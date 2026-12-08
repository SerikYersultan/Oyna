from django.urls import path

from . import views

urlpatterns = [
    path("bookings/<uuid:pk>/split/", views.BookingSplit.as_view()),
    path("splits/", views.ListSplits.as_view()),
    path("splits/<uuid:pk>/", views.SplitDetail.as_view()),
    path("splits/shares/<uuid:pk>/decision/", views.SplitAction.as_view(), {"invitation": True}),
    path("splits/shares/<uuid:pk>/simulate/", views.SplitAction.as_view(), {"invitation": False}),
]
