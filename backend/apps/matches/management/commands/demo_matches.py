import os
from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import now

from apps.accounts.models import Role, User
from apps.facilities.models import Facility
from apps.facilities.schedule import ALMATY, active_claims, local_today, overlaps
from apps.facilities.scheduling_service import publish_slot
from apps.matches.models import MatchStatus, OpenMatch, PaymentEvent, PaymentStatus
from apps.matches.services import expire_match, join, publish, simulate


class Command(BaseCommand):
    help = "Prepare a local ten-player match and an incomplete match, or run the demonstration end to end."

    def add_arguments(self, parser):
        parser.add_argument(
            "--run",
            action="store_true",
            help="Join and pay through services, then advance the incomplete fixture to its cutoff.",
        )
        parser.add_argument(
            "--short-cutoff",
            action="store_true",
            help="Prepare one partially paid match with a real cutoff 20 seconds away for scheduler verification.",
        )

    def handle(self, *args, run, short_cutoff, **options):
        if not (settings.DEV_MODE and settings.DEV_SEED and settings.MOCK_PAYMENTS):
            raise CommandError("Demo matches require local development, seed and mock payment flags.")
        if run and short_cutoff:
            raise CommandError("Choose one demonstration mode.")
        password = os.environ.get("OYNA_DEMO_PASSWORD", "")
        if len(password) < 12:
            raise CommandError("Set the local demo password before running this command.")
        players = self.players(password)
        venue = (
            Facility.objects.public()
            .filter(is_sample=True, name="Arena 01", owner__email="owner@demo.example.test")
            .first()
        )
        if not venue:
            raise CommandError("An approved Arena 01 sample venue is required. Run seed_demo first.")
        if short_cutoff:
            record = self.prepare(venue, "Scheduler demonstration", short_cutoff=True)
            result, _ = join(players[0].pk, record.pk, f"demo-scheduler-join-{record.pk}")
            simulate(
                players[0].pk,
                result["payment_id"],
                {
                    "outcome": "SUCCESS",
                    "event_key": f"demo-scheduler-{result['payment_id']}",
                },
                f"demo-scheduler-pay-{record.pk}",
            )
            self.stdout.write(str(record.pk))
            return
        for title, count in (("Demo · Ten-player kickoff", 10), ("Demo · Incomplete match", 8)):
            match = self.prepare(venue, title)
            self.stdout.write(f"{match.title} http://localhost:8080/matches/{match.pk}")
            if not run:
                continue
            for player in players[:count]:
                result, _ = join(player.pk, match.pk, f"demo-join-{match.pk}")
                simulate(
                    player.pk,
                    result["payment_id"],
                    {"outcome": "SUCCESS", "event_key": f"demo-{result['payment_id']}"},
                    f"demo-pay-{match.pk}",
                )
            if count < 10:
                expire_match(match.pk, at=match.cutoff_at)
            match.refresh_from_db()
            if count == 10 and (match.status != MatchStatus.CONFIRMED or not hasattr(match, "booking")):
                raise CommandError("The ten-player demonstration did not settle.")
            if count < 10:
                refunds = PaymentEvent.objects.filter(
                    payment__participation__match=match,
                    payment__status=PaymentStatus.REFUNDED,
                    event_type="REFUND",
                ).count()
                if match.status != MatchStatus.EXPIRED or refunds != count:
                    raise CommandError(
                        "The incomplete demonstration did not expire and refund all paid places."
                    )
                self.stdout.write(f"EXPIRED with {refunds} mock refunds and a released claim.")
            else:
                self.stdout.write(f"CONFIRMED with group booking {match.booking.pk}.")

    @staticmethod
    def players(password):
        result = []
        for number in range(1, 11):
            email = f"match-player-{number:02d}@demo.example.test"
            identifier = uuid5(NAMESPACE_URL, f"oyna/sprint-4/{email}")
            player = User.objects.filter(email=email).first()
            if not player:
                player = User.objects.create_user(
                    email, password, id=identifier, display_name=f"Demo Match Player {number:02d}"
                )
            if player.pk != identifier or player.role != Role.PLAYER or not player.is_active:
                raise CommandError("A reserved match demo account conflicts with existing data.")
            result.append(player)
        return result

    @staticmethod
    def prepare(venue, title, *, short_cutoff=False):
        if not short_cutoff:
            reusable = OpenMatch.objects.filter(
                claim__facility=venue,
                status=MatchStatus.OPEN,
                title=title,
                cutoff_at__gt=now(),
                participations__isnull=True,
            ).first()
            if reusable:
                return reusable
        for offset in range(1, 31):
            for hour in (15, 16, 18, 19, 20):
                start = datetime.combine(local_today() + timedelta(days=offset), time(hour), ALMATY)
                end = start + timedelta(hours=1)
                if start.time() < venue.opens_at or end.time() > venue.closes_at:
                    continue
                if overlaps(active_claims(venue.pk), start, end).exists():
                    continue
                slot = venue.slots.filter(starts_at=start, ends_at=end, is_published=True).first()
                if not slot:
                    if overlaps(venue.slots.all(), start, end).exists():
                        continue
                    row = publish_slot(venue.owner_id, venue.pk, {"starts_at": start, "ends_at": end})
                    slot = venue.slots.get(pk=row["id"])
                if not short_cutoff and OpenMatch.objects.filter(claim__slot=slot).exists():
                    continue
                cutoff = now() + timedelta(seconds=20) if short_cutoff else start - timedelta(minutes=30)
                result, _ = publish(
                    venue.owner_id,
                    {
                        "slot_id": slot.pk,
                        "cutoff_at": cutoff,
                        "total_price_kzt": 10000,
                        "title": title,
                    },
                    f"demo-match-{uuid5(NAMESPACE_URL, str(slot.pk) + cutoff.isoformat())}",
                )
                return OpenMatch.objects.get(pk=result["id"])
        raise CommandError("No unclaimed demo interval was found.")
