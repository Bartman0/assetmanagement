"""Step 4 of docs/plan-remove-nepali-calendar.md: drop the Nepali calendar columns.

Nothing has read or written them since step 3. Deploy this only once no app versions from
before the switch are in use, and back up the columns first if the Bikram Sambat text may be
wanted later. Reversing adds the columns back, empty.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0047_maintenance_date_np_nullable'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='componentinfo',
            name='next_action_np',
        ),
        migrations.RemoveField(
            model_name='componentinfolog',
            name='maintenance_date_np',
        ),
    ]
