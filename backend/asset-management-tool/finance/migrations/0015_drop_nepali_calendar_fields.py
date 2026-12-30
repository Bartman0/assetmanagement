"""Step 4 of docs/plan-remove-nepali-calendar.md: drop the Nepali calendar columns.

Nothing has read or written them since step 3. Deploy this only once no app versions from
before the switch are in use, and back up the columns first if the Bikram Sambat text may be
wanted later. Reversing adds the columns back, empty.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0014_auto_20220209_0531'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='expenditure',
            name='date_np',
        ),
        migrations.RemoveField(
            model_name='income',
            name='date_np',
        ),
    ]
