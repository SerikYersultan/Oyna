from datetime import timedelta
from logging import getLogger

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.timezone import now as business_now

from apps.bookings.models import Booking
from apps.bookings.services import player_lock, snapshot, venue_lock
from apps.facilities.idempotency import fingerprint, remember, replay, request_key
from apps.facilities.models import ClaimKind, Facility, Slot, SlotClaim
from apps.facilities.schedule import active_claims, overlaps, validate_interval
from apps.facilities.scheduling_service import (
    facility_lock,
    owner_and_venue_approved,
    owner_lock,
    save_interval,
    slot_conflict,
)
from apps.operations.models import NoticeKind
from apps.operations.notifications import notify
from config.errors import DomainError

from .models import (
    CAPACITY,
    EventType,
    MatchStatus,
    MockPayment,
    OpenMatch,
    Participation,
    ParticipationStatus,
    PaymentEvent,
    PaymentStatus,
)
from .representation import match_data, participation_data, payment_data

logger = getLogger(__name__)


def receipt(actor_id, operation, key, payload):
    return {"actor_id": actor_id, "operation": operation, "key": request_key(key)}, fingerprint(payload)


def match_lock(match_id):
    ref = get_object_or_404(OpenMatch.objects.select_related("claim"), pk=match_id)
    venue_lock(ref.claim.facility_id)
    return (
        OpenMatch.objects.select_for_update(of=("self", "claim"))
        .select_related("claim__facility__city")
        .get(pk=match_id)
    )


def require_open(match, now):
    if match.status != MatchStatus.OPEN or now >= match.cutoff_at:
        raise DomainError(409, "MATCH_CLOSED", "Registration for this match has closed.")


@transaction.atomic
def publish(owner_id, data, key):
    lookup, digest = receipt(owner_id, "publish_match", key, data)
    owner = owner_lock(owner_id)
    ref = get_object_or_404(Slot.objects.only("facility_id"), pk=data["slot_id"], facility__owner_id=owner_id)
    venue = facility_lock(owner_id, ref.facility_id)
    owner_and_venue_approved(owner, venue)
    if cached := replay(lookup, digest):
        return cached
    slot = Slot.objects.select_for_update().get(pk=ref.pk, facility=venue)
    now = business_now()
    validate_interval(venue, slot.starts_at, slot.ends_at, now=now)
    if not venue.sports.filter(slug="football").exists() or slot.ends_at - slot.starts_at != timedelta(
        hours=1
    ):
        raise DomainError(
            400, "VALIDATION_ERROR", "Open matches require a 60-minute slot at a football venue."
        )
    if not now < data["cutoff_at"] < slot.starts_at:
        raise DomainError(400, "INVALID_CUTOFF", "Choose a cutoff in the future and before kickoff.")
    total = data["total_price_kzt"]
    if total <= 0 or total % CAPACITY:
        raise DomainError(400, "INVALID_PRICE", "The total must be a positive multiple of 10 KZT.")
    if not slot.is_published or overlaps(active_claims(venue.pk), slot.starts_at, slot.ends_at).exists():
        raise slot_conflict("This time is no longer available for a match.")
    claim = SlotClaim(
        facility=venue, slot=slot, starts_at=slot.starts_at, ends_at=slot.ends_at, kind=ClaimKind.MATCH_HOLD
    )
    save_interval(claim)
    match = OpenMatch.objects.create(
        claim=claim,
        owner=owner,
        title=data.get("title") or f"5-a-side at {venue.name}"[:100],
        cutoff_at=data["cutoff_at"],
        total_price_kzt=total,
        price_per_player_kzt=total // CAPACITY,
    )
    return remember(lookup, digest, match_data(match, now, owner_view=True), 201)


