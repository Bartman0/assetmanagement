"""Operations for the TokenTap ingest: is it alive, retention of raw readings, mail to the operators.

See docs/plan-mqtt-ingestion.md (phase 8) and docs/runbook-tokentap.md.

- check_ingest() runs every 5 minutes (task telemetry.ingest_health). When no
  message has arrived from any device for INGEST_DOWN_MINUTES, the problem is
  on our side or the broker's: it opens an IngestOutage and mails the
  operators once. When messages arrive again it resolves the outage and mails
  once more.
- purge_readings() runs daily (task telemetry.retention) and deletes raw
  Reading rows received more than RETENTION_MONTHS ago. DailyUsage, LatestValue
  and alerts are kept.
- certificate_warning() is called by the ingest service at start and daily.
- health() is what GET /api/v1/telemetry/health/ returns, for an uptime
  monitor outside. It also reports a stopped Celery beat, which can't mail
  about itself.

Mail goes to settings.TELEMETRY_OPS_EMAILS. Without addresses, or when sending
fails, the message is only logged (as an error), so nothing here ever raises
because of mail.
"""
import calendar
import datetime
import logging
from typing import Optional, Tuple

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Max
from django.utils import timezone

from .models import Device, IngestOutage, Reading

log = logging.getLogger(__name__)

UTC = datetime.timezone.utc

DEFAULTS = {
    'INGEST_DOWN_MINUTES': 60,   # no message from any device for this long: mail the operators
    'RETENTION_MONTHS': 13,      # delete raw readings received longer ago than this
    'RETENTION_BATCH': 10_000,   # rows per DELETE, so no statement holds locks for long
    'CERT_WARN_DAYS': 30,        # warn when the MQTT client certificate expires within this many days
    'SCHEDULER_STALE_MINUTES': 15,  # telemetry.ingest_health (every 5 min) not run for this long: beat is down
}

OK = 'ok'
DOWN = 'down'
NO_DATA = 'no_data'
STALE = 'stale'
HEALTH_TASK = 'telemetry.ingest_health'
SUBJECT_PREFIX = '[AMS TokenTap] '


def limits():
    return {**DEFAULTS, **getattr(settings, 'TELEMETRY_OPS', {})}


# ---------- mail ----------

def notify_ops(subject: str, body: str) -> bool:
    """Mail the operators; returns True if a mail went out. Always logs the message as an error first."""
    log.error('%s: %s', subject, body)
    recipients = [a for a in getattr(settings, 'TELEMETRY_OPS_EMAILS', []) if a]
    if not recipients:
        log.warning('TELEMETRY_OPS_EMAILS is empty: no mail sent')
        return False
    try:
        send_mail(SUBJECT_PREFIX + subject, body, None, recipients)  # None: DEFAULT_FROM_EMAIL
    except Exception:
        log.exception('could not mail the operators')
        return False
    return True


# ---------- ingest health ----------

def last_message_at() -> Optional[datetime.datetime]:
    """When the newest message from any device arrived, ours or not; None if no device ever reported.

    Device.last_seen_at is updated for every device, also unknown and unassigned
    ones, at most once a minute (telemetry/ingest.py).
    """
    return Device.objects.aggregate(newest=Max('last_seen_at'))['newest']


def ingest_status(now=None) -> Tuple[str, Optional[datetime.datetime]]:
    """('ok' | 'down' | 'no_data', time of the newest message)."""
    now = now or timezone.now()
    newest = last_message_at()
    if newest is None:
        return NO_DATA, None
    if newest < now - datetime.timedelta(minutes=limits()['INGEST_DOWN_MINUTES']):
        return DOWN, newest
    return OK, newest


def scheduler_status(now=None) -> str:
    """'ok' if Celery beat started telemetry.ingest_health recently, else 'stale'.

    django_celery_beat writes last_run_at when it sends the task (and saves it
    every few minutes). A task that never ran counts from when it was created.
    """
    from django_celery_beat.models import PeriodicTask

    now = now or timezone.now()
    task = PeriodicTask.objects.filter(name=HEALTH_TASK, enabled=True).first()
    if task is None:
        return STALE
    since = task.last_run_at or task.date_changed
    if since < now - datetime.timedelta(minutes=limits()['SCHEDULER_STALE_MINUTES']):
        return STALE
    return OK


