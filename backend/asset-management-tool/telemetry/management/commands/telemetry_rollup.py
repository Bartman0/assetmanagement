"""Recalculate the daily volume per tap for the last N UTC days.

    python manage.py telemetry_rollup --days 10

The hourly task (telemetry.daily_rollup) only covers today and yesterday. Run
this after Celery or beat was down for longer; see docs/runbook-tokentap.md.
Days already complete are calculated again with the same result; supply
records entered by hand are never overwritten.
"""
from django.core.management.base import BaseCommand, CommandError

from telemetry import rollup


class Command(BaseCommand):
    help = 'Recalculate the TokenTap daily volume per tap (and telemetry supply records) for the last N days.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=2, help='How many UTC days, counting today (default 2).')

    def handle(self, *args, days, **options):
        if not 1 <= days <= 400:
            raise CommandError('--days must be between 1 and 400')
        rows, records = rollup.rollup(days=days)
        self.stdout.write(f'{rows} daily usage row(s) and {records} supply record(s) written for {days} day(s)')
