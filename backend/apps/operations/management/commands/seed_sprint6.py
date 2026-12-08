from datetime import datetime, time, timedelta
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import cancel, reserve
from apps.community.models import MembershipRequest, RequestKind, Team
from apps.facilities.models import Facility, FacilityPhoto, Slot, VerificationStatus
from apps.facilities.schedule import ALMATY, local_today, overlaps
from apps.facilities.taxonomy import CITY_NAMES, SPORT_NAMES, ensure_taxonomies
from apps.matches.models import MatchStatus, OpenMatch
from apps.operations.models import Complaint, NoticeKind, Review
from apps.operations.notifications import notify, remind
from apps.splits.models import InvitationState, SplitShare

SPORT_AMENITIES = {
    "football": ("Floodlights", "Five-a-side markings"),
    "basketball": ("Adjustable hoops", "Indoor hardwood"),
    "volleyball": ("Adjustable net", "Indoor court"),
    "tennis": ("Hard court", "Court divider"),
    "padel": ("Glass walls", "Equipment rental"),
    "badminton": ("Indoor court", "Net provided"),
}


def stable(label):
    return uuid5(NAMESPACE_URL, f"oyna/sprint-6/{label}")


def day_slot(day, hour):
    start = datetime.combine(day, time(hour), ALMATY)
    return start, start + timedelta(hours=1)


