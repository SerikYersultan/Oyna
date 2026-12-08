import os
import re
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403
from .settings import MIDDLEWARE as BASE_MIDDLEWARE
from .settings import SECRET_KEY as BASE_SECRET_KEY


def required_list(name):
    values = [value.strip() for value in os.environ.get(name, "").split(",") if value.strip()]
    if not values:
        raise ImproperlyConfigured(f"{name} must be set in production.")
    return values


if len(BASE_SECRET_KEY) < 50 or len(set(BASE_SECRET_KEY)) < 5 or BASE_SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Generate a strong production DJANGO_SECRET_KEY of at least 50 characters.")

ALLOWED_HOSTS = required_list("DJANGO_ALLOWED_HOSTS")
if any(not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host) for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Production allowed hosts must be explicit DNS names or IPv4 addresses.")

CSRF_TRUSTED_ORIGINS = required_list("DJANGO_CSRF_TRUSTED_ORIGINS")
for origin in CSRF_TRUSTED_ORIGINS:
    parts = urlsplit(origin)
    if (
        parts.scheme != "https" or parts.hostname not in {host.lower() for host in ALLOWED_HOSTS}
        or parts.username is not None or parts.path or parts.query or parts.fragment
    ):
        raise ImproperlyConfigured("Trusted origins must be HTTPS origins on an allowed host.")

DEBUG = DEV_MODE = DEV_SEED = False
ISOLATED_DEMO = os.environ.get("OYNA_ISOLATED_DEMO") == "1"
MOCK_PAYMENTS = ISOLATED_DEMO and os.environ.get("OYNA_MOCK_PAYMENTS") == "1"
MIDDLEWARE = [*BASE_MIDDLEWARE, "django.middleware.clickjacking.XFrameOptionsMiddleware"]
X_FRAME_OPTIONS = "DENY"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_REFERRER_POLICY = "same-origin"
