from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q


class SplitMode(models.TextChoices):
    EQUAL = "EQUAL", "Equal"
    CUSTOM = "CUSTOM", "Custom"


class InvitationState(models.TextChoices):
    INVITED = "INVITED", "Invited"
    ACCEPTED = "ACCEPTED", "Accepted"
    DECLINED = "DECLINED", "Declined"
    CANCELLED = "CANCELLED", "Cancelled"


class PaymentState(models.TextChoices):
    OUTSTANDING = "OUTSTANDING", "Outstanding"
    PENDING = "PENDING", "Pending"
    PAID = "PAID", "Paid"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"
    VOID = "VOID", "Closed"


class EventKind(models.TextChoices):
    SUCCESS = "SUCCESS", "Success"
    FAILURE = "FAILURE", "Failure"
    REFUND = "REFUND", "Refund"
    VOID = "VOID", "Closed"


class SplitGroup(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    booking = models.OneToOneField("bookings.Booking", on_delete=models.PROTECT, related_name="split_group")
    mode = models.CharField(max_length=6, choices=SplitMode)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(mode__in=SplitMode.values), name="split_valid_mode"),
        ]


class SplitShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    group = models.ForeignKey(SplitGroup, on_delete=models.PROTECT, related_name="shares")
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    ordinal = models.PositiveSmallIntegerField()
    amount_kzt = models.PositiveBigIntegerField()
    invitation_status = models.CharField(max_length=9, choices=InvitationState)
    invitation_decided_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("ordinal",)
        constraints = [
            models.UniqueConstraint(fields=["group", "player"], name="split_player_once"),
            models.UniqueConstraint(fields=["group", "ordinal"], name="split_ordinal_once"),
            models.CheckConstraint(condition=Q(amount_kzt__gt=0), name="split_positive_share"),
            models.CheckConstraint(
                condition=Q(invitation_status=InvitationState.INVITED, invitation_decided_at__isnull=True)
                | Q(
                    invitation_status__in=(
                        InvitationState.ACCEPTED,
                        InvitationState.DECLINED,
                        InvitationState.CANCELLED,
                    ),
                    invitation_decided_at__isnull=False,
                ),
                name="split_valid_invite",
            ),
        ]


class SplitPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    share = models.OneToOneField(SplitShare, on_delete=models.PROTECT, related_name="payment")
    status = models.CharField(max_length=11, choices=PaymentState, default=PaymentState.OUTSTANDING)
    attempt = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=PaymentState.values, attempt__gte=1), name="split_valid_payment"
            ),
        ]


class SplitEvent(models.Model):
    payment = models.ForeignKey(SplitPayment, on_delete=models.PROTECT, related_name="events")
    attempt = models.PositiveIntegerField()
    kind = models.CharField(max_length=7, choices=EventKind)
    happened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["happened_at"], name="split_ledger_event_time")]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=EventKind.values, attempt__gte=1), name="split_valid_event"
            ),
            models.UniqueConstraint(
                fields=["payment", "attempt"],
                condition=Q(kind__in=(EventKind.SUCCESS, EventKind.FAILURE)),
                name="split_one_outcome_per_attempt",
            ),
            models.UniqueConstraint(
                fields=["payment", "kind"],
                condition=Q(kind__in=(EventKind.SUCCESS, EventKind.REFUND, EventKind.VOID)),
                name="split_one_settlement_event",
            ),
        ]
