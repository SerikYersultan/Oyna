from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q


class NoticeKind(models.TextChoices):
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED", "Booking confirmation"
    BOOKING_CANCELLED = "BOOKING_CANCELLED", "Booking cancellation"
    BOOKING_REMINDER = "BOOKING_REMINDER", "Upcoming reservation"
    MATCH_CONFIRMED = "MATCH_CONFIRMED", "Open match confirmed"
    MATCH_EXPIRED = "MATCH_EXPIRED", "Open match expired"
    MOCK_SUCCESS = "MOCK_SUCCESS", "Mock payment successful"
    MOCK_FAILED = "MOCK_FAILED", "Mock payment failed"
    MOCK_REFUND = "MOCK_REFUND", "Mock refund recorded"
    TEAM_INVITED = "TEAM_INVITED", "Team invitation"
    APPLICATION_DECIDED = "APPLICATION_DECIDED", "Team application decision"
    SPLIT_INVITED = "SPLIT_INVITED", "Split payment invitation"
    OWNER_DECIDED = "OWNER_DECIDED", "Owner approval decision"
    FACILITY_DECIDED = "FACILITY_DECIDED", "Facility approval decision"
    REVIEW_MODERATED = "REVIEW_MODERATED", "Review moderation"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    event_key = models.CharField(max_length=100)
    kind = models.CharField(max_length=24, choices=NoticeKind)
    title = models.CharField(max_length=160)
    detail = models.CharField(max_length=160, blank=True)
    location = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=["recipient", "-created_at"], name="notification_history"),
            models.Index(fields=["recipient"], condition=Q(read_at__isnull=True), name="notification_unread"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "event_key"], name="notification_once_per_event"),
            models.CheckConstraint(condition=Q(kind__in=NoticeKind.values), name="notification_kind_valid"),
        ]


class NotificationPreferences(models.Model):
    recipient = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    disabled_kinds = models.JSONField(default=list)


class ReviewState(models.TextChoices):
    VISIBLE = "VISIBLE", "Visible"
    HIDDEN = "HIDDEN", "Hidden"
    REMOVED = "REMOVED", "Removed"


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    booking = models.ForeignKey("bookings.Booking", on_delete=models.PROTECT, related_name="reviews")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    rating = models.PositiveSmallIntegerField()
    text = models.CharField(max_length=1000, blank=True)
    state = models.CharField(max_length=7, choices=ReviewState, default=ReviewState.VISIBLE)
    owner_reply = models.CharField(max_length=1000, blank=True)
    owner_replied_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True)
    is_sample = models.BooleanField(default=False)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [
            models.UniqueConstraint(fields=["booking", "author"], name="one_review_per_booking_player"),
            models.CheckConstraint(condition=Q(rating__range=(1, 5)), name="review_rating_one_to_five"),
            models.CheckConstraint(condition=Q(state__in=ReviewState.values), name="review_state_valid"),
        ]


class ReportState(models.TextChoices):
    OPEN = "OPEN", "Open"
    RESOLVED = "RESOLVED", "Resolved"
    DISMISSED = "DISMISSED", "Dismissed"


class Complaint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    review = models.ForeignKey(Review, null=True, on_delete=models.PROTECT)
    facility = models.ForeignKey("facilities.Facility", null=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=500)
    state = models.CharField(max_length=9, choices=ReportState, default=ReportState.OPEN)
    resolution = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [
            models.CheckConstraint(
                condition=Q(review__isnull=True, facility__isnull=False)
                | Q(review__isnull=False, facility__isnull=True),
                name="complaint_exact_target",
            ),
            models.CheckConstraint(
                condition=Q(state=ReportState.OPEN, resolved_at__isnull=True)
                | Q(state__in=(ReportState.RESOLVED, ReportState.DISMISSED), resolved_at__isnull=False),
                name="complaint_resolution_consistency",
            ),
            models.UniqueConstraint(
                fields=["reporter", "review"],
                condition=Q(state=ReportState.OPEN),
                name="one_open_review_complaint",
            ),
            models.UniqueConstraint(
                fields=["reporter", "facility"],
                condition=Q(state=ReportState.OPEN),
                name="one_open_facility_complaint",
            ),
        ]


class AuditEntry(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    target_type = models.CharField(max_length=20)
    target_id = models.UUIDField()
    previous = models.CharField(max_length=40, blank=True)
    current = models.CharField(max_length=40, blank=True)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=["-created_at", "-id"], name="audit_recent")]
