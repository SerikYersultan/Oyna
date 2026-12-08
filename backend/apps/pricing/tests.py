from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import OwnerStatus, Role, User
from apps.bookings.models import Booking
from apps.bookings.tests import make_slot, reserve, venue_fixture
from apps.facilities.models import SlotClaim
from apps.facilities.schedule import iso_utc
from apps.facilities.test_sprint_2 import client_for, date_at, fixture, mutate
from apps.matches.models import OpenMatch
from apps.matches.tests import publish

from .models import RateRule


def rule(day, **changes):
    return {
        "label": "Peak",
        "weekday": day.weekday(),
        "start_minute": 600,
        "end_minute": 720,
        "hourly_price_kzt": 14501,
        "priority": 10,
        "enabled": True,
        "effective_from": None,
        "effective_through": None,
        **changes,
    }


class PricingTests(APITestCase):
    def setUp(self):
        self.owner, city, sport = fixture()
        self.venue = venue_fixture(self.owner, city, sport)
        self.owner_client = client_for(self.owner)
        self.player = client_for(User.objects.create_user("tariff-player@example.test"))
        self.other_owner = client_for(
            User.objects.create_user(
                "other-owner@example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
            )
        )
        self.start = date_at()
        self.path = f"/api/v1/owner/facilities/{self.venue.pk}/pricing/"
        self.rules = self.path + "rules/"

    def add(self, **changes):
        return mutate(self.owner_client, "post", self.rules, rule(self.start, **changes))

    def preview(self, instant):
        response = self.owner_client.get(self.path + "preview/", {"starts_at": iso_utc(instant)})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_a55_owner_boundary_csrf_and_input_validation(self):
        self.assertEqual(self.other_owner.get(self.path).status_code, 404)
        self.assertEqual(mutate(self.other_owner, "post", self.rules, rule(self.start)).status_code, 404)
        self.assertEqual(self.player.get(self.path).status_code, 403)
        self.assertEqual(self.owner_client.post(self.rules, rule(self.start), format="json").status_code, 403)
        for fields in (
            {"hourly_price_kzt": 0},
            {"weekday": 7},
            {"end_minute": 599},
            {"end_minute": 1441},
            {"effective_from": "2030-01-02", "effective_through": "2030-01-01"},
        ):
            self.assertEqual(self.add(**fields).status_code, 400)
        row = self.add().json()
        self.assertEqual(
            mutate(self.other_owner, "put", f"{self.rules}{row['id']}/", rule(self.start)).status_code, 404
        )
        self.assertEqual(
            mutate(self.other_owner, "patch", self.path, {"hourly_price_kzt": 1}).status_code, 404
        )
        self.assertEqual(
            self.other_owner.get(self.path + "preview/", {"starts_at": iso_utc(self.start)}).status_code, 404
        )

    def test_a56_precedence_date_boundaries_half_open_windows_and_disabled_rules(self):
        from datetime import timedelta

        day = self.start.date().isoformat()
        self.assertEqual(
            self.add(start_minute=540, end_minute=1320, hourly_price_kzt=7000, priority=0).status_code, 201
        )
        peak = self.add(effective_from=day, effective_through=day)
        self.assertEqual(peak.status_code, 201, peak.content)
        self.assertEqual(self.preview(self.start - timedelta(minutes=1))["hourly_price_kzt"], 7000)
        self.assertEqual(self.preview(self.start)["hourly_price_kzt"], 14501)
        self.assertEqual(self.preview(self.start + timedelta(hours=2))["hourly_price_kzt"], 7000)
        self.assertEqual(self.preview(self.start - timedelta(days=7))["hourly_price_kzt"], 7000)
        self.assertEqual(self.preview(self.start + timedelta(days=7))["hourly_price_kzt"], 7000)
        self.assertEqual(self.preview(self.start + timedelta(days=1))["hourly_price_kzt"], 9999)
        saturday = self.start + timedelta(days=(5 - self.start.weekday()) % 7)
        self.assertEqual(self.add(weekday=5, hourly_price_kzt=7001, priority=5).status_code, 201)
        self.assertIsNotNone(self.preview(saturday)["rule"])
        disabled = mutate(
            self.owner_client,
            "put",
            self.rules + peak.json()["id"] + "/",
            rule(self.start, enabled=False, effective_from=day, effective_through=day),
        )
        self.assertEqual(disabled.status_code, 200)
        self.assertEqual(
            self.preview(self.start)["hourly_price_kzt"], 7001 if self.start.weekday() == 5 else 7000
        )

    def test_a57_exclusion_constraint_applies_to_enabled_ties(self):
        self.assertEqual(self.add().status_code, 201)
        conflict = self.add(start_minute=660, end_minute=780)
        self.assertEqual((conflict.status_code, conflict.json()["error"]["code"]), (409, "RATE_OVERLAP"))
        self.assertEqual(self.add(start_minute=720, end_minute=780).status_code, 201)
        self.assertEqual(self.add(enabled=False).status_code, 201)
        data = rule(self.start)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RateRule.objects.create(facility=self.venue, **data)
        self.assertEqual(RateRule.objects.count(), 3)

    def test_a58_stale_quote_rounding_override_and_snapshots(self):
        slot = make_slot(self.venue, self.start, length=30)
        match_slot = make_slot(self.venue, date_at(hour=13))
        override = make_slot(self.venue, date_at(hour=11), length=30, price_override_kzt=9997)
        match = publish(self.owner_client, match_slot, total_price_kzt=12000)
        self.assertEqual(match.status_code, 201, match.content)
        self.assertEqual(self.add().status_code, 201)
        availability_path = f"/api/v1/facilities/{self.venue.pk}/availability/"
        calendar = self.client.get(availability_path, {"date": self.start.date().isoformat()}).json()
        prices = {row["id"]: row["total_price_kzt"] for row in calendar["slots"]}
        self.assertEqual(prices[str(override.pk)], 4999)
        preview = self.preview(override.starts_at)
        self.assertEqual((preview["source"], preview["total_price_kzt"]), ("SLOT_OVERRIDE", 4999))
        self.assertEqual(prices[str(slot.pk)], 7251)
        stale = reserve(self.player, slot, expected_total_price_kzt=5000)
        self.assertEqual((stale.status_code, stale.json()["error"]["code"]), (409, "PRICE_CHANGED"))
        self.assertEqual(stale.json()["error"]["fields"]["total_price_kzt"], ["7251"])
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(reserve(self.player, slot, expected_total_price_kzt=7251).status_code, 201)
        self.assertEqual(
            mutate(self.owner_client, "patch", self.path, {"hourly_price_kzt": 18000}).status_code, 200
        )
        self.assertEqual(
            (Booking.objects.get().total_price_kzt, OpenMatch.objects.get().total_price_kzt), (7251, 12000)
        )
        self.venue.refresh_from_db()
        self.assertEqual(self.venue.verification_status, "APPROVED")


