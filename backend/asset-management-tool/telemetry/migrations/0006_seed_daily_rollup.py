"""Schedule telemetry.daily_rollup every hour in django_celery_beat (docs/plan-mqtt-ingestion.md, phase 5)."""
from django.db import migrations

NAME = 'telemetry.daily_rollup'


def seed(apps, schema_editor):
    IntervalSchedule = apps.get_model('django_celery_beat', 'IntervalSchedule')
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')
    hourly, _ = IntervalSchedule.objects.get_or_create(every=1, period='hours')
    # get_or_create: keep an existing row, including changes made in the admin.
    PeriodicTask.objects.get_or_create(
        name=NAME,
        defaults={'task': NAME, 'interval': hourly, 'enabled': True,
                  'description': "Recalculate today's and yesterday's TokenTap volume per tap and scheme."})


def unseed(apps, schema_editor):
    apps.get_model('django_celery_beat', 'PeriodicTask').objects.filter(name=NAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('telemetry', '0005_drop_nepali_calendar_fields'),
        ('django_celery_beat', '0015_edit_solarschedule_events_choices'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
