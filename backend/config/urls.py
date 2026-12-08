from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import errors


@require_safe
@never_cache
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse(errors.envelope("SERVICE_UNAVAILABLE", "Service unavailable."), status=503)
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("api/v1/health/", health),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.facilities.urls")),
    path("api/v1/", include("apps.bookings.urls")),
    path("api/v1/", include("apps.matches.urls")),
    path("api/v1/", include("apps.community.urls")),
    path("api/v1/", include("apps.pricing.urls")),
    path("api/v1/", include("apps.splits.urls")),
    path("api/v1/", include("apps.operations.urls")),
]
handler400 = errors.bad_request
handler404 = errors.not_found
handler500 = errors.server_error
