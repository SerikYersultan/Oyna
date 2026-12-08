from django.core.management.base import BaseCommand
from django.db import transaction

from apps.facilities.taxonomy import ensure_taxonomies


class Command(BaseCommand):
    help = "Add the supported public city and sport lookup values without creating demo records."

    @transaction.atomic
    def handle(self, *args, **options):
        cities, sports = ensure_taxonomies()
        self.stdout.write(f"Lookup values ready for {len(cities)} cities and {len(sports)} sports.")
