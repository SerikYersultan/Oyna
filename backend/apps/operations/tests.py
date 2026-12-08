import csv
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.db import transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import OwnerStatus, Role, User
from apps.bookings.models import Booking
from apps.bookings.tests import cancellation, make_slot, reserve, venue_fixture
from apps.community.models import Profile
from apps.facilities.models import City, ClaimKind, Facility, SlotClaim, Sport
from apps.facilities.test_sprint_2 import client_for, date_at, fixture, mutate
from apps.matches.models import EventType, MatchStatus, MockPayment, OpenMatch
from apps.matches.tests import publish
from apps.splits.models import EventKind, InvitationState, PaymentState, SplitEvent, SplitGroup, SplitPayment

from .analytics import csv_report
from .models import AuditEntry, Complaint, NoticeKind, Notification, Review
from .notifications import notify, remind

API = "/api/v1"


def checked(response, expected):
    assert response.status_code == expected, response.content
    return response.json() if expected != 204 else None


class OperationsTest(APITestCase):
    def setUp(self):
        owner, self.city, self.sport = fixture()
        self.owner_user = owner
        self.venue = venue_fixture(owner, self.city, self.sport)
        self.other_owner = User.objects.create_user(
            "separate-owner@example.test", role=Role.OWNER, owner_status=OwnerStatus.APPROVED
        )
        self.other_venue = venue_fixture(self.other_owner, self.city, self.sport, "Foreign venue")
        self.player = User.objects.create_user(
            "reviewer@example.test", "Fictional-Test-9981!Pass", display_name="Synthetic reviewer"
        )
        self.other = User.objects.create_user("separate-reviewer@example.test")
        self.admin_user = User.objects.create_user("staff@example.test", role=Role.ADMIN, is_staff=True)
        self.actor = client_for(self.player)
        self.second = client_for(self.other)
        self.owner = client_for(owner)
        self.admin = client_for(self.admin_user)
        self.public_reviews = f"{API}/facilities/{self.venue.pk}/reviews/"

    def booking(self, at, actor=None, *, cancel=False, length=60):
        slot = make_slot(self.venue, at, length=length)
        with patch("apps.bookings.services.business_now", return_value=at - timedelta(days=1)):
            client = actor or self.actor
            receipt = checked(reserve(client, slot), 201)
            if cancel:
                checked(cancellation(client, receipt["id"]), 200)
        return Booking.objects.select_related("claim").get(pk=receipt["id"])

    def review(self, booking, *, rating=5, actor=None, text="A synthetic review."):
        return mutate(
            actor or self.actor,
            "post",
            f"{API}/reviews/",
            {
                "booking_id": str(booking.pk),
                "rating": rating,
                "text": text,
            },
        )

    def analytics(self, day, actor=None, **changes):
        payload = {"start": day, "end": day, "facility": str(self.venue.pk), **changes}
        return (actor or self.owner).get(f"{API}/owner/analytics/", payload)

    def test_a60_a61_analytics_filters_occupancy_and_repeat_players(self):
        start = date_at(-2, hour=10)
        self.booking(start)
        self.booking(date_at(-2, hour=19))
        self.booking(date_at(-2, hour=21), cancel=True)
        self.booking(date_at(-1, hour=10))
        blocked = make_slot(self.venue, date_at(-2, hour=11))
        SlotClaim.objects.create(
            facility=self.venue,
            slot=blocked,
            kind=ClaimKind.OWNER_BLOCK,
            starts_at=blocked.starts_at + timedelta(minutes=30),
            ends_at=blocked.ends_at,
        )
        make_slot(self.venue, date_at(-2, hour=16, minute=45), length=30)
        withdrawn = make_slot(self.venue, date_at(-2, hour=14), is_published=False)
        result = checked(self.analytics(start.date()), 200)
        self.assertEqual(result["bookings"]["confirmed"], 2)
        self.assertEqual(result["bookings"]["completed"], 2)
        self.assertEqual(result["bookings"]["cancelled"], 1)
        self.assertEqual(result["bookings"]["cancellation_rate"], 33.33)
        self.assertEqual(result["bookings"]["booking_value"], 19998)
        self.assertEqual(result["owner_earnings_estimate"], 19998)
        self.assertIsNone(result["platform_revenue"])
        self.assertEqual(
            result["customers"], {"unique_customers": 1, "repeat_customers": 1, "repeat_rate": 100.0}
        )
        self.assertEqual(
            result["occupancy"]["total"],
            {"offered_minutes": 240, "booked_minutes": 120, "occupancy_rate": 50.0},
        )
        self.assertEqual(result["occupancy"]["peak"]["offered_minutes"], 135)
        self.assertEqual(result["occupancy"]["off_peak"]["offered_minutes"], 105)
        self.assertFalse(any(item["hour"] == withdrawn.starts_at.hour for item in result["heatmap"]))
        self.assertEqual(len(result["trends"]), 1)
        self.assertEqual(result["trends"][0]["day"], start.date().isoformat())

    def test_a62_zero_cross_owner_admin_and_csv(self):
        day = date_at(-3).date()
        result = checked(self.analytics(day), 200)
        self.assertEqual(result["bookings"]["booking_value"], 0)
        self.assertIsNone(result["occupancy"]["total"]["occupancy_rate"])
        self.assertIsNone(result["matches"]["confirmation_rate"])
        self.assertEqual(self.analytics(day, facility=str(self.other_venue.pk)).status_code, 404)
        self.assertEqual(self.analytics(day, actor=self.second).status_code, 403)
        self.assertEqual(self.owner.get(f"{API}/admin/analytics/").status_code, 403)
        self.assertEqual(len(checked(self.admin.get(f"{API}/admin/analytics/"), 200)["facilities"]), 2)
        self.assertEqual(self.analytics(day, end=date_at(100).date()).status_code, 400)
        self.venue.name = "=1+1"
        self.venue.save(update_fields=["name"])
        response = self.owner.get(f"{API}/owner/analytics/export/", {"facility": self.venue.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.headers["Content-Type"])
        self.assertIn("'=1+1", response.content.decode())
        self.assertEqual(
            self.owner.get(f"{API}/owner/analytics/export/", {"facility": self.other_venue.pk}).status_code,
            404,
        )

    def group_booking(self, at, *, state=MatchStatus.CONFIRMED):
        venue = self.venue
        slot = make_slot(venue, at)
        claim = SlotClaim.objects.create(
            facility=venue,
            slot=slot,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            kind=ClaimKind.MATCH_BOOKING if state == MatchStatus.CONFIRMED else ClaimKind.MATCH_HOLD,
            released_at=at - timedelta(hours=1) if state == MatchStatus.EXPIRED else None,
        )
        match = OpenMatch.objects.create(
            owner=self.owner_user,
            claim=claim,
            title="Synthetic match",
            total_price_kzt=10000,
            price_per_player_kzt=1000,
            cutoff_at=at - timedelta(hours=1),
            status=state,
        )
        booking = None
        if state == MatchStatus.CONFIRMED:
            booking = Booking.objects.create(
                match=match, claim=claim, total_price_kzt=10000, venue_snapshot={"name": venue.name}
            )
        return match, booking

    def test_a63_ledger_and_recovered_value_are_separate(self):
        start = date_at(hour=10)
        group, _ = self.group_booking(start)
        self.group_booking(date_at(hour=11), state=MatchStatus.EXPIRED)
        part = group.participations.create(player=self.player, seat=1, status="PAID")
        pmt = MockPayment.objects.create(participation=part, amount_kzt=1000)
        for kind in (EventType.SUCCESS, EventType.REFUND):
            pmt.events.create(event_type=kind, amount_kzt=1000, event_key=str(uuid4()))
        booking = self.booking(date_at(hour=13))
        with transaction.atomic():
            split = SplitGroup.objects.create(booking=booking, mode="EQUAL")
            for index, user in enumerate((self.player, self.other)):
                share = split.shares.create(
                    player=user,
                    ordinal=index,
                    amount_kzt=5000 - index,
                    invitation_status=InvitationState.ACCEPTED,
                    invitation_decided_at=timezone.now(),
                )
                payment = SplitPayment.objects.create(share=share, status=PaymentState.PAID)
                SplitEvent.objects.create(payment=payment, kind=EventKind.SUCCESS, attempt=1)
        result = checked(self.analytics(start.date()), 200)
        self.assertEqual((result["bookings"]["confirmed"], result["bookings"]["recovered_slots"]), (2, 1))
        self.assertEqual(result["bookings"]["booking_value"], 19999)
        self.assertEqual(result["bookings"]["recovered_value"], 10000)
        self.assertEqual(result["matches"]["confirmation_rate"], 50.0)
        self.assertEqual(result["matches"]["expiration_rate"], 50.0)
        ledger = checked(self.analytics(timezone.localdate()), 200)["payments"]
        self.assertEqual(
            [(r["source"], r["simulated_volume"], r["simulated_refunds"]) for r in ledger],
            [("match", 1000, 1000), ("split", 9999, 0)],
        )

    def test_a64_verified_review_authorization_and_rating_validation(self):
        booked = self.booking(date_at(-1))
        future = self.booking(date_at())
        cancelled = self.booking(date_at(-1, hour=11), cancel=True)
        group, group_booking = self.group_booking(date_at(-1, hour=17))
        group.participations.create(player=self.other, seat=1, status="PAID")
        self.assertEqual(self.review(booked, actor=self.second).status_code, 404)
        self.assertEqual(self.review(future).status_code, 404)
        self.assertEqual(self.review(cancelled).status_code, 404)
        self.assertEqual(self.review(booked, actor=self.owner).status_code, 403)
        self.assertEqual(self.review(booked, rating=0).status_code, 400)
        self.assertEqual(self.review(booked, rating=6).status_code, 400)
        self.assertEqual(self.review(booked, text="\x00").status_code, 400)
        self.assertEqual(self.review(group_booking).status_code, 404)
        self.assertEqual(self.review(group_booking, actor=self.second).status_code, 201)
        self.assertEqual(self.review(booked).status_code, 201)
        self.assertEqual(self.review(booked).status_code, 409)
        eligible = checked(self.actor.get(f"{API}/reviews/", {"facility": self.venue.pk}), 200)
        self.assertEqual(eligible["count"], 1)
        self.assertEqual(eligible["results"][0]["review"]["rating"], 5)

    def test_a65_review_state_reporting_and_averages(self):
        first = checked(self.review(self.booking(date_at(-1)), text="<script>alert(1)</script>"), 201)
        second = checked(self.review(self.booking(date_at(-2)), rating=3), 201)
        route = f"{API}/reviews/{first['id']}/"
        self.assertEqual(mutate(self.second, "patch", route, {"rating": 1, "text": "No"}).status_code, 404)
        self.assertEqual(
            mutate(client_for(self.other_owner), "put", route + "reply/", {"text": "No"}).status_code, 404
        )
        self.assertEqual(
            mutate(self.owner, "put", route + "reply/", {"text": "Owner reply"}).status_code, 200
        )
        result = checked(self.client.get(self.public_reviews, {"sort": "lowest"}), 200)
        self.assertEqual((result["summary"]["average"], result["summary"]["count"]), (4.0, 2))
        self.assertEqual(result["results"][0]["id"], second["id"])
        self.assertIn("<script>", result["results"][1]["text"])
        self.assertNotIn("reviewer@example.test", str(result))
        checked(mutate(self.actor, "patch", route, {"rating": 1, "text": "Edited review."}), 200)
        self.assertEqual(self.client.get(self.public_reviews).json()["summary"]["average"], 2.0)
        complaint = checked(
            mutate(self.second, "post", route + "report/", {"reason": "Synthetic moderation report."}), 201
        )
        self.assertEqual(
            mutate(
                self.second, "post", route + "report/", {"reason": "Repeat synthetic report."}
            ).status_code,
            200,
        )
        self.assertEqual(Complaint.objects.count(), 1)
        admin_path = f"{API}/admin/reviews/{first['id']}/decision/"
        decision = {"state": "HIDDEN", "reason": "Check report", "confirmed": True}
        self.assertEqual(mutate(self.second, "post", admin_path, decision).status_code, 403)
        self.assertEqual(
            mutate(self.admin, "post", admin_path, dict(decision, confirmed=False)).status_code, 400
        )
        self.assertEqual(mutate(self.admin, "post", admin_path, decision).status_code, 200)
        self.assertEqual(self.client.get(self.public_reviews).json()["summary"]["average"], 3.0)
        self.assertEqual(
            Notification.objects.filter(recipient=self.player, kind=NoticeKind.REVIEW_MODERATED).count(), 1
        )
        self.assertEqual(
            mutate(
                self.admin,
                "post",
                f"{API}/admin/reports/{complaint['id']}/decision/",
                dict(decision, state="RESOLVED"),
            ).status_code,
            200,
        )
        self.assertEqual(AuditEntry.objects.count(), 2)
        self.assertEqual(mutate(self.actor, "delete", route).status_code, 204)
        self.assertEqual(
            mutate(self.admin, "post", admin_path, dict(decision, state="VISIBLE")).status_code, 409
        )
        self.assertEqual(Review.objects.count(), 2)

    def test_a66_notifications_deduplication_privacy_and_preferences(self):
        slot = make_slot(self.venue)
        checked(reserve(self.actor, slot, key="repeat"), 201)
        checked(reserve(self.actor, slot, key="repeat"), 201)
        notif = Notification.objects.get(recipient=self.player, kind=NoticeKind.BOOKING_CONFIRMED)
        self.assertEqual(checked(self.actor.get(f"{API}/notifications/"), 200)["unread_count"], 1)
        self.assertEqual(checked(self.second.get(f"{API}/notifications/"), 200)["count"], 0)
        path = f"{API}/notifications/{notif.pk}/"
        self.assertEqual(mutate(self.second, "patch", path, {"read": True}).status_code, 404)
        self.assertEqual(mutate(self.actor, "patch", path, {"read": True}).status_code, 200)
        self.assertEqual(checked(self.actor.get(f"{API}/notifications/unread/"), 200)["unread_count"], 0)
        self.assertEqual(mutate(self.actor, "patch", path, {"read": False}).status_code, 200)
        self.assertEqual(mutate(self.actor, "post", f"{API}/notifications/read-all/", {}).status_code, 204)
        prefs = {"disabled_kinds": [NoticeKind.BOOKING_CANCELLED]}
        checked(mutate(self.actor, "put", f"{API}/notifications/preferences/", prefs), 200)
        checked(cancellation(self.actor, Booking.objects.get().pk), 200)
        self.assertFalse(Notification.objects.filter(kind=NoticeKind.BOOKING_CANCELLED).exists())
        with self.assertRaises(ValueError), transaction.atomic():
            notify(
                [self.player.pk], NoticeKind.TEAM_INVITED, "rollback", "Synthetic team", "/community/requests"
            )
            raise ValueError("Force rollback")
        self.assertFalse(Notification.objects.filter(event_key="rollback").exists())

    def test_a67_worker_reminders_once_only_for_upcoming_confirmed(self):
        start = date_at(hour=10)
        now = start - timedelta(hours=3)
        ongoing = self.booking(start)
        self.booking(start + timedelta(hours=2), cancel=True)
        # A cancelled reservation should never receive a reminder.
        self.assertEqual(Notification.objects.filter(kind=NoticeKind.BOOKING_REMINDER).count(), 0)
        with patch("apps.operations.notifications.timezone.now", return_value=now):
            call_command("expire_matches", stdout=StringIO())
            call_command("expire_matches", stdout=StringIO())
        reminders = Notification.objects.filter(kind=NoticeKind.BOOKING_REMINDER)
        self.assertEqual(reminders.count(), 1)
        self.assertEqual(reminders.get().location, f"/bookings/{ongoing.pk}")
        remind(now + timedelta(days=1))
        self.assertEqual(reminders.count(), 1)

    def test_a68_admin_suspension_revokes_sessions_and_keeps_bookings(self):
        booking = self.booking(date_at())
        untouched_session = client_for(self.player)
        route = f"{API}/admin/users/{self.player.pk}/state/"
        payload = {"active": False, "confirmed": True, "reason": "Synthetic suspension."}
        self.assertEqual(self.actor.get(f"{API}/admin/overview/").status_code, 403)
        self.assertEqual(self.owner.get(f"{API}/admin/users/").status_code, 403)
        self.assertEqual(mutate(self.actor, "post", route, payload).status_code, 403)
        self.assertEqual(self.admin.post(route, payload, format="json").status_code, 403)
        self.assertEqual(mutate(self.admin, "post", route, dict(payload, confirmed=False)).status_code, 400)
        self.assertEqual(mutate(self.admin, "post", route, payload).status_code, 200)
        self.assertEqual(mutate(self.admin, "post", route, payload).status_code, 200)
        self.assertEqual(self.actor.get(f"{API}/auth/me/").status_code, 401)
        self.assertEqual(mutate(self.admin, "post", route, dict(payload, active=True)).status_code, 200)
        self.assertEqual(untouched_session.get(f"{API}/auth/me/").status_code, 401)
        self.assertEqual(
            client_for(self.player.__class__.objects.get(pk=self.player.pk))
            .get(f"{API}/auth/me/")
            .status_code,
            200,
        )
        self.assertEqual(AuditEntry.objects.filter(target_id=self.player.pk).count(), 2)
        booking.refresh_from_db()
        self.assertIsNone(booking.claim.released_at)
        data = checked(self.admin.get(f"{API}/admin/users/", {"q": "reviewer@example", "page_size": 1}), 200)
        self.assertIn("next", data)
        self.assertNotIn("password", str(data))
        self.assertNotIn("auth_epoch", str(data))

    def test_a69_other_sport_city_reserves_and_open_match_rejects(self):
        city = City.objects.create(slug="astana", name="Astana")
        sport = Sport.objects.create(slug="padel", name="Padel")
        court = venue_fixture(self.owner_user, city, sport, "Synthetic Padel Court")
        slot = make_slot(court)
        filtered = checked(self.client.get(f"{API}/facilities/", {"city": "astana", "sport": "padel"}), 200)
        self.assertEqual([item["id"] for item in filtered["results"]], [str(court.pk)])
        self.assertEqual(publish(self.owner, slot).status_code, 400)
        self.assertEqual(reserve(self.actor, slot).status_code, 201)

    @override_settings(MOCK_PAYMENTS=True)
    def test_a70_match_and_owner_events_notify_in_transaction(self):
        slot = make_slot(self.venue)
        match_id = checked(publish(self.owner, slot), 201)["id"]
        from apps.matches.models import MockPayment
        from apps.matches.tests import pay

        checked(
            mutate(self.actor, "post", f"{API}/matches/{match_id}/join/", {}, key="notification-join"), 201
        )
        payment = MockPayment.objects.get()
        event = str(uuid4())
        checked(pay(self.actor, payment.pk, "FAILED", key="same-outcome", event=event), 200)
        checked(pay(self.actor, payment.pk, "FAILED", key="same-outcome", event=event), 200)
        self.assertEqual(
            Notification.objects.filter(recipient=self.player, kind=NoticeKind.MOCK_FAILED).count(), 1
        )
        check = mutate(
            self.admin,
            "post",
            f"{API}/admin/facilities/{self.venue.pk}/decision/",
            {"decision": "REJECTED", "reason": "Synthetic check"},
        )
        self.assertEqual(check.status_code, 200)
        self.assertEqual(
            Notification.objects.filter(recipient=self.owner_user, kind=NoticeKind.FACILITY_DECIDED).count(),
            1,
        )
        self.assertEqual(AuditEntry.objects.filter(target_id=self.venue.pk).count(), 1)

    def test_a70_team_and_split_invitations_and_application_notice(self):
        from apps.community.models import Profile

        for user in (self.player, self.other):
            Profile.objects.create(player=user, display_name=user.email.split("@")[0], is_public=True)
        team = checked(
            mutate(
                self.actor,
                "post",
                f"{API}/community/teams/create/",
                {"name": "Synthetic joining test", "city": "almaty", "sport": "football"},
            ),
            201,
        )
        team_url = f"{API}/community/teams/{team['id']}/"
        invite = {"player_id": str(self.other.pk)}
        result = checked(mutate(self.actor, "post", team_url + "invite/", invite), 201)
        checked(mutate(self.actor, "post", team_url + "invite/", invite), 200)
        self.assertEqual(
            Notification.objects.filter(recipient=self.other, kind=NoticeKind.TEAM_INVITED).count(), 1
        )
        checked(
            mutate(
                self.actor,
                "post",
                f"{API}/community/requests/{result['id']}/decision/",
                {"action": "withdraw"},
            ),
            200,
        )
        application = checked(mutate(self.second, "post", team_url + "apply/", {}), 201)
        for _ in range(2):
            checked(
                mutate(
                    self.actor,
                    "post",
                    f"{API}/community/requests/{application['id']}/decision/",
                    {"action": "accept"},
                ),
                200,
            )
        self.assertEqual(
            Notification.objects.filter(recipient=self.other, kind=NoticeKind.APPLICATION_DECIDED).count(), 1
        )
        booking = self.booking(date_at())
        endpoint = f"{API}/bookings/{booking.pk}/split/"
        for _ in range(2):
            checked(
                mutate(
                    self.actor,
                    "post",
                    endpoint,
                    {"mode": "EQUAL", "invitees": [str(self.other.pk)]},
                    key="same-split",
                ),
                201,
            )
        self.assertEqual(
            Notification.objects.filter(recipient=self.other, kind=NoticeKind.SPLIT_INVITED).count(), 1
        )


    def test_release_csv_escapes_formulas_and_preserves_plain_labels(self):
        names = ["=1+1", "  @test", "\tSyn", " \tSyn", "\rSyn", "\nSyn", "＝1+1", 'Fictional "Court", Almaty']
        data = dict(period={}, bookings={}, matches={}, customers={}, occupancy={}, trends=[], payments=[], heatmap=[])
        data.update(facilities=[{"name": name, "confirmed": 1} for name in names],
                    owner_earnings_estimate=0, platform_revenue=None)
        csv_response = csv_report(data)
        rows = csv.reader(StringIO(csv_response.content.decode()))
        labels = [row[1] for row in rows if row[0] == "facilities"]
        self.assertEqual(labels, ["'" + name for name in names[:-1]] + names[-1:])

    def test_release_review_author_is_nullable_without_modifying_public_name(self):
        reviewed = checked(self.review(self.booking(date_at(-1))), 201)
        public = self.client.get(self.public_reviews).json()["results"][0]
        self.assertEqual(public["id"], reviewed["id"])
        self.assertIsNone(public["author"])
        Profile.objects.create(player=self.player, display_name="Verified player", is_public=True)
        public = self.client.get(self.public_reviews).json()["results"][0]
        self.assertEqual(public["author"], "Verified player")
        self.assertNotIn(self.player.email, str(public))

    def test_release_complaint_budget_is_per_user_and_retries_are_safe(self):
        reason = {"reason": "Fictional report for moderation verification."}
        facilities = [self.venue] + [
            venue_fixture(self.owner_user, self.city, self.sport, f"Limited venue {index}") for index in range(12)
        ]
        routes = [f"{API}/facilities/{venue.pk}/report/" for venue in facilities]
        for path in routes[:-1]:
            checked(mutate(self.actor, "post", path, reason), 201)
        limited = mutate(self.actor, "post", routes[-1], reason)
        self.assertEqual(checked(limited, 429)["error"]["code"], "RATE_LIMITED")
        self.assertIn("Retry-After", limited)
        checked(mutate(self.actor, "post", routes[0], reason), 200)
        checked(mutate(self.second, "post", routes[-1], reason), 201)
        self.assertEqual(Complaint.objects.count(), 13)


    def test_release_taxonomy_bootstrap_preserves_data_and_adds_no_demo_accounts(self):
        before = User.objects.count(), Facility.objects.count()
        call_command("bootstrap_taxonomies", stdout=StringIO())
        call_command("bootstrap_taxonomies", stdout=StringIO())
        self.assertTrue(City.objects.filter(slug="shymkent").exists())
        self.assertTrue(Sport.objects.filter(slug="padel").exists())
        self.assertEqual((User.objects.count(), Facility.objects.count()), before)
