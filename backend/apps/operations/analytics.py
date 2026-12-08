import csv
import json
from datetime import timedelta

from django.db import connection, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.accounts.models import OwnerStatus, Role
from apps.accounts.serializers import StrictSerializer
from apps.accounts.views import AccountView
from apps.facilities.management_api import parsed
from apps.facilities.models import Facility
from apps.facilities.schedule import day_bounds, local_today
from config.errors import DomainError

# One PostgreSQL snapshot for every slice. Hours are generated only for published
# slot intervals in the authorized date range. Claims never overlap at a venue.
REPORT_SQL = """
WITH params AS (
    SELECT %(start)s::timestamptz AS since, %(end)s::timestamptz AS until,
           %(now)s::timestamptz AS observed
),
venues AS (
    SELECT id, name, is_sample FROM facilities_facility
    WHERE (%(owner)s::uuid IS NULL OR owner_id = %(owner)s)
      AND (%(facility)s::uuid IS NULL OR id = %(facility)s)
),
booked AS (
    SELECT b.id, b.status, b.player_id, b.match_id, b.total_price_kzt AS value,
           c.facility_id, (c.starts_at AT TIME ZONE 'Asia/Almaty')::date AS day,
           c.ends_at <= p.observed AND b.status = 'CONFIRMED' AS completed
    FROM bookings_booking b JOIN facilities_slotclaim c ON c.id = b.claim_id
    JOIN venues v ON v.id = c.facility_id CROSS JOIN params p
    WHERE c.starts_at >= p.since AND c.starts_at < p.until
),
booking_totals AS (
    SELECT count(*) AS total, count(*) FILTER (WHERE status = 'CONFIRMED') AS confirmed,
           count(*) FILTER (WHERE completed) AS completed,
           count(*) FILTER (WHERE status = 'CANCELLED') AS cancelled,
           coalesce(sum(value) FILTER (WHERE status = 'CONFIRMED'), 0) AS booking_value,
           coalesce(sum(value) FILTER (WHERE completed), 0) AS completed_value,
           count(*) FILTER (WHERE match_id IS NOT NULL AND status = 'CONFIRMED') AS recovered_slots,
           coalesce(sum(value) FILTER (WHERE match_id IS NOT NULL AND status = 'CONFIRMED'), 0) AS recovered_value
    FROM booked
),
trend AS (
    SELECT day, count(*) FILTER (WHERE status = 'CONFIRMED') AS confirmed,
           count(*) FILTER (WHERE status = 'CANCELLED') AS cancelled,
           coalesce(sum(value) FILTER (WHERE status = 'CONFIRMED'), 0) AS booking_value
    FROM booked GROUP BY day
),
match_totals AS (
    SELECT count(*) AS published, count(*) FILTER (WHERE m.status = 'CONFIRMED') AS confirmed,
           count(*) FILTER (WHERE m.status = 'EXPIRED') AS expired,
           count(*) FILTER (WHERE m.status = 'OPEN') AS open
    FROM matches_openmatch m JOIN facilities_slotclaim c ON c.id = m.claim_id
    JOIN venues v ON v.id = c.facility_id CROSS JOIN params p
    WHERE c.starts_at >= p.since AND c.starts_at < p.until
),
customers AS (
    SELECT id AS booking_id, player_id FROM booked WHERE status = 'CONFIRMED' AND player_id IS NOT NULL
    UNION ALL
    SELECT b.id, participation.player_id FROM booked b
    JOIN matches_participation participation ON participation.match_id = b.match_id
    WHERE b.status = 'CONFIRMED' AND participation.status = 'PAID'
),
customer_totals AS (
    SELECT count(*) AS unique_customers, count(*) FILTER (WHERE visits >= 2) AS repeat_customers
    FROM (SELECT player_id, count(DISTINCT booking_id) AS visits FROM customers GROUP BY player_id) visits
),
ledger AS (
    SELECT 'match' AS source, e.event_type AS kind, e.amount_kzt AS amount
    FROM matches_paymentevent e
    JOIN matches_mockpayment m ON m.id = e.payment_id
    JOIN matches_participation r ON r.id = m.participation_id
    JOIN matches_openmatch om ON om.id = r.match_id JOIN facilities_slotclaim c ON c.id = om.claim_id
    JOIN venues v ON v.id = c.facility_id CROSS JOIN params p
    WHERE e.created_at >= p.since AND e.created_at < p.until
    UNION ALL
    SELECT 'split', e.kind, s.amount_kzt
    FROM splits_splitevent e JOIN splits_splitpayment m ON m.id = e.payment_id
    JOIN splits_splitshare s ON s.id = m.share_id JOIN splits_splitgroup g ON g.id = s.group_id
    JOIN bookings_booking b ON b.id = g.booking_id JOIN facilities_slotclaim c ON c.id = b.claim_id
    JOIN venues v ON v.id = c.facility_id CROSS JOIN params p
    WHERE e.happened_at >= p.since AND e.happened_at < p.until AND e.kind <> 'VOID'
),
payment_totals AS (
    SELECT source, count(*) FILTER (WHERE kind = 'SUCCESS') AS success_events,
           count(*) FILTER (WHERE kind IN ('FAILED','FAILURE')) AS failed_events,
           count(*) FILTER (WHERE kind = 'REFUND') AS refund_events,
           coalesce(sum(amount) FILTER (WHERE kind = 'SUCCESS'), 0) AS simulated_volume,
           coalesce(sum(amount) FILTER (WHERE kind = 'REFUND'), 0) AS simulated_refunds
    FROM ledger GROUP BY source
),
segments AS (
    SELECT s.facility_id, hour.at, greatest(s.starts_at, hour.at, p.since) AS lower_at,
           least(s.ends_at, hour.at + interval '1 hour', p.until) AS upper_at
    FROM facilities_slot s JOIN venues v ON v.id = s.facility_id CROSS JOIN params p
    CROSS JOIN LATERAL generate_series(
        date_trunc('hour', greatest(s.starts_at,p.since), 'Asia/Almaty'),
        least(s.ends_at,p.until) - interval '1 microsecond', interval '1 hour'
    ) hour(at)
    WHERE s.is_published AND s.starts_at < p.until AND s.ends_at > p.since
),
minutes AS (
    SELECT s.facility_id, extract(isodow FROM s.at AT TIME ZONE 'Asia/Almaty')::int AS weekday,
           extract(hour FROM s.at AT TIME ZONE 'Asia/Almaty')::int AS hour,
           extract(epoch FROM (s.upper_at - s.lower_at)) - coalesce(oc.blocked, 0) AS offered,
           coalesce(oc.booked, 0) AS reserved
    FROM segments s LEFT JOIN LATERAL (
        SELECT sum(extract(epoch FROM (least(c.ends_at,s.upper_at) - greatest(c.starts_at,s.lower_at))))
                   FILTER (WHERE c.kind = 'OWNER_BLOCK') AS blocked,
               sum(extract(epoch FROM (least(c.ends_at,s.upper_at) - greatest(c.starts_at,s.lower_at))))
                   FILTER (WHERE b.status = 'CONFIRMED') AS booked
        FROM facilities_slotclaim c LEFT JOIN bookings_booking b ON b.claim_id = c.id
        WHERE c.facility_id = s.facility_id AND c.released_at IS NULL
          AND c.starts_at < s.upper_at AND c.ends_at > s.lower_at
          AND (c.kind = 'OWNER_BLOCK' OR b.status = 'CONFIRMED')
    ) oc ON TRUE
),
occupancy AS (
    SELECT weekday, hour, round(sum(offered) / 60, 2) AS offered_minutes,
           round(sum(reserved) / 60, 2) AS booked_minutes FROM minutes GROUP BY weekday, hour
),
comparison AS (
    SELECT v.id, v.name, v.is_sample, coalesce(o.offered_minutes,0) AS offered_minutes,
           coalesce(o.booked_minutes,0) AS booked_minutes, coalesce(b.confirmed,0) AS confirmed,
           coalesce(b.booking_value,0) AS booking_value
    FROM venues v LEFT JOIN (
        SELECT facility_id, round(sum(offered)/60,2) AS offered_minutes, round(sum(reserved)/60,2) AS booked_minutes
        FROM minutes GROUP BY facility_id
    ) o ON o.facility_id = v.id LEFT JOIN (
        SELECT facility_id, count(*) AS confirmed, sum(value) AS booking_value
        FROM booked WHERE status = 'CONFIRMED' GROUP BY facility_id
    ) b ON b.facility_id = v.id
)
SELECT jsonb_build_object(
    'bookings', (SELECT to_jsonb(b) FROM booking_totals b),
    'matches', (SELECT to_jsonb(m) FROM match_totals m),
    'customers', (SELECT to_jsonb(c) FROM customer_totals c),
    'trends', (SELECT coalesce(jsonb_agg(t ORDER BY day), '[]') FROM trend t),
    'payments', (SELECT coalesce(jsonb_agg(l ORDER BY source), '[]') FROM payment_totals l),
    'heatmap', (SELECT coalesce(jsonb_agg(o ORDER BY weekday, hour), '[]') FROM occupancy o),
    'facilities', (SELECT coalesce(jsonb_agg(c ORDER BY booking_value DESC, name, id), '[]') FROM comparison c)
)
"""


