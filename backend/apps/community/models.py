from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q


class Level(models.TextChoices):
    BEGINNER = "BEGINNER", "Beginner"
    INTERMEDIATE = "INTERMEDIATE", "Intermediate"
    ADVANCED = "ADVANCED", "Advanced"


POSITIONS = ("goalkeeper", "defender", "midfielder", "forward", "flexible")
WINDOWS = tuple(f"{day}-{period}" for day in range(7) for period in ("morning", "afternoon", "evening"))
AVATARS = ("mint", "sky", "violet")


class Profile(models.Model):
    player = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    display_name = models.CharField(max_length=80)
    city = models.ForeignKey("facilities.City", null=True, on_delete=models.PROTECT)
    sports = models.ManyToManyField("facilities.Sport")
    level = models.CharField(max_length=12, choices=Level, blank=True)
    positions = models.JSONField(default=list)
    availability = models.JSONField(default=list)
    about = models.CharField(max_length=500, blank=True)
    avatar = models.CharField(max_length=8, blank=True)
    is_public = models.BooleanField(default=False)
    show_details = models.BooleanField(default=True)
    is_sample = models.BooleanField(default=False)

    class Meta:
        ordering = ("display_name", "player")
        constraints = [
            models.CheckConstraint(condition=Q(level__in=("", *Level.values)), name="community_valid_level"),
        ]


class Team(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    captain = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=500, blank=True)
    city = models.ForeignKey("facilities.City", on_delete=models.PROTECT)
    sport = models.ForeignKey("facilities.Sport", on_delete=models.PROTECT)
    level = models.CharField(max_length=12, choices=Level, blank=True)
    positions = models.JSONField(default=list)
    availability = models.JSONField(default=list)
    recruiting = models.BooleanField(default=True)
    is_sample = models.BooleanField(default=False)

    class Meta:
        ordering = ("name", "id")
        constraints = [
            models.CheckConstraint(condition=Q(level__in=("", *Level.values)), name="team_valid_level"),
        ]


class MemberRole(models.TextChoices):
    CAPTAIN = "CAPTAIN", "Captain"
    MEMBER = "MEMBER", "Member"


class Membership(models.Model):
    team = models.ForeignKey(Team, related_name="memberships", on_delete=models.PROTECT)
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=7, choices=MemberRole)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["team", "player"],
                condition=Q(left_at__isnull=True),
                name="team_one_active_membership",
            ),
            models.UniqueConstraint(
                fields=["team"],
                condition=Q(left_at__isnull=True, role=MemberRole.CAPTAIN),
                name="team_one_active_captain",
            ),
            models.CheckConstraint(condition=Q(role__in=MemberRole.values), name="membership_valid_role"),
            models.CheckConstraint(
                condition=Q(left_at__isnull=True) | Q(left_at__gte=models.F("joined_at")),
                name="membership_valid_interval",
            ),
        ]


class RequestKind(models.TextChoices):
    APPLICATION = "APPLICATION", "Application"
    INVITATION = "INVITATION", "Invitation"


class RequestState(models.TextChoices):
    PENDING = "PENDING", "Pending"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


class MembershipRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    team = models.ForeignKey(Team, related_name="requests", on_delete=models.PROTECT)
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=11, choices=RequestKind)
    status = models.CharField(max_length=9, choices=RequestState, default=RequestState.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("-created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=["team", "player"],
                condition=Q(status=RequestState.PENDING),
                name="team_one_pending_request",
            ),
            models.CheckConstraint(condition=Q(kind__in=RequestKind.values), name="team_valid_request_kind"),
            models.CheckConstraint(
                condition=Q(status__in=RequestState.values), name="team_valid_request_state"
            ),
            models.CheckConstraint(
                condition=Q(status=RequestState.PENDING, decided_at__isnull=True)
                | (~Q(status=RequestState.PENDING) & Q(decided_at__isnull=False)),
                name="team_request_decision_time",
            ),
        ]
