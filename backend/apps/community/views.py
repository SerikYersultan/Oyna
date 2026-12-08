from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.models import Role, User
from apps.accounts.views import AccountView
from apps.bookings.views import PlayerView
from apps.facilities.management_api import parsed
from apps.facilities.views import CatalogPagination
from apps.operations.models import NoticeKind
from apps.operations.notifications import notify
from config.errors import DomainError

from .matching import WEIGHTS, compatibility
from .models import MemberRole, Membership, MembershipRequest, Profile, RequestKind, RequestState, Team
from .queries import public_profiles
from .serializers import DecisionInput, DiscoveryInput, EmptyInput, InviteInput, ProfileInput, TeamInput


def profile_data(profile, *, private=False):
    details = private or profile.show_details
    return {
        "id": str(profile.pk),
        "display_name": profile.display_name,
        "avatar": profile.avatar,
        "about": profile.about if details else "",
        "city": profile.city.slug if details and profile.city else None,
        "sports": [sport.slug for sport in profile.sports.all()] if details else [],
        "level": profile.level if details else "",
        "availability": profile.availability if details else [],
        "positions": profile.positions if details else [],
        "show_details": profile.show_details,
        "is_public": profile.is_public,
        "is_sample": profile.is_sample,
    }


def team_data(team):
    return {
        "id": str(team.pk),
        "name": team.name,
        "description": team.description,
        "city": team.city.slug,
        "sport": team.sport.slug,
        "level": team.level,
        "positions": team.positions,
        "availability": team.availability,
        "recruiting": team.recruiting,
        "is_sample": team.is_sample,
        "member_count": getattr(team, "member_count", None),
    }


def abbreviated_player(player, profiles):
    profile = profiles.get(player)
    if not profile:
        return {"id": None, "display_name": "Private player", "avatar": "", "is_sample": False}
    return {
        "id": str(player),
        "display_name": profile.display_name,
        "avatar": profile.avatar,
        "is_sample": profile.is_sample,
    }


def request_data(row, actor, profiles):
    sender = row.team.captain_id if row.kind == RequestKind.INVITATION else row.player_id
    return {
        "id": str(row.pk),
        "team_id": str(row.team_id),
        "team_name": row.team.name,
        "player": abbreviated_player(row.player_id, profiles),
        "kind": row.kind,
        "status": row.status,
        "outgoing": sender == actor,
        "created_at": row.created_at.isoformat(),
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }


def team_profiles(ids):
    return public_profiles().in_bulk(ids)


def page(request, rows, serialize):
    paginator = CatalogPagination()
    selected = paginator.paginate_queryset(rows, request)
    return paginator.get_paginated_response([serialize(row) for row in selected])


def player_filters(query, filters):
    if term := filters.get("q"):
        query = query.filter(display_name__icontains=term)
    for field, lookup in [("city", "city__slug"), ("sport", "sports__slug"), ("level", "level")]:
        if field in filters:
            query = query.filter(show_details=True, **{lookup: filters[field]})
    if window := filters.get("availability"):
        query = query.filter(show_details=True, availability__contains=[window])
    return query


class PublicView(AccountView):
    permission_classes = [AllowAny]


class Players(PublicView):
    def get(self, request):
        filters = parsed(DiscoveryInput, request.query_params.dict())
        query = public_profiles().select_related("city").prefetch_related("sports")
        return page(request, player_filters(query, filters), profile_data)


class PublicProfile(PublicView):
    def get(self, request, pk):
        profile = get_object_or_404(
            public_profiles().select_related("city").prefetch_related("sports"), pk=pk
        )
        return Response(profile_data(profile))


class OwnProfile(PlayerView):
    def get(self, request):
        profile = Profile.objects.filter(pk=request.user.pk).first()
        if profile is None:
            profile = Profile(player=request.user, display_name=request.user.display_name)
            return Response(
                {
                    "id": str(profile.pk),
                    "display_name": profile.display_name,
                    "city": None,
                    "sports": [],
                    "level": "",
                    "availability": [],
                    "positions": [],
                    "about": "",
                    "avatar": "",
                    "is_public": False,
                    "show_details": True,
                    "is_sample": False,
                }
            )
        return Response(profile_data(profile, private=True))

    @transaction.atomic
    def put(self, request):
        data = parsed(ProfileInput, request.data)
        sports = data.pop("sports")
        User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
        profile, _ = Profile.objects.update_or_create(player=request.user, defaults=data)
        profile.sports.set(sports)
        return Response(profile_data(profile, private=True))


