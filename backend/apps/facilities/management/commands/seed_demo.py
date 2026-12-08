import os
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from apps.accounts.models import OwnerStatus, Role, User
from apps.facilities.models import City, Facility, FacilityPhoto, Sport, VerificationStatus

NAMES = (
    "Arena 01",
    "Urban Pitch",
    "Greenline Football",
    "Northside Arena",
    "The Cage",
    "Central Turf",
    "Parkside Field",
    "East End Arena",
    "West Field",
    "South Pitch",
    "Metro Football",
    "Summit Arena",
    "Goalhouse",
    "Alatau Turf",
    "Corner Club",
    "Riverside Pitch",
    "Next Goal",
    "Matchpoint",
    "Field 19",
    "City Football",
)
DISTRICTS = ("Bostandyk", "Medeu", "Almaly", "Auezov")
PRICES = (12000, 8000, 10000, 9000, 11000, 7000)


class Command(BaseCommand):
    help = (
        "Create the local demo accounts and 20 fictional football facilities without resetting existing data."
    )

    def handle(self, *args, **options):
        if not (settings.DEV_MODE and settings.DEV_SEED):
            raise CommandError("Demo seeding requires both OYNA_DEV_MODE=1 and OYNA_DEV_SEED=1.")
        password = os.environ.get("OYNA_DEMO_PASSWORD", "")
        if len(password) < 12:
            raise CommandError("Set OYNA_DEMO_PASSWORD to a generated password of at least 12 characters.")
        try:
            self.seed(password)
        except IntegrityError as exc:
            raise CommandError(
                "Demo data conflicts with existing records. Existing data was preserved."
            ) from exc
        self.stdout.write(self.style.SUCCESS("Demo fixtures ready: 3 accounts and 20 sample facilities."))

    @transaction.atomic
    def seed(self, password):
        city, _ = City.objects.get_or_create(slug="almaty", defaults={"name": "Almaty"})
        sport, _ = Sport.objects.get_or_create(slug="football", defaults={"name": "Football"})
        for number, role in enumerate(Role, start=1):
            account_id = UUID(f"10000000-0000-4000-8000-{number:012d}")
            email = f"{role.lower()}@demo.example.test"
            defaults = {
                "email": email,
                "display_name": f"Demo {role.label}",
                "city": city,
                "role": role,
                "owner_status": OwnerStatus.APPROVED if role == Role.OWNER else None,
                "is_staff": role == Role.ADMIN,
            }

            def new_password():
                user = User()
                user.set_password(password)
                return user.password

            account, _ = User.objects.get_or_create(
                id=account_id, defaults={**defaults, "password": new_password}
            )
            if account.email != email or account.role != role:
                raise CommandError("A reserved demo account ID belongs to an existing account.")
            if role == Role.OWNER:
                owner = account

        for index, name in enumerate(NAMES):
            district = DISTRICTS[index % len(DISTRICTS)]
            facility, created = Facility.objects.get_or_create(
                id=UUID(f"20000000-0000-4000-8000-{index + 1:012d}"),
                defaults={
                    "owner": owner,
                    "city": city,
                    "name": name,
                    "address": f"{district} · Demo site {index + 1:02d}",
                    "description": "Fictional football pitch for the Oyna demonstration.",
                    "hourly_price_kzt": PRICES[index % len(PRICES)],
                    "verification_status": VerificationStatus.APPROVED,
                    "is_sample": True,
                },
            )
            if not facility.is_sample or facility.owner_id != owner.id:
                raise CommandError("A reserved demo facility ID belongs to an existing venue.")
            if created:
                facility.sports.add(sport)
                FacilityPhoto.objects.create(
                    facility=facility,
                    url=f"/art/pitch-{index % 4 + 1}.svg",
                    alt_text="Illustrated football pitch",
                )