def percent(part, total):
    return round(100 * part / total, 2) if total else None


def utilization(cells):
    groups = {"total": [0, 0], "peak": [0, 0], "off_peak": [0, 0]}
    for item in cells:
        booked, offered = item["booked_minutes"], item["offered_minutes"]
        key = "peak" if 17 <= item["hour"] < 22 else "off_peak"
        for bucket in (key, "total"):
            groups[bucket][0] += booked
            groups[bucket][1] += offered
        item["occupancy_rate"] = percent(booked, offered)
    return {
        key: {
            "booked_minutes": round(booked, 2),
            "offered_minutes": round(offered, 2),
            "occupancy_rate": percent(booked, offered),
        }
        for key, (booked, offered) in groups.items()
    }


class RangeInput(StrictSerializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)
    facility = serializers.UUIDField(required=False)

    def validate(self, values):
        end = values.get("end", local_today())
        start = values.get("start", end - timedelta(days=min(29, end.toordinal() - 1)))
        if start.year < 1900 or end.year == 9999 or start > end or (end - start).days >= 92:
            raise serializers.ValidationError({"end": ["Choose a date range of at most 92 days."]})
        return values | {"start": start, "end": end}


def report(user, values):
    owner = None
    if user.role == Role.OWNER and user.owner_status == OwnerStatus.APPROVED:
        owner = user.pk
    elif user.role != Role.ADMIN or not user.is_staff:
        raise DomainError(403, "FORBIDDEN", "An approved owner or administrator is required.")
    if facility := values.get("facility"):
        scope = Facility.objects.filter(owner_id=owner) if owner else Facility.objects.all()
        get_object_or_404(scope, pk=facility)
    with transaction.atomic(), connection.cursor() as cursor:
        # PostgreSQL overestimates the number of generated hourly spans. Compiling
        # this short aggregate costs more than interpreting it on the pilot data.
        cursor.execute("SET LOCAL jit = off")
        cursor.execute(
            REPORT_SQL,
            {
                "start": day_bounds(values["start"])[0],
                "end": day_bounds(values["end"])[1],
                "now": timezone.now(),
                "owner": owner,
                "facility": facility,
            },
        )
        (raw,) = cursor.fetchone()
    data = json.loads(raw) if isinstance(raw, str) else raw
    data["period"] = {"start": values["start"], "end": values["end"], "timezone": "Asia/Almaty"}
    data["occupancy"] = utilization(data["heatmap"])
    b, m, c = (data[key] for key in ("bookings", "matches", "customers"))
    b["cancellation_rate"] = percent(b["cancelled"], b["total"])
    m["confirmation_rate"] = percent(m["confirmed"], m["confirmed"] + m["expired"])
    m["expiration_rate"] = percent(m["expired"], m["confirmed"] + m["expired"])
    c["repeat_rate"] = percent(c["repeat_customers"], c["unique_customers"])
    for item in data["facilities"]:
        item["occupancy_rate"] = percent(item["booked_minutes"], item["offered_minutes"])
    for entry in data["payments"]:
        entry["simulated_net"] = entry["simulated_volume"] - entry["simulated_refunds"]
    data["owner_earnings_estimate"] = b["completed_value"]
    data["platform_revenue"] = None
    return data


