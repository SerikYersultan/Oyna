from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.timezone import now as business_now
from rest_framework import serializers
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role
from apps.accounts.serializers import StrictSerializer
from apps.accounts.views import AccountView
from apps.facilities.management_api import OwnerOnly, parsed
from apps.facilities.schedule import day_bounds
from apps.facilities.views import CatalogPagination
from apps.matches.models import MatchStatus, Participation, ParticipationStatus
from config.errors import DomainError

from .models import Booking, BookingStatus
from .representation import booking_data
from .services import cancel, reserve


class PlayerOnly(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.PLAYER


class ReservationInput(StrictSerializer):
    slot_id = serializers.UUIDField()
    expected_total_price_kzt = serializers.IntegerField(required=False, min_value=0, max_value=2**63 - 1)


class CancellationInput(StrictSerializer):
    pass


class HistoryQuery(serializers.Serializer):
    status = serializers.ChoiceField(choices=BookingStatus.values, required=False)
    period = serializers.ChoiceField(choices=("upcoming", "completed", "cancelled"), required=False)


class OwnerHistoryQuery(HistoryQuery):
    facility_id = serializers.UUIDField(required=False)
    date = serializers.DateField(required=False)

    def validate_date(self, value):
        if value.year >= 9999:
            raise serializers.ValidationError("Choose an earlier date.")
        return value


def booking_list(request, query, filters, *, owner_view=False):
    now = business_now()
    if status := filters.get("status"):
        query = query.filter(status=status)
    period = filters.get("period")
    if period == "upcoming":
        query = query.filter(status=BookingStatus.CONFIRMED, claim__ends_at__gt=now).order_by(
            "claim__starts_at", "id"
        )
    elif period == "completed":
        query = query.filter(status=BookingStatus.CONFIRMED, claim__ends_at__lte=now).order_by(
            "-claim__ends_at", "-id"
        )
    elif period == "cancelled":
        query = query.filter(status=BookingStatus.CANCELLED).order_by("-cancelled_at", "-id")
    if day := filters.get("date"):
        start, end = day_bounds(day)
        query = query.filter(claim__starts_at__gte=start, claim__starts_at__lt=end)
    paginator = CatalogPagination()
    page = paginator.paginate_queryset(query, request)
    return paginator.get_paginated_response(
        [booking_data(record, now, owner_view=owner_view) for record in page]
    )


class PlayerView(AccountView):
    permission_classes = [PlayerOnly]


def player_history(player_id):
    matches = Participation.objects.filter(
        player_id=player_id,
        status=ParticipationStatus.PAID,
        match__status=MatchStatus.CONFIRMED,
    ).values("match_id")
    return Booking.objects.filter(Q(player_id=player_id) | Q(match_id__in=matches)).select_related("claim")


class PlayerBookings(PlayerView):
    def post(self, request):
        data = parsed(ReservationInput, request.data)
        body, status = reserve(request.user.pk, data, request.headers.get("Idempotency-Key", ""))
        return Response(body, status=status)

    def get(self, request):
        filters = parsed(HistoryQuery, request.query_params.dict())
        query = player_history(request.user.pk)
        return booking_list(request, query, filters)


class PlayerBooking(PlayerView):
    def get(self, request, pk):
        booking = get_object_or_404(player_history(request.user.pk), pk=pk)
        return Response(booking_data(booking, business_now()))


class PlayerCancellation(PlayerView):
    def post(self, request, pk):
        parsed(CancellationInput, request.data)
        booking = get_object_or_404(player_history(request.user.pk), pk=pk)
        if booking.match_id:
            raise DomainError(
                409, "INVALID_TRANSITION", "Individual players cannot cancel a confirmed group reservation."
            )
        body, status = cancel(request.user.pk, pk, request.headers.get("Idempotency-Key", ""))
        return Response(body, status=status)


class OwnerBookings(AccountView):
    permission_classes = [OwnerOnly]

    def get(self, request):
        if request.user.owner_status != OwnerStatus.APPROVED:
            raise DomainError(403, "OWNER_NOT_APPROVED", "Owner approval is required to view reservations.")
        filters = parsed(OwnerHistoryQuery, request.query_params.dict())
        query = Booking.objects.filter(claim__facility__owner_id=request.user.pk).select_related(
            "claim", "player"
        )
        if venue_id := filters.get("facility_id"):
            get_object_or_404(request.user.facilities.all(), pk=venue_id)
            query = query.filter(claim__facility_id=venue_id)
        return booking_list(request, query, filters, owner_view=True)
