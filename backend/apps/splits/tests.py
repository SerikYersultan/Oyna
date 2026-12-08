from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.tests import BOOKINGS, cancellation, make_slot, reserve, venue_fixture
from apps.community.models import Profile
from apps.facilities.models import SlotClaim
from apps.facilities.test_sprint_2 import client_for, fixture, mutate

from .models import EventKind, PaymentState, SplitEvent, SplitGroup, SplitPayment

SPLITS = "/api/v1/splits/"


class Fixtures:
    def setUp(self):
        owner, city, sport = fixture()
        self.owner = client_for(owner)
        self.venue = venue_fixture(owner, city, sport)
        self.venue.hourly_price_kzt = 10001
        self.venue.save(update_fields=["hourly_price_kzt"])
        self.slot = make_slot(self.venue)
        self.organizer, self.invitee, self.wing, self.stranger = [
            User.objects.create_user(f"split-{index}@example.test") for index in range(4)
        ]
        for player in (self.invitee, self.wing):
            Profile.objects.create(player=player, display_name=f"Participant {player.pk}", is_public=True)
        self.organizer_client = client_for(self.organizer)
        self.invited_client = client_for(self.invitee)
        self.stranger_client = client_for(self.stranger)
        response = reserve(self.organizer_client, self.slot, expected_total_price_kzt=10001)
        self.assertEqual(response.status_code, 201, response.content)
        self.id = response.json()["id"]
        self.endpoint = f"{BOOKINGS}{self.id}/split/"

    def configuration(self, **changes):
        return {"mode": "EQUAL", "invitees": [str(self.wing.pk), str(self.invitee.pk)], **changes}

    def create_group(self, *, client=None, key=None, **changes):
        return mutate(
            client or self.organizer_client,
            "post",
            self.endpoint,
            self.configuration(**changes),
            key=key or str(uuid4()),
        )

    def group(self):
        response = self.create_group()
        self.assertEqual(response.status_code, 201, response.content)
        return SplitGroup.objects.get(pk=response.json()["id"])

    def action(self, actor, share, action="success", *, key=None, attempt=1, **changes):
        invitation = action in ("accept", "decline")
        segment = "decision" if invitation else "simulate"
        data = {"action": action} if invitation else {"action": action, "attempt": attempt, **changes}
        return mutate(actor, "post", f"{SPLITS}shares/{share.pk}/{segment}/", data, key=key or str(uuid4()))

    def integrity(self, group):
        booking = Booking.objects.get(pk=self.id)
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(SlotClaim.objects.count(), 1)
        self.assertEqual(group.booking_id, booking.pk)
        self.assertEqual(sum(group.shares.values_list("amount_kzt", flat=True)), booking.total_price_kzt)
        self.assertEqual(SplitPayment.objects.count(), group.shares.count())
        self.assertEqual(
            SplitEvent.objects.filter(kind=EventKind.SUCCESS).count(),
            SplitEvent.objects.filter(kind=EventKind.SUCCESS).values("payment_id").distinct().count(),
        )
        self.assertEqual(
            SplitEvent.objects.filter(kind=EventKind.REFUND).count(),
            SplitEvent.objects.filter(kind=EventKind.REFUND).values("payment_id").distinct().count(),
        )
        self.assertEqual(booking.claim.released_at is not None, booking.status == "CANCELLED")