def health(now=None) -> dict:
    """{'status': 'ok' | 'no_data' | 'down', 'ingest': ..., 'scheduler': 'ok' | 'stale'}.

    'down' when messages stopped arriving or Celery beat stopped; 'no_data' when
    no device ever reported (ingest not in use yet) and beat runs.
    """
    now = now or timezone.now()
    ingest, _ = ingest_status(now)
    scheduler = scheduler_status(now)
    status = DOWN if ingest == DOWN or scheduler == STALE else ingest
    return {'status': status, 'ingest': ingest, 'scheduler': scheduler}


def check_ingest(now=None) -> str:
    """Open or resolve the ingest outage; returns the status. Mails once per change."""
    now = now or timezone.now()
    status, newest = ingest_status(now)
    open_outage = IngestOutage.objects.filter(resolved_at__isnull=True).order_by('opened_at').first()

    if status == DOWN and open_outage is None:
        IngestOutage.objects.create(opened_at=now, last_message_at=newest)
        notify_ops(
            'no TokenTap messages',
            f'No message from any TokenTap device since {_fmt(newest)} '
            f'({_minutes(now - newest)} minutes). The ingest service (mqtt-ingest) or its connection to '
            f'the broker is probably down. After {_session_hours()} the broker drops the messages it queued '
            f'for us. See docs/runbook-tokentap.md, "No messages".')
    elif status == OK and open_outage is not None:
        open_outage.resolved_at = now
        open_outage.resumed_at = newest
        open_outage.save(update_fields=['resolved_at', 'resumed_at'])
        gap = newest - open_outage.last_message_at
        notify_ops(
            'TokenTap messages again',
            f'Messages arrive again since {_fmt(newest)}. The gap since the last message before it, '
            f'{_fmt(open_outage.last_message_at)}, was {_minutes(gap)} minutes. '
            + ('Messages from a gap this long are partly lost; the daily volumes of those days are marked '
               'not complete. ' if gap > datetime.timedelta(seconds=_session_seconds()) else '')
            + 'See docs/runbook-tokentap.md, "After an outage".')
    return status


def _session_seconds() -> int:
    from decouple import config
    return config('MQTT_SESSION_EXPIRY', default=3600, cast=int)


def _session_hours() -> str:
    seconds = _session_seconds()
    return f'{seconds / 3600:g} hour' + ('' if seconds == 3600 else 's')


def _fmt(at: datetime.datetime) -> str:
    return at.astimezone(UTC).strftime('%Y-%m-%d %H:%M UTC')


def _minutes(delta: datetime.timedelta) -> int:
    return int(delta.total_seconds() // 60)


# ---------- retention ----------

def retention_cutoff(now: datetime.datetime, months: int) -> datetime.datetime:
    """Midnight UTC on the same day `months` calendar months before `now` (clamped to the month's last day)."""
    now = now.astimezone(UTC)
    index = now.year * 12 + (now.month - 1) - months
    year, month = divmod(index, 12)
    month += 1
    day = min(now.day, calendar.monthrange(year, month)[1])
    return datetime.datetime(year, month, day, tzinfo=UTC)


def purge_readings(now=None, months=None, batch=None) -> Tuple[int, datetime.datetime]:
    """Delete readings received before the cutoff, in batches. Returns (rows deleted, cutoff).

    received_at, not event_at: it is when the row came in, it never lies in the
    future, and it grows with the id, so the BRIN index on it stays small.
    """
    lim = limits()
    cutoff = retention_cutoff(now or timezone.now(), months or lim['RETENTION_MONTHS'])
    batch = batch or lim['RETENTION_BATCH']
    total = 0
    while True:
        ids = list(Reading.objects.filter(received_at__lt=cutoff).values_list('pk', flat=True)[:batch])
        if not ids:
            break
        deleted, _ = Reading.objects.filter(pk__in=ids).delete()
        total += deleted
    return total, cutoff


# ---------- MQTT client certificate ----------

def certificate_expiry(path: str) -> datetime.datetime:
    """The notAfter time of the first certificate in a PEM file."""
    from cryptography import x509

    with open(path, 'rb') as f:
        return x509.load_pem_x509_certificate(f.read()).not_valid_after_utc


def certificate_warning(path: str, now=None) -> Optional[str]:
    """A warning text when the certificate expires within CERT_WARN_DAYS (or has expired), else None."""
    now = now or timezone.now()
    expires = certificate_expiry(path)
    days = (expires - now).total_seconds() / 86400
    if days >= limits()['CERT_WARN_DAYS']:
        return None
    if days <= 0:
        return f'The MQTT client certificate expired on {_fmt(expires)}. The broker will refuse the connection.'
    return (f'The MQTT client certificate expires on {_fmt(expires)}, in {int(days)} days. '
            f'Ask Practica for a new one; see docs/runbook-tokentap.md, "Rotating the client certificate".')
