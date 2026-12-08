from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import OwnerStatus, Role, User
from apps.facilities.models import ClaimKind, Facility, IdempotencyRecord, Slot, SlotClaim, VerificationStatus
from apps.facilities.test_sprint_2 import client_for, date_at, fixture, interval, mutate

from .models import Booking

BOOKINGS = "/api/v1/bookings/"
VENUES = "/api/v1/facilities/"
OWNER = "/api/v1/owner/"


def venue_fixture(owner, city, sport, name="Booking pitch"):
    venue = Facility.objects.create(
        owner=owner,
        city=city,
        name=name,
        address="Test pitch · Almaty",
        hourly_price_kzt=9999,
        verification_status=VerificationStatus.APPROVED,
    )
    venue.sports.add(sport)
    return venue


def make_slot(venue, start=None, length=60, **fields):
    start = start or date_at()
    return Slot.objects.create(
        facility=venue,
        starts_at=start,
        ends_at=start + timedelta(minutes=length),
        **fields,
    )


def reserve(client, slot, *, key=None, **fields):
    return mutate(client, "post", BOOKINGS, {"slot_id": str(slot.pk), **fields}, key=key or str(uuid4()))


def cancellation(client, booking_id, *, key=None):
    return mutate(client, "post", f"{BOOKINGS}{booking_id}/cancel/", {}, key=key or str(uuid4()))


@contextmanager
def at(instant):
    # Exercise booking time rules without shifting the Django session expiry clock.
    with (
        patch("apps.bookings.services.business_now", return_value=instant),
        patch("apps.bookings.views.business_now", return_value=instant),
    ):
        yield


class PrivateBookingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.city, cls.sport = fixture()
        cls.venue = venue_fixture(cls.owner, cls.city, cls.sport)
        cls.player = User.objects.create_user("player@example.test", display_name="Fictional Player")
        cls.second = User.objects.create_user("other-player@example.test")
        cls.slot = make_slot(cls.venue)

    def setUp(self):
        self.player_client = client_for(self.player)
        self.second_client = client_for(self.second)
        self.owner_client = client_for(self.owner)

    def calendar(self, venue=None):
        venue = venue or self.venue
        response = self.client.get(f"{VENUES}{venue.pk}/availability/", {"date": date_at().date()})
        self.assertEqual(response.status_code, 200)
        return response.json()["slots"]

    def test_a12_reserve_snapshots_price_and_creates_one_private_claim(self):
        response = reserve(self.player_client, self.slot, expected_total_price_kzt=9999)
        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get()
        claim = SlotClaim.objects.get()
        self.assertEqual(booking.claim, claim)
        self.assertEqual(booking.player, self.player)
        self.assertEqual(claim.kind, ClaimKind.PRIVATE)
        self.assertEqual((claim.starts_at, claim.ends_at), (self.slot.starts_at, self.slot.ends_at))
        self.assertIsNone(claim.released_at)
        self.assertEqual(response.json()["facility"]["name"], self.venue.name)
        self.assertEqual(self.calendar()[0]["availability"], "BOOKED")
        self.assertNotIn(self.player.display_name, str(self.calendar()))
        Facility.objects.filter(pk=self.venue.pk).update(hourly_price_kzt=14999, name="Renamed")
        updated = self.player_client.get(f"{BOOKINGS}{booking.pk}/").json()
        self.assertEqual(updated["total_price_kzt"], 9999)
        self.assertEqual(updated["facility"]["name"], self.venue.name)

    def test_a13_past_withdrawn_outside_hours_or_hidden_slot_cannot_be_reserved(self):
        past = make_slot(self.venue, date_at(-1))
        withdrawn = make_slot(self.venue, date_at(hour=11), is_published=False)
        outside_hours = make_slot(self.venue, date_at(hour=8))
        for item, code in ((past, 400), (withdrawn, 409), (outside_hours, 400)):
            self.assertEqual(reserve(self.player_client, item).status_code, code)
        Facility.objects.filter(pk=self.venue.pk).update(is_active=False)
        self.assertEqual(reserve(self.player_client, self.slot).status_code, 404)
        self.assertFalse(Booking.objects.exists())
        self.assertFalse(SlotClaim.objects.exists())

    def test_a14_partial_owner_block_and_match_hold_reject_reservation(self):
        block = mutate(
            self.owner_client,
            "post",
            f"{OWNER}facilities/{self.venue.pk}/blocks/",
            interval(date_at(minute=30), 15),
            key="partial-block",
        )
        self.assertEqual(block.status_code, 201)
        response = reserve(self.player_client, self.slot)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "SLOT_CONFLICT"))
        another = make_slot(self.venue, date_at(hour=11))
        SlotClaim.objects.create(
            facility=self.venue,
            slot=another,
            kind=ClaimKind.MATCH_HOLD,
            starts_at=another.starts_at,
            ends_at=another.ends_at,
        )
        self.assertEqual(reserve(self.player_client, another).status_code, 409)
        self.assertEqual(SlotClaim.objects.count(), 2)
        self.assertFalse(Booking.objects.exists())

    def test_a18_a19_a20_booked_and_overlapping_intervals_rejected_adjacent_accepted(self):
        self.assertEqual(reserve(self.player_client, self.slot).status_code, 201)
        second = reserve(self.second_client, self.slot)
        self.assertEqual((second.status_code, second.json()["error"]["code"]), (409, "SLOT_CONFLICT"))
        adjacent = make_slot(self.venue, date_at(hour=11))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SlotClaim.objects.create(
                facility=self.venue,
                slot=adjacent,
                kind=ClaimKind.PRIVATE,
                starts_at=date_at(minute=30),
                ends_at=date_at(hour=11, minute=30),
            )
        self.assertEqual(reserve(self.second_client, adjacent).status_code, 201)
        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(SlotClaim.objects.filter(released_at__isnull=True).count(), 2)

    def test_a21_idempotent_create_replays_original_body_and_rejects_different_data(self):
        first = reserve(self.player_client, self.slot, key="booking-key", expected_total_price_kzt=9999)
        repeat = reserve(self.player_client, self.slot, key="booking-key", expected_total_price_kzt=9999)
        self.assertEqual(first.status_code, 201)
        self.assertEqual((repeat.status_code, repeat.json()), (201, first.json()))
        conflict = reserve(self.player_client, self.slot, key="booking-key", expected_total_price_kzt=8000)
        self.assertEqual(
            (conflict.status_code, conflict.json()["error"]["code"]), (409, "IDEMPOTENCY_CONFLICT")
        )
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(SlotClaim.objects.count(), 1)
        self.assertEqual(IdempotencyRecord.objects.count(), 1)

    def test_price_manipulation_rejected_and_override_uses_server_rounding(self):
        slot = make_slot(self.venue, date_at(hour=11), 30, price_override_kzt=11999)
        bad = reserve(self.player_client, slot, expected_total_price_kzt=1)
        self.assertEqual(bad.status_code, 409)
        self.assertEqual(bad.json()["error"]["code"], "PRICE_CHANGED")
        self.assertEqual(bad.json()["error"]["fields"]["total_price_kzt"], ["6000"])
        injected = reserve(self.player_client, slot, total_price_kzt=1, player_id=str(self.second.pk))
        self.assertEqual(injected.status_code, 400)
        self.assertFalse(Booking.objects.exists())
        self.assertFalse(SlotClaim.objects.exists())
        self.assertEqual(
            reserve(self.player_client, slot, expected_total_price_kzt=6000).json()["total_price_kzt"], 6000
        )

    def test_a15_a22_cancel_releases_slot_rebooking_preserves_history(self):
        original = reserve(self.player_client, self.slot).json()
        cancelled = cancellation(self.player_client, original["id"], key="cancel-key")
        replay = cancellation(self.player_client, original["id"], key="cancel-key")
        again = cancellation(self.player_client, original["id"])
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json(), replay.json())
        self.assertEqual(cancelled.json(), again.json())
        self.assertEqual(cancelled.json()["status"], "CANCELLED")
        self.assertEqual(self.calendar()[0]["availability"], "AVAILABLE")
        new = reserve(self.second_client, self.slot)
        self.assertEqual(new.status_code, 201)
        self.assertNotEqual(new.json()["id"], original["id"])
        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(SlotClaim.objects.filter(released_at__isnull=True).count(), 1)

    def test_a16_deadline_rejects_one_microsecond_late_and_accepts_exact_boundary(self):
        booking_id = reserve(self.player_client, self.slot).json()["id"]
        cutoff = self.slot.starts_at - timedelta(hours=2)
        with at(cutoff + timedelta(microseconds=1)):
            self.assertFalse(self.player_client.get(f"{BOOKINGS}{booking_id}/").json()["can_cancel"])
            denied = cancellation(self.player_client, booking_id)
            self.assertEqual(
                (denied.status_code, denied.json()["error"]["code"]), (409, "CANCELLATION_TOO_LATE")
            )
        self.assertIsNone(SlotClaim.objects.get().released_at)
        self.assertEqual(Booking.objects.get().status, "CONFIRMED")
        with at(cutoff):
            self.assertTrue(self.player_client.get(f"{BOOKINGS}{booking_id}/").json()["can_cancel"])
            self.assertEqual(cancellation(self.player_client, booking_id).status_code, 200)
        self.assertEqual(SlotClaim.objects.get().released_at, cutoff)

    def test_a17_a23_a24_a25_private_history_and_detail_ownership_and_periods(self):
        original = reserve(self.player_client, self.slot).json()
        mine = original["id"]
        other_slot = make_slot(self.venue, date_at(hour=11))
        theirs = reserve(self.second_client, other_slot).json()["id"]
        self.assertEqual(self.player_client.get(f"{BOOKINGS}{theirs}/").status_code, 404)
        self.assertEqual(cancellation(self.second_client, mine).status_code, 404)
        self.assertEqual([item["id"] for item in self.player_client.get(BOOKINGS).json()["results"]], [mine])
        self.assertEqual(cancellation(self.player_client, mine).status_code, 200)
        end = other_slot.ends_at
        with at(end):
            completed = self.second_client.get(BOOKINGS, {"period": "completed"}).json()["results"]
            self.assertEqual([item["id"] for item in completed], [theirs])
            self.assertFalse(completed[0]["can_cancel"])
            self.assertEqual(completed[0]["status"], "CONFIRMED")
            self.assertEqual(self.player_client.get(BOOKINGS, {"period": "cancelled"}).json()["count"], 1)
            self.assertEqual(self.player_client.get(BOOKINGS, {"period": "upcoming"}).json()["count"], 0)

    def test_owner_history_scoped_read_only_and_minimal_player_data(self):
        booking = reserve(self.player_client, self.slot).json()
        owner2 = User.objects.create_user(
            "outside@example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
        )
        venue2 = venue_fixture(owner2, self.city, self.sport, "Other pitch")
        reserve(self.second_client, make_slot(venue2))
        path = OWNER + "bookings/"
        listings = self.owner_client.get(path, {"date": date_at().date(), "period": "upcoming"}).json()[
            "results"
        ]
        self.assertEqual([item["id"] for item in listings], [booking["id"]])
        self.assertEqual(listings[0]["player_display_name"], self.player.display_name)
        self.assertNotIn(self.player.email, str(listings))
        self.assertFalse(listings[0]["can_cancel"])
        self.assertEqual(client_for(owner2).get(path, {"facility_id": self.venue.pk}).status_code, 404)
        self.assertEqual(self.player_client.get(path).status_code, 403)
        self.assertEqual(cancellation(self.owner_client, booking["id"]).status_code, 403)
        User.objects.filter(pk=self.owner.pk).update(owner_status=OwnerStatus.REJECTED)
        self.assertEqual(self.owner_client.get(path).status_code, 403)

    def test_roles_csrf_unknown_fields_and_missing_key(self):
        self.assertEqual(self.client.get(BOOKINGS).status_code, 401)
        self.assertEqual(reserve(self.owner_client, self.slot).status_code, 403)
        self.assertEqual(
            self.player_client.post(BOOKINGS, {"slot_id": str(self.slot.pk)}, format="json").status_code, 403
        )
        missing = mutate(self.player_client, "post", BOOKINGS, {"slot_id": str(self.slot.pk)})
        self.assertEqual(missing.json()["error"]["code"], "MISSING_IDEMPOTENCY_KEY")
        self.assertFalse(Booking.objects.exists())

    def test_failure_before_idempotency_commit_rolls_back_booking_and_claim_and_cancel(self):
        with patch("apps.bookings.services.remember", side_effect=RuntimeError("commit failure")):
            with self.assertRaisesRegex(RuntimeError, "commit failure"):
                reserve(self.player_client, self.slot, key="retry-me")
        self.assertFalse(Booking.objects.exists())
        self.assertFalse(SlotClaim.objects.exists())
        self.assertFalse(IdempotencyRecord.objects.exists())
        created = reserve(self.player_client, self.slot, key="retry-me")
        self.assertEqual(created.status_code, 201)
        with patch("apps.bookings.services.remember", side_effect=RuntimeError("commit failure")):
            with self.assertRaisesRegex(RuntimeError, "commit failure"):
                cancellation(self.player_client, created.json()["id"])
        self.assertEqual(Booking.objects.get().status, "CONFIRMED")
        self.assertIsNone(SlotClaim.objects.get().released_at)

    def test_owner_cannot_edit_slot_or_release_private_claim(self):
        reserve(self.player_client, self.slot)
        patch_result = mutate(
            self.owner_client, "patch", f"{OWNER}slots/{self.slot.pk}/", {"is_published": False}
        )
        self.assertEqual(patch_result.status_code, 409)
        release = mutate(self.owner_client, "delete", f"{OWNER}blocks/{SlotClaim.objects.get().pk}/")
        self.assertEqual(release.status_code, 404)


class BookingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.owner, city, sport = fixture()
        self.venue = venue_fixture(self.owner, city, sport)
        self.first = User.objects.create_user("first@example.test")
        self.second = User.objects.create_user("second@example.test")

    def parallel(self, actors, action):
        self.assertEqual(connection.vendor, "postgresql")
        ready = Barrier(2, timeout=10)

        def worker(index):
            close_old_connections()
            try:
                client = client_for(actors[index])
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    pid = cursor.fetchone()[0]
                ready.wait()
                response = action(client, index)
                return pid, response
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, range(2)))
        self.assertNotEqual(results[0][0], results[1][0])
        return [response for _, response in results]

    def test_a18_ten_independent_postgresql_same_slot_races(self):
        for trial in range(1, 11):
            with self.subTest(trial=trial):
                slot = make_slot(self.venue, date_at(trial))
                responses = self.parallel(
                    (self.first, self.second), lambda client, _index: reserve(client, slot)
                )
                statuses = sorted(item.status_code for item in responses)
                self.assertEqual(statuses, [201, 409])
                self.assertEqual(
                    next(item for item in responses if item.status_code == 409).json()["error"]["code"],
                    "SLOT_CONFLICT",
                )
                self.assertEqual(Booking.objects.filter(claim__slot=slot, status="CONFIRMED").count(), 1)
                self.assertEqual(SlotClaim.objects.filter(slot=slot, released_at__isnull=True).count(), 1)
                print(
                    f"A18 trial {trial:02d}: {statuses}; one booking and one active claim; distinct PostgreSQL connections"
                )

    def test_owner_block_and_reservation_race_no_orphan_records(self):
        slot = make_slot(self.venue)
        endpoint = f"{OWNER}facilities/{self.venue.pk}/blocks/"

        def action(client, index):
            if index == 0:
                return reserve(client, slot)
            return mutate(client, "post", endpoint, interval(date_at()), key="owner-race")

        responses = self.parallel((self.first, self.owner), action)
        self.assertCountEqual([item.status_code for item in responses], [201, 409])
        self.assertEqual(SlotClaim.objects.filter(released_at__isnull=True).count(), 1)
        booking_won = responses[0].status_code == 201
        self.assertEqual(Booking.objects.count(), int(booking_won))
        self.assertEqual(
            SlotClaim.objects.get().kind, ClaimKind.PRIVATE if booking_won else ClaimKind.OWNER_BLOCK
        )

    def test_same_player_concurrent_retry_replays_one_booking_across_connections(self):
        slot = make_slot(self.venue)
        first, second = self.parallel(
            (self.first, self.first), lambda client, _index: reserve(client, slot, key="same-retry")
        )
        self.assertEqual((first.status_code, second.status_code), (201, 201))
        self.assertEqual(first.json(), second.json())
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(SlotClaim.objects.count(), 1)
