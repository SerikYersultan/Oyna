from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.accounts.serializers import StrictSerializer
from apps.accounts.views import AccountView
from apps.facilities.management_api import parsed
from apps.facilities.views import CatalogPagination

from .models import NoticeKind, Notification, NotificationPreferences


def paginated(request, rows, serialize):
    paginator = CatalogPagination()
    page = paginator.paginate_queryset(rows, request)
    return paginator.get_paginated_response([serialize(row) for row in page])


def serialize_notice(row):
    return {
        "id": row.pk,
        "kind": row.kind,
        "title": row.title,
        "detail": row.detail,
        "location": row.location,
        "created_at": row.created_at,
        "read_at": row.read_at,
    }


def inbox(request):
    return Notification.objects.filter(recipient=request.user)


class Inbox(AccountView):
    def get(self, request):
        rows = inbox(request)
        unread = rows.filter(read_at__isnull=True)
        pagination = paginated(
            request, unread if request.query_params.get("unread") == "1" else rows, serialize_notice
        )
        pagination.data["unread_count"] = unread.count()
        return pagination


class Unread(AccountView):
    def get(self, request):
        return Response({"unread_count": inbox(request).filter(read_at__isnull=True).count()})


class Empty(StrictSerializer):
    pass


class ReadInput(StrictSerializer):
    read = serializers.BooleanField()


class ReadNotice(AccountView):
    def patch(self, request, pk):
        read = parsed(ReadInput, request.data)["read"]
        row = get_object_or_404(inbox(request), pk=pk)
        row.read_at = (row.read_at or timezone.now()) if read else None
        row.save(update_fields=["read_at"])
        return Response(serialize_notice(row))


class ReadAll(AccountView):
    def post(self, request):
        parsed(Empty, request.data)
        inbox(request).filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)


class PreferencesInput(StrictSerializer):
    disabled_kinds = serializers.ListField(
        child=serializers.ChoiceField(NoticeKind.values), max_length=len(NoticeKind)
    )


class Preferences(AccountView):
    def get(self, request):
        row = NotificationPreferences.objects.filter(recipient=request.user).first()
        return Response({"disabled_kinds": row.disabled_kinds if row else [], "kinds": NoticeKind.values})

    def put(self, request):
        disabled = sorted(set(parsed(PreferencesInput, request.data)["disabled_kinds"]))
        NotificationPreferences.objects.update_or_create(
            recipient=request.user, defaults={"disabled_kinds": disabled}
        )
        return Response({"disabled_kinds": disabled, "kinds": NoticeKind.values})
