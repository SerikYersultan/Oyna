from datetime import time
from decimal import Decimal
from re import fullmatch

from django.core.exceptions import ValidationError
from rest_framework import serializers

from apps.accounts.serializers import StrictSerializer

from .models import City, Facility, Sport, local_photo
from .schedule import local_today


def safe_photos(facility):
    for photo in facility.photos.all():
        try:
            local_photo(photo.url)
        except ValidationError:
            continue
        yield photo


class CitySerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = ("slug", "name")


class SportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sport
        fields = ("slug", "name")


class FacilitySerializer(serializers.ModelSerializer):
    city = CitySerializer(read_only=True)
    sports = SportSerializer(many=True, read_only=True)
    cover_photo_url = serializers.SerializerMethodField()

    def get_cover_photo_url(self, facility):
        return next((photo.url for photo in safe_photos(facility)), None)

    class Meta:
        model = Facility
        fields = (
            "id",
            "name",
            "city",
            "sports",
            "address",
            "hourly_price_kzt",
            "cover_photo_url",
            "is_sample",
        )


class CatalogDate(serializers.DateField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise serializers.ValidationError("Use the YYYY-MM-DD date format.")
        day = super().to_internal_value(value)
        if day < local_today():
            raise serializers.ValidationError("Choose today or a future date in Almaty.")
        if day.year >= 9999:
            raise serializers.ValidationError("Choose an earlier date.")
        return day


class CatalogQuery(serializers.Serializer):
    q = serializers.CharField(required=False, max_length=120, allow_blank=True)
    city = serializers.SlugField(required=False, max_length=50)
    sport = serializers.SlugField(required=False, max_length=50)
    min_price_kzt = serializers.IntegerField(required=False, min_value=0, max_value=2**31 - 1)
    max_price_kzt = serializers.IntegerField(required=False, min_value=0, max_value=2**31 - 1)
    date = CatalogDate(required=False)
    available = serializers.ChoiceField(choices=("true", "false"), required=False)
    sort = serializers.ChoiceField(
        choices=("recommended", "price_asc", "price_desc", "name"), default="recommended"
    )

    def validate(self, attrs):
        if attrs.get("min_price_kzt", 0) > attrs.get("max_price_kzt", 2**31 - 1):
            raise serializers.ValidationError(
                {"max_price_kzt": ["Maximum price must be at least the minimum."]}
            )
        if "available" in attrs and "date" not in attrs:
            raise serializers.ValidationError({"date": ["Choose a date to filter by availability."]})
        return attrs


class CalendarQuery(serializers.Serializer):
    date = CatalogDate()


class WriteDateTime(serializers.DateTimeField):
    def enforce_timezone(self, value):
        from datetime import timezone

        if value.tzinfo is None or value.utcoffset() is None:
            raise serializers.ValidationError("Include an explicit timezone offset.")
        if value.second or value.microsecond:
            raise serializers.ValidationError("Use whole minutes.")
        return value.astimezone(timezone.utc)


class SlotInput(StrictSerializer):
    starts_at = WriteDateTime()
    ends_at = WriteDateTime()
    price_override_kzt = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=2**31 - 1
    )
    is_published = serializers.BooleanField(required=False)


class BlockInput(StrictSerializer):
    starts_at = WriteDateTime()
    ends_at = WriteDateTime()
    slot_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240, default="")


class FacilityDetailSerializer(FacilitySerializer):
    photos = serializers.SerializerMethodField()
    latitude = serializers.DecimalField(max_digits=8, decimal_places=6, coerce_to_string=False)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, coerce_to_string=False)
    opens_at = serializers.TimeField(format="%H:%M")
    closes_at = serializers.TimeField(format="%H:%M")

    def get_photos(self, facility):
        return [{"url": photo.url, "alt_text": photo.alt_text} for photo in safe_photos(facility)]

    class Meta(FacilitySerializer.Meta):
        fields = FacilitySerializer.Meta.fields + (
            "description",
            "photos",
            "latitude",
            "longitude",
            "amenities",
            "opens_at",
            "closes_at",
        )


class OwnedFacilitySerializer(FacilityDetailSerializer):
    city_id = serializers.IntegerField(read_only=True)
    sport_ids = serializers.SerializerMethodField()

    def get_sport_ids(self, facility):
        return [sport.pk for sport in facility.sports.all()]

    class Meta(FacilityDetailSerializer.Meta):
        fields = FacilityDetailSerializer.Meta.fields + (
            "city_id",
            "sport_ids",
            "is_active",
            "verification_status",
            "review_reason",
        )


class FacilityInput(StrictSerializer):
    name = serializers.CharField(max_length=120)
    address = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=5000, allow_blank=True, required=False)
    city_id = serializers.PrimaryKeyRelatedField(queryset=City.objects.all(), source="city")
    sport_ids = serializers.PrimaryKeyRelatedField(
        queryset=Sport.objects.all(), source="sports", many=True, allow_empty=False
    )
    hourly_price_kzt = serializers.IntegerField(min_value=1, max_value=2**31 - 1)
    amenities = serializers.ListField(
        child=serializers.CharField(max_length=50), max_length=12, required=False
    )
    latitude = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("-90"),
        max_value=Decimal("90"),
        allow_null=True,
        required=False,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal("-180"),
        max_value=Decimal("180"),
        allow_null=True,
        required=False,
    )
    opens_at = serializers.TimeField(input_formats=["%H:%M"], required=False)
    closes_at = serializers.TimeField(input_formats=["%H:%M"], required=False)
    is_active = serializers.BooleanField(required=False)

    def validate(self, attrs):
        def value(field, default=None):
            return attrs.get(field, getattr(self.instance, field, default))

        if (value("latitude") is None) != (value("longitude") is None):
            raise serializers.ValidationError({"latitude": ["Enter both coordinates or leave both blank."]})
        if value("opens_at", time(9)) >= value("closes_at", time(22)):
            raise serializers.ValidationError(
                {"closes_at": ["Closing time must be later than opening time."]}
            )
        if "sports" in attrs and len(set(attrs["sports"])) != len(attrs["sports"]):
            raise serializers.ValidationError({"sport_ids": ["Select each sport only once."]})
        return attrs


class ReviewInput(StrictSerializer):
    decision = serializers.ChoiceField(choices=("APPROVED", "REJECTED"))
    reason = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")

    def validate(self, attrs):
        if attrs["decision"] == "REJECTED" and not attrs["reason"]:
            raise serializers.ValidationError({"reason": ["Give a reason for rejecting this record."]})
        return attrs


class CityLookupSerializer(CitySerializer):
    class Meta(CitySerializer.Meta):
        fields = ("id",) + CitySerializer.Meta.fields


class SportLookupSerializer(SportSerializer):
    class Meta(SportSerializer.Meta):
        fields = ("id",) + SportSerializer.Meta.fields
