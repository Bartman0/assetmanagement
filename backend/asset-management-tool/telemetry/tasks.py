import logging

from celery import shared_task

from . import alerts
from .models import Reading

log = logging.getLogger(__name__)


@shared_task(name='telemetry.process_reading', ignore_result=True)
def process_reading(reading_id):
    """Check a newly stored reading against the alert rules (telemetry/alerts.py).

    The ingest service enqueues this for every reading it stores.
    """
    reading = Reading.objects.select_related('device__water_scheme').filter(pk=reading_id).first()
    if reading is None:  # deleted meanwhile, e.g. by retention
        return
    alerts.check_reading(reading)


@shared_task(name='telemetry.silence_check', ignore_result=True)
def silence_check():
    """Open "silent" alerts for devices that stopped reporting. Seeded in django_celery_beat, every 15 minutes."""
    opened = alerts.check_silence()
    if opened:
        log.info('silence check: %d alert(s) opened', opened)


@shared_task(name='telemetry.daily_rollup', ignore_result=True)
def daily_rollup():
    """Recalculate today's and yesterday's volume per tap (telemetry/rollup.py). Seeded in django_celery_beat, hourly."""
    from . import rollup
    rows, records = rollup.rollup()
    log.info('daily rollup: %d daily usage row(s), %d supply record(s) written', rows, records)


@shared_task(name='telemetry.ingest_health', ignore_result=True)
def ingest_health():
    """Mail the operators when no TokenTap message arrived for an hour (telemetry/ops.py). Every 5 minutes."""
    from . import ops
    ops.check_ingest()


@shared_task(name='telemetry.retention', ignore_result=True)
def retention():
    """Delete raw readings older than 13 months (telemetry/ops.py). Daily at 02:30 UTC."""
    from . import ops
    deleted, cutoff = ops.purge_readings()
    log.info('retention: %d reading(s) received before %s deleted', deleted, cutoff.date())
