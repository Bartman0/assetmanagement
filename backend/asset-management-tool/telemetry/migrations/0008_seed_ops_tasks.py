"""Schedule the operations tasks in django_celery_beat (docs/plan-mqtt-ingestion.md, phase 8).

- telemetry.ingest_health every 5 minutes;
- telemetry.retention daily at 02:30 UTC.
"""
from django.db import migrations

HEALTH = 'telemetry.ingest_health'
RETENTION = 'telemetry.retention'


def seed(apps, schema_editor):
    IntervalSchedule = apps.get_model('django_celery_beat', 'IntervalSchedule')
    CrontabSchedule = apps.get_model('django_celery_beat', 'CrontabSchedule')
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')
    every_5_minutes, _ = IntervalSchedule.objects.get_or_create(every=5, period='minutes')
    nightly, _ = CrontabSchedule.objects.get_or_create(
        minute='30', hour='2', day_of_week='*', day_of_month='*', month_of_year='*', timezone='UTC')
    # get_or_create: keep existing rows, including changes made in the admin.
    PeriodicTask.objects.get_or_create(
        name=HEALTH,
        defaults={'task': HEALTH, 'interval': every_5_minutes, 'enabled': True,
                  'description': 'Mail the operators when no TokenTap message arrived for an hour, and when '
                                 'messages arrive again.'})
    PeriodicTask.objects.get_or_create(
        name=RETENTION,
        defaults={'task': RETENTION, 'crontab': nightly, 'enabled': True,
                  'description': 'Delete raw TokenTap readings received more than 13 months ago.'})


def unseed(apps, schema_editor):
    apps.get_model('django_celery_beat', 'PeriodicTask').objects.filter(name__in=[HEALTH, RETENTION]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('telemetry', '0007_ops_outage_and_retention_index'),
        ('django_celery_beat', '0015_edit_solarschedule_events_choices'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
