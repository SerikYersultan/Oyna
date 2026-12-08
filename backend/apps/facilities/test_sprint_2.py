from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from threading import Barrier
from uuid import uuid4

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import OwnerStatus, Role, User

from .models import City, ClaimKind, Facility, FacilityPhoto, Slot, SlotClaim, Sport, VerificationStatus
from .schedule import ALMATY, iso_utc, local_today

API = "/api/v1"
VENUES = API + "/facilities/"
OWNER = API + "/owner/"
ADMIN = API + "/admin/"


def fixture():
    owner = User.objects.create_user(
        "owner@example.test",
        role=Role.OWNER,
        owner_status=OwnerStatus.APPROVED,
        display_name="Fixture Owner",
    )
    city = City.objects.create(slug="almaty", name="Almaty")
    sport = Sport.objects.create(slug="football", name="Football")
    return owner, city, sport


def date_at(day_offset=1, hour=10, minute=0):
    return datetime.combine(local_today() + timedelta(days=day_offset), time(hour, minute), ALMATY)


def interval(start, length=60):
    return {"starts_at": iso_utc(start), "ends_at": iso_utc(start + timedelta(minutes=length))}


def mutate(client, method, path, payload=None, key=None):
    token = client.get(API + "/auth/csrf/").json()["csrfToken"]
    headers = {"HTTP_X_CSRFTOKEN": token}
    if key:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    return getattr(client, method)(path, payload, format="json", **headers)


