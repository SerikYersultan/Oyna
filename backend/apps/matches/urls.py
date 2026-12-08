from django.urls import path

from .views import (
    MatchDetail,
    MatchDiscovery,
    MatchJoin,
    MatchLeave,
    OwnerMatches,
    PaymentDetail,
    PaymentSimulation,
    PlayerParticipations,
)

urlpatterns = [
    path("matches/", MatchDiscovery.as_view()),
    path("matches/<uuid:pk>/", MatchDetail.as_view()),
    path("matches/<uuid:pk>/join/", MatchJoin.as_view()),
    path("matches/<uuid:pk>/leave/", MatchLeave.as_view()),
    path("owner/matches/", OwnerMatches.as_view()),
    path("me/participations/", PlayerParticipations.as_view()),
    path("payments/<uuid:pk>/", PaymentDetail.as_view()),
    path("payments/<uuid:pk>/simulate/", PaymentSimulation.as_view()),
]