def require_captain(team, actor_id):
    if team.captain_id != actor_id:
        raise DomainError(403, "CAPTAIN_REQUIRED", "Only this team's captain can manage it.")


class Teams(PublicView):
    def get(self, request):
        filters = parsed(DiscoveryInput, request.query_params.dict())
        query = Team.objects.select_related("city", "sport")
        if term := filters.get("q"):
            query = query.filter(name__icontains=term)
        for field, lookup in [("city", "city__slug"), ("sport", "sport__slug"), ("level", "level")]:
            if field in filters:
                query = query.filter(**{lookup: filters[field]})
            query = query.annotate(
                member_count=Count("memberships", filter=Q(memberships__left_at__isnull=True))
            )
        return page(request, query, team_data)


class CreateTeam(PlayerView):
    @transaction.atomic
    def post(self, request):
        data = parsed(TeamInput, request.data)
        team = Team.objects.create(captain=request.user, **data)
        Membership.objects.create(team=team, player=request.user, role=MemberRole.CAPTAIN)
        return Response(dict(team_data(team), member_count=1), status=201)


class TeamDetail(PublicView):
    def get(self, request, pk):
        team = get_object_or_404(Team.objects.select_related("city", "sport"), pk=pk)
        rows = list(team.memberships.filter(left_at__isnull=True).order_by("role", "joined_at"))
        profiles = team_profiles([row.player_id for row in rows])
        own = next((row for row in rows if row.player_id == request.user.pk), None)
        pending = (
            team.requests.filter(player_id=request.user.pk, status=RequestState.PENDING)
            .values_list("kind", flat=True)
            .first()
            if request.user.is_authenticated
            else None
        )
        return Response(
            dict(
                team_data(team),
                member_count=len(rows),
                my_role=own.role if own else None,
                my_pending_request=pending,
                members=[
                    dict(
                        abbreviated_player(row.player_id, profiles),
                        role=row.role,
                        mine=row.player_id == request.user.pk,
                    )
                    for row in rows
                ],
            )
        )


class EditTeam(PlayerView):
    @transaction.atomic
    def put(self, request, pk):
        team = get_object_or_404(Team.objects.select_for_update(no_key=True), pk=pk)
        require_captain(team, request.user.pk)
        for field, value in parsed(TeamInput, request.data).items():
            setattr(team, field, value)
        team.save()
        return Response(team_data(team))


class TeamRequests(PlayerView):
    def get(self, request):
        query = MembershipRequest.objects.filter(Q(player=request.user) | Q(team__captain=request.user))
        paginator = CatalogPagination()
        rows = paginator.paginate_queryset(query.select_related("team"), request)
        profiles = team_profiles([row.player_id for row in rows])
        return paginator.get_paginated_response(
            [request_data(row, request.user.pk, profiles) for row in rows]
        )


class RequestTeamAccess(PlayerView):
    @transaction.atomic
    def post(self, request, pk, kind):
        team = get_object_or_404(Team.objects.select_for_update(no_key=True), pk=pk)
        if kind == RequestKind.INVITATION:
            require_captain(team, request.user.pk)
            player_id = parsed(InviteInput, request.data)["player_id"]
        else:
            parsed(EmptyInput, request.data)
            player_id = request.user.pk
            if not team.recruiting:
                raise DomainError(409, "RECRUITMENT_CLOSED", "This team has closed applications.")
        profiles = team_profiles([player_id])
        if player_id not in profiles:
            if player_id == request.user.pk:
                raise DomainError(409, "PUBLIC_PROFILE_REQUIRED", "Publish your profile before applying.")
            raise DomainError(404, "NOT_FOUND", "This player is unavailable for invitations.")
        if team.memberships.filter(player_id=player_id, left_at__isnull=True).exists():
            raise DomainError(409, "ALREADY_MEMBER", "This player already belongs to the team.")
        row, created = team.requests.get_or_create(
            player_id=player_id,
            status=RequestState.PENDING,
            defaults={"kind": kind},
        )
        if row.kind != kind:
            raise DomainError(409, "REQUEST_PENDING", "A request for this player is already pending.")
        if created and kind == RequestKind.INVITATION:
            notify(
                [player_id],
                NoticeKind.TEAM_INVITED,
                f"team-invited:{row.pk}",
                team.name,
                "/community/requests",
            )
        return Response(request_data(row, request.user.pk, profiles), status=201 if created else 200)


