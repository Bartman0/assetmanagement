"""Every scheme uses the Gregorian calendar (docs/plan-remove-nepali-calendar.md, step 1).

Schemes that used the Nepali calendar ('nep') become 'en'. The Gregorian dates were always
stored, so no dates change. The *_np columns stay, unused, until step 4 drops them.
Reversing does not restore 'nep': which schemes had it is not kept.
"""
from django.db import migrations, models


def all_gregorian(apps, schema_editor):
    WaterScheme = apps.get_model('config_pannel', 'WaterScheme')
    changed = WaterScheme.objects.exclude(system_date_format='en').update(system_date_format='en')
    if changed:
        print(f'\n  {changed} scheme(s) switched from the Nepali calendar to Gregorian dates.')


class Migration(migrations.Migration):

    dependencies = [
        ('config_pannel', '0065_nepali_text_for_new_calendar'),
    ]

    operations = [
        migrations.RunPython(all_gregorian, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='waterscheme',
            name='system_date_format',
            field=models.CharField(choices=[('en', 'ENGLISH-AD')], default='en', editable=False, max_length=50),
        ),
        migrations.AlterField(
            model_name='watersupplyrecord',
            name='supply_date_np',
            field=models.CharField(blank=True, max_length=13, null=True),
        ),
        migrations.AlterField(
            model_name='watertestresults',
            name='date_np',
            field=models.CharField(blank=True, max_length=13, null=True),
        ),
    ]