@transaction.atomic
def join(player_id, match_id, key):
    lookup, digest = receipt(player_id, "join_match", key, {"match_id": match_id})
    player_lock(player_id)
    if cached := replay(lookup, digest):
        return cached
    match = match_lock(match_id)
    now = business_now()
    require_open(match, now)
    if not Facility.objects.public().filter(pk=match.claim.facility_id).exists():
        raise DomainError(404, "NOT_FOUND", "This match is unavailable.")
    active = match.participations.filter(released_at__isnull=True)
    if existing := active.filter(player_id=player_id).first():
        return remember(lookup, digest, participation_data(existing, now), 200)
    used = set(active.values_list("seat", flat=True))
    seat = next((n for n in range(1, CAPACITY + 1) if n not in used), None)
    if seat is None:
        raise DomainError(409, "CAPACITY_FULL", "All ten places are currently held.")
    participant = Participation.objects.create(match=match, player_id=player_id, seat=seat)
    MockPayment.objects.create(participation=participant, amount_kzt=match.price_per_player_kzt)
    return remember(lookup, digest, participation_data(participant, now), 201)


def set_payment(payment, status, now, reason=""):
    kinds = {
        PaymentStatus.SUCCESS: NoticeKind.MOCK_SUCCESS,
        PaymentStatus.FAILED: NoticeKind.MOCK_FAILED,
        PaymentStatus.REFUNDED: NoticeKind.MOCK_REFUND,
    }
    part = payment.participation
    notify(
        [part.player_id],
        kinds[status],
        f"match-payment:{payment.pk}:{status}",
        part.match.title,
        "/participations",
    )
    payment.status = status
    payment.failure_reason = reason
    payment.settled_at = now
    payment.save(update_fields=["status", "failure_reason", "settled_at"])


def refund(payment, now):
    if payment.status != PaymentStatus.SUCCESS:
        return
    PaymentEvent.objects.get_or_create(
        payment=payment,
        event_type=EventType.REFUND,
        defaults={"event_key": f"refund:{payment.pk}", "amount_kzt": payment.amount_kzt},
    )
    set_payment(payment, PaymentStatus.REFUNDED, now)


def release(participation, now):
    if participation.released_at is None:
        participation.status = ParticipationStatus.RELEASED
        participation.released_at = now
        participation.save(update_fields=["status", "released_at"])


@transaction.atomic
def leave(player_id, match_id, key):
    lookup, digest = receipt(player_id, "leave_match", key, {"match_id": match_id})
    player_lock(player_id)
    if cached := replay(lookup, digest):
        return cached
    match = match_lock(match_id)
    now = business_now()
    participant = match.participations.filter(player_id=player_id).order_by("-joined_at", "-id").first()
    if participant is None:
        raise DomainError(404, "NOT_FOUND", "No participation was found for this account.")
    require_open(match, now)
    release(participant, now)
    refund(participant.payment, now)
    return remember(lookup, digest, participation_data(participant, now), 200)


def verified_hold(match):
    claim = match.claim
    return (
        claim.kind == ClaimKind.MATCH_HOLD
        and claim.released_at is None
        and claim.slot_id is not None
        and claim.slot.facility_id == claim.facility_id
        and claim.slot.starts_at == claim.starts_at
        and claim.slot.ends_at == claim.ends_at
        and claim.facility.owner_id == match.owner_id
        and not Booking.objects.filter(claim_id=claim.pk).exists()
    )


def settle_locked(match, now):
    if match.status == MatchStatus.CONFIRMED:
        return match.booking
    if match.status != MatchStatus.OPEN or now >= match.cutoff_at:
        return None
    paid = match.participations.filter(status=ParticipationStatus.PAID, payment__status=PaymentStatus.SUCCESS)
    if paid.count() != CAPACITY:
        return None
    if not verified_hold(match):
        match.needs_review = True
        logger.warning("Open match %s has an invalid hold.", match.pk)
        match.save(update_fields=["needs_review"])
        return None
    claim = match.claim
    booking = Booking.objects.create(
        claim=claim,
        match=match,
        total_price_kzt=match.total_price_kzt,
        venue_snapshot=snapshot(claim.facility),
    )
    claim.kind = ClaimKind.MATCH_BOOKING
    claim.save(update_fields=["kind"])
    match.status = MatchStatus.CONFIRMED
    match.save(update_fields=["status"])
    recipients = [*paid.values_list("player_id", flat=True), match.owner_id]
    notify(
        recipients,
        NoticeKind.MATCH_CONFIRMED,
        f"match-confirmed:{match.pk}",
        match.title,
        f"/matches/{match.pk}",
    )
    return booking