class DecideRequest(PlayerView):
    @transaction.atomic
    def post(self, request, pk):
        actor = request.user.pk
        visible = Q(player_id=actor) | Q(team__captain_id=actor)
        ref = get_object_or_404(MembershipRequest.objects.filter(visible), pk=pk)
        team = Team.objects.select_for_update(no_key=True).get(pk=ref.team_id)
        row = get_object_or_404(team.requests, pk=pk)
        sender = team.captain_id if row.kind == RequestKind.INVITATION else row.player_id
        recipient = row.player_id if row.kind == RequestKind.INVITATION else team.captain_id
        action = parsed(DecisionInput, request.data)["action"]
        if actor != (sender if action == "withdraw" else recipient):
            raise DomainError(403, "FORBIDDEN", "This action belongs to the other party.")
        target = {
            "accept": RequestState.ACCEPTED,
            "reject": RequestState.REJECTED,
            "withdraw": RequestState.WITHDRAWN,
        }[action]
        if row.status != target:
            if row.status != RequestState.PENDING:
                raise DomainError(409, "INVALID_TRANSITION", "This request has already been resolved.")
            if target == RequestState.ACCEPTED:
                if not User.objects.filter(pk=row.player_id, is_active=True, role=Role.PLAYER).exists():
                    raise DomainError(
                        409, "PLAYER_UNAVAILABLE", "This player no longer has an active account."
                    )
                Membership.objects.create(team=team, player_id=row.player_id, role=MemberRole.MEMBER)
            row.status = target
            row.decided_at = timezone.now()
            row.save(update_fields=["status", "decided_at"])
            if row.kind == RequestKind.APPLICATION and target != RequestState.WITHDRAWN:
                notify(
                    [row.player_id],
                    NoticeKind.APPLICATION_DECIDED,
                    f"application:{row.pk}",
                    team.name,
                    "/community/requests",
                    target,
                )
        return Response(request_data(row, actor, team_profiles([row.player_id])))


class TeamMemberships(PlayerView):
    def get(self, request):
        rows = (
            Membership.objects.filter(player=request.user).select_related("team").order_by("-joined_at", "pk")
        )
        return page(
            request,
            rows,
            lambda row: {
                "team_id": str(row.team_id),
                "team_name": row.team.name,
                "role": row.role,
                "joined_at": row.joined_at.isoformat(),
                "left_at": row.left_at.isoformat() if row.left_at else None,
            },
        )


class LeaveTeam(PlayerView):
    @transaction.atomic
    def post(self, request, pk):
        parsed(EmptyInput, request.data)
        team = get_object_or_404(Team.objects.select_for_update(no_key=True), pk=pk)
        if team.captain_id == request.user.pk:
            raise DomainError(409, "CAPTAIN_CANNOT_LEAVE", "The captain must stay with this team.")
        team.memberships.filter(player=request.user, left_at__isnull=True).update(left_at=timezone.now())
        return Response(status=204)


class Recommendations(PlayerView):
    def get(self, request, pk):
        team = get_object_or_404(Team, pk=pk, captain=request.user)
        filters = parsed(DiscoveryInput, request.query_params.dict())
        unavailable = team.memberships.filter(left_at__isnull=True).values("player_id")
        candidates = player_filters(
            public_profiles().select_related("city").prefetch_related("sports"), filters
        )
        items = []
        for profile in candidates.exclude(player_id__in=unavailable).exclude(player=request.user):
            breakdown, reasons = compatibility(team, profile)
            items.append(
                {
                    "player": profile_data(profile),
                    "score": sum(breakdown.values()),
                    "breakdown": breakdown,
                    "reasons": reasons,
                }
            )
        items.sort(
            key=lambda item: (-item["score"], item["player"]["display_name"].casefold(), item["player"]["id"])
        )
        return page(request, items, lambda item: dict(item, weights=WEIGHTS))
