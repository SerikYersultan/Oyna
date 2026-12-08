from datetime import datetime, timedelta
from datetime import timezone as utc_timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.pricing.rates import effective_rate

from .models import ClaimKind, Slot, SlotClaim

ALMATY = ZoneInfo("Asia/Almaty")
CLAIM_STATE = {
    ClaimKind.PRIVATE: "BOOKED",
    ClaimKind.MATCH_BOOKING: "BOOKED",
    ClaimKind.OWNER_BLOCK: "OWNER_BLOCK",
    ClaimKind.MATCH_HOLD: "MATCH_HOLD",
}
STATE_PRIORITY = {"BOOKED": 0, "OWNER_BLOCK": 1, "MATCH_HOLD": 2}


def local_today():
    return timezone.localdate(timezone=ALMATY)


def day_bounds(day):
    return (
        datetime.combine(day, datetime.min.time(), ALMATY),
        datetime.combine(day + timedelta(days=1), datetime.min.time(), ALMATY),
    )


def overlaps(query, starts_at, ends_at):
    return query.filter(starts_at__lt=ends_at, ends_at__gt=starts_at)


def active_claims(facility_id):
    return SlotClaim.objects.filter(facility_id=facility_id, released_at__isnull=True)


def eligible_slots(facility_id, day, now):
    start, end = day_bounds(day)
    return Slot.objects.filter(
        facility_id=facility_id,
        is_published=True,
        starts_at__gte=start,
        starts_at__lt=end,
        starts_at__gt=now,
    )


def free_slots(slots):
    occupied = overlaps(active_claims(OuterRef("facility_id")), OuterRef("starts_at"), OuterRef("ends_at"))
    return slots.filter(~Exists(occupied))


def validate_interval(facility, starts_at, ends_at, *, now=None):
    start = starts_at.astimezone(ALMATY)
    end = ends_at.astimezone(ALMATY)
    if starts_at <= (timezone.now() if now is None else now):
        raise ValidationError({"starts_at": ["Choose a future start time in Almaty."]})
    if start >= end:
        raise ValidationError({"ends_at": ["End time must be after the start time."]})
    if start.date() != end.date() or start.time() < facility.opens_at or end.time() > facility.closes_at:
        raise ValidationError(
            {"ends_at": ["The interval must be within the facility’s daily working hours."]}
        )


def iso_utc(value):
    return value.astimezone(utc_timezone.utc).isoformat().replace("+00:00", "Z")


def slot_price(slot, rules=None):
    minutes = int((slot.ends_at - slot.starts_at).total_seconds() // 60)
    hourly = slot.price_override_kzt
    if hourly is None:
        hourly, _ = effective_rate(slot.facility, slot.starts_at.astimezone(ALMATY), rules)
    return minutes, int((Decimal(hourly) * minutes / 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def slot_data(slot, claims, now, rules=None):
    matches = [claim for claim in claims if claim.starts_at < slot.ends_at and claim.ends_at > slot.starts_at]
    if slot.starts_at <= now:
        state = "PAST"
    elif not slot.is_published:
        state = "UNAVAILABLE"
    else:
        state = min(
            (CLAIM_STATE[claim.kind] for claim in matches), key=STATE_PRIORITY.get, default="AVAILABLE"
        )
    minutes, total = slot_price(slot, rules)
    return {
        "id": str(slot.pk),
        "starts_at": iso_utc(slot.starts_at),
        "ends_at": iso_utc(slot.ends_at),
        "duration_minutes": minutes,
        "total_price_kzt": total,
        "availability": state,
        "bookable": state == "AVAILABLE",
    }


def block_data(claim):
    return {
        "id": str(claim.pk),
        "facility_id": str(claim.facility_id),
        "slot_id": str(claim.slot_id) if claim.slot_id else None,
        "kind": claim.kind,
        "starts_at": iso_utc(claim.starts_at),
        "ends_at": iso_utc(claim.ends_at),
        "reason": claim.reason,
        "released_at": iso_utc(claim.released_at) if claim.released_at else None,
    }


def calendar_data(facility, day, private=False):
    start, end = day_bounds(day)
    slots = facility.slots.filter(starts_at__gte=start, starts_at__lt=end).select_related("facility")
    if not private:
        slots = slots.filter(is_published=True)
    claims = list(overlaps(active_claims(facility.pk), start, end))
    rules = list(facility.rates.filter(weekday=day.weekday(), enabled=True))
    now = timezone.now()
    payload = {
        "facility_id": str(facility.pk),
        "date": day.isoformat(),
        "timezone": ALMATY.key,
        "slots": [slot_data(slot, claims, now, rules) for slot in slots],
    }
    if private:
        payload["slots"] = [
            dict(data, is_published=slot.is_published, price_override_kzt=slot.price_override_kzt)
            for data, slot in zip(payload["slots"], slots, strict=True)
        ]
        payload["blocks"] = [block_data(claim) for claim in claims if claim.kind == ClaimKind.OWNER_BLOCK]
    return payload
