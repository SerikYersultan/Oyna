from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role, User
from apps.accounts.serializers import UserSerializer
from apps.accounts.views import AccountView
from apps.operations.models import NoticeKind
from apps.operations.notifications import audit, notify
from config.errors import DomainError

from .models import Facility, VerificationStatus
from .schedule import ALMATY, active_claims, calendar_data
from .scheduling_service import (
    change_slot,
    create_block,
    facility_lock,
    owner_lock,
    publish_slot,
    release_block,
    slot_conflict,
)
from .serializers import (
    BlockInput,
    CalendarQuery,
    FacilityInput,
    OwnedFacilitySerializer,
    ReviewInput,
    SlotInput,
)


class OwnerOnly(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.OWNER


class AdminOnly(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.ADMIN and request.user.is_staff


def own_facilities(request):
    return (
        Facility.objects.filter(owner_id=request.user.pk)
        .select_related("city")
        .prefetch_related("sports", "photos")
    )


def parsed(serializer_class, data, **kwargs):
    form = serializer_class(data=data, **kwargs)
    form.is_valid(raise_exception=True)
    return form.validated_data


class OwnerView(AccountView):
    permission_classes = [OwnerOnly]


class OwnerFacilities(OwnerView):
    def get(self, request):
        return Response(OwnedFacilitySerializer(own_facilities(request), many=True).data)

    @transaction.atomic
    def post(self, request):
        data = parsed(FacilityInput, request.data)
        sports = data.pop("sports")
        venue = Facility.objects.create(owner=request.user, **data)
        venue.sports.set(sports)
        return Response(OwnedFacilitySerializer(venue).data, status=201)


class OwnerFacility(OwnerView):
    def get(self, request, pk):
        return Response(OwnedFacilitySerializer(get_object_or_404(own_facilities(request), pk=pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        owner_lock(request.user.pk)
        venue = facility_lock(request.user.pk, pk)
        data = parsed(FacilityInput, request.data, instance=venue, partial=True)
        sports = data.pop("sports", None)
        sports_changed = sports is not None and set(venue.sports.all()) != set(sports)
        edits = {field: value for field, value in data.items() if value != getattr(venue, field)}
        if edits or sports_changed:
            upcoming = timezone.now()
            if active_claims(venue.pk).filter(ends_at__gt=upcoming).exists():
                raise slot_conflict(
                    "Release upcoming blocks or resolve other active claims before editing the venue."
                )
            for field, value in edits.items():
                setattr(venue, field, value)
            if {"opens_at", "closes_at"} & edits.keys():
                for slot in venue.slots.filter(starts_at__gt=upcoming, is_published=True):
                    if (
                        slot.starts_at.astimezone(ALMATY).time() < venue.opens_at
                        or slot.ends_at.astimezone(ALMATY).time() > venue.closes_at
                    ):
                        raise slot_conflict(
                            "Update or withdraw published slots outside the proposed working hours first."
                        )
            venue.verification_status = VerificationStatus.PENDING
            venue.review_reason = ""
            venue.save()
            if sports_changed:
                venue.sports.set(sports)
        return Response(OwnedFacilitySerializer(venue).data)


class OwnerCalendar(OwnerView):
    def get(self, request, pk):
        venue = get_object_or_404(Facility, pk=pk, owner_id=request.user.pk)
        day = parsed(CalendarQuery, request.query_params.dict())["date"]
        return Response(calendar_data(venue, day, private=True))


class OwnerSlots(OwnerView):
    def post(self, request, pk):
        return Response(publish_slot(request.user.pk, pk, parsed(SlotInput, request.data)), status=201)


class OwnerSlot(OwnerView):
    def patch(self, request, pk):
        return Response(change_slot(request.user.pk, pk, parsed(SlotInput, request.data, partial=True)))


class OwnerBlocks(OwnerView):
    def post(self, request, pk):
        body, status = create_block(
            request.user.pk, pk, parsed(BlockInput, request.data), request.headers.get("Idempotency-Key", "")
        )
        return Response(body, status=status)


class OwnerBlock(OwnerView):
    def delete(self, request, pk):
        release_block(request.user.pk, pk)
        return Response(status=204)


class AdminView(AccountView):
    permission_classes = [AdminOnly]


def owner_summary(owner):
    return dict(
        UserSerializer(owner).data, review_reason=owner.owner_review_reason, is_active=owner.is_active
    )


class AdminOwners(AdminView):
    def get(self, request):
        owners = User.objects.filter(role=Role.OWNER).order_by("display_name", "pk")
        if status := request.query_params.get("status"):
            if status not in OwnerStatus.values:
                raise ValidationError({"status": ["Choose a valid owner status."]})
            owners = owners.filter(owner_status=status)
        return Response([owner_summary(owner) for owner in owners])


class AdminOwnerDecision(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        owner = get_object_or_404(User.objects.select_for_update(), pk=pk, role=Role.OWNER)
        data = parsed(ReviewInput, request.data)
        if data["decision"] == OwnerStatus.APPROVED and not owner.is_active:
            raise DomainError(
                409, "INVALID_TRANSITION", "Reactivate the owner before approving this account."
            )
        previous = owner.owner_status
        if (previous, owner.owner_review_reason) == (data["decision"], data["reason"]):
            return Response(owner_summary(owner))
        owner.owner_status = data["decision"]
        owner.owner_review_reason = data["reason"]
        owner.save(update_fields=["owner_status", "owner_review_reason"])
        entry = audit(
            request.user, "OWNER_DECISION", "owner", owner.pk, previous, owner.owner_status, data["reason"]
        )
        if previous != owner.owner_status:
            notify(
                [owner.pk],
                NoticeKind.OWNER_DECIDED,
                f"approval:{entry.pk}",
                "Owner account",
                "/profile",
                owner.owner_status,
            )
        return Response(owner_summary(owner))


def facility_review(venue):
    return dict(OwnedFacilitySerializer(venue).data, owner=owner_summary(venue.owner))


class AdminFacilities(AdminView):
    def get(self, request):
        query = Facility.objects.select_related("owner", "city").prefetch_related("sports", "photos")
        if status := request.query_params.get("verification_status"):
            if status not in VerificationStatus.values:
                raise ValidationError({"verification_status": ["Choose a valid facility status."]})
            query = query.filter(verification_status=status)
        return Response([facility_review(venue) for venue in query])


class AdminFacilityDecision(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        ref = get_object_or_404(Facility, pk=pk)
        owner = User.objects.select_for_update().get(pk=ref.owner_id)
        venue = get_object_or_404(Facility.objects.select_for_update(), pk=pk)
        data = parsed(ReviewInput, request.data)
        if data["decision"] == VerificationStatus.APPROVED:
            if owner.role != Role.OWNER or not owner.is_active or owner.owner_status != OwnerStatus.APPROVED:
                raise DomainError(403, "OWNER_NOT_APPROVED", "Approve the venue owner first.")
            if not venue.is_active or not venue.sports.exists():
                raise DomainError(
                    409, "INVALID_TRANSITION", "An active venue with at least one sport is required."
                )
        previous = venue.verification_status
        if (previous, venue.review_reason) == (data["decision"], data["reason"]):
            return Response(facility_review(venue))
        venue.verification_status = data["decision"]
        venue.review_reason = data["reason"]
        venue.save(update_fields=["verification_status", "review_reason", "updated_at"])
        entry = audit(
            request.user,
            "FACILITY_DECISION",
            "facility",
            venue.pk,
            previous,
            venue.verification_status,
            data["reason"],
        )
        if previous != venue.verification_status:
            notify(
                [owner.pk],
                NoticeKind.FACILITY_DECIDED,
                f"approval:{entry.pk}",
                venue.name,
                "/owner/facilities",
                venue.verification_status,
            )
        return Response(facility_review(venue))
