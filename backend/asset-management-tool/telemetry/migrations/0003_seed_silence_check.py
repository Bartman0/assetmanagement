"""Schedule telemetry.silence_check every 15 minutes in django_celery_beat.

Beat runs with the database scheduler (CELERY_BEAT_SCHEDULER), so the
schedule lives in the database and can be changed or switched off in the admin.
"""
from django.db import migrations

NAME = 'telemetry.silence_check'


def seed(apps, schema_editor):
    IntervalSchedule = apps.get_model('django_celery_beat', 'IntervalSchedule')
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')
    every_15_min, _ = IntervalSchedule.objects.get_or_create(every=15, period='minutes')
    # get_or_create: keep an existing row, including changes made in the admin.
    PeriodicTask.objects.get_or_create(
        name=NAME,
        defaults={'task': NAME, 'interval': every_15_min, 'enabled': True,
                  'description': 'Open "silent" alerts for TokenTap devices that stopped reporting.'})


def unseed(apps, schema_editor):
    apps.get_model('django_celery_beat', 'PeriodicTask').objects.filter(name=NAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('telemetry', '0002_device_home_position'),
        ('django_celery_beat', '0015_edit_solarschedule_events_choices'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
