from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role, User
from apps.accounts.serializers import StrictSerializer
from apps.bookings.models import Booking, BookingStatus
from apps.facilities.management_api import AdminView, facility_review, owner_summary, parsed
from apps.facilities.models import Facility, VerificationStatus
from apps.matches.models import MockPayment, OpenMatch, PaymentStatus
from apps.splits.models import PaymentState, SplitEvent, SplitPayment
from config.errors import DomainError

from .inbox import paginated
from .models import AuditEntry, Complaint, NoticeKind, ReportState, Review, ReviewState
from .notifications import audit, notify
from .reviews import Text, review_data


class TableQuery(StrictSerializer):
    q = serializers.CharField(max_length=120, allow_blank=True, default="")
    state = serializers.CharField(max_length=24, allow_blank=True, default="")
    role = serializers.ChoiceField(Role.values, required=False)
    target = serializers.UUIDField(required=False)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, required=False)


class ConfirmedDecision(StrictSerializer):
    confirmed = serializers.BooleanField()
    reason = Text(max_length=500, min_length=3)

    def validate_confirmed(self, value):
        if not value:
            raise serializers.ValidationError("Confirm this action before submitting.")
        return value


class AccountDecision(ConfirmedDecision):
    active = serializers.BooleanField()


class ReviewDecision(ConfirmedDecision):
    state = serializers.ChoiceField(ReviewState.values)


class ReportDecision(ConfirmedDecision):
    state = serializers.ChoiceField((ReportState.RESOLVED, ReportState.DISMISSED))


def user_data(user):
    return {
        "id": user.pk,
        "display_name": user.display_name,
        "email": user.email,
        "role": user.role,
        "active": user.is_active,
        "owner_status": user.owner_status,
        "joined_at": user.date_joined,
    }


class Overview(AdminView):
    def get(self, request):
        users = User.objects.aggregate(count=Count("id"), active=Count("id", filter=Q(is_active=True)))
        return Response(
            {
                "users": users["count"],
                "active_users": users["active"],
                "public_facilities": Facility.objects.public().count(),
                "bookings": Booking.objects.count(),
                "matches": OpenMatch.objects.count(),
                "pending_owners": User.objects.filter(owner_status=OwnerStatus.PENDING).count(),
                "pending_facilities": Facility.objects.filter(
                    verification_status=VerificationStatus.PENDING
                ).count(),
                "open_reports": Complaint.objects.filter(state=ReportState.OPEN).count(),
                "visible_reviews": Review.objects.filter(state=ReviewState.VISIBLE).count(),
            }
        )


class Users(AdminView):
    def get(self, request):
        filters = parsed(TableQuery, request.query_params.dict())
        rows = User.objects.only(
            "id", "display_name", "email", "role", "is_active", "owner_status", "date_joined"
        )
        if q := filters["q"]:
            rows = rows.filter(Q(email__icontains=q) | Q(display_name__icontains=q))
        if role := filters.get("role"):
            rows = rows.filter(role=role)
        if state := filters["state"]:
            if state not in ("active", "suspended"):
                raise serializers.ValidationError({"state": ["Choose active or suspended."]})
            rows = rows.filter(is_active=state == "active")
        return paginated(request, rows.order_by("-date_joined", "id"), user_data)


