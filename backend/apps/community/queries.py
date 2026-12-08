from apps.accounts.models import Role

from .models import Profile


def public_profiles():
    return Profile.objects.filter(is_public=True, player__is_active=True, player__role=Role.PLAYER)