def client_for(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    return client


class DiscoveryTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.city, cls.sport = fixture()

    def venue(self, name, price=10000, **kwargs):
        values = dict(
            owner=self.owner,
            city=self.city,
            name=name,
            hourly_price_kzt=price,
            address="Medeu test",
            verification_status=VerificationStatus.APPROVED,
        )
        venue = Facility.objects.create(**(values | kwargs))
        venue.sports.add(self.sport)
        return venue

    def slot(self, venue, start, length=60, **kwargs):
        return Slot.objects.create(
            facility=venue, starts_at=start, ends_at=start + timedelta(minutes=length), **kwargs
        )

    def claim(self, slot, kind):
        return SlotClaim.objects.create(
            facility=slot.facility,
            slot=slot,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            kind=kind,
        )

    def test_a06_city_sport_text_price_and_sort_filter_before_pagination(self):
        other_city = City.objects.create(slug="astana", name="Astana")
        other_sport = Sport.objects.create(slug="basketball", name="Basketball")
        cheap = self.venue("Indoor East", 8000)
        self.venue("Indoor West", 12000)
        self.venue("Indoor Astana", 7000, city=other_city)
        basketball = self.venue("Indoor courts", 6000)
        basketball.sports.set([other_sport])
        result = self.client.get(
            VENUES,
            {
                "city": "almaty",
                "sport": "football",
                "q": "mEdEu",
                "max_price_kzt": 10000,
                "sort": "price_desc",
                "page_size": 1,
            },
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["count"], 1)
        self.assertEqual(result.json()["results"][0]["id"], str(cheap.pk))
        result = self.client.get(VENUES, {"sort": "price_asc", "page_size": 1, "page": 2})
        self.assertEqual(result.json()["results"][0]["hourly_price_kzt"], 7000)

    def test_a07_inclusive_price_range_empty_and_invalid_filters(self):
        boundary = self.venue("At range", 10000)
        self.venue("Above range", 10001)
        self.venue("Below range", 9999)
        response = self.client.get(VENUES, {"min_price_kzt": "10000", "max_price_kzt": "10000"})
        self.assertEqual([item["id"] for item in response.json()["results"]], [str(boundary.pk)])
        self.assertEqual(self.client.get(VENUES, {"q": "no known venue"}).json()["count"], 0)
        for params in (
            {"min_price_kzt": -1},
            {"min_price_kzt": 10, "max_price_kzt": 9},
            {"available": "true"},
            {"available": "wrong", "date": local_today()},
            {"sort": "made_up"},
            {"date": "2026-02-30"},
            {"date": local_today() - timedelta(days=1)},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(VENUES, params).status_code, 400)

    def test_a08_detail_reads_description_amenities_price_and_ordered_safe_photos(self):
        venue = self.venue(
            "Stored venue",
            8500,
            description="Stored detail",
            amenities=["Lights"],
            latitude=43.25,
            longitude=76.94,
        )
        FacilityPhoto.objects.create(
            facility=venue, url="/art/pitch-2.svg", alt_text="Second", display_order=2
        )
        FacilityPhoto.objects.create(
            facility=venue, url="/art/pitch-1.svg", alt_text="First", display_order=1
        )
        FacilityPhoto.objects.create(facility=venue, url="//external.example.test/file.png")
        response = self.client.get(f"{VENUES}{venue.pk}/")
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["description"], "Stored detail")
        self.assertEqual(result["amenities"], ["Lights"])
        self.assertEqual(result["address"], "Medeu test")
        self.assertEqual(result["hourly_price_kzt"], 8500)
        self.assertEqual(result["latitude"], 43.25)
        self.assertEqual([photo["alt_text"] for photo in result["photos"]], ["First", "Second"])
        self.assertNotIn(self.owner.email, response.content.decode())

    def test_a09_hidden_or_missing_venues_are_404_for_details_and_calendar(self):
        hidden = self.venue("Hidden", is_active=False)
        pending = self.venue("Pending", verification_status=VerificationStatus.PENDING)
        for venue_id in (hidden.pk, pending.pk, uuid4()):
            with self.subTest(venue_id=venue_id):
                self.assertEqual(self.client.get(f"{VENUES}{venue_id}/").status_code, 404)
                self.assertEqual(
                    self.client.get(
                        f"{VENUES}{venue_id}/availability/", {"date": date_at().date()}
                    ).status_code,
                    404,
                )

    def test_a10_a11_calendar_projects_claims_without_leaking_identity(self):
        venue = self.venue("Schedule", price=9999)
        day = date_at().date()
        free = self.slot(venue, date_at(hour=9), 30)
        reserved = self.slot(venue, date_at(hour=10))
        blocked = self.slot(venue, date_at(hour=11))
        held = self.slot(venue, date_at(hour=12))
        self.slot(venue, date_at(hour=13), is_published=False)
        for slot, kind in (
            (reserved, ClaimKind.PRIVATE),
            (blocked, ClaimKind.OWNER_BLOCK),
            (held, ClaimKind.MATCH_HOLD),
        ):
            self.claim(slot, kind)
        response = self.client.get(f"{VENUES}{venue.pk}/availability/", {"date": day})
        body = response.json()
        self.assertEqual(body["timezone"], "Asia/Almaty")
        self.assertEqual(
            [item["availability"] for item in body["slots"]],
            ["AVAILABLE", "BOOKED", "OWNER_BLOCK", "MATCH_HOLD"],
        )
        self.assertEqual([item["bookable"] for item in body["slots"]], [True, False, False, False])
        self.assertEqual(body["slots"][0]["id"], str(free.pk))
        self.assertEqual(body["slots"][0]["total_price_kzt"], 5000)
        self.assertTrue(body["slots"][0]["starts_at"].endswith("Z"))
        self.assertNotIn("reason", response.content.decode())
        self.assertEqual(self.client.get(f"{VENUES}{venue.pk}/availability/").status_code, 400)

    def test_date_and_availability_filter_use_projected_future_slots_and_exclude_released_claims(self):
        free = self.venue("Free")
        blocked = self.venue("Blocked")
        self.venue("No times")
        released = self.claim(self.slot(free, date_at(hour=11)), ClaimKind.OWNER_BLOCK)
        released.released_at = date_at(hour=10)
        released.save(update_fields=["released_at"])
        slot = self.slot(blocked, date_at(hour=11))
        SlotClaim.objects.create(
            facility=blocked,
            kind=ClaimKind.OWNER_BLOCK,
            starts_at=date_at(hour=11, minute=30),
            ends_at=slot.ends_at,
        )
        for flag, expected in (
            ("true", [str(free.pk)]),
            ("false", [str(blocked.pk)]),
            (None, [str(free.pk), str(blocked.pk)]),
        ):
            query = {"date": date_at().date(), **({"available": flag} if flag else {})}
            body = self.client.get(VENUES, query).json()
            self.assertCountEqual([venue["id"] for venue in body["results"]], expected)


class ManagementTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.city, cls.sport = fixture()
        cls.second = User.objects.create_user(
            "other@example.test", role=Role.OWNER, owner_status=OwnerStatus.PENDING
        )
        cls.admin = User.objects.create_superuser("admin@example.test", display_name="Admin")
        cls.player = User.objects.create_user("player@example.test")
        cls.venue = Facility.objects.create(
            owner=cls.owner,
            city=cls.city,
            name="Managed venue",
            address="Sample",
            hourly_price_kzt=9000,
            verification_status=VerificationStatus.APPROVED,
        )
        cls.venue.sports.add(cls.sport)

    def setUp(self):
        self.owner_client = client_for(self.owner)
        self.other_client = client_for(self.second)
        self.admin_client = client_for(self.admin)
        self.venue_url = f"{OWNER}facilities/{self.venue.pk}/"
        self.slots = self.venue_url + "slots/"
        self.blocks = self.venue_url + "blocks/"

    def test_a26_block_retry_key_release_and_availability(self):
        payload = interval(date_at())
        slot_response = mutate(self.owner_client, "post", self.slots, payload)
        self.assertEqual(slot_response.status_code, 201)
        payload["slot_id"] = slot_response.json()["id"]
        self.assertEqual(mutate(self.owner_client, "post", self.blocks, payload).status_code, 400)
        first = mutate(self.owner_client, "post", self.blocks, payload, key="block-a")
        self.assertEqual(first.status_code, 201)
        replay = mutate(self.owner_client, "post", self.blocks, payload, key="block-a")
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(SlotClaim.objects.count(), 1)
        changed = mutate(
            self.owner_client, "post", self.blocks, {**payload, "reason": "Other"}, key="block-a"
        )
        self.assertEqual(changed.json()["error"]["code"], "IDEMPOTENCY_CONFLICT")
        calendar = f"{VENUES}{self.venue.pk}/availability/"
        query = {"date": date_at().date()}
        self.assertEqual(self.client.get(calendar, query).json()["slots"][0]["availability"], "OWNER_BLOCK")
        target = f"{OWNER}blocks/{first.json()['id']}/"
        self.assertEqual(mutate(self.owner_client, "delete", target).status_code, 204)
        self.assertEqual(mutate(self.owner_client, "delete", target).status_code, 204)
        self.assertEqual(self.client.get(calendar, query).json()["slots"][0]["availability"], "AVAILABLE")
        self.assertIsNotNone(SlotClaim.objects.get().released_at)

    def test_a27_pending_owner_draft_and_ordered_admin_approvals(self):
        create = mutate(
            self.other_client,
            "post",
            OWNER + "facilities/",
            {
                "name": "Owner draft",
                "address": "Fictional venue",
                "description": "Details",
                "city_id": self.city.pk,
                "sport_ids": [self.sport.pk],
                "hourly_price_kzt": 9500,
            },
        )
        self.assertEqual(create.status_code, 201)
        pk = create.json()["id"]
        self.assertEqual(create.json()["verification_status"], "PENDING")
        venue = f"{OWNER}facilities/{pk}/"
        slots = venue + "slots/"
        self.assertEqual(self.client.get(VENUES + pk + "/").status_code, 404)
        self.assertEqual(
            mutate(self.other_client, "post", slots, interval(date_at())).json()["error"]["code"],
            "OWNER_NOT_APPROVED",
        )
        decision = {"decision": "APPROVED"}
        venue_decision = f"{ADMIN}facilities/{pk}/decision/"
        owner_decision = f"{ADMIN}owners/{self.second.pk}/decision/"
        self.assertEqual(mutate(self.admin_client, "post", venue_decision, decision).status_code, 403)
        self.assertEqual(mutate(self.admin_client, "post", owner_decision, decision).status_code, 200)
        self.assertEqual(
            mutate(self.other_client, "post", slots, interval(date_at())).json()["error"]["code"],
            "FACILITY_NOT_APPROVED",
        )
        self.assertEqual(mutate(self.admin_client, "post", venue_decision, decision).status_code, 200)
        self.assertEqual(mutate(self.other_client, "post", slots, interval(date_at())).status_code, 201)
        self.assertEqual(self.client.get(VENUES + pk + "/").status_code, 200)
        self.assertEqual(
            mutate(self.other_client, "patch", venue, {"description": "Updated details"}).json()[
                "verification_status"
            ],
            "PENDING",
        )
        self.assertEqual(self.client.get(VENUES + pk + "/").status_code, 404)

    def test_a28_cross_owner_read_manage_and_release_rejected_without_mutation(self):
        slot_id = mutate(self.owner_client, "post", self.slots, interval(date_at())).json()["id"]
        block_id = mutate(
            self.owner_client, "post", self.blocks, interval(date_at(hour=12)), key="mine"
        ).json()["id"]
        self.assertEqual(self.other_client.get(OWNER + "facilities/").json(), [])
        self.assertEqual(self.other_client.get(self.venue_url).status_code, 404)
        self.assertEqual(
            self.other_client.get(self.venue_url + "schedule/", {"date": date_at().date()}).status_code, 404
        )
        for method, path, data in (
            ("patch", self.venue_url, {"name": "Wrong"}),
            ("patch", f"{OWNER}slots/{slot_id}/", {"is_published": False}),
            ("post", self.blocks, interval(date_at(hour=13))),
            ("delete", f"{OWNER}blocks/{block_id}/", None),
        ):
            self.assertEqual(mutate(self.other_client, method, path, data, key="foreign").status_code, 404)
        self.venue.refresh_from_db()
        self.assertEqual(self.venue.name, "Managed venue")
        self.assertTrue(Slot.objects.get().is_published)
        self.assertIsNone(SlotClaim.objects.get().released_at)

    def test_guests_players_and_owners_cannot_use_wrong_roles_and_csrf_is_required(self):
        self.assertEqual(self.client.get(OWNER + "facilities/").status_code, 401)
        player = client_for(self.player)
        self.assertEqual(player.get(OWNER + "facilities/").status_code, 403)
        self.assertEqual(self.owner_client.get(ADMIN + "owners/").status_code, 403)
        self.assertEqual(self.admin_client.get(OWNER + "facilities/").status_code, 403)
        response = self.owner_client.post(self.slots, interval(date_at()), format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")

    def test_invalid_intervals_overlap_slot_changes_and_working_hours(self):
        for invalid in (
            interval(date_at(day_offset=-1)),
            interval(date_at(hour=8)),
            interval(date_at(hour=21), 120),
            interval(date_at(), -15),
            interval(date_at(), 0),
            {"starts_at": "2027-01-01T10:00:00", "ends_at": "2027-01-01T11:00:00"},
        ):
            with self.subTest(invalid=invalid):
                self.assertEqual(mutate(self.owner_client, "post", self.slots, invalid).status_code, 400)
        first = mutate(self.owner_client, "post", self.slots, interval(date_at()))
        self.assertEqual(first.status_code, 201)
        response = mutate(self.owner_client, "post", self.slots, interval(date_at(minute=30)))
        self.assertEqual(response.json()["error"]["code"], "SLOT_CONFLICT")
        second = mutate(self.owner_client, "post", self.slots, interval(date_at(hour=11)))
        self.assertEqual(second.status_code, 201)
        slot_path = f"{OWNER}slots/{second.json()['id']}/"
        changed = mutate(self.owner_client, "patch", slot_path, {"price_override_kzt": 12000})
        self.assertEqual(changed.json()["total_price_kzt"], 12000)
        withdrawn = mutate(self.owner_client, "patch", slot_path, {"is_published": False})
        self.assertEqual(withdrawn.json()["availability"], "UNAVAILABLE")
        response = mutate(self.owner_client, "patch", self.venue_url, {"opens_at": "10:30"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Slot.objects.count(), 2)

    def test_existing_reservation_claim_protects_slot_and_cannot_be_released_by_owner(self):
        slot_response = mutate(self.owner_client, "post", self.slots, interval(date_at()))
        slot = Slot.objects.get(pk=slot_response.json()["id"])
        claim = SlotClaim.objects.create(
            facility=self.venue,
            slot=slot,
            kind=ClaimKind.PRIVATE,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
        )
        self.assertEqual(
            mutate(
                self.owner_client, "patch", f"{OWNER}slots/{slot.pk}/", {"is_published": False}
            ).status_code,
            409,
        )
        self.assertEqual(
            mutate(self.owner_client, "post", self.blocks, interval(date_at()), key="reserved").status_code,
            409,
        )
        self.assertEqual(mutate(self.owner_client, "delete", f"{OWNER}blocks/{claim.pk}/").status_code, 404)
        self.assertEqual(
            mutate(self.owner_client, "patch", self.venue_url, {"is_active": False}).status_code, 409
        )

    def test_admin_review_reason_and_filters(self):
        url = f"{ADMIN}owners/{self.second.pk}/decision/"
        self.assertEqual(mutate(self.admin_client, "post", url, {"decision": "REJECTED"}).status_code, 400)
        response = mutate(
            self.admin_client, "post", url, {"decision": "REJECTED", "reason": "Documents required"}
        )
        self.assertEqual(response.json()["review_reason"], "Documents required")
        self.assertEqual(len(self.admin_client.get(ADMIN + "owners/", {"status": "REJECTED"}).json()), 1)
        self.assertEqual(
            self.admin_client.get(ADMIN + "facilities/", {"verification_status": "PENDING"}).json(), []
        )


class ScheduleConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.owner, city, sport = fixture()
        self.venue = Facility.objects.create(
            owner=self.owner,
            city=city,
            name="Concurrent",
            hourly_price_kzt=10000,
            verification_status=VerificationStatus.APPROVED,
        )
        self.venue.sports.add(sport)

    def parallel(self, action):
        self.assertEqual(connection.vendor, "postgresql")
        ready = Barrier(2, timeout=10)

        def worker(index):
            close_old_connections()
            try:
                client = client_for(self.owner)
                ready.wait()
                return action(client, index)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(worker, range(2)))

    def test_overlapping_slot_posts_race_and_database_rejects_bypass(self):
        endpoint = f"{OWNER}facilities/{self.venue.pk}/slots/"
        statuses = self.parallel(
            lambda client, index: (
                mutate(client, "post", endpoint, interval(date_at(minute=index * 30))).status_code
            )
        )
        self.assertCountEqual(statuses, [201, 409])
        slot = Slot.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Slot.objects.create(facility=self.venue, starts_at=slot.starts_at, ends_at=slot.ends_at)

    def test_same_key_concurrent_blocks_replay_then_database_rejects_exclusive_claim_bypass(self):
        endpoint = f"{OWNER}facilities/{self.venue.pk}/blocks/"
        responses = self.parallel(
            lambda client, index: mutate(client, "post", endpoint, interval(date_at()), key="same")
        )
        self.assertEqual([response.status_code for response in responses], [201, 201])
        self.assertEqual(responses[0].json(), responses[1].json())
        claim = SlotClaim.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            SlotClaim.objects.create(
                facility=self.venue,
                kind=ClaimKind.OWNER_BLOCK,
                starts_at=claim.starts_at,
                ends_at=claim.ends_at,
            )
