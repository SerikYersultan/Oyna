from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from apps.accounts.serializers import StrictSerializer
from apps.facilities.management_api import OwnerView, parsed
from apps.facilities.models import Facility
from apps.facilities.schedule import ALMATY, slot_price
from apps.facilities.scheduling_service import approved_owner, facility_lock, owner_lock
from config.errors import DomainError

from .models import RateRule
from .rates import effective_rate


class BaseInput(StrictSerializer):
    hourly_price_kzt = serializers.IntegerField(min_value=1, max_value=2_147_483_647)


class RateInput(BaseInput):
    label = serializers.CharField(max_length=60)
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    start_minute = serializers.IntegerField(min_value=0, max_value=1439)
    end_minute = serializers.IntegerField(min_value=1, max_value=1440)
    priority = serializers.IntegerField(min_value=0, max_value=100)
    effective_from = serializers.DateField(allow_null=True)
    effective_through = serializers.DateField(allow_null=True)
    enabled = serializers.BooleanField()

    def validate(self, data):
        if data["start_minute"] >= data["end_minute"]:
            raise serializers.ValidationError({"end_minute": ["End must be after start on the same day."]})
        start, end = data["effective_from"], data["effective_through"]
        if start and end and end < start:
            raise serializers.ValidationError({"effective_through": ["End date must be on or after start."]})
        return data


class RateRead(serializers.ModelSerializer):
    class Meta:
        model = RateRule
        exclude = ("facility",)


class PreviewInput(StrictSerializer):
    starts_at = serializers.DateTimeField()


def own_venue(request, pk, *, lock=False):
    if lock:
        approved_owner(owner_lock(request.user.pk))
        return facility_lock(request.user.pk, pk)
    return get_object_or_404(Facility, owner=request.user, pk=pk)


class PricingView(OwnerView):
    def get(self, request, pk):
        venue = own_venue(request, pk)
        return Response(
            {
                "hourly_price_kzt": venue.hourly_price_kzt,
                "rules": RateRead(venue.rates.all(), many=True).data,
            }
        )

    @transaction.atomic
    def patch(self, request, pk):
        venue = own_venue(request, pk, lock=True)
        venue.hourly_price_kzt = parsed(BaseInput, request.data)["hourly_price_kzt"]
        venue.save(update_fields=["hourly_price_kzt", "updated_at"])
        return Response({"hourly_price_kzt": venue.hourly_price_kzt})


class RuleView(OwnerView):
    @transaction.atomic
    def post(self, request, pk):
        return self.write(request, pk)

    @transaction.atomic
    def put(self, request, pk, rule_id):
        return self.write(request, pk, rule_id)

    def write(self, request, pk, rule_id=None):
        venue = own_venue(request, pk, lock=True)
        data = parsed(RateInput, request.data)
        rule = get_object_or_404(venue.rates, pk=rule_id) if rule_id else RateRule(facility=venue)
        for field, value in data.items():
            setattr(rule, field, value)
        try:
            with transaction.atomic():
                rule.save(force_insert=rule_id is None)
        except IntegrityError as exc:
            if getattr(getattr(exc.__cause__, "diag", None), "constraint_name", "") != "rate_no_enabled_tie":
                raise
            raise DomainError(409, "RATE_OVERLAP", "An enabled rule with this priority overlaps.") from exc
        return Response(RateRead(rule).data, status=200 if rule_id else 201)


class PricePreview(OwnerView):
    def get(self, request, pk):
        venue = own_venue(request, pk)
        data = parsed(PreviewInput, request.query_params.dict())
        start = data["starts_at"].astimezone(ALMATY)
        slot = venue.slots.filter(starts_at=start, is_published=True).first()
        amount, rule = effective_rate(venue, start)
        source = "RULE" if rule else "BASE"
        if slot is not None and slot.price_override_kzt is not None:
            amount, rule, source = slot.price_override_kzt, None, "SLOT_OVERRIDE"
        minutes, total = slot_price(slot, [rule] if rule else []) if slot else (None, None)
        return Response(
            {
                "hourly_price_kzt": amount,
                "source": source,
                "rule": RateRead(rule).data if rule else None,
                "starts_at": start.isoformat(),
                "timezone": ALMATY.key,
                "duration_minutes": minutes,
                "total_price_kzt": total,
            }
        )