def csv_report(data):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="oyna-analytics.csv"'
    writer = csv.writer(response)
    writer.writerow(("section", "label", "metric", "value"))
    for section in ("period", "bookings", "matches", "customers"):
        for key, value in data[section].items():
            writer.writerow((section, "", key, value))
    for key in ("owner_earnings_estimate", "platform_revenue"):
        writer.writerow(("estimate", "", key, data[key]))
    for label, stats in data["occupancy"].items():
        for key, value in stats.items():
            writer.writerow(("occupancy", label, key, value))
    for section, key in (
        ("trends", "day"),
        ("payments", "source"),
        ("facilities", "name"),
        ("heatmap", "hour"),
    ):
        for item in data[section]:
            label = str(item[key])
            if label.lstrip(" ").startswith(("\t", "\r", "\n")) or label.lstrip().startswith(
                ("=", "+", "-", "@", "＝", "＋", "－", "＠")
            ):
                label = "'" + label
            if section == "heatmap":
                label = f"{item['weekday']}/{label}:00"
            for metric, value in item.items():
                if metric != key:
                    writer.writerow((section, label, metric, value))
    return response


class Analytics(AccountView):
    def get(self, request, export=False, admin=False):
        if request.user.role != (Role.ADMIN if admin else Role.OWNER):
            raise DomainError(403, "FORBIDDEN", "This workspace requires the corresponding account role.")
        data = report(request.user, parsed(RangeInput, request.query_params.dict()))
        if export:
            return csv_report(data)
        data["facility_count"] = len(data["facilities"])
        data["facilities"] = data["facilities"][:100]
        return Response(data)
