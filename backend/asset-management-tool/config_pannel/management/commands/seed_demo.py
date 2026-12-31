"""Fill an EMPTY development database with fixed demo data.

    python manage.py seed_demo --not-production

Two water schemes with every kind of record, a superuser, and per scheme an
administrator and a caretaker, all with the same known password
(asset_management_system/demo_data.py, shared with the API contract test).
For the browser smoke run of the web app (docs/plan-react-upgrade.md, step 0).

Because every account gets a published password, it refuses to run unless
the database has no water schemes and no users, and unless --not-production
is given.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from asset_management_system.demo_data import PASSWORD, build_data
from config_pannel.models import WaterScheme
from users.models import Users


class Command(BaseCommand):
    help = 'Fill an empty development database with demo schemes and users (known password). Never on production.'

    def add_arguments(self, parser):
        parser.add_argument('--not-production', action='store_true',
                            help='Confirm this is not a production database. Required.')

    def handle(self, *args, not_production, **options):
        if not not_production:
            raise CommandError('Every demo account gets a published password. Run with --not-production, '
                               'and only on a development or test database.')
        if WaterScheme.objects.exists() or Users.objects.exists():
            raise CommandError('The database already has water schemes or users; seed_demo only fills an empty one.')
        with transaction.atomic():
            roles = build_data()
        self.stdout.write('Demo data created. Log in with password %r as:' % PASSWORD)
        for role, (user, scheme) in roles.items():
            if user is not None:
                where = f'scheme "{scheme.scheme_name}" (slug {scheme.slug})' if scheme else 'no scheme'
                self.stdout.write(f'  {user.username:15} {role:10} {where}')
