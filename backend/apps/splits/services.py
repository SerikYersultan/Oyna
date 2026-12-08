from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.bookings.models import Booking, BookingStatus
from apps.bookings.services import player_lock, venue_lock
from apps.community.queries import public_profiles
from apps.facilities.idempotency import fingerprint, remember, replay, request_key
from apps.operations.models import NoticeKind
from apps.operations.notifications import notify
from config.errors import DomainError

from .models import EventKind, InvitationState, PaymentState, SplitEvent, SplitGroup, SplitMode, SplitPayment


def allocation(mode, total, organizer, invitees, custom):
    players = [organizer, *sorted(invitees)]
    if len(set(players)) != len(players):
        raise ValidationError(
            {"invitees": ["Each player may appear once. The organizer is included automatically."]}
        )
    if mode == SplitMode.EQUAL:
        if custom:
            raise ValidationError({"shares": ["Use custom mode to enter share amounts."]})
        quotient, remainder = divmod(total, len(players))
        if quotient == 0:
            raise ValidationError({"invitees": ["The amount is too small to allocate positive shares."]})
        return [(player, quotient + (index < remainder)) for index, player in enumerate(players)]
    amounts = {share["player_id"]: share["amount_kzt"] for share in custom}
    if len(amounts) != len(custom) or set(amounts) != set(players) or sum(amounts.values()) != total:
        raise ValidationError(
            {"shares": ["Enter one positive share per player. Shares must equal the booking total."]}
        )
    return [(player, amounts[player]) for player in players]


def open_booking(booking):
    if booking.status != BookingStatus.CONFIRMED or booking.claim.starts_at <= timezone.now():
        raise DomainError(409, "SPLIT_CLOSED", "The reservation is cancelled or has already started.")


def idempotency(actor, operation, key, data):
    lookup = {"actor_id": actor, "operation": operation, "key": request_key(key)}
    digest = fingerprint(data)
    player_lock(actor)
    return lookup, digest, replay(lookup, digest)


@transaction.atomic
def create(actor, booking_id, data, key):
    lookup, digest, cached = idempotency(actor, "split_create", key, {"booking_id": booking_id, **data})
    if cached:
        return cached
    ref = get_object_or_404(Booking.objects.select_related("claim"), pk=booking_id, player_id=actor)
    venue_lock(ref.claim.facility_id)
    booking = Booking.objects.select_for_update().select_related("claim").get(pk=booking_id)
    open_booking(booking)
    if SplitGroup.objects.filter(booking=booking).exists():
        raise DomainError(
            409, "SPLIT_EXISTS", "This booking already has a split. Allocations are fixed once sent."
        )
    shares = allocation(data["mode"], booking.total_price_kzt, actor, data["invitees"], data["shares"])
    if public_profiles().filter(pk__in=data["invitees"]).count() != len(data["invitees"]):
        raise ValidationError({"invitees": ["Choose available players from the Community directory."]})
    group = SplitGroup.objects.create(booking=booking, mode=data["mode"])
    now = timezone.now()
    for index, (player_id, amount) in enumerate(shares):
        own = player_id == actor
        share = group.shares.create(
            player_id=player_id,
            amount_kzt=amount,
            ordinal=index,
            invitation_status=InvitationState.ACCEPTED if own else InvitationState.INVITED,
            invitation_decided_at=now if own else None,
        )
        SplitPayment.objects.create(share=share)
        if not own:
            notify(
                [player_id],
                NoticeKind.SPLIT_INVITED,
                f"split-invited:{share.pk}",
                booking.venue_snapshot["name"],
                f"/splits/{group.pk}",
            )
    return remember(lookup, digest, {"id": str(group.pk)}, 201)


def locked_share(actor, share_id):
    ref = get_object_or_404(
        SplitPayment.objects.select_related("share__group__booking__claim"),
        share_id=share_id,
        share__player_id=actor,
    )
    booking_id = ref.share.group.booking_id
    venue_lock(ref.share.group.booking.claim.facility_id)
    booking = Booking.objects.select_for_update().select_related("claim").get(pk=booking_id)
    return booking, SplitPayment.objects.select_for_update().select_related("share").get(pk=ref.pk)


