from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.timezone import now as business_now

from apps.accounts.models import Role, User
from apps.facilities.idempotency import fingerprint, remember, replay, request_key
from apps.facilities.models import ClaimKind, Facility, Slot, SlotClaim
from apps.facilities.schedule import active_claims, overlaps, slot_price, validate_interval
from apps.facilities.scheduling_service import facility_lock, owner_lock, save_interval, slot_conflict
from apps.facilities.serializers import safe_photos
from apps.operations.models import NoticeKind
from apps.operations.notifications import notify
from config.errors import DomainError

from .models import Booking, BookingStatus
from .representation import CANCELLATION_WINDOW, booking_data


def player_lock(player_id):
    player = User.objects.select_for_update(no_key=True).get(pk=player_id)
    if not player.is_active or player.role != Role.PLAYER:
        raise DomainError(403, "FORBIDDEN", "A player account is required to manage reservations.")


def venue_lock(facility_id):
    # Ownership is immutable in the current API. Follow the scheduling write order.
    venue = get_object_or_404(Facility.objects.only("owner_id"), pk=facility_id)
    owner_lock(venue.owner_id)
    return facility_lock(venue.owner_id, facility_id)


def snapshot(venue):
    photo = next(safe_photos(venue), None)
    return {
        "name": venue.name,
        "address": venue.address,
        "city": venue.city.name,
        "cover_photo_url": photo.url if photo else None,
        "is_sample": venue.is_sample,
    }


@transaction.atomic
def reserve(player_id, data, key):
    lookup = {"actor_id": player_id, "operation": "private_booking", "key": request_key(key)}
    digest = fingerprint(data)
    player_lock(player_id)
    if cached := replay(lookup, digest):
        return cached

    reference = get_object_or_404(Slot.objects.only("facility_id"), pk=data["slot_id"])
    venue = venue_lock(reference.facility_id)
    if not Facility.objects.public().filter(pk=venue.pk).exists():
        raise DomainError(404, "NOT_FOUND", "This facility is not available.")
    slot = get_object_or_404(Slot.objects.select_for_update(), pk=reference.pk, facility=venue)
    slot.facility = venue
    now = business_now()
    validate_interval(venue, slot.starts_at, slot.ends_at, now=now)
    if not slot.is_published or overlaps(active_claims(venue.pk), slot.starts_at, slot.ends_at).exists():
        raise slot_conflict("This time is no longer available. Choose another slot.")
    _, total = slot_price(slot)
    if "expected_total_price_kzt" in data and data["expected_total_price_kzt"] != total:
        raise DomainError(
            409,
            "PRICE_CHANGED",
            "The price changed. Review the updated total before confirming.",
            fields={"total_price_kzt": [str(total)]},
        )
    claim = SlotClaim(
        facility=venue,
        slot=slot,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        kind=ClaimKind.PRIVATE,
    )
    save_interval(claim)
    booking = Booking.objects.create(
        claim=claim,
        player_id=player_id,
        total_price_kzt=total,
        venue_snapshot=snapshot(venue),
    )
    notify(
        [player_id],
        NoticeKind.BOOKING_CONFIRMED,
        f"booking-confirmed:{booking.pk}",
        booking.venue_snapshot["name"],
        f"/bookings/{booking.pk}",
    )
    return remember(lookup, digest, booking_data(booking, now), 201)


@transaction.atomic
def cancel(player_id, booking_id, key):
    lookup = {"actor_id": player_id, "operation": "cancel_private_booking", "key": request_key(key)}
    digest = fingerprint({"booking_id": booking_id})
    player_lock(player_id)
    ref = get_object_or_404(Booking.objects.select_related("claim"), pk=booking_id, player_id=player_id)
    if cached := replay(lookup, digest):
        return cached
    venue_lock(ref.claim.facility_id)
    booking = get_object_or_404(Booking.objects.select_for_update(), pk=booking_id, player_id=player_id)
    claim = SlotClaim.objects.select_for_update().get(pk=booking.claim_id)
    booking.claim = claim
    now = business_now()
    if booking.status == BookingStatus.CONFIRMED:
        from apps.splits.services import close_for_cancellation

        if now > claim.starts_at - CANCELLATION_WINDOW:
            raise DomainError(409, "CANCELLATION_TOO_LATE", "The two-hour cancellation deadline has passed.")
        claim.released_at = now
        claim.save(update_fields=["released_at"])
        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = now
        booking.save(update_fields=["status", "cancelled_at"])
        close_for_cancellation(booking, now)
        notify(
            [player_id],
            NoticeKind.BOOKING_CANCELLED,
            f"booking-cancelled:{booking.pk}",
            booking.venue_snapshot["name"],
            f"/bookings/{booking.pk}",
        )
    return remember(lookup, digest, booking_data(booking, now), 200)