@transaction.atomic
def settle_match(match_id):
    return settle_locked(match_lock(match_id), business_now())


def expire_locked(match, now):
    if match.status != MatchStatus.OPEN or now < match.cutoff_at:
        return False
    claim = match.claim
    match.needs_review |= not verified_hold(match)
    if (
        claim.kind == ClaimKind.MATCH_HOLD
        and claim.released_at is None
        and not Booking.objects.filter(claim_id=claim.pk).exists()
    ):
        claim.released_at = now
        claim.save(update_fields=["released_at"])
    for participant in match.participations.select_related("payment", "match"):
        release(participant, now)
        payment = participant.payment
        if payment.status == PaymentStatus.PENDING:
            set_payment(payment, PaymentStatus.FAILED, now, "EXPIRED")
        else:
            refund(payment, now)
    match.status = MatchStatus.EXPIRED
    match.save(update_fields=["status", "needs_review"])
    recipients = [*match.participations.values_list("player_id", flat=True), match.owner_id]
    notify(
        recipients, NoticeKind.MATCH_EXPIRED, f"match-expired:{match.pk}", match.title, f"/matches/{match.pk}"
    )
    return True


@transaction.atomic
def expire_match(match_id, *, at=None):
    match = match_lock(match_id)
    return expire_locked(match, at if at is not None else business_now())


@transaction.atomic
def simulate(player_id, payment_id, data, key):
    if not settings.MOCK_PAYMENTS:
        raise DomainError(403, "MOCK_DISABLED", "Mock payment simulation is disabled.")
    lookup, digest = receipt(player_id, "simulate_payment", key, {"payment_id": payment_id, **data})
    player_lock(player_id)
    ref = get_object_or_404(
        MockPayment.objects.select_related("participation"), pk=payment_id, participation__player_id=player_id
    )
    if cached := replay(lookup, digest):
        return cached
    match = match_lock(ref.participation.match_id)
    now = business_now()
    existing = PaymentEvent.objects.filter(event_key=data["event_key"]).first()
    if existing and (existing.payment_id != ref.pk or existing.event_type != data["outcome"]):
        raise DomainError(
            409, "IDEMPOTENCY_CONFLICT", "This event key was used for a different payment outcome."
        )
    if not existing:
        expire_locked(match, now)
    payment = MockPayment.objects.select_related("participation").get(pk=payment_id)
    participant = payment.participation
    participant.match = match
    participant.payment = payment
    if not existing:
        outcome = data["outcome"]
        late_success = (
            outcome == EventType.SUCCESS
            and participant.status == ParticipationStatus.RELEASED
            and payment.status == PaymentStatus.FAILED
            and payment.failure_reason == "EXPIRED"
        )
        if payment.status != PaymentStatus.PENDING and not late_success:
            raise DomainError(409, "INVALID_TRANSITION", "This payment already has an outcome.")
        event, created = PaymentEvent.objects.get_or_create(
            event_key=data["event_key"],
            defaults={"payment": payment, "event_type": outcome, "amount_kzt": payment.amount_kzt},
        )
        if not created and (event.payment_id != ref.pk or event.event_type != outcome):
            raise DomainError(
                409, "IDEMPOTENCY_CONFLICT", "This event key was used for a different payment outcome."
            )
        if outcome == EventType.FAILED:
            release(participant, now)
            set_payment(payment, PaymentStatus.FAILED, now, "SIMULATED")
        else:
            set_payment(payment, PaymentStatus.SUCCESS, now)
            if (
                participant.released_at is not None
                or match.status != MatchStatus.OPEN
                or now >= match.cutoff_at
            ):
                refund(payment, now)
            else:
                participant.status = ParticipationStatus.PAID
                participant.save(update_fields=["status"])
                settle_locked(match, now)
    return remember(lookup, digest, payment_data(payment, now), 200)
