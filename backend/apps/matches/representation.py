from django.conf import settings
from django.db.models import Count, Q

from apps.facilities.schedule import iso_utc

from .models import CAPACITY, MatchStatus, ParticipationStatus


def with_counts(query):
    return query.annotate(
        held_count=Count("participations", filter=Q(participations__released_at__isnull=True)),
        paid_count=Count("participations", filter=Q(participations__status=ParticipationStatus.PAID)),
    )


def counts(match):
    if hasattr(match, "held_count"):
        return match.held_count, match.paid_count
    active = match.participations.filter(released_at__isnull=True)
    return active.count(), active.filter(status=ParticipationStatus.PAID).count()


def match_data(match, now, *, owner_view=False):
    claim = match.claim
    venue = claim.facility
    held, paid = counts(match)
    can_join = match.status == MatchStatus.OPEN and now < match.cutoff_at
    result = {
        "id": str(match.pk),
        "title": match.title,
        "facility_id": str(venue.pk),
        "facility_name": venue.name,
        "city": venue.city.name,
        "is_sample": venue.is_sample,
        "starts_at": iso_utc(claim.starts_at),
        "ends_at": iso_utc(claim.ends_at),
        "cutoff_at": iso_utc(match.cutoff_at),
        "server_now": iso_utc(now),
        "status": match.status,
        "capacity": CAPACITY,
        "minimum_players": CAPACITY,
        "held_count": held,
        "paid_count": paid,
        "remaining_places": CAPACITY - held if can_join else 0,
        "accepting_joins": can_join,
        "payment_mode": "MOCK",
        "price_per_player_kzt": match.price_per_player_kzt,
        "total_price_kzt": match.total_price_kzt,
    }
    if owner_view:
        result["needs_review"] = match.needs_review
    return result


def participation_data(participation, now):
    match = participation.match
    payment = participation.payment
    held, paid = counts(match)
    result = {
        "participation_id": str(participation.pk),
        "participation_status": participation.status,
        "payment_id": str(payment.pk),
        "payment_status": payment.status,
        "amount_kzt": payment.amount_kzt,
        "match_id": str(match.pk),
        "match_status": match.status,
        "held_count": held,
        "paid_count": paid,
        "joined_at": iso_utc(participation.joined_at),
        "released_at": iso_utc(participation.released_at) if participation.released_at else None,
        "can_leave": (
            participation.released_at is None and match.status == MatchStatus.OPEN and now < match.cutoff_at
        ),
    }
    if match.status == MatchStatus.CONFIRMED and participation.status == ParticipationStatus.PAID:
        result["booking_id"] = str(match.booking.pk)
    return result


def payment_data(payment, now):
    return {
        **participation_data(payment.participation, now),
        "provider": payment.provider,
        "simulation_enabled": settings.MOCK_PAYMENTS,
        "failure_reason": payment.failure_reason,
        "settled_at": iso_utc(payment.settled_at) if payment.settled_at else None,
    }
