from uuid import uuid4

from django.conf import settings
from django.db import models

CAPACITY = 10


class MatchStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    CONFIRMED = "CONFIRMED", "Confirmed"
    EXPIRED = "EXPIRED", "Expired"


class ParticipationStatus(models.TextChoices):
    PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
    PAID = "PAID", "Paid"
    RELEASED = "RELEASED", "Released"


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SUCCESS = "SUCCESS", "Success"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"


class OpenMatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    claim = models.OneToOneField("facilities.SlotClaim", on_delete=models.PROTECT, related_name="open_match")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="open_matches")
    title = models.CharField(max_length=100)
    cutoff_at = models.DateTimeField()
    total_price_kzt = models.PositiveBigIntegerField()
    price_per_player_kzt = models.PositiveBigIntegerField()
    status = models.CharField(max_length=9, choices=MatchStatus, default=MatchStatus.OPEN)
    needs_review = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["status", "cutoff_at"], name="match_expiry_queue")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=MatchStatus.values), name="valid_match_status"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    price_per_player_kzt__gt=0, total_price_kzt=models.F("price_per_player_kzt") * CAPACITY
                ),
                name="match_total_equals_ten_shares",
            ),
        ]


class Participation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    match = models.ForeignKey(OpenMatch, on_delete=models.PROTECT, related_name="participations")
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="match_participations"
    )
    seat = models.PositiveSmallIntegerField()
    status = models.CharField(
        max_length=15, choices=ParticipationStatus, default=ParticipationStatus.PENDING_PAYMENT
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["player", "-joined_at"], name="participation_player_history")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(seat__gte=1, seat__lte=CAPACITY), name="valid_match_seat"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status__in=[ParticipationStatus.PENDING_PAYMENT, ParticipationStatus.PAID],
                        released_at__isnull=True,
                    )
                    | models.Q(status=ParticipationStatus.RELEASED, released_at__isnull=False)
                ),
                name="participation_release_state",
            ),
            models.UniqueConstraint(
                fields=["match", "player"],
                condition=models.Q(released_at__isnull=True),
                name="unique_active_match_player",
            ),
            models.UniqueConstraint(
                fields=["match", "seat"],
                condition=models.Q(released_at__isnull=True),
                name="unique_active_match_seat",
            ),
        ]


class MockPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    participation = models.OneToOneField(Participation, on_delete=models.PROTECT, related_name="payment")
    provider = models.CharField(max_length=4, default="MOCK", editable=False)
    amount_kzt = models.PositiveBigIntegerField()
    status = models.CharField(max_length=8, choices=PaymentStatus, default=PaymentStatus.PENDING)
    failure_reason = models.CharField(max_length=16, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(provider="MOCK", amount_kzt__gt=0), name="valid_mock_intent"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=PaymentStatus.PENDING, settled_at__isnull=True)
                    | models.Q(
                        status__in=[PaymentStatus.SUCCESS, PaymentStatus.FAILED, PaymentStatus.REFUNDED],
                        settled_at__isnull=False,
                    )
                ),
                name="mock_intent_settlement_state",
            ),
        ]


class EventType(models.TextChoices):
    SUCCESS = "SUCCESS", "Success"
    FAILED = "FAILED", "Failed"
    REFUND = "REFUND", "Refund"


class PaymentEvent(models.Model):
    payment = models.ForeignKey(MockPayment, on_delete=models.PROTECT, related_name="events")
    event_key = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=7, choices=EventType)
    amount_kzt = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["created_at"], name="match_ledger_event_time")]
        constraints = [
            models.UniqueConstraint(fields=["payment", "event_type"], name="single_event_of_each_type"),
            models.CheckConstraint(
                condition=models.Q(event_type__in=EventType.values, amount_kzt__gt=0), name="valid_mock_event"
            ),
        ]
