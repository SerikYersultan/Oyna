from django.urls import path

from .views import OwnerBookings, PlayerBooking, PlayerBookings, PlayerCancellation

urlpatterns = [
    path("bookings/", PlayerBookings.as_view()),
    path("bookings/<uuid:pk>/", PlayerBooking.as_view()),
    path("bookings/<uuid:pk>/cancel/", PlayerCancellation.as_view()),
    path("owner/bookings/", OwnerBookings.as_view()),
]
