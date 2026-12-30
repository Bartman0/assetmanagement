"""Step 4 of docs/plan-remove-nepali-calendar.md: drop the Nepali calendar columns.

Nothing has read or written them since step 3. Deploy this only once no app versions from
before the switch are in use, and back up the columns first if the Bikram Sambat text may be
wanted later. Reversing adds the columns back, empty.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('telemetry', '0004_daily_usage_utc_days'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='dailyusage',
            name='date_np',
        ),
    ]