class Command(BaseCommand):
    help = "Seed local fictional multi-sport venues and Sprint 6 demonstration activity."

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEV_MODE and settings.DEV_SEED and settings.MOCK_PAYMENTS):
            raise CommandError("Local demo and mock-payment flags must be enabled.")
        call_command("seed_sprint5", stdout=self.stdout)
        owner = User.objects.get(email="owner@demo.example.test")
        player = User.objects.get(email="sprint5.captain@example.test")
        teammate = User.objects.get(email="sprint5.player@example.test")
        venues = self.catalog(owner)
        demo = venues["astana-padel"]
        self.activity(demo, player, teammate)
        self.invitations(player, teammate)
        if not OpenMatch.objects.filter(
            title="Demo · Ten-player kickoff",
            status=MatchStatus.CONFIRMED,
            claim__facility__is_sample=True,
        ).exists():
            call_command("demo_matches", "--run", stdout=self.stdout)
        remind()
        self.stdout.write("18 fictional multisport venues in three cities are ready.")
        self.stdout.write(f"Padel sample /facilities/{demo.pk}")
        self.stdout.write(f"Reviews /facilities/{demo.pk}/reviews")
        self.stdout.write(f"Analytics /owner/analytics?facility={demo.pk}")
        self.stdout.write(
            "Player sprint5.captain@example.test · Owner owner@demo.example.test · Admin admin@demo.example.test"
        )

    def invitations(self, captain, invitee):
        team = Team.objects.select_for_update(no_key=True).get(
            pk=uuid5(NAMESPACE_URL, "oyna-sprint5-team-city")
        )
        if (
            team.captain_id == captain.pk
            and not team.memberships.filter(player=invitee, left_at__isnull=True).exists()
            and not team.requests.filter(player=invitee, status="PENDING").exists()
        ):
            row, created = MembershipRequest.objects.get_or_create(
                pk=stable("team-invitation"),
                defaults={
                    "team": team,
                    "player": invitee,
                    "kind": RequestKind.INVITATION,
                },
            )
            if created:
                notify(
                    [invitee.pk],
                    NoticeKind.TEAM_INVITED,
                    f"team-invited:{row.pk}",
                    team.name,
                    "/community/requests",
                )
        shares = SplitShare.objects.filter(
            player=invitee,
            group__booking__player=captain,
            group__booking__claim__facility__is_sample=True,
            group__booking__status="CONFIRMED",
            invitation_status=InvitationState.INVITED,
        ).select_related("group__booking")
        for share in shares:
            notify(
                [invitee.pk],
                NoticeKind.SPLIT_INVITED,
                f"split-invited:{share.pk}",
                share.group.booking.venue_snapshot["name"],
                f"/splits/{share.group_id}",
            )

    def catalog(self, owner):
        cities, sports = ensure_taxonomies()
        result = {}
        today = local_today()
        for city, city_name in CITY_NAMES.items():
            for index, (sport, sport_name) in enumerate(SPORT_NAMES.items()):
                first, second = SPORT_AMENITIES[sport]
                slug = f"{city}-{sport}"
                venue, created = Facility.objects.get_or_create(
                    pk=stable(slug),
                    defaults={
                        "owner": owner,
                        "city": cities[city],
                        "name": f"Demo {city_name} {sport_name}",
                        "address": f"Fictional court · {city_name}",
                        "is_sample": True,
                        "verification_status": VerificationStatus.APPROVED,
                        "hourly_price_kzt": 6500 + 900 * index,
                        "description": f"A fictional {sport_name.lower()} venue in the Oyna demonstration.",
                        "amenities": [first, second, "Changing rooms"],
                    },
                )
                if not venue.is_sample or venue.owner_id != owner.pk:
                    raise CommandError("A reserved venue ID conflicts with existing data.")
                if created:
                    venue.sports.add(sports[sport])
                    photo = FacilityPhoto(
                        facility=venue,
                        url="/art/pitch-1.svg" if sport == "football" else f"/art/court-{sport}.png",
                        alt_text=f"Illustration of a {sport_name.lower()} court",
                    )
                    photo.full_clean()
                    photo.save()
                result[slug] = venue
                for offset in range(1, 8):
                    for hour in (10, 14, 19):
                        start, end = day_slot(today + timedelta(days=offset), hour)
                        if not overlaps(venue.slots.all(), start, end).exists():
                            Slot.objects.create(facility=venue, starts_at=start, ends_at=end)
        return result

    def activity(self, venue, player, teammate):
        today = local_today()
        for index, (days, hour, actor, status) in enumerate(
            (
                (-3, 10, player, "completed"),
                (-2, 19, teammate, "completed"),
                (-1, 14, player, "cancelled"),
                (-4, 17, player, "to-review"),
                (0, 19, player, "upcoming"),
            )
        ):
            if status == "upcoming":
                start = datetime.combine(today, time(19), ALMATY)
                from django.utils import timezone

                now = timezone.now()
                start = start if start > now + timedelta(minutes=30) else start + timedelta(days=1)
                end = start + timedelta(hours=1)
                slot, _ = Slot.objects.get_or_create(facility=venue, starts_at=start, ends_at=end)
            else:
                start, end = day_slot(today + timedelta(days=days), hour)
                slot, _ = Slot.objects.get_or_create(
                    pk=stable(f"past-slot:{index}"),
                    defaults={
                        "facility": venue,
                        "starts_at": start,
                        "ends_at": end,
                    },
                )
            with patch(
                "apps.bookings.services.business_now", return_value=slot.starts_at - timedelta(days=1)
            ):
                result, _ = reserve(actor.pk, {"slot_id": slot.pk}, f"sprint6-booking:{slot.pk}")
                if status == "cancelled":
                    cancel(actor.pk, result["id"], f"sprint6-cancel:{slot.pk}")
            if status == "completed":
                booking = Booking.objects.get(pk=result["id"])
                review, _ = Review.objects.get_or_create(
                    booking=booking,
                    author=actor,
                    defaults={
                        "rating": 5 - index,
                        "text": "Synthetic review for the demo court. Booking and check-in were straightforward.",
                        "is_sample": True,
                        "owner_reply": "Thank you for trying the demonstration court." if index == 0 else "",
                    },
                )
                if index == 0:
                    Complaint.objects.get_or_create(
                        pk=stable("review-report"),
                        defaults={
                            "reporter": teammate,
                            "review": review,
                            "reason": "Synthetic moderation example for the administrator workspace.",
                        },
                    )