class PriceRace(TransactionTestCase):
    def test_a59_booking_and_base_rate_change_serialize(self):
        self.assertEqual(connection.vendor, "postgresql")
        owner, city, sport = fixture()
        venue = venue_fixture(owner, city, sport)
        player = User.objects.create_user("pricing-race@example.test")
        slot = make_slot(venue)
        route = f"/api/v1/owner/facilities/{venue.pk}/pricing/"
        barrier = Barrier(2, timeout=10)

        def run(action):
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    (pid,) = cursor.fetchone()
                barrier.wait()
                return pid, action()
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as workers:
            pricing = workers.submit(
                run, lambda: mutate(client_for(owner), "patch", route, {"hourly_price_kzt": 17001})
            )
            booking = workers.submit(
                run, lambda: reserve(client_for(player), slot, expected_total_price_kzt=9999)
            )
            tariff_pid, tariff_response = pricing.result(timeout=20)
            reserve_pid, reservation = booking.result(timeout=20)
        self.assertNotEqual(tariff_pid, reserve_pid)
        self.assertEqual(tariff_response.status_code, 200)
        self.assertIn(reservation.status_code, (201, 409))
        venue.refresh_from_db()
        self.assertEqual(venue.hourly_price_kzt, 17001)
        if reservation.status_code == 201:
            self.assertEqual(Booking.objects.get().total_price_kzt, 9999)
            self.assertEqual(SlotClaim.objects.filter(released_at__isnull=True).count(), 1)
        else:
            self.assertEqual(reservation.json()["error"]["code"], "PRICE_CHANGED")
            self.assertFalse(Booking.objects.exists())
            self.assertFalse(SlotClaim.objects.exists())
        print(
            f"Pricing race: PATCH {tariff_response.status_code}, reservation {reservation.status_code}; distinct PostgreSQL connections"
        )
