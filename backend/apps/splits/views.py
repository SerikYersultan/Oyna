from django.conf import settings
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.accounts.serializers import StrictSerializer
from apps.bookings.models import Booking, BookingStatus
from apps.bookings.views import PlayerView
from apps.community.views import abbreviated_player, page, team_profiles
from apps.facilities.management_api import parsed
from apps.facilities.schedule import iso_utc

from .models import PaymentState, SplitGroup, SplitMode, SplitShare
from .services import change_share, create


class Allocation(StrictSerializer):
    player_id = serializers.UUIDField()
    amount_kzt = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class SplitInput(StrictSerializer):
    mode = serializers.ChoiceField(SplitMode.values)
    invitees = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=29)
    shares = Allocation(many=True, max_length=30, default=list)


class Decision(StrictSerializer):
    action = serializers.ChoiceField(("accept", "decline"))


class Simulation(StrictSerializer):
    action = serializers.ChoiceField(("start", "success", "failure"))
    attempt = serializers.IntegerField(min_value=1, max_value=2_147_483_647)


def split_query(player):
    return (
        SplitGroup.objects.filter(Q(booking__player=player) | Q(shares__player=player))
        .distinct()
        .select_related("booking__claim")
        .prefetch_related(Prefetch("shares", queryset=SplitShare.objects.select_related("payment")))
        .order_by("-created_at", "-pk")
    )


def split_data(group, actor):
    booking = group.booking
    organizer = booking.player_id == actor
    shares = list(group.shares.all())
    visible = shares if organizer else [share for share in shares if share.player_id == actor]
    profiles = team_profiles([share.player_id for share in visible])
    amounts = dict.fromkeys(PaymentState.values, 0)
    for share in visible:
        amounts[share.payment.status] += share.amount_kzt
    return {
        "id": str(group.pk),
        "mode": group.mode,
        "organizer": organizer,
        "booking_id": str(booking.pk) if organizer else None,
        "venue": booking.venue_snapshot["name"],
        "starts_at": iso_utc(booking.claim.starts_at),
        "total_price_kzt": booking.total_price_kzt if organizer else None,
        "cancelled": booking.status == BookingStatus.CANCELLED,
        "open": booking.status == BookingStatus.CONFIRMED and booking.claim.starts_at > timezone.now(),
        "mock_enabled": settings.MOCK_PAYMENTS,
        "amounts": amounts,
        "shares": [
            {
                "id": str(share.pk),
                "mine": share.player_id == actor,
                "player": abbreviated_player(share.player_id, profiles),
                "amount_kzt": share.amount_kzt,
                "status": share.payment.status,
                "invitation_status": share.invitation_status,
                "invitation_decided_at": iso_utc(share.invitation_decided_at)
                if share.invitation_decided_at
                else None,
                "attempt": share.payment.attempt if share.player_id == actor else None,
                "payment_id": str(share.payment.pk) if share.player_id == actor else None,
            }
            for share in visible
        ],
    }


class BookingSplit(PlayerView):
    def get(self, request, pk):
        get_object_or_404(Booking, pk=pk, player=request.user)
        group = split_query(request.user).filter(booking_id=pk).first()
        return Response({"group": split_data(group, request.user.pk) if group else None})

    def post(self, request, pk):
        body, status = create(
            request.user.pk,
            pk,
            parsed(SplitInput, request.data),
            request.headers.get("Idempotency-Key", ""),
        )
        return Response(body, status=status)


class ListSplits(PlayerView):
    def get(self, request):
        return page(request, split_query(request.user), lambda group: split_data(group, request.user.pk))


def detail_data(group, actor):
    data = split_data(group, actor)
    mine = next(share for share in group.shares.all() if share.player_id == actor)
    data["events"] = list(mine.payment.events.order_by("id").values("kind", "attempt", "happened_at"))
    return data


class SplitDetail(PlayerView):
    def get(self, request, pk):
        group = get_object_or_404(split_query(request.user), pk=pk)
        return Response(detail_data(group, request.user.pk))


class SplitAction(PlayerView):
    def post(self, request, pk, invitation):
        data = parsed(Decision if invitation else Simulation, request.data)
        body, status = change_share(
            request.user.pk,
            pk,
            data,
            request.headers.get("Idempotency-Key", ""),
            invitation=invitation,
        )
        group_id = SplitShare.objects.values_list("group_id", flat=True).get(pk=pk, player=request.user)
        group = get_object_or_404(split_query(request.user), pk=group_id)
        return Response({"receipt": body, "group": detail_data(group, request.user.pk)}, status=status)
