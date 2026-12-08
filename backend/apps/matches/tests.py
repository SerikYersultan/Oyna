from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from os import environ
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import OwnerStatus, Role, User
from apps.bookings.models import Booking
from apps.bookings.tests import BOOKINGS, make_slot, reserve, venue_fixture
from apps.facilities.models import ClaimKind, SlotClaim
from apps.facilities.schedule import iso_utc
from apps.facilities.test_sprint_2 import client_for, date_at, fixture, interval, mutate

from .models import EventType, MatchStatus, MockPayment, OpenMatch, Participation, PaymentEvent
from .services import expire_match, settle_match

MATCHES = "/api/v1/matches/"
OWNER_MATCHES = "/api/v1/owner/matches/"
PAYMENTS = "/api/v1/payments/"
PARTICIPATIONS = "/api/v1/me/participations/"


def publication(slot, **changes):
    return {
        "slot_id": str(slot.pk),
        "cutoff_at": iso_utc(slot.starts_at - timedelta(minutes=30)),
        "total_price_kzt": 10000,
        **changes,
    }


def publish(client, slot, *, key=None, **changes):
    return mutate(client, "post", OWNER_MATCHES, publication(slot, **changes), key=key or str(uuid4()))


def match_action(client, match, action="join", key=None):
    return mutate(client, "post", f"{MATCHES}{match.pk}/{action}/", {}, key=key or str(uuid4()))


def pay(client, payment, outcome="SUCCESS", *, event=None, key=None, **changes):
    return mutate(
        client,
        "post",
        f"{PAYMENTS}{payment}/simulate/",
        {
            "outcome": outcome,
            "event_key": event or str(uuid4()),
            **changes,
        },
        key=key or str(uuid4()),
    )


class MatchFixtures:
    def populate(self):
        self.owner, self.city, self.sport = fixture()
        self.venue = venue_fixture(self.owner, self.city, self.sport, "Fictional match venue")
        self.slot = make_slot(self.venue)
        self.players = [User.objects.create_user(f"player{index}@example.test") for index in range(11)]
        self.clients = [client_for(player) for player in self.players]
        self.owner_client = client_for(self.owner)

    def match(self):
        result = publish(self.owner_client, self.slot)
        self.assertEqual(result.status_code, 201, result.content)
        return OpenMatch.objects.get(pk=result.json()["id"])

    def join(self, match, index=0):
        response = match_action(self.clients[index], match)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["payment_id"]

    def fill(self, match, count):
        for index in range(count):
            response = pay(self.clients[index], self.join(match, index))
            self.assertEqual(response.status_code, 200, response.content)

    def integrity(self, match):
        match.refresh_from_db()
        active = match.participations.filter(released_at__isnull=True)
        self.assertLessEqual(active.count(), 10)
        self.assertEqual(active.count(), active.values("seat").distinct().count())
        self.assertEqual(active.count(), active.values("player_id").distinct().count())
        claims = SlotClaim.objects.filter(facility=self.venue, released_at__isnull=True)
        for claim in claims:
            self.assertFalse(
                claims.exclude(pk=claim.pk)
                .filter(starts_at__lt=claim.ends_at, ends_at__gt=claim.starts_at)
                .exists()
            )
        self.assertEqual(
            Booking.objects.filter(match=match).count(), int(match.status == MatchStatus.CONFIRMED)
        )
        refunds = PaymentEvent.objects.filter(
            payment__participation__match=match, event_type=EventType.REFUND
        )
        self.assertEqual(refunds.count(), refunds.values("payment_id").distinct().count())


