from django.urls import path

from . import admin_api, inbox, reviews
from .analytics import Analytics

urlpatterns = [
    path("notifications/", inbox.Inbox.as_view()),
    path("notifications/unread/", inbox.Unread.as_view()),
    path("notifications/read-all/", inbox.ReadAll.as_view()),
    path("notifications/preferences/", inbox.Preferences.as_view()),
    path("notifications/<uuid:pk>/", inbox.ReadNotice.as_view()),
    path("facilities/<uuid:pk>/reviews/", reviews.FacilityReviews.as_view()),
    path("facilities/<uuid:pk>/report/", reviews.FileReport.as_view(), {"target": "facility"}),
    path("reviews/", reviews.MyReviews.as_view()),
    path("reviews/<uuid:pk>/", reviews.MyReview.as_view()),
    path("reviews/<uuid:pk>/reply/", reviews.OwnerReply.as_view()),
    path("reviews/<uuid:pk>/report/", reviews.FileReport.as_view(), {"target": "review"}),
    path("owner/analytics/", Analytics.as_view()),
    path("owner/analytics/export/", Analytics.as_view(), {"export": True}),
    path("admin/analytics/", Analytics.as_view(), {"admin": True}),
    path("admin/analytics/export/", Analytics.as_view(), {"export": True, "admin": True}),
    path("admin/overview/", admin_api.Overview.as_view()),
    path("admin/users/", admin_api.Users.as_view()),
    path("admin/users/<uuid:pk>/state/", admin_api.AccountState.as_view()),
    path("admin/reviews/<uuid:pk>/decision/", admin_api.ModerateReview.as_view()),
    path("admin/reports/<uuid:pk>/decision/", admin_api.ResolveComplaint.as_view()),
]
urlpatterns += [
    path(f"admin/records/{resource}/", admin_api.AdminTable.as_view(), {"resource": resource})
    for resource in (
        "owners",
        "facilities",
        "bookings",
        "reviews",
        "reports",
        "split-payments",
        "match-payments",
        "audit",
    )
]
