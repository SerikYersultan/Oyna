from uuid import uuid4

from django.conf import settings
from django.db import models


class BookingStatus(models.TextChoices):
    CONFIRMED = "CONFIRMED", "Confirmed"
    CANCELLED = "CANCELLED", "Cancelled"


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    claim = models.OneToOneField("facilities.SlotClaim", on_delete=models.PROTECT, related_name="booking")
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings", null=True, blank=True
    )
    match = models.OneToOneField(
        "matches.OpenMatch", on_delete=models.PROTECT, null=True, blank=True, related_name="booking"
    )
    status = models.CharField(max_length=9, choices=BookingStatus, default=BookingStatus.CONFIRMED)
    total_price_kzt = models.PositiveBigIntegerField()
    venue_snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=["player", "status", "-created_at"], name="booking_player_history")]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(player__isnull=False, match__isnull=True)
                    | models.Q(player__isnull=True, match__isnull=False, status=BookingStatus.CONFIRMED)
                ),
                name="booking_private_or_confirmed_match",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=BookingStatus.CONFIRMED, cancelled_at__isnull=True)
                    | models.Q(status=BookingStatus.CANCELLED, cancelled_at__isnull=False)
                ),
                name="booking_status_matches_cancellation",
            ),
        ]
