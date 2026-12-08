from datetime import time
from uuid import uuid4

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.core.validators import RegexValidator
from django.db import models

from apps.accounts.models import OwnerStatus, Role


class City(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ("slug",)


class Sport(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ("slug",)


class VerificationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class FacilityQuerySet(models.QuerySet):
    def public(self):
        return self.filter(
            is_active=True,
            verification_status=VerificationStatus.APPROVED,
            owner__role=Role.OWNER,
            owner__is_active=True,
            owner__owner_status=OwnerStatus.APPROVED,
        ).filter(models.Exists(FacilitySport.objects.filter(facility_id=models.OuterRef("pk"))))


class Facility(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="facilities")
    city = models.ForeignKey(City, on_delete=models.PROTECT)
    sports = models.ManyToManyField(Sport, through="FacilitySport")
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    amenities = models.JSONField(default=list, blank=True)
    opens_at = models.TimeField(default=time(9))
    closes_at = models.TimeField(default=time(22))
    review_reason = models.CharField(max_length=500, blank=True)
    latitude = models.DecimalField(max_digits=8, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    hourly_price_kzt = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)
    verification_status = models.CharField(
        max_length=8,
        choices=VerificationStatus,
        default=VerificationStatus.PENDING,
    )
    is_sample = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = FacilityQuerySet.as_manager()

    class Meta:
        ordering = ("id",)
        indexes = [models.Index(fields=["is_active", "verification_status", "city", "hourly_price_kzt"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(hourly_price_kzt__gt=0), name="positive_hourly_price"),
            models.CheckConstraint(
                condition=models.Q(closes_at__gt=models.F("opens_at")), name="valid_working_hours"
            ),
            models.CheckConstraint(
                condition=models.Q(verification_status__in=VerificationStatus.values),
                name="valid_facility_verification",
            ),
        ]


class FacilitySport(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE)
    sport = models.ForeignKey(Sport, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["facility", "sport"], name="unique_facility_sport"),
        ]


# Local paths only. Require a filename and forbid path traversal or external URLs.
local_photo = RegexValidator(
    r"\A/(?:art|media)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:svg|webp|avif|png|jpe?g)\Z",
    "Use a local image path.",
)


class FacilityPhoto(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="photos")
    url = models.CharField(max_length=200, validators=[local_photo])
    alt_text = models.CharField(max_length=120)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("display_order", "pk")


class Interval(models.Model):
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    class Meta:
        abstract = True


def exclusive_interval(name, condition=None):
    return ExclusionConstraint(
        name=name,
        expressions=[
            ("facility", RangeOperators.EQUAL),
            (
                models.Func("starts_at", "ends_at", function="TSTZRANGE", output_field=DateTimeRangeField()),
                RangeOperators.OVERLAPS,
            ),
        ],
        condition=condition,
    )


class Slot(Interval):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT, related_name="slots")
    price_override_kzt = models.PositiveIntegerField(null=True, blank=True)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("starts_at", "id")
        indexes = [models.Index(fields=["facility", "starts_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")), name="valid_slot_interval"
            ),
            models.CheckConstraint(
                condition=models.Q(price_override_kzt__gt=0) | models.Q(price_override_kzt__isnull=True),
                name="valid_slot_override",
            ),
            exclusive_interval("exclusive_facility_slots"),
        ]


class ClaimKind(models.TextChoices):
    PRIVATE = "PRIVATE", "Private reservation"
    OWNER_BLOCK = "OWNER_BLOCK", "Owner block"
    MATCH_HOLD = "MATCH_HOLD", "Match hold"
    MATCH_BOOKING = "MATCH_BOOKING", "Match reservation"


class SlotClaim(Interval):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT, related_name="claims")
    slot = models.ForeignKey(Slot, null=True, blank=True, on_delete=models.PROTECT, related_name="claims")
    kind = models.CharField(max_length=13, choices=ClaimKind)
    reason = models.CharField(max_length=240, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("starts_at", "id")
        indexes = [
            models.Index(
                fields=["facility", "starts_at"],
                condition=models.Q(released_at__isnull=True),
                name="active_claims_by_start",
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")), name="valid_claim_interval"
            ),
            models.CheckConstraint(condition=models.Q(kind__in=ClaimKind.values), name="valid_claim_kind"),
            models.CheckConstraint(
                condition=models.Q(kind=ClaimKind.OWNER_BLOCK) | models.Q(slot__isnull=False),
                name="claim_slot_required",
            ),
            exclusive_interval("exclusive_active_claims", models.Q(released_at__isnull=True)),
            models.UniqueConstraint(
                fields=["slot"],
                condition=models.Q(released_at__isnull=True, slot__isnull=False),
                name="unique_active_claim_per_slot",
            ),
        ]


class IdempotencyRecord(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operation = models.CharField(max_length=48)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField()
    response_body = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor", "operation", "key"], name="unique_operation_key")
        ]