@override_settings(MOCK_PAYMENTS=True)
class SplitTests(Fixtures, APITestCase):
    def test_a50_equal_remainder_exact_balance_and_idempotent_creation(self):
        response = self.create_group(key="group")
        retry = self.create_group(key="group")
        self.assertEqual((response.status_code, retry.status_code), (201, 201))
        self.assertEqual(response.json(), retry.json())
        self.assertEqual(
            self.create_group(key="group", invitees=[str(self.invitee.pk)]).json()["error"]["code"],
            "IDEMPOTENCY_CONFLICT",
        )
        self.assertEqual(self.create_group().json()["error"]["code"], "SPLIT_EXISTS")
        group = SplitGroup.objects.get()
        rows = list(group.shares.all())
        self.assertEqual(
            [row.player_id for row in rows], [self.organizer.pk, *sorted([self.invitee.pk, self.wing.pk])]
        )
        self.assertEqual([row.amount_kzt for row in rows], [3334, 3334, 3333])
        self.assertEqual(
            self.organizer_client.get(self.endpoint).json()["group"]["amounts"]["OUTSTANDING"], 10001
        )
        self.integrity(group)

    def test_a50_custom_amounts_and_constraints_reject_bad_allocations(self):
        valid = [
            {"player_id": str(user.pk), "amount_kzt": amount}
            for user, amount in zip(
                (self.organizer, self.invitee, self.wing), (5001, 3000, 2000), strict=True
            )
        ]
        self.assertEqual(self.create_group(mode="CUSTOM", shares=valid[:-1]).status_code, 400)
        self.assertEqual(self.create_group(mode="CUSTOM", shares=valid + valid[:1]).status_code, 400)
        self.assertEqual(
            self.create_group(
                mode="CUSTOM", shares=[dict(valid[0], amount_kzt=5000), *valid[1:]]
            ).status_code,
            400,
        )
        self.assertEqual(self.create_group(invitees=[str(self.wing.pk)] * 2).status_code, 400)
        self.assertEqual(self.create_group(invitees=[str(self.organizer.pk)]).status_code, 400)
        self.assertEqual(self.create_group(invitees=[str(self.stranger.pk)]).status_code, 400)
        self.assertEqual(self.create_group(total_price_kzt=100).status_code, 400)
        self.assertFalse(SplitGroup.objects.exists())
        with self.assertRaises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            SplitGroup.objects.create(booking_id=self.id, mode="EQUAL")
            cursor.execute("SET CONSTRAINTS split_group_balance IMMEDIATE")
        self.assertEqual(self.create_group(mode="CUSTOM", shares=valid).status_code, 201)
        group = SplitGroup.objects.get()
        self.assertEqual(group.shares.get(player=self.organizer).amount_kzt, 5001)
        with self.assertRaises(IntegrityError), transaction.atomic():
            group.shares.filter(player=self.organizer).update(amount_kzt=1)
        self.integrity(group)

    def test_a51_invitation_and_payment_visibility_csrf_mock_flag_and_tampering(self):
        self.assertEqual(self.create_group(client=self.invited_client).status_code, 404)
        self.assertEqual(
            self.organizer_client.post(self.endpoint, self.configuration(), format="json").status_code, 403
        )
        group = self.group()
        share = group.shares.get(player=self.invitee)
        detail = f"{SPLITS}{group.pk}/"
        self.assertEqual(self.stranger_client.get(detail).status_code, 404)
        self.assertEqual(self.stranger_client.get(SPLITS).json()["count"], 0)
        participant_data = self.invited_client.get(detail).json()
        self.assertEqual(len(participant_data["shares"]), 1)
        self.assertIsNone(participant_data["total_price_kzt"])
        self.assertIsNone(participant_data["booking_id"])
        self.assertIsNotNone(participant_data["shares"][0]["payment_id"])
        other = [
            row for row in self.organizer_client.get(detail).json()["shares"] if row["id"] == str(share.pk)
        ][0]
        self.assertIsNone(other["payment_id"])
        self.assertNotIn(self.invitee.email, str(participant_data))
        self.assertEqual(self.action(self.organizer_client, share, "start").status_code, 404)
        self.assertEqual(self.action(self.stranger_client, share, "accept").status_code, 404)
        self.assertEqual(self.action(self.invited_client, share, "start").status_code, 409)
        self.assertEqual(self.action(self.invited_client, share, "accept").status_code, 200)
        self.assertEqual(self.action(self.invited_client, share, "start", amount_kzt=1).status_code, 400)
        self.assertEqual(
            self.action(self.invited_client, share, "start", payer=str(self.organizer.pk)).status_code, 400
        )
        with override_settings(MOCK_PAYMENTS=False):
            self.assertEqual(self.action(self.invited_client, share, "start").status_code, 403)

    def test_release_disabling_simulation_blocks_even_valid_receipt_replay(self):
        group = self.group()
        share = group.shares.get(player=self.invitee)
        self.assertEqual(self.action(self.invited_client, share, "accept").status_code, 200)
        self.assertEqual(self.action(self.invited_client, share, "start").status_code, 200)
        self.assertEqual(self.action(self.invited_client, share, key="processed-demo-payment").status_code, 200)
        with override_settings(MOCK_PAYMENTS=False):
            response = self.action(self.invited_client, share, key="processed-demo-payment")
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "MOCK_PAYMENTS_DISABLED")
        self.assertEqual(SplitEvent.objects.filter(kind=EventKind.SUCCESS).count(), 1)
        self.integrity(group)

    def test_a52_failure_retry_decline_and_cancel_refund(self):
        group = self.group()
        share = group.shares.get(player=self.invitee)
        declined = group.shares.get(player=self.wing)
        self.assertEqual(
            self.action(client_for(self.wing), declined, "decline").json()["receipt"]["status"], "VOID"
        )
        self.assertEqual(self.action(client_for(self.wing), declined, "accept").status_code, 409)
        self.assertEqual(self.action(self.invited_client, share, "accept").status_code, 200)
        self.assertEqual(
            self.action(self.invited_client, share, "start").json()["receipt"]["status"], "PENDING"
        )
        self.assertEqual(
            self.action(self.invited_client, share, "failure").json()["receipt"]["status"], "FAILED"
        )
        self.assertEqual(self.action(self.invited_client, share, "success").status_code, 409)
        self.assertEqual(self.action(self.invited_client, share, "start").json()["receipt"]["attempt"], 2)
        self.assertEqual(
            self.action(self.invited_client, share, "success").json()["error"]["code"],
            "PAYMENT_ATTEMPT_CHANGED",
        )
        self.assertEqual(
            self.action(self.invited_client, share, "success", attempt=2, key="retry").status_code, 200
        )
        self.assertEqual(
            self.action(self.invited_client, share, "failure", attempt=2, key="retry").json()["error"][
                "code"
            ],
            "IDEMPOTENCY_CONFLICT",
        )
        repriced = mutate(
            self.owner,
            "patch",
            f"/api/v1/owner/facilities/{self.venue.pk}/pricing/",
            {"hourly_price_kzt": 15000},
        )
        self.assertEqual(repriced.status_code, 200, repriced.content)
        claim = SlotClaim.objects.get()
        self.assertEqual(self.action(self.invited_client, share, "success", attempt=2).status_code, 200)
        self.assertIsNone(claim.released_at)
        self.assertEqual(cancellation(self.organizer_client, self.id).status_code, 200)
        self.assertEqual(cancellation(self.organizer_client, self.id).status_code, 200)
        self.assertEqual(self.action(self.invited_client, share, "success", attempt=2).status_code, 409)
        self.assertEqual(
            self.action(self.invited_client, share, "success", attempt=2, key="retry").json()["group"][
                "amounts"
            ]["REFUNDED"],
            share.amount_kzt,
        )
        self.assertEqual(
            list(
                SplitEvent.objects.filter(payment__share=share).order_by("id").values_list("kind", flat=True)
            ),
            [EventKind.FAILURE, EventKind.SUCCESS, EventKind.REFUND],
        )
        self.assertEqual(Booking.objects.get(pk=self.id).total_price_kzt, 10001)
        self.integrity(group)

    def test_a52_pending_and_unaccepted_shares_close_without_refunds(self):
        group = self.group()
        own = group.shares.get(player=self.organizer)
        self.assertEqual(self.action(self.organizer_client, own, "start").status_code, 200)
        self.assertEqual(cancellation(self.organizer_client, self.id).status_code, 200)
        self.assertEqual(group.shares.filter(invitation_status="CANCELLED").count(), 2)
        self.assertEqual(SplitPayment.objects.filter(status="VOID").count(), 3)
        self.assertEqual(SplitEvent.objects.filter(kind=EventKind.REFUND).count(), 0)
        self.integrity(group)


