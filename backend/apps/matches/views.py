from datetime import timezone

from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role
from apps.accounts.serializers import StrictSerializer
from apps.accounts.views import AccountView
from apps.bookings.views import PlayerView
from apps.facilities.management_api import OwnerOnly, parsed
from apps.facilities.models import Facility
from apps.facilities.schedule import day_bounds
from apps.facilities.serializers import CatalogDate
from apps.facilities.views import CatalogPagination
from config.errors import DomainError

from .models import MatchStatus, MockPayment, OpenMatch, Participation, ParticipationStatus
from .representation import match_data, participation_data, payment_data, with_counts
from .services import join, leave, publish, simulate


class CutoffField(serializers.DateTimeField):
    def enforce_timezone(self, value):
        if value.utcoffset() is None:
            raise serializers.ValidationError("Include a timezone offset.")
        return value.astimezone(timezone.utc)


class Publication(StrictSerializer):
    slot_id = serializers.UUIDField()
    cutoff_at = CutoffField()
    total_price_kzt = serializers.IntegerField(min_value=1, max_value=2**31 - 1)
    title = serializers.CharField(max_length=100, required=False)


class Simulation(StrictSerializer):
    outcome = serializers.ChoiceField(choices=("SUCCESS", "FAILED"))
    event_key = serializers.RegexField(r"\A[A-Za-z0-9._-]{1,128}\Z", max_length=128)


class Empty(StrictSerializer):
    pass


class Discovery(serializers.Serializer):
    city = serializers.SlugField(required=False, max_length=50)
    facility_id = serializers.UUIDField(required=False)
    date = CatalogDate(required=False)


class OwnerQuery(serializers.Serializer):
    status = serializers.ChoiceField(choices=MatchStatus.values, required=False)


class ParticipationQuery(serializers.Serializer):
    status = serializers.ChoiceField(choices=ParticipationStatus.values, required=False)
    match_id = serializers.UUIDField(required=False)


def match_query():
    return with_counts(OpenMatch.objects.select_related("claim__facility__city")).order_by(
        "claim__starts_at", "pk"
    )


def visible_matches(instant):
    return match_query().filter(
        status=MatchStatus.OPEN,
        cutoff_at__gt=instant,
        claim__facility__in=Facility.objects.public(),
    )


def page_list(request, query, serialize):
    paginator = CatalogPagination()
    return paginator.get_paginated_response(
        [serialize(record) for record in paginator.paginate_queryset(query, request)]
    )


def mutation(request, action, pk):
    parsed(Empty, request.data)
    data, status = action(request.user.pk, pk, request.headers.get("Idempotency-Key", ""))
    return Response(data, status=status)


class MatchDiscovery(AccountView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        filters = parsed(Discovery, request.query_params.dict())
        instant = now()
        query = visible_matches(instant)
        if city := filters.get("city"):
            query = query.filter(claim__facility__city__slug=city)
        if facility := filters.get("facility_id"):
            query = query.filter(claim__facility_id=facility)
        if day := filters.get("date"):
            start, end = day_bounds(day)
            query = query.filter(claim__starts_at__gte=start, claim__starts_at__lt=end)
        return page_list(request, query, lambda match: match_data(match, instant))


class MatchDetail(AccountView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        instant = now()
        match = visible_matches(instant).filter(pk=pk).first()
        if match is None and request.user.is_authenticated:
            query = match_query()
            if request.user.role == Role.OWNER:
                match = query.filter(pk=pk, owner_id=request.user.pk).first()
            elif request.user.role == Role.PLAYER:
                ids = Participation.objects.filter(player_id=request.user.pk).values("match_id")
                match = query.filter(pk=pk, pk__in=ids).first()
        if match is None:
            raise DomainError(404, "NOT_FOUND", "This match is unavailable.")
        return Response(match_data(match, instant))


class OwnerMatches(AccountView):
    permission_classes = [OwnerOnly]

    def get(self, request):
        if request.user.owner_status != OwnerStatus.APPROVED:
            raise DomainError(403, "OWNER_NOT_APPROVED", "Owner approval is required to manage matches.")
        filters = parsed(OwnerQuery, request.query_params.dict())
        query = match_query().filter(owner_id=request.user.pk)
        if status := filters.get("status"):
            query = query.filter(status=status)
        instant = now()
        return page_list(request, query, lambda match: match_data(match, instant, owner_view=True))

    def post(self, request):
        data, status = publish(
            request.user.pk,
            parsed(Publication, request.data),
            request.headers.get("Idempotency-Key", ""),
        )
        return Response(data, status=status)


class MatchJoin(PlayerView):
    def post(self, request, pk):
        return mutation(request, join, pk)


class MatchLeave(PlayerView):
    def post(self, request, pk):
        return mutation(request, leave, pk)


class PlayerParticipations(PlayerView):
    def get(self, request):
        filters = parsed(ParticipationQuery, request.query_params.dict())
        query = (
            Participation.objects.filter(player_id=request.user.pk)
            .select_related(
                "match__claim__facility",
                "payment",
            )
            .order_by("-joined_at", "-pk")
        )
        instant = now()

        def serialize(participation):
            return {
                **participation_data(participation, instant),
                "match_title": participation.match.title,
                "facility_name": participation.match.claim.facility.name,
                "starts_at": match_start(participation),
            }

        return page_list(request, query.filter(**filters), serialize)


def match_start(participation):
    from apps.facilities.schedule import iso_utc

    return iso_utc(participation.match.claim.starts_at)


class PaymentDetail(PlayerView):
    def get(self, request, pk):
        payment = get_object_or_404(
            MockPayment.objects.select_related("participation__match"),
            pk=pk,
            participation__player_id=request.user.pk,
        )
        return Response(payment_data(payment, now()))


class PaymentSimulation(PlayerView):
    def post(self, request, pk):
        data, status = simulate(
            request.user.pk,
            pk,
            parsed(Simulation, request.data),
            request.headers.get("Idempotency-Key", ""),
        )
        return Response(data, status=status)
