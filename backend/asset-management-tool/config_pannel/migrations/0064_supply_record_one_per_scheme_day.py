"""One water supply record per scheme and date.

The app already behaves as if this holds: saving a record updates whatever
record the scheme has on that date, and then reads it back with .get(). Before
Phase 0 fixed the scoping bug, saving could move other schemes' records onto a
scheme, so old data may hold duplicates. This migration refuses to run while
any exist, and lists them, rather than deleting data itself.

To find them before deploying:

    SELECT water_scheme_id, supply_date, COUNT(*)
    FROM config_pannel_watersupplyrecord
    GROUP BY water_scheme_id, supply_date
    HAVING COUNT(*) > 1;
"""
from django.db import migrations, models
from django.db.models import Count


def check_no_duplicates(apps, schema_editor):
    WaterSupplyRecord = apps.get_model('config_pannel', 'WaterSupplyRecord')
    duplicates = list(
        WaterSupplyRecord.objects.values('water_scheme_id', 'supply_date')
        .annotate(n=Count('id')).filter(n__gt=1).order_by('water_scheme_id', 'supply_date')
    )
    if duplicates:
        shown = '\n'.join(
            f"  scheme {d['water_scheme_id']}, {d['supply_date']}: {d['n']} records" for d in duplicates[:50])
        more = f'\n  ... and {len(duplicates) - 50} more' if len(duplicates) > 50 else ''
        raise RuntimeError(
            f'{len(duplicates)} scheme/date combinations have more than one water supply record:\n'
            f'{shown}{more}\n'
            'Decide which record to keep for each, delete the others, and run the migration again.')


class Migration(migrations.Migration):

    dependencies = [
        ('config_pannel', '0063_telemetry_fields'),
    ]

    operations = [
        migrations.RunPython(check_no_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='watersupplyrecord',
            constraint=models.UniqueConstraint(
                fields=('water_scheme', 'supply_date'), name='supply_record_one_per_scheme_day'),
        ),
    ]
