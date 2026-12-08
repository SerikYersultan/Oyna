from rest_framework import serializers

from apps.accounts.serializers import StrictSerializer
from apps.facilities.models import City, Sport

from .models import AVATARS, POSITIONS, WINDOWS, Level


class Preferences(StrictSerializer):
    availability = serializers.ListField(child=serializers.ChoiceField(WINDOWS), default=list, max_length=21)
    positions = serializers.ListField(child=serializers.ChoiceField(POSITIONS), default=list, max_length=5)
    level = serializers.ChoiceField(Level.values, allow_blank=True, default="")

    def validate(self, attrs):
        for field in ("positions", "availability", "sports"):
            if field in attrs and len(set(attrs[field])) != len(attrs[field]):
                raise serializers.ValidationError({field: ["Each option can be selected once."]})
        return attrs


class ProfileInput(Preferences):
    display_name = serializers.CharField(max_length=80)
    city = serializers.SlugRelatedField(slug_field="slug", queryset=City.objects.all(), allow_null=True)
    sports = serializers.ListField(
        child=serializers.SlugRelatedField(slug_field="slug", queryset=Sport.objects.all()),
        default=list,
        max_length=12,
    )
    about = serializers.CharField(max_length=500, allow_blank=True, default="")
    avatar = serializers.ChoiceField(AVATARS, allow_blank=True, default="")
    is_public = serializers.BooleanField(default=False)
    show_details = serializers.BooleanField(default=True)


class TeamInput(Preferences):
    name = serializers.CharField(max_length=80)
    description = serializers.CharField(max_length=500, allow_blank=True, default="")
    city = serializers.SlugRelatedField(slug_field="slug", queryset=City.objects.all())
    sport = serializers.SlugRelatedField(slug_field="slug", queryset=Sport.objects.all())
    recruiting = serializers.BooleanField(default=True)


class DiscoveryInput(StrictSerializer):
    q = serializers.CharField(max_length=80, required=False, allow_blank=True)
    city = serializers.SlugField(required=False)
    sport = serializers.SlugField(required=False)
    level = serializers.ChoiceField(Level.values, required=False)
    availability = serializers.ChoiceField(WINDOWS, required=False)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, required=False)


class InviteInput(StrictSerializer):
    player_id = serializers.UUIDField()


class DecisionInput(StrictSerializer):
    action = serializers.ChoiceField(("accept", "reject", "withdraw"))


class EmptyInput(StrictSerializer):
    pass
