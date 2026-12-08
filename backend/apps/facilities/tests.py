from io import StringIO
from os import environ
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import OwnerStatus, Role, User

from .models import City, Facility, FacilityPhoto, Sport, VerificationStatus

CATALOG = "/api/v1/facilities/"


def seed():
    with (
        override_settings(DEV_MODE=True, DEV_SEED=True),
        patch.dict(environ, OYNA_DEMO_PASSWORD="Fixture!Pass-9934"),
    ):
        call_command("seed_demo", stdout=StringIO())


class CatalogTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.owner = User.objects.get(role=Role.OWNER)
        cls.city = City.objects.get()
        cls.sport = Sport.objects.get()

    def facility(self, **overrides):
        fields = {
            "owner": self.owner,
            "city": self.city,
            "name": "Fixture",
            "address": "Fixture address",
            "hourly_price_kzt": 5000,
            "verification_status": VerificationStatus.APPROVED,
        }
        facility = Facility.objects.create(**(fields | overrides))
        facility.sports.add(self.sport)
        return facility

    def test_a04_catalog_hides_ineligible_facilities_and_owner_data(self):
        self.facility(is_active=False)
        self.facility(verification_status=VerificationStatus.PENDING)
        for status, active in (
            (OwnerStatus.PENDING, True),
            (OwnerStatus.REJECTED, True),
            (OwnerStatus.APPROVED, False),
        ):
            owner = User.objects.create_user(
                f"{status.lower()}@example.test",
                role=Role.OWNER,
                owner_status=status,
                is_active=active,
            )
            self.facility(owner=owner)
        self.facility().sports.clear()
        self.facility(owner=User.objects.get(role=Role.PLAYER))
        response = self.client.get(CATALOG)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 20)
        self.assertEqual(len(body["results"]), 20)
        self.assertTrue(all(venue["is_sample"] for venue in body["results"]))
        first = body["results"][0]
        self.assertEqual(first["name"], "Arena 01")
        self.assertEqual(first["hourly_price_kzt"], 12000)
        self.assertEqual(first["city"], {"slug": "almaty", "name": "Almaty"})
        self.assertEqual(first["sports"], [{"slug": "football", "name": "Football"}])
        self.assertNotIn("owner", first)
        self.assertNotIn(self.owner.email, response.content.decode())

    def test_a05_no_visible_facilities(self):
        Facility.objects.update(is_active=False)
        self.facility(verification_status=VerificationStatus.REJECTED)
        self.assertEqual(
            self.client.get(CATALOG).json(), {"count": 0, "next": None, "previous": None, "results": []}
        )

    def test_pagination_is_stable_and_rejects_nonexistent_pages(self):
        base = self.client.get(CATALOG).json()
        first = self.client.get(CATALOG, {"page_size": 7}).json()
        second = self.client.get(CATALOG, {"page_size": 7, "page": 2}).json()
        self.assertEqual(first["results"] + second["results"], base["results"][:14])
        self.assertIsNotNone(second["previous"])
        self.assertEqual(self.client.get(CATALOG, {"page": 999}).status_code, 404)

    def test_seed_is_deterministic_with_no_existing_record_reset(self):
        before = tuple(Facility.objects.values_list("id", flat=True))
        stored_password = self.owner.password
        Facility.objects.filter(pk=before[0]).update(is_active=False)
        seed()
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.password, stored_password)
        self.assertEqual(tuple(Facility.objects.values_list("id", flat=True)), before)
        self.assertFalse(Facility.objects.get(pk=before[0]).is_active)
        self.assertEqual(FacilityPhoto.objects.count(), 20)
        self.assertEqual(User.objects.count(), 3)

    @override_settings(DEV_MODE=False, DEV_SEED=True)
    def test_seed_is_blocked_outside_development(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())

    def test_lookups_and_health(self):
        self.assertEqual(
            self.client.get("/api/v1/cities/").json(),
            [{"id": self.city.pk, "slug": "almaty", "name": "Almaty"}],
        )
        self.assertEqual(
            self.client.get("/api/v1/sports/").json(),
            [{"id": self.sport.pk, "slug": "football", "name": "Football"}],
        )
        self.assertEqual(self.client.get("/api/v1/health/").json(), {"status": "ok"})

    def test_unsafe_photo_urls_are_not_exposed(self):
        facility = Facility.objects.first()
        FacilityPhoto.objects.filter(facility=facility).update(url="//untrusted.example.test/image.png")
        first = self.client.get(CATALOG).json()["results"][0]
        self.assertIsNone(first["cover_photo_url"])
