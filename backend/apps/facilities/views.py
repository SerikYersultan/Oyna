from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Lower
from django.utils import timezone
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import City, Facility, Sport
from .schedule import calendar_data, eligible_slots, free_slots
from .serializers import (
    CalendarQuery,
    CatalogQuery,
    CityLookupSerializer,
    FacilityDetailSerializer,
    FacilitySerializer,
    SportLookupSerializer,
)


class PublicList(ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]


class CatalogPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class CityList(PublicList):
    queryset = City.objects.all()
    serializer_class = CityLookupSerializer


class SportList(PublicList):
    queryset = Sport.objects.all()
    serializer_class = SportLookupSerializer


class FacilityList(PublicList):
    queryset = Facility.objects.public().select_related("city").prefetch_related("sports", "photos")
    serializer_class = FacilitySerializer
    pagination_class = CatalogPagination

    def get_queryset(self):
        form = CatalogQuery(data=self.request.query_params.dict())
        form.is_valid(raise_exception=True)
        filters = form.validated_data
        query = super().get_queryset()
        if term := filters.get("q"):
            query = query.filter(Q(name__icontains=term) | Q(address__icontains=term))
        if city := filters.get("city"):
            query = query.filter(city__slug=city)
        if sport := filters.get("sport"):
            query = query.filter(sports__slug=sport)
        if "min_price_kzt" in filters:
            query = query.filter(hourly_price_kzt__gte=filters["min_price_kzt"])
        if "max_price_kzt" in filters:
            query = query.filter(hourly_price_kzt__lte=filters["max_price_kzt"])
        if day := filters.get("date"):
            slots = eligible_slots(OuterRef("pk"), day, timezone.now())
            query = query.filter(Exists(slots))
            if "available" in filters:
                is_free = Exists(free_slots(slots))
                query = query.filter(is_free if filters["available"] == "true" else ~is_free)
        return query.order_by(
            *{
                "recommended": ("id",),
                "price_asc": ("hourly_price_kzt", "id"),
                "price_desc": ("-hourly_price_kzt", "id"),
                "name": (Lower("name"), "id"),
            }[filters["sort"]]
        )


class FacilityDetail(RetrieveAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    queryset = FacilityList.queryset
    serializer_class = FacilityDetailSerializer


class FacilityAvailability(FacilityDetail):
    def get(self, request, *args, **kwargs):
        facility = self.get_object()
        form = CalendarQuery(data=request.query_params.dict())
        form.is_valid(raise_exception=True)
        return Response(calendar_data(facility, form.validated_data["date"]))
