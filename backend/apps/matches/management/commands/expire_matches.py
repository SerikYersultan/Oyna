from datetime import timedelta
from pathlib import Path
from time import monotonic, sleep, time

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils.timezone import now

from apps.accounts.models import AuthAttempt
from apps.matches.models import MatchStatus, OpenMatch
from apps.matches.services import expire_match
from apps.operations.notifications import remind


class Command(BaseCommand):
    help = "Release due open matches and send upcoming reservation reminders."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Run every five seconds.")
        parser.add_argument("--heartbeat", type=Path, help="Update this file after each successful pass.")

    def handle(self, *args, watch, heartbeat, **options):
        last_reminder = None
        while True:
            if watch:
                close_old_connections()
            ids = list(
                OpenMatch.objects.filter(status=MatchStatus.OPEN, cutoff_at__lte=now()).values_list(
                    "pk", flat=True
                )
            )
            count = sum(expire_match(match_id) for match_id in ids)
            if count or not watch:
                self.stdout.write(f"Expired {count} match(es).")
            tick = monotonic()
            if last_reminder is None or tick - last_reminder >= 60:
                remind()
                AuthAttempt.objects.filter(expires_at__lt=now() - timedelta(hours=1)).delete()
                last_reminder = tick
            if heartbeat:
                heartbeat.write_text(str(time()))
            if not watch:
                return
            sleep(5)
