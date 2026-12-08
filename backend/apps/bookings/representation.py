from datetime import timedelta

from apps.facilities.schedule import iso_utc

from .models import BookingStatus

CANCELLATION_WINDOW = timedelta(hours=2)


def booking_period(booking, now):
    if booking.status == BookingStatus.CANCELLED:
        return "cancelled"
    return "completed" if booking.claim.ends_at <= now else "upcoming"


def booking_data(booking, now, *, owner_view=False):
    claim = booking.claim
    deadline = claim.starts_at - CANCELLATION_WINDOW
    data = {
        "id": str(booking.pk),
        "type": "GROUP" if booking.match_id else "PRIVATE",
        "match_id": str(booking.match_id) if booking.match_id else None,
        "status": booking.status,
        "period": booking_period(booking, now),
        "facility_id": str(claim.facility_id),
        "slot_id": str(claim.slot_id),
        "starts_at": iso_utc(claim.starts_at),
        "ends_at": iso_utc(claim.ends_at),
        "duration_minutes": int((claim.ends_at - claim.starts_at).total_seconds() // 60),
        "total_price_kzt": booking.total_price_kzt,
        "created_at": iso_utc(booking.created_at),
        "cancelled_at": iso_utc(booking.cancelled_at) if booking.cancelled_at else None,
        "cancel_until": iso_utc(deadline) if not booking.match_id else None,
        "can_cancel": not owner_view
        and not booking.match_id
        and booking.status == BookingStatus.CONFIRMED
        and now <= deadline,
        "facility": booking.venue_snapshot,
    }
    if owner_view:
        data["player_display_name"] = booking.player.display_name if booking.player_id else None
    return data
