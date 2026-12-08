from django.urls import path

from .views import PricePreview, PricingView, RuleView

urlpatterns = [
    path("owner/facilities/<uuid:pk>/pricing/", PricingView.as_view()),
    path("owner/facilities/<uuid:pk>/pricing/rules/", RuleView.as_view()),
    path("owner/facilities/<uuid:pk>/pricing/rules/<uuid:rule_id>/", RuleView.as_view()),
    path("owner/facilities/<uuid:pk>/pricing/preview/", PricePreview.as_view()),
]