@override_settings(MOCK_PAYMENTS=True)
class SplitConcurrency(Fixtures, TransactionTestCase):
    def race(self, title, calls):
        self.assertEqual(connection.vendor, "postgresql")
        barrier = Barrier(2, timeout=12)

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
            futures = [workers.submit(run, call) for call in calls]
            pairs = [future.result(timeout=20) for future in futures]
        self.assertNotEqual(pairs[0][0], pairs[1][0])
        results = [result for _, result in pairs]
        print(
            f"Split race {title}: {[response.status_code for response in results]}; distinct PostgreSQL connections"
        )
        return results

    def test_a53_simultaneous_same_payment_retry_settles_once(self):
        group = self.group()
        own = group.shares.get(player=self.organizer)
        self.assertEqual(self.action(self.organizer_client, own, "start").status_code, 200)
        responses = self.race(
            "payment retry",
            [
                lambda: self.action(client_for(self.organizer), own, key="same-key"),
                lambda: self.action(client_for(self.organizer), own, key="same-key"),
            ],
        )
        self.assertEqual([response.status_code for response in responses], [200, 200])
        self.assertEqual(responses[0].json()["receipt"], responses[1].json()["receipt"])
        self.assertEqual(SplitEvent.objects.filter(kind=EventKind.SUCCESS).count(), 1)
        self.integrity(group)

    def test_a54_cancellation_and_different_player_settlement_serialize(self):
        group = self.group()
        invited = group.shares.get(player=self.invitee)
        self.assertEqual(self.action(self.invited_client, invited, "accept").status_code, 200)
        self.assertEqual(self.action(self.invited_client, invited, "start").status_code, 200)
        self.assertEqual(invited.payment.status, PaymentState.PENDING)
        paid, cancelled = self.race(
            "payment vs cancellation",
            [
                lambda: self.action(client_for(self.invitee), invited, key="race-payment"),
                lambda: cancellation(client_for(self.organizer), self.id),
            ],
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        self.assertIn(paid.status_code, (200, 409))
        invited.payment.refresh_from_db()
        if paid.status_code == 200:
            self.assertEqual(invited.payment.status, PaymentState.REFUNDED)
            self.assertEqual(
                list(invited.payment.events.order_by("id").values_list("kind", flat=True)),
                [EventKind.SUCCESS, EventKind.REFUND],
            )
        else:
            self.assertEqual(invited.payment.status, PaymentState.VOID)
            self.assertEqual(list(invited.payment.events.values_list("kind", flat=True)), [EventKind.VOID])
        self.integrity(group)
