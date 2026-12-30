"""Step 4 of docs/plan-remove-nepali-calendar.md: drop the Nepali calendar columns and WaterScheme.timezone (telemetry uses UTC days).

Nothing has read or written them since step 3. Deploy this only once no app versions from
before the switch are in use, and back up the columns first if the Bikram Sambat text may be
wanted later. Reversing adds the columns back, empty (system_date_format as 'en', timezone as Asia/Kathmandu).
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('config_pannel', '0066_gregorian_calendar_only'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='waterscheme',
            name='system_date_format',
        ),
        migrations.RemoveField(
            model_name='waterscheme',
            name='timezone',
        ),
        migrations.RemoveField(
            model_name='watersupplyrecord',
            name='supply_date_np',
        ),
        migrations.RemoveField(
            model_name='watertestresults',
            name='date_np',
        ),
    ]