def record(payment, kind, target):
    event = SplitEvent.objects.create(payment=payment, attempt=payment.attempt, kind=kind)
    kinds = {
        EventKind.SUCCESS: NoticeKind.MOCK_SUCCESS,
        EventKind.FAILURE: NoticeKind.MOCK_FAILED,
        EventKind.REFUND: NoticeKind.MOCK_REFUND,
    }
    if kind in kinds:
        notify(
            [payment.share.player_id],
            kinds[kind],
            f"split-event:{event.pk}",
            "Private booking split",
            f"/splits/{payment.share.group_id}",
        )
    payment.status = target
    payment.save(update_fields=["status"])


def decide(payment, action):
    share = payment.share
    target = InvitationState.ACCEPTED if action == "accept" else InvitationState.DECLINED
    if share.invitation_status == target:
        return
    if share.invitation_status != InvitationState.INVITED:
        raise DomainError(409, "INVALID_TRANSITION", "This invitation has already been resolved.")
    share.invitation_status = target
    share.invitation_decided_at = timezone.now()
    share.save(update_fields=["invitation_status", "invitation_decided_at"])
    if target == InvitationState.DECLINED:
        record(payment, EventKind.VOID, PaymentState.VOID)


def pay(payment, action, attempt):
    if payment.share.invitation_status != InvitationState.ACCEPTED:
        raise DomainError(409, "INVITATION_REQUIRED", "Accept the invitation before starting a mock payment.")
    if attempt != payment.attempt:
        raise DomainError(409, "PAYMENT_ATTEMPT_CHANGED", "Refresh this payment to see the current attempt.")
    if action == "start":
        if payment.status == PaymentState.PENDING:
            return
        if payment.status not in (PaymentState.OUTSTANDING, PaymentState.FAILED):
            raise DomainError(409, "INVALID_TRANSITION", "This share cannot start a new payment.")
        if payment.status == PaymentState.FAILED:
            payment.attempt += 1
        payment.status = PaymentState.PENDING
        payment.save(update_fields=["attempt", "status"])
        return
    target = PaymentState.PAID if action == "success" else PaymentState.FAILED
    if payment.status == target:
        return
    if payment.status != PaymentState.PENDING:
        raise DomainError(409, "INVALID_TRANSITION", "Start a mock payment before submitting its outcome.")
    record(payment, EventKind.SUCCESS if action == "success" else EventKind.FAILURE, target)


@transaction.atomic
def change_share(actor, share_id, data, key, *, invitation):
    if not invitation and not settings.MOCK_PAYMENTS:
        raise DomainError(403, "MOCK_PAYMENTS_DISABLED", "Mock payments are disabled.")
    operation = "split_invitation" if invitation else "split_payment"
    lookup, digest, cached = idempotency(actor, operation, key, {"share_id": share_id, **data})
    if cached:
        return cached
    booking, payment = locked_share(actor, share_id)
    open_booking(booking)
    if invitation:
        decide(payment, data["action"])
    else:
        pay(payment, data["action"], data["attempt"])
    return remember(
        lookup,
        digest,
        {
            "id": str(payment.share_id),
            "payment_id": str(payment.pk),
            "status": payment.status,
            "invitation_status": payment.share.invitation_status,
            "attempt": payment.attempt,
        },
        200,
    )


def close_for_cancellation(booking, now):
    payments = (
        SplitPayment.objects.select_for_update()
        .filter(share__group__booking=booking)
        .select_related("share")
        .order_by("share__ordinal")
    )
    for payment in payments:
        share = payment.share
        if share.invitation_status == InvitationState.INVITED:
            share.invitation_status = InvitationState.CANCELLED
            share.invitation_decided_at = now
            share.save(update_fields=["invitation_status", "invitation_decided_at"])
        if payment.status == PaymentState.PAID:
            record(payment, EventKind.REFUND, PaymentState.REFUNDED)
        elif payment.status in (PaymentState.OUTSTANDING, PaymentState.PENDING, PaymentState.FAILED):
            record(payment, EventKind.VOID, PaymentState.VOID)
