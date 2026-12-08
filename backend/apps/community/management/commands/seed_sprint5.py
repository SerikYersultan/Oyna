import os
from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, User
from apps.bookings.models import Booking
from apps.bookings.services import reserve
from apps.community.models import MemberRole, Membership, Profile, Team
from apps.facilities.models import Facility, Slot
from apps.facilities.schedule import ALMATY, local_today
from apps.pricing.models import RateRule
from apps.splits.models import SplitGroup, SplitMode
from apps.splits.services import create

ROSTER = (
    ("captain", "Demo Amina", "ADVANCED", ["midfielder", "forward"], ["1-evening", "5-evening"], "mint"),
    ("player", "Demo Daniyar", "ADVANCED", ["forward"], ["1-evening", "5-evening"], "sky"),
    ("wing", "Demo Mira", "INTERMEDIATE", ["forward", "defender"], ["5-evening"], "violet"),
    ("keeper", "Demo Samat", "BEGINNER", ["goalkeeper"], ["0-morning"], "mint"),
)


class Command(BaseCommand):
    help = "Seed labeled local-only Sprint 5 players, teams, rates, booking and split invitations."

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.environ.get("OYNA_DEMO_PASSWORD", "")
        if not settings.DEV_MODE or not settings.DEV_SEED or len(password) < 12:
            raise CommandError("Enable local development and demo seeding, and set OYNA_DEMO_PASSWORD.")
        venue = (
            Facility.objects.public()
            .filter(is_sample=True, sports__slug="football", opens_at__lte=time(17), closes_at__gte=time(20))
            .order_by("name", "pk")
            .first()
        )
        if venue is None:
            raise CommandError("Run seed_demo first to create fictional Almaty facilities.")
        players = {}
        for key, name, level, positions, availability, avatar in ROSTER:
            email = f"sprint5.{key}@example.test"
            user = User.objects.filter(
                pk=uuid5(NAMESPACE_URL, f"oyna-sprint5-player-{key}"), email=email
            ).first()
            if user is None:
                if User.objects.filter(email=email).exists():
                    raise CommandError(f"The demo identity {email} is already in use.")
                user = User.objects.create_user(
                    email,
                    password,
                    id=uuid5(NAMESPACE_URL, f"oyna-sprint5-player-{key}"),
                    display_name=name,
                    role=Role.PLAYER,
                )
            profile, new = Profile.objects.get_or_create(
                player=user,
                defaults={
                    "display_name": name,
                    "city": venue.city,
                    "level": level,
                    "positions": positions,
                    "availability": availability,
                    "avatar": avatar,
                    "is_public": True,
                    "is_sample": True,
                    "about": "Synthetic player profile for the Oyna local demonstration.",
                },
            )
            if new:
                profile.sports.set(venue.sports.filter(slug="football"))
            players[key] = user

        sport = venue.sports.get(slug="football")
        captain = players["captain"]
        for slug, label, recruiting in [
            ("city", "Demo City Rovers", True),
            ("park", "Demo Park Athletic", False),
        ]:
            team, new = Team.objects.get_or_create(
                pk=uuid5(NAMESPACE_URL, f"oyna-sprint5-team-{slug}"),
                defaults={
                    "captain": captain,
                    "name": label,
                    "city": venue.city,
                    "sport": sport,
                    "description": "Fictional five-a-side team. Evening sessions in Almaty.",
                    "level": "ADVANCED",
                    "positions": ["forward", "midfielder"],
                    "availability": ["1-evening", "5-evening"],
                    "is_sample": True,
                    "recruiting": recruiting,
                },
            )
            if new:
                Membership.objects.create(team=team, player=captain, role=MemberRole.CAPTAIN)
                if slug == "park":
                    Membership.objects.create(team=team, player=players["keeper"], role=MemberRole.MEMBER)

        today = local_today()
        monday = today + timedelta(days=28 - today.weekday())
        for weekday, label, start, end, price in [
            (0, "Demo weekday off-peak", 540, 1020, 7200),
            (0, "Demo evening peak", 1020, 1260, 12451),
            (5, "Demo weekend fixtures", 600, 1200, 11000),
        ]:
            RateRule.objects.get_or_create(
                pk=uuid5(NAMESPACE_URL, f"oyna-sprint5-rate-{label}-{monday}"),
                defaults={
                    "facility": venue,
                    "label": label,
                    "weekday": weekday,
                    "start_minute": start,
                    "end_minute": end,
                    "enabled": True,
                    "priority": 17,
                    "effective_from": monday,
                    "effective_through": monday + timedelta(days=6),
                    "hourly_price_kzt": price,
                },
            )
        start = datetime.combine(monday, time(19), ALMATY)
        slot, _ = Slot.objects.get_or_create(
            facility=venue,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )
        existing = Booking.objects.filter(claim__slot=slot, player=captain).first()
        if existing is None:
            result, _ = reserve(captain.pk, {"slot_id": slot.pk}, f"sprint5-booking:{monday}")
            booking_id = result["id"]
        else:
            booking_id = str(existing.pk)
        group = SplitGroup.objects.filter(booking_id=booking_id).first()
        if group is None:
            result, _ = create(
                captain.pk,
                booking_id,
                {
                    "mode": SplitMode.EQUAL,
                    "invitees": [players["player"].pk, players["wing"].pk],
                    "shares": [],
                },
                f"sprint5-split:{monday}",
            )
            group_id = result["id"]
        else:
            group_id = str(group.pk)
        self.stdout.write(self.style.SUCCESS("Sprint 5 demonstration data is ready."))
        self.stdout.write(f"Community captain: {captain.email}\nSplit participant: {players['player'].email}")
        self.stdout.write(
            f"Pricing: /owner/pricing?venue={venue.pk} · {venue.name} · preview {monday} at 19:00"
        )
        self.stdout.write(f"Private booking: /bookings/{booking_id}\nBooking split: /splits/{group_id}")
