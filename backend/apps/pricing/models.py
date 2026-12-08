from uuid import uuid4

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, IntegerRangeField, RangeOperators
from django.db import models
from django.db.models import F, Q


class RateRule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    facility = models.ForeignKey("facilities.Facility", on_delete=models.PROTECT, related_name="rates")
    label = models.CharField(max_length=60)
    weekday = models.PositiveSmallIntegerField()
    start_minute = models.PositiveSmallIntegerField()
    end_minute = models.PositiveSmallIntegerField()
    effective_from = models.DateField(null=True, blank=True)
    effective_through = models.DateField(null=True, blank=True)
    hourly_price_kzt = models.PositiveIntegerField()
    priority = models.PositiveSmallIntegerField()
    enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ("weekday", "start_minute", "-priority", "id")
        constraints = [
            models.CheckConstraint(condition=Q(weekday__lte=6), name="rate_valid_weekday"),
            models.CheckConstraint(
                condition=Q(end_minute__gt=F("start_minute"), end_minute__lte=1440),
                name="rate_valid_minutes",
            ),
            models.CheckConstraint(
                condition=Q(effective_through__gte=F("effective_from"))
                | Q(effective_from__isnull=True)
                | Q(effective_through__isnull=True),
                name="rate_valid_dates",
            ),
            models.CheckConstraint(condition=Q(hourly_price_kzt__gt=0), name="rate_positive_price"),
            ExclusionConstraint(
                name="rate_no_enabled_tie",
                expressions=[
                    ("facility", RangeOperators.EQUAL),
                    ("weekday", RangeOperators.EQUAL),
                    ("priority", RangeOperators.EQUAL),
                    (
                        models.Func(
                            "start_minute",
                            "end_minute",
                            function="int4range",
                            output_field=IntegerRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                    (
                        models.Func(
                            "effective_from",
                            "effective_through",
                            models.Value("[]"),
                            function="daterange",
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(enabled=True),
            ),
        ]
