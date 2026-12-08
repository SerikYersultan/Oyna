from datetime import timedelta
from hashlib import sha256
from ipaddress import ip_address

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.authentication import SessionAuthentication as DjangoSessionAuthentication
from rest_framework.exceptions import Throttled

from .models import AuthAttempt, Role


def demo_blocks_account(user):
    return settings.ISOLATED_DEMO and getattr(user, "role", None) == Role.ADMIN


class SessionAuthentication(DjangoSessionAuthentication):
    def authenticate(self, request):
        if demo_blocks_account(request._request.user):
            return None
        return super().authenticate(request)

    def authenticate_header(self, request):
        return "Session"


def enforce_auth_limit(request, operation, limit, email=None):
    # The only published HTTP listener is Nginx, which overwrites this header.
    address = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "unknown")
    try:
        address = str(ip_address(address))
    except ValueError:
        address = "unknown"
    identities = [(f"{operation}:ip:{address}", limit)]
    if email is not None:
        identities.append((f"{operation}:account:{email}", 10))
    for identity, budget in identities:
        # Hash identifiers so the rate limit table contains no raw IPs or email addresses.
        enforce_limit(identity, budget)


def enforce_account_limit(user_id, operation, limit):
    enforce_limit(f"{operation}:user:{user_id}", limit)


def enforce_limit(identity, budget):
    key = salted_hmac("oyna.auth-attempt", identity, algorithm=sha256().name).hexdigest()
    wait = _take_attempt(key, budget)
    if wait is not None:
        raise Throttled(wait=wait)


@transaction.atomic
def _take_attempt(key, limit):
    now = timezone.now()
    expires = now + timedelta(minutes=15)
    row, created = AuthAttempt.objects.select_for_update().get_or_create(
        key=key,
        defaults={"expires_at": expires, "count": 1},
    )
    if created:
        return None
    if row.expires_at <= now:
        row.expires_at = expires
        row.count = 0
    if row.count >= limit:
        return (row.expires_at - now).total_seconds()
    row.count += 1
    row.save(update_fields=["count", "expires_at"])
    return None
