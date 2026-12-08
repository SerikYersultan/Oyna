from datetime import datetime, time, timedelta
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.facilities.models import ClaimKind, Facility, FacilityPhoto, Slot, SlotClaim
from apps.facilities.schedule import ALMATY, active_claims, overlaps

HOURS = (10, 11, 12, 14, 17)


class Command(BaseCommand):
    help = "Extend local demonstration schedules and add illustrative venue details."

    def handle(self, *args, **options):
        if not (settings.DEV_MODE and settings.DEV_SEED):
            raise CommandError("Schedule seeding requires local demonstration mode.")
        owner_id = UUID("10000000-0000-4000-8000-000000000002")
        created = 0
        current = timezone.now()
        today = timezone.localdate(current, ALMATY)
        for index in range(1, 21):
            venue_id = UUID(f"20000000-0000-4000-8000-{index:012d}")
            with transaction.atomic():
                User.objects.select_for_update().get(pk=owner_id)
                venue = (
                    Facility.objects.public()
                    .select_for_update(of=("self",))
                    .filter(
                        pk=venue_id,
                        owner_id=owner_id,
                        is_sample=True,
                    )
                    .first()
                )
                if venue:
                    self.enrich(venue, index)
                    if index <= 8:
                        created += self.add_slots(venue, index, today, current)
        self.stdout.write(self.style.SUCCESS(f"Demo schedules ready. Added {created} upcoming slots."))

    def enrich(self, venue, index):
        if venue.description != "Fictional football pitch for the Oyna demonstration.":
            return
        venue.description = (
            f"{venue.name} is an illustrated five-a-side football venue in the Almaty demonstration catalog. "
            "Browse the sample schedule to compare times and hourly prices."
        )
        if not venue.amenities:
            venue.amenities = (
                ["Changing rooms", "Floodlights", "Equipment storage"]
                if index % 2
                else [
                    "Floodlights",
                    "Player benches",
                    "Water station",
                ]
            )
        venue.save(update_fields=["description", "amenities", "updated_at"])
        # An original prototype illustration of an alternate layout, with no real venue imagery.
        FacilityPhoto.objects.get_or_create(
            facility=venue,
            display_order=1,
            defaults={
                "url": f"/art/pitch-{(index + 1) % 4 + 1}.svg",
                "alt_text": "Illustrated alternate pitch view",
            },
        )

    def add_slots(self, venue, index, today, current):
        created = 0
        for offset in range(10):
            day = today + timedelta(days=offset)
            for hour in HOURS:
                if time(hour) < venue.opens_at or time(hour + 1) > venue.closes_at:
                    continue
                start = datetime.combine(day, time(hour), ALMATY)
                end = start + timedelta(hours=1)
                if start <= current or overlaps(venue.slots.all(), start, end).exists():
                    continue
                if overlaps(active_claims(venue.pk), start, end).exists():
                    continue
                slot = Slot.objects.create(facility=venue, starts_at=start, ends_at=end)
                created += 1
                if index == 1 and offset == 1 and hour == 12:
                    SlotClaim.objects.create(
                        facility=venue,
                        slot=slot,
                        kind=ClaimKind.OWNER_BLOCK,
                        starts_at=start,
                        ends_at=end,
                        reason="Illustrative maintenance window",
                    )
        return created