class AccountState(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        data = parsed(AccountDecision, request.data)
        user = get_object_or_404(User.objects.select_for_update(no_key=True), pk=pk)
        if user.role == Role.ADMIN:
            raise DomainError(
                403, "PROTECTED_ACCOUNT", "Administrator access is managed outside this workspace."
            )
        if user.is_active != data["active"]:
            previous = "ACTIVE" if user.is_active else "SUSPENDED"
            user.is_active = data["active"]
            if not user.is_active:
                user.auth_epoch += 1
            user.save(update_fields=["is_active", "auth_epoch"])
            audit(
                request.user,
                "ACCOUNT_STATE",
                "user",
                user.pk,
                previous,
                "ACTIVE" if user.is_active else "SUSPENDED",
                data["reason"],
            )
        return Response(user_data(user))


def filtered(rows, key, value, options):
    if value:
        if value not in options:
            raise serializers.ValidationError({"state": ["Choose a listed state."]})
        return rows.filter(**{key: value})
    return rows


class AdminTable(AdminView):
    def get(self, request, resource):
        data = parsed(TableQuery, request.query_params.dict())
        q, status = data["q"], data["state"]
        if resource == "owners":
            rows = User.objects.filter(role=Role.OWNER).order_by("display_name", "id")
            if q:
                rows = rows.filter(Q(display_name__icontains=q) | Q(email__icontains=q))
            return paginated(
                request, filtered(rows, "owner_status", status, OwnerStatus.values), owner_summary
            )
        if resource == "facilities":
            rows = (
                Facility.objects.select_related("owner", "city")
                .prefetch_related("sports", "photos")
                .order_by("name", "id")
            )
            if q:
                rows = rows.filter(Q(name__icontains=q) | Q(city__name__icontains=q))
            return paginated(
                request,
                filtered(rows, "verification_status", status, VerificationStatus.values),
                facility_review,
            )
        if resource == "bookings":
            rows = Booking.objects.select_related("claim__facility", "player")
            if q:
                rows = rows.filter(
                    Q(claim__facility__name__icontains=q) | Q(player__display_name__icontains=q)
                )
            return paginated(request, filtered(rows, "status", status, BookingStatus.values), booking_record)
        if resource == "reviews":
            rows = Review.objects.select_related("booking__claim__facility", "author")
            if target := data.get("target"):
                rows = rows.filter(pk=target)
            if q:
                rows = rows.filter(Q(text__icontains=q) | Q(booking__claim__facility__name__icontains=q))
            return paginated(request, filtered(rows, "state", status, ReviewState.values), review_record)
        if resource == "reports":
            rows = Complaint.objects.select_related(
                "reporter", "review__booking__claim__facility", "facility"
            )
            if q:
                rows = rows.filter(reason__icontains=q)
            return paginated(request, filtered(rows, "state", status, ReportState.values), complaint_record)
        if resource == "split-payments":
            rows = SplitPayment.objects.select_related(
                "share__group__booking__claim__facility", "share__player"
            )
            rows = rows.prefetch_related(
                Prefetch("events", queryset=SplitEvent.objects.order_by("-happened_at", "-pk")[:20])
            ).order_by("-id")
            if q:
                rows = rows.filter(
                    Q(share__group__booking__claim__facility__name__icontains=q)
                    | Q(share__player__display_name__icontains=q)
                )
            return paginated(request, filtered(rows, "status", status, PaymentState.values), split_record)
        if resource == "match-payments":
            rows = MockPayment.objects.select_related(
                "participation__player", "participation__match__claim__facility"
            )
            rows = rows.prefetch_related("events").order_by("-created_at", "-id")
            if q:
                rows = rows.filter(
                    Q(participation__match__claim__facility__name__icontains=q)
                    | Q(participation__player__display_name__icontains=q)
                )
            return paginated(request, filtered(rows, "status", status, PaymentStatus.values), payment_record)
        rows = AuditEntry.objects.select_related("actor")
        if q:
            rows = rows.filter(Q(action__icontains=q) | Q(reason__icontains=q))
        return paginated(request, rows, audit_record)


def booking_record(row):
    return {
        "id": row.pk,
        "facility": row.claim.facility.name,
        "player": row.player.display_name if row.player_id else None,
        "type": "GROUP" if row.match_id else "PRIVATE",
        "status": row.status,
        "total_price_kzt": row.total_price_kzt,
        "starts_at": row.claim.starts_at,
        "ends_at": row.claim.ends_at,
        "cancelled_at": row.cancelled_at,
    }


def review_record(row):
    return dict(
        review_data(row, row.author.display_name),
        facility=row.booking.claim.facility.name,
        booking_id=row.booking_id,
    )


def complaint_record(row):
    return {
        "id": row.pk,
        "reason": row.reason,
        "state": row.state,
        "resolution": row.resolution,
        "reporter": row.reporter.display_name,
        "review_id": row.review_id,
        "facility_id": row.facility_id,
        "facility": row.facility.name if row.facility_id else row.review.booking.claim.facility.name,
        "created_at": row.created_at,
        "resolved_at": row.resolved_at,
    }


def split_record(row):
    return {
        "id": row.pk,
        "status": row.status,
        "amount_kzt": row.share.amount_kzt,
        "facility": row.share.group.booking.claim.facility.name,
        "player": row.share.player.display_name,
        "events": [{"kind": event.kind, "at": event.happened_at} for event in row.events.all()],
    }


def payment_record(row):
    return {
        "id": row.pk,
        "status": row.status,
        "amount_kzt": row.amount_kzt,
        "facility": row.participation.match.claim.facility.name,
        "player": row.participation.player.display_name,
        "events": [{"kind": event.event_type, "at": event.created_at} for event in row.events.all()],
    }


def audit_record(row):
    return {
        "id": row.pk,
        "action": row.action,
        "actor": row.actor.display_name,
        "target_id": row.target_id,
        "target_type": row.target_type,
        "previous": row.previous,
        "current": row.current,
        "reason": row.reason,
        "created_at": row.created_at,
    }


class ModerateReview(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        data = parsed(ReviewDecision, request.data)
        row = get_object_or_404(
            Review.objects.select_for_update(of=("self",)).select_related("booking__claim__facility"), pk=pk
        )
        previous = row.state
        if previous != data["state"]:
            if previous == ReviewState.REMOVED:
                raise DomainError(409, "REVIEW_REMOVED", "Removal is final.")
            row.state = data["state"]
            row.save(update_fields=["state"])
            entry = audit(
                request.user, "REVIEW_MODERATION", "review", row.pk, previous, row.state, data["reason"]
            )
            notify(
                [row.author_id],
                NoticeKind.REVIEW_MODERATED,
                f"review:{entry.pk}",
                row.booking.claim.facility.name,
                f"/facilities/{row.booking.claim.facility_id}/reviews",
                row.state,
            )
        return Response(review_record(row))


class ResolveComplaint(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        data = parsed(ReportDecision, request.data)
        row = get_object_or_404(Complaint.objects.select_for_update(), pk=pk)
        if row.state != data["state"]:
            if row.state != ReportState.OPEN:
                raise DomainError(409, "INVALID_TRANSITION", "This report has already been closed.")
            row.state = data["state"]
            row.resolution = data["reason"]
            row.resolved_at = timezone.now()
            row.save(update_fields=["state", "resolution", "resolved_at"])
            audit(
                request.user, "REPORT_DECISION", "report", row.pk, ReportState.OPEN, row.state, data["reason"]
            )
        return Response(complaint_record(row))
