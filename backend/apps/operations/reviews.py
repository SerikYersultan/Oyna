from django.db import transaction
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role
from apps.accounts.security import enforce_account_limit
from apps.accounts.serializers import StrictSerializer
from apps.accounts.views import AccountView
from apps.bookings.models import BookingStatus
from apps.bookings.services import player_lock
from apps.bookings.views import PlayerView, player_history
from apps.community.queries import public_profiles
from apps.facilities.management_api import OwnerView, parsed
from apps.facilities.models import Facility
from config.errors import DomainError

from .inbox import paginated
from .models import Complaint, ReportState, Review, ReviewState


class Text(serializers.CharField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if any(ord(char) < 32 and char not in "\n\r\t" for char in value) or "\x7f" in value:
            self.fail("invalid")
        return value


class ReviewFields(StrictSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    text = Text(max_length=1000, allow_blank=True, default="")


class CreateReview(ReviewFields):
    booking_id = serializers.UUIDField()


class ReplyInput(StrictSerializer):
    text = Text(max_length=1000)


class ReportInput(StrictSerializer):
    reason = Text(max_length=500, min_length=8)


def review_data(row, name=None):
    return {
        "id": row.pk,
        "rating": row.rating,
        "text": row.text,
        "state": row.state,
        "author": name,
        "owner_reply": row.owner_reply,
        "owner_replied_at": row.owner_replied_at,
        "created_at": row.created_at,
        "edited_at": row.edited_at,
        "is_sample": row.is_sample,
    }


def eligible(user_id, now):
    return player_history(user_id).filter(
        status=BookingStatus.CONFIRMED,
        claim__ends_at__lte=now,
        claim__released_at__isnull=True,
    )


class FacilityReviews(AccountView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        venue = get_object_or_404(Facility.objects.public(), pk=pk)
        order = request.query_params.get("sort", "newest")
        ordering = {
            "newest": ("-created_at", "-id"),
            "highest": ("-rating", "-created_at", "-id"),
            "lowest": ("rating", "-created_at", "-id"),
        }
        if order not in ordering:
            raise serializers.ValidationError({"sort": ["Choose newest, highest or lowest."]})
        query = Review.objects.filter(booking__claim__facility_id=pk, state=ReviewState.VISIBLE)
        summary = query.aggregate(average=Avg("rating"), count=Count("id"))
        grouped = dict(query.order_by().values_list("rating").annotate(count=Count("id")))
        from apps.facilities.views import CatalogPagination

        pagination = CatalogPagination()
        page = pagination.paginate_queryset(query.order_by(*ordering[order]), request)
        names = dict(
            public_profiles().filter(pk__in=[row.author_id for row in page]).values_list("pk", "display_name")
        )
        response = pagination.get_paginated_response(
            [review_data(row, names.get(row.author_id)) for row in page]
        )
        response.data["summary"] = dict(
            summary, distribution={rating: grouped.get(rating, 0) for rating in range(1, 6)}
        )
        response.data["can_reply"] = (
            request.user.is_authenticated
            and request.user.role == Role.OWNER
            and request.user.pk == venue.owner_id
        )
        return response


class MyReviews(PlayerView):
    def get(self, request):
        venue = serializers.UUIDField().run_validation(request.query_params.get("facility"))
        rows = eligible(request.user.pk, timezone.now()).filter(claim__facility_id=venue)
        from django.db.models import FilteredRelation, Q

        rows = rows.annotate(
            my_review=FilteredRelation("reviews", condition=Q(reviews__author_id=request.user.pk)),
        ).values(
            "id",
            "claim__starts_at",
            "my_review__id",
            "my_review__rating",
            "my_review__text",
            "my_review__state",
        )
        return paginated(
            request,
            rows,
            lambda row: {
                "booking_id": row["id"],
                "starts_at": row["claim__starts_at"],
                "review": {
                    "id": row["my_review__id"],
                    "rating": row["my_review__rating"],
                    "text": row["my_review__text"],
                    "state": row["my_review__state"],
                }
                if row["my_review__id"]
                else None,
            },
        )

    @transaction.atomic
    def post(self, request):
        data = parsed(CreateReview, request.data)
        booking_id = data.pop("booking_id")
        player_lock(request.user.pk)
        booking = get_object_or_404(eligible(request.user.pk, timezone.now()), pk=booking_id)
        row, created = Review.objects.get_or_create(booking=booking, author=request.user, defaults=data)
        if not created:
            raise DomainError(409, "REVIEW_EXISTS", "This reservation already has a review.")
        return Response(review_data(row), status=201)


class MyReview(PlayerView):
    @transaction.atomic
    def patch(self, request, pk):
        data = parsed(ReviewFields, request.data)
        row = get_object_or_404(Review.objects.select_for_update(), pk=pk, author=request.user)
        if row.state == ReviewState.REMOVED:
            raise DomainError(409, "REVIEW_REMOVED", "A removed review cannot be edited.")
        row.rating, row.text, row.edited_at = data["rating"], data["text"], timezone.now()
        row.save(update_fields=["rating", "text", "edited_at"])
        return Response(review_data(row))

    @transaction.atomic
    def delete(self, request, pk):
        row = get_object_or_404(Review.objects.select_for_update(), pk=pk, author=request.user)
        if row.state != ReviewState.REMOVED:
            row.state = ReviewState.REMOVED
            row.edited_at = timezone.now()
            row.save(update_fields=["state", "edited_at"])
        return Response(status=204)


class OwnerReply(OwnerView):
    @transaction.atomic
    def put(self, request, pk):
        if request.user.owner_status != OwnerStatus.APPROVED:
            raise DomainError(403, "OWNER_NOT_APPROVED", "Owner approval is required.")
        data = parsed(ReplyInput, request.data)
        row = get_object_or_404(
            Review.objects.select_for_update(of=("self",)),
            pk=pk,
            booking__claim__facility__owner=request.user,
            state=ReviewState.VISIBLE,
        )
        row.owner_reply = data["text"]
        row.owner_replied_at = timezone.now()
        row.save(update_fields=["owner_reply", "owner_replied_at"])
        return Response(review_data(row))


class FileReport(AccountView):
    def post(self, request, pk, target):
        reason = parsed(ReportInput, request.data)["reason"]
        if target == "review":
            row = get_object_or_404(
                Review,
                pk=pk,
                state=ReviewState.VISIBLE,
                booking__claim__facility__in=Facility.objects.public(),
            )
            if row.author_id == request.user.pk:
                raise DomainError(
                    409, "INVALID_TRANSITION", "You can remove your own review from your booking history."
                )
        else:
            row = get_object_or_404(Facility.objects.public(), pk=pk)
        lookup = {"reporter": request.user, "state": ReportState.OPEN, target: row}
        existing = Complaint.objects.filter(**lookup).first()
        if existing:
            return Response({"id": existing.pk, "state": existing.state})
        enforce_account_limit(request.user.pk, "complaint", 12)
        report, created = Complaint.objects.get_or_create(
            **lookup,
            defaults={"reason": reason},
        )
        return Response({"id": report.pk, "state": report.state}, status=201 if created else 200)
