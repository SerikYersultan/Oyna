from collections import defaultdict
from datetime import timedelta
from itertools import batched

from django.db import transaction
from django.utils import timezone

from .models import AuditEntry, NoticeKind, Notification, NotificationPreferences


def insert_notices(rows, kind):
    recipients = {row.recipient_id for row in rows}
    if not recipients:
        return
    disabled = set(
        NotificationPreferences.objects.filter(
            recipient_id__in=recipients, disabled_kinds__contains=[kind]
        ).values_list("recipient_id", flat=True)
    )
    Notification.objects.bulk_create(
        [row for row in rows if row.recipient_id not in disabled],
        ignore_conflicts=True,
    )


def notify(recipients, kind, key, title, location, detail=""):
    """Write inbox entries in the caller's business transaction."""
    ids = {user_id for user_id in recipients if user_id is not None}
    insert_notices(
        [
            Notification(
                recipient_id=recipient,
                kind=kind,
                event_key=key,
                title=title,
                detail=detail,
                location=location,
            )
            for recipient in sorted(ids)
        ],
        kind,
    )


def audit(actor, action, target_type, target_id, previous, current, reason):
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        previous=previous or "",
        current=current or "",
        reason=reason,
    )


@transaction.atomic
def remind(at=None):
    from apps.bookings.models import Booking, BookingStatus
    from apps.matches.models import Participation, ParticipationStatus

    now = at or timezone.now()
    bookings = Booking.objects.filter(
        status=BookingStatus.CONFIRMED,
        claim__starts_at__gt=now,
        claim__starts_at__lte=now + timedelta(hours=24),
    ).select_for_update(of=("self",), skip_locked=True)
    for batch in batched(bookings.iterator(chunk_size=100), 100):
        recipients = defaultdict(list)
        match_ids = [booking.match_id for booking in batch if booking.match_id]
        for match, player in Participation.objects.filter(
            match_id__in=match_ids,
            status=ParticipationStatus.PAID,
        ).values_list("match_id", "player_id"):
            recipients[match].append(player)
        rows = [
            Notification(
                recipient_id=player,
                kind=NoticeKind.BOOKING_REMINDER,
                event_key=f"booking-reminder:{booking.pk}",
                title=booking.venue_snapshot["name"],
                location=f"/bookings/{booking.pk}",
            )
            for booking in batch
            for player in ([booking.player_id] if booking.player_id else recipients[booking.match_id])
        ]
        insert_notices(rows, NoticeKind.BOOKING_REMINDER)
