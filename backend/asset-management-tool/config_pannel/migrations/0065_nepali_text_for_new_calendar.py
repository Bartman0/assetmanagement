"""No longer does anything.

This migration used to rewrite the stored Nepali date text (supply_date_np, date_np,
next_action_np, maintenance_date_np) from the nepali-datetime 1.0.7 calendar to 1.0.8.5.
Since the Nepali calendar was removed (docs/plan-remove-nepali-calendar.md) that text is
no longer read or written, and nepali-datetime is no longer installed. The migration is
kept so that databases which already ran it, and the migrations that follow, keep a
consistent history.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('config_pannel', '0064_supply_record_one_per_scheme_day'),
        ('finance', '0014_auto_20220209_0531'),
        ('maintenance', '0046_auto_20220906_1357'),
    ]

    operations = [
        migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop),
    ]