@override_settings(MOCK_PAYMENTS=True)
class MatchAcceptance(MatchFixtures, APITestCase):
    def setUp(self):
        self.populate()

    @override_settings(DEV_MODE=True, DEV_SEED=True)
    def test_release_demo_can_seed_open_matches_after_completed_demonstration(self):
        owner = User.objects.create_user(
            "owner@demo.example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
        )
        demo = venue_fixture(owner, self.city, self.sport, "Arena 01")
        demo.is_sample = True
        demo.save(update_fields=["is_sample"])
        with patch.dict(environ, {"OYNA_DEMO_PASSWORD": "Local-only-fixture-88623"}):
            call_command("demo_matches", "--run", stdout=StringIO())
            call_command("demo_matches", stdout=StringIO())
        history = OpenMatch.objects.filter(claim__facility=demo)
        self.assertEqual(history.count(), 4)
        self.assertEqual(history.filter(status=MatchStatus.OPEN).count(), 2)
        self.assertEqual(history.values("claim__slot").distinct().count(), 4)

    def test_a29_publication_holds_empty_match_and_replays_same_key(self):
        result = publish(self.owner_client, self.slot, key="publish")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(publish(self.owner_client, self.slot, key="publish").json(), result.json())
        conflict = publish(self.owner_client, self.slot, key="publish", total_price_kzt=12000)
        self.assertEqual(conflict.json()["error"]["code"], "IDEMPOTENCY_CONFLICT")
        match = OpenMatch.objects.get()
        self.assertEqual(match.claim.kind, ClaimKind.MATCH_HOLD)
        self.assertEqual((result.json()["held_count"], result.json()["price_per_player_kzt"]), (0, 1000))
        blocked = reserve(self.clients[0], self.slot)
        self.assertEqual(blocked.json()["error"]["code"], "SLOT_CONFLICT")
        public = self.client.get(
            MATCHES, {"city": "almaty", "date": date_at().date(), "facility_id": self.venue.pk}
        )
        self.assertEqual(public.json()["count"], 1)
        self.assertNotIn(self.owner.email, public.content.decode())
        self.integrity(match)

    def test_a30_private_owner_block_and_match_conflicts(self):
        self.assertEqual(reserve(self.clients[0], self.slot).status_code, 201)
        self.assertEqual(publish(self.owner_client, self.slot).json()["error"]["code"], "SLOT_CONFLICT")
        blocked = make_slot(self.venue, date_at(hour=11))
        result = mutate(
            self.owner_client,
            "post",
            f"/api/v1/owner/facilities/{self.venue.pk}/blocks/",
            interval(date_at(hour=11)),
            key="block",
        )
        self.assertEqual(result.status_code, 201)
        self.assertEqual(publish(self.owner_client, blocked).status_code, 409)
        self.assertFalse(OpenMatch.objects.exists())
        good = make_slot(self.venue, date_at(hour=13))
        match = OpenMatch.objects.get(pk=publish(self.owner_client, good).json()["id"])
        self.assertEqual(publish(self.owner_client, good).status_code, 409)
        self.integrity(match)

    def test_a31_invalid_cutoff_duration_and_price(self):
        for cutoff in (self.slot.starts_at, self.slot.ends_at, date_at(-1)):
            response = publish(self.owner_client, self.slot, cutoff_at=iso_utc(cutoff))
            self.assertEqual(
                (response.status_code, response.json()["error"]["code"]), (400, "INVALID_CUTOFF")
            )
        self.assertEqual(
            publish(self.owner_client, self.slot, total_price_kzt=10001).json()["error"]["code"],
            "INVALID_PRICE",
        )
        self.assertEqual(
            publish(self.owner_client, make_slot(self.venue, date_at(hour=12), 30)).status_code, 400
        )
        self.assertFalse(OpenMatch.objects.exists())
        self.assertFalse(SlotClaim.objects.exists())

    def test_a32_a33_one_intent_per_active_join_and_capacity_counts(self):
        match = self.match()
        for index in range(8):
            self.join(match, index)
        result = match_action(self.clients[8], match, key="join")
        self.assertEqual(result.status_code, 201)
        duplicate = match_action(self.clients[8], match)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.json(), result.json())
        self.assertEqual(match_action(self.clients[8], match, key="join").status_code, 201)
        self.assertEqual((result.json()["held_count"], MockPayment.objects.count()), (9, 9))
        self.integrity(match)

    def test_a35_closed_and_post_cutoff_joins_and_reads_do_not_expire(self):
        match = self.match()
        with patch("apps.matches.services.business_now", return_value=match.cutoff_at):
            self.assertEqual(match_action(self.clients[0], match).json()["error"]["code"], "MATCH_CLOSED")
        with patch("apps.matches.views.now", return_value=match.cutoff_at):
            self.assertEqual(self.client.get(f"{MATCHES}{match.pk}/").status_code, 404)
        match.refresh_from_db()
        self.assertEqual(match.status, MatchStatus.OPEN)
        self.assertTrue(expire_match(match.pk, at=match.cutoff_at))
        self.assertEqual(match_action(self.clients[0], match).status_code, 409)
        self.integrity(match)

    def test_a36_failed_payment_releases_and_same_player_can_rejoin(self):
        match = self.match()
        first = self.join(match)
        failed = pay(self.clients[0], first, "FAILED")
        self.assertEqual((failed.json()["payment_status"], failed.json()["held_count"]), ("FAILED", 0))
        self.assertNotEqual(self.join(match), first)
        self.assertEqual(match.participations.count(), 2)
        self.integrity(match)

    def test_a37_paid_withdrawal_refunds_once_and_preserves_history(self):
        match = self.match()
        payment = self.join(match)
        self.assertEqual(pay(self.clients[0], payment).status_code, 200)
        left = match_action(self.clients[0], match, "leave", key="leave")
        self.assertEqual(left.json()["payment_status"], "REFUNDED")
        self.assertEqual(match_action(self.clients[0], match, "leave", key="leave").json(), left.json())
        self.assertEqual(match_action(self.clients[0], match, "leave").status_code, 200)
        self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 1)
        self.assertEqual(self.clients[0].get(PARTICIPATIONS, {"status": "RELEASED"}).json()["count"], 1)
        self.integrity(match)

    def test_a38_a39_a43_tenth_payment_settles_same_hold_for_all_players(self):
        match = self.match()
        claim_id = match.claim_id
        self.fill(match, 9)
        match.refresh_from_db()
        self.assertEqual(match.status, MatchStatus.OPEN)
        self.assertFalse(Booking.objects.exists())
        final = pay(self.clients[9], self.join(match, 9), event="final")
        self.assertEqual(final.json()["match_status"], "CONFIRMED")
        booking = Booking.objects.get(match=match)
        self.assertEqual(booking.claim_id, claim_id)
        self.assertIsNone(booking.claim.released_at)
        self.assertEqual(booking.claim.kind, ClaimKind.MATCH_BOOKING)
        self.assertEqual(settle_match(match.pk).pk, booking.pk)
        for client in self.clients[:10]:
            self.assertEqual(client.get(BOOKINGS).json()["count"], 1)
            detail = client.get(f"{BOOKINGS}{booking.pk}/").json()
            self.assertEqual((detail["type"], detail["can_cancel"]), ("GROUP", False))
            self.assertEqual(
                mutate(client, "post", f"{BOOKINGS}{booking.pk}/cancel/", {}, key="no").status_code, 409
            )
        self.assertEqual(self.clients[10].get(f"{BOOKINGS}{booking.pk}/").status_code, 404)
        self.assertEqual(match_action(self.clients[10], match).status_code, 409)
        self.integrity(match)

    def test_a40_expire_eight_refund_late_success_and_rebook(self):
        match = self.match()
        self.fill(match, 8)
        pending = self.join(match, 8)
        with (
            patch("apps.matches.management.commands.expire_matches.now", return_value=match.cutoff_at),
            patch(
                "apps.matches.services.business_now",
                return_value=match.cutoff_at,
            ),
        ):
            output = StringIO()
            call_command("expire_matches", stdout=output)
            call_command("expire_matches", stdout=output)
        self.assertIn("Expired 1 match(es).\nExpired 0 match(es).", output.getvalue())
        self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 8)
        self.assertEqual(MockPayment.objects.get(pk=pending).failure_reason, "EXPIRED")
        late = pay(self.clients[8], pending, event="late")
        self.assertEqual(
            (late.json()["payment_status"], late.json()["match_status"]), ("REFUNDED", "EXPIRED")
        )
        self.assertEqual(pay(self.clients[8], pending, event="late").json()["payment_status"], "REFUNDED")
        self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 9)
        self.assertEqual(reserve(self.clients[9], self.slot).status_code, 201)
        self.integrity(match)

    def test_a41_event_and_request_receipts_do_not_duplicate_or_accept_inconsistent_keys(self):
        match = self.match()
        payment = self.join(match)
        first = pay(self.clients[0], payment, event="replay", key="same")
        self.assertEqual(pay(self.clients[0], payment, event="replay", key="same").json(), first.json())
        self.assertEqual(pay(self.clients[0], payment, event="replay").status_code, 200)
        self.assertEqual(
            pay(self.clients[0], payment, "FAILED", event="replay").json()["error"]["code"],
            "IDEMPOTENCY_CONFLICT",
        )
        self.assertEqual(
            pay(self.clients[0], payment, event="other", key="same").json()["error"]["code"],
            "IDEMPOTENCY_CONFLICT",
        )
        other = self.join(match, 1)
        self.assertEqual(pay(self.clients[1], other, event="replay").status_code, 409)
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.integrity(match)

    def test_a42_invalid_hold_sets_review_flag_then_refunds(self):
        match = self.match()
        self.fill(match, 9)
        last = self.join(match, 9)
        SlotClaim.objects.filter(pk=match.claim_id).update(released_at=match.cutoff_at - timedelta(seconds=1))
        self.assertEqual(pay(self.clients[9], last).json()["match_status"], "OPEN")
        match.refresh_from_db()
        self.assertTrue(match.needs_review)
        self.assertFalse(Booking.objects.filter(match=match).exists())
        self.assertTrue(expire_match(match.pk, at=match.cutoff_at))
        self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 10)
        self.integrity(match)

    def test_authorization_csrf_price_tampering_mock_toggle_and_private_payment(self):
        foreign_owner = User.objects.create_user(
            "other-owner@example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
        )
        self.assertEqual(publish(client_for(foreign_owner), self.slot).status_code, 404)
        self.assertEqual(publish(self.clients[0], self.slot).status_code, 403)
        self.assertEqual(
            self.owner_client.post(OWNER_MATCHES, publication(self.slot), format="json").status_code, 403
        )
        match = self.match()
        self.assertEqual(self.client.get(f"{MATCHES}{match.pk}/").status_code, 200)
        self.assertEqual(match_action(self.owner_client, match).status_code, 403)
        payment = self.join(match)
        self.assertEqual(self.clients[1].get(f"{PAYMENTS}{payment}/").status_code, 404)
        self.assertEqual(pay(self.clients[1], payment).status_code, 404)
        csrf_denial = self.clients[0].post(
            f"{PAYMENTS}{payment}/simulate/",
            {"outcome": "SUCCESS", "event_key": "no-csrf"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="no-csrf",
        )
        self.assertEqual(csrf_denial.json()["error"]["code"], "CSRF_FAILED")
        self.assertEqual(pay(self.clients[0], payment, amount_kzt=1).status_code, 400)
        with override_settings(MOCK_PAYMENTS=False):
            self.assertEqual(pay(self.clients[0], payment).json()["error"]["code"], "MOCK_DISABLED")
        self.assertFalse(PaymentEvent.objects.exists())
        self.assertEqual(self.client.get(PARTICIPATIONS).status_code, 401)
        self.integrity(match)

    def test_database_rejects_eleventh_active_seat_and_second_active_join(self):
        match = self.match()
        for index in range(10):
            self.join(match, index)
        for seat, player in ((11, self.players[10]), (10, self.players[10]), (1, self.players[0])):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Participation.objects.create(match=match, player=player, seat=seat)
        self.integrity(match)


@override_settings(MOCK_PAYMENTS=True)
class MatchRaces(MatchFixtures, TransactionTestCase):
    def setUp(self):
        self.populate()

    def race(self, name, actions):
        self.assertEqual(connection.vendor, "postgresql")
        barrier = Barrier(2, timeout=10)

        def worker(action):
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    pid = cursor.fetchone()[0]
                barrier.wait()
                result = action()
                return pid, result
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as workers:
            left, right = list(workers.map(worker, actions))
        self.assertNotEqual(left[0], right[0])
        results = [left[1], right[1]]
        print(
            f"Match race {name}: {[getattr(result, 'status_code', result) for result in results]}; distinct PostgreSQL connections"
        )
        return results

    def statuses(self, responses, expected):
        self.assertCountEqual([item.status_code for item in responses], expected)

    def test_private_vs_match_publication(self):
        results = self.race(
            "private vs publication",
            [
                lambda: reserve(client_for(self.players[0]), self.slot),
                lambda: publish(client_for(self.owner), self.slot),
            ],
        )
        self.statuses(results, [201, 409])
        self.assertEqual(SlotClaim.objects.count(), 1)
        self.assertEqual(Booking.objects.count() + OpenMatch.objects.count(), 1)
        if match := OpenMatch.objects.first():
            self.integrity(match)

    def test_two_owner_requests_conflicting_publication(self):
        results = self.race("duplicate publication", [lambda: publish(client_for(self.owner), self.slot)] * 2)
        self.statuses(results, [201, 409])
        self.assertEqual(SlotClaim.objects.count(), 1)
        self.integrity(OpenMatch.objects.get())

    def test_distinct_owners_cannot_publish_same_foreign_slot(self):
        other = User.objects.create_user(
            "foreign-owner@example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
        )
        results = self.race(
            "distinct owners",
            [
                lambda: publish(client_for(self.owner), self.slot),
                lambda: publish(client_for(other), self.slot),
            ],
        )
        self.statuses(results, [201, 404])
        self.assertEqual(SlotClaim.objects.count(), 1)
        self.integrity(OpenMatch.objects.get())

    def test_a34_two_players_final_place(self):
        match = self.match()
        for index in range(9):
            self.join(match, index)
        results = self.race(
            "final place",
            [
                lambda: match_action(client_for(self.players[9]), match),
                lambda: match_action(client_for(self.players[10]), match),
            ],
        )
        self.statuses(results, [201, 409])
        self.assertEqual(
            next(r for r in results if r.status_code == 409).json()["error"]["code"], "CAPACITY_FULL"
        )
        self.assertEqual(MockPayment.objects.count(), 10)
        self.integrity(match)

    def test_same_player_simultaneous_joins(self):
        match = self.match()
        results = self.race("duplicate join", [lambda: match_action(client_for(self.players[0]), match)] * 2)
        self.statuses(results, [201, 200])
        self.assertEqual(results[0].json(), results[1].json())
        self.assertEqual(MockPayment.objects.count(), 1)
        self.integrity(match)

    def test_concurrent_payment_retry(self):
        match = self.match()
        payment = self.join(match)
        results = self.race(
            "payment retry",
            [
                lambda: pay(client_for(self.players[0]), payment, event="shared-event", key="shared-request"),
            ]
            * 2,
        )
        self.statuses(results, [200, 200])
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.integrity(match)

    def test_final_payment_vs_expiry(self):
        match = self.match()
        self.fill(match, 9)
        final = self.join(match, 9)
        with patch(
            "apps.matches.services.business_now", return_value=match.cutoff_at - timedelta(microseconds=1)
        ):
            outcomes = self.race(
                "final payment vs expiry",
                [
                    lambda: pay(client_for(self.players[9]), final),
                    lambda: expire_match(match.pk, at=match.cutoff_at),
                ],
            )
        self.assertEqual(outcomes[0].status_code, 200)
        self.integrity(match)
        if match.status == MatchStatus.EXPIRED:
            self.assertFalse(SlotClaim.objects.filter(released_at__isnull=True).exists())
            self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 10)
        else:
            self.assertEqual(match.status, MatchStatus.CONFIRMED)
            self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 0)

    def test_withdrawal_vs_mock_success(self):
        match = self.match()
        payment = self.join(match)
        results = self.race(
            "withdrawal vs success",
            [
                lambda: match_action(client_for(self.players[0]), match, "leave"),
                lambda: pay(client_for(self.players[0]), payment),
            ],
        )
        self.statuses(results, [200, 200])
        self.assertEqual(MockPayment.objects.get().status, "REFUNDED")
        self.assertEqual(Participation.objects.get().status, "RELEASED")
        self.assertEqual(PaymentEvent.objects.filter(event_type="REFUND").count(), 1)
        self.integrity(match)

    def test_simultaneous_settlement_replays_confirmed_booking(self):
        match = self.match()
        self.fill(match, 10)
        booking = str(match.booking.pk)
        results = self.race("settlement replay", [lambda: str(settle_match(match.pk).pk)] * 2)
        self.assertEqual(results, [booking, booking])
        self.assertEqual(PaymentEvent.objects.count(), 10)
        self.integrity(match)

    def test_same_global_event_key_different_actors_cannot_double_apply(self):
        match = self.match()
        first, second = self.join(match), self.join(match, 1)
        results = self.race(
            "same event key different payments",
            [
                lambda: pay(client_for(self.players[0]), first, event="global"),
                lambda: pay(client_for(self.players[1]), second, event="global"),
            ],
        )
        self.statuses(results, [200, 409])
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.integrity(match)
