from django.urls import path

from . import views
from .models import RequestKind

urlpatterns = [
    path("community/players/", views.Players.as_view()),
    path("community/players/me/", views.OwnProfile.as_view()),
    path("community/players/<uuid:pk>/", views.PublicProfile.as_view()),
    path("community/teams/", views.Teams.as_view()),
    path("community/teams/create/", views.CreateTeam.as_view()),
    path("community/teams/<uuid:pk>/", views.TeamDetail.as_view()),
    path("community/teams/<uuid:pk>/edit/", views.EditTeam.as_view()),
    path(
        "community/teams/<uuid:pk>/apply/",
        views.RequestTeamAccess.as_view(),
        {"kind": RequestKind.APPLICATION},
    ),
    path(
        "community/teams/<uuid:pk>/invite/",
        views.RequestTeamAccess.as_view(),
        {"kind": RequestKind.INVITATION},
    ),
    path("community/teams/<uuid:pk>/leave/", views.LeaveTeam.as_view()),
    path("community/teams/<uuid:pk>/recommendations/", views.Recommendations.as_view()),
    path("community/requests/", views.TeamRequests.as_view()),
    path("community/requests/<uuid:pk>/decision/", views.DecideRequest.as_view()),
    path("community/memberships/", views.TeamMemberships.as_view()),
]
