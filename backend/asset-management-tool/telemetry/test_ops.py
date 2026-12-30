"""Operations: ingest health, retention, certificate expiry (telemetry/ops.py; docs/plan-mqtt-ingestion.md, phase 8)."""
import datetime
import io
import logging
import os
import tempfile
import uuid
from unittest import mock

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django_celery_beat.models import PeriodicTask
from rest_framework.test import APIClient

from . import ops, tasks
from .models import IngestOutage, Reading
from .service import IngestService
from .test_ingest import SETTINGS
from .tests import make_device, make_scheme

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
OPS = ['ops@example.org']


def minutes_ago(n, now=NOW):
    return now - datetime.timedelta(minutes=n)


def reading(device, received_at):
    return Reading.objects.create(
        device=device, sid=uuid.UUID(int=1), kind=Reading.Kind.TELEMETRY, name='tach', value=1, format_version=1,
        ts_raw=0, received_at=received_at, event_at=received_at, event_at_source=Reading.EventAtSource.RECEIVED)


@override_settings(TELEMETRY_OPS_EMAILS=OPS)
class IngestHealthTests(TestCase):
    def setUp(self):
        self.device = make_device(make_scheme(), 'Tap')

    def seen(self, minutes):
        self.device.last_seen_at = minutes_ago(minutes)
        self.device.save()

    def test_status(self):
        self.assertEqual(ops.ingest_status(NOW)[0], ops.NO_DATA)
        self.seen(59)
        self.assertEqual(ops.ingest_status(NOW)[0], ops.OK)
        self.seen(61)
        self.assertEqual(ops.ingest_status(NOW)[0], ops.DOWN)

    def test_any_device_counts_also_unassigned(self):
        self.seen(120)
        make_device(None, last_seen_at=minutes_ago(5))
        self.assertEqual(ops.ingest_status(NOW)[0], ops.OK)

    def test_outage_mails_once_when_it_starts_and_once_when_it_ends(self):
        self.seen(61)
        self.assertEqual(ops.check_ingest(NOW), ops.DOWN)
        self.assertEqual(ops.check_ingest(NOW + datetime.timedelta(minutes=5)), ops.DOWN)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, OPS)
        self.assertIn('no TokenTap messages', mail.outbox[0].subject)
        self.assertIn('2026-12-31 10:59 UTC', mail.outbox[0].body)
        outage = IngestOutage.objects.get()
        self.assertIsNone(outage.resolved_at)

        later = NOW + datetime.timedelta(minutes=30)
        self.device.last_seen_at = later - datetime.timedelta(minutes=1)
        self.device.save()
        self.assertEqual(ops.check_ingest(later), ops.OK)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('messages again', mail.outbox[1].subject)
        self.assertIn('90 minutes', mail.outbox[1].body)  # 10:59 .. 12:29
        self.assertIn('partly lost', mail.outbox[1].body)  # longer than the 1-hour session
        outage.refresh_from_db()
        self.assertEqual((outage.resolved_at, outage.resumed_at), (later, self.device.last_seen_at))

        self.assertEqual(ops.check_ingest(later + datetime.timedelta(minutes=5)), ops.OK)
        self.assertEqual(len(mail.outbox), 2)

    def test_short_outage_lost_nothing(self):
        self.seen(61)
        ops.check_ingest(NOW)
        self.device.last_seen_at = NOW - datetime.timedelta(minutes=2)  # 59 minutes after the last message
        self.device.save()
        ops.check_ingest(NOW)
        self.assertNotIn('partly lost', mail.outbox[1].body)

    def test_no_devices_no_alert(self):
        self.assertEqual(ops.check_ingest(NOW), ops.NO_DATA)
        self.assertFalse(IngestOutage.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(TELEMETRY_OPS_EMAILS=[])
    def test_without_addresses_only_logs(self):
        self.seen(61)
        with self.assertLogs('telemetry.ops', 'ERROR') as logs:
            ops.check_ingest(NOW)
        self.assertIn('no TokenTap messages', logs.output[0])
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(IngestOutage.objects.exists())

    def test_mail_failure_never_raises(self):
        self.seen(61)
        with mock.patch('telemetry.ops.send_mail', side_effect=OSError('no SMTP server')), \
                self.assertLogs('telemetry.ops', 'ERROR'):
            self.assertEqual(ops.check_ingest(NOW), ops.DOWN)

    def test_task(self):
        self.seen(61)
        with mock.patch('telemetry.ops.timezone.now', return_value=NOW):
            tasks.ingest_health()
        self.assertTrue(IngestOutage.objects.filter(resolved_at__isnull=True).exists())


class HealthEndpointTests(TestCase):
    URL = '/api/v1/telemetry/health/'

    def setUp(self):
        self.beat_ran(minutes_ago(3))

    def beat_ran(self, at):
        PeriodicTask.objects.filter(name=ops.HEALTH_TASK).update(last_run_at=at)

    def get(self, **headers):
        with mock.patch('telemetry.ops.timezone.now', return_value=NOW):
            return APIClient().get(self.URL, **headers)

    def test_statuses_without_login(self):
        response = self.get()
        self.assertEqual((response.status_code, response.json()),
                         (200, {'status': 'no_data', 'ingest': 'no_data', 'scheduler': 'ok'}))
        device = make_device(None, last_seen_at=minutes_ago(5))
        self.assertEqual(self.get().json(), {'status': 'ok', 'ingest': 'ok', 'scheduler': 'ok'})
        device.last_seen_at = minutes_ago(61)
        device.save()
        response = self.get()
        self.assertEqual((response.status_code, response.json()),
                         (503, {'status': 'down', 'ingest': 'down', 'scheduler': 'ok'}))

    def test_stopped_beat_is_down(self):
        make_device(None, last_seen_at=minutes_ago(5))
        self.beat_ran(minutes_ago(16))
        response = self.get()
        self.assertEqual((response.status_code, response.json()),
                         (503, {'status': 'down', 'ingest': 'ok', 'scheduler': 'stale'}))

    def test_task_that_never_ran_counts_from_its_creation(self):
        PeriodicTask.objects.filter(name=ops.HEALTH_TASK).update(last_run_at=None, date_changed=minutes_ago(10))
        self.assertEqual(self.get().json()['scheduler'], 'ok')
        PeriodicTask.objects.filter(name=ops.HEALTH_TASK).update(date_changed=minutes_ago(20))
        self.assertEqual(self.get().json()['scheduler'], 'stale')

    def test_disabled_health_task_is_stale(self):
        PeriodicTask.objects.filter(name=ops.HEALTH_TASK).update(enabled=False)
        self.assertEqual(self.get().json()['scheduler'], 'stale')

    def test_a_bad_token_does_not_matter(self):
        self.assertEqual(self.get(HTTP_AUTHORIZATION='Bearer not-a-token').status_code, 200)


class RetentionTests(TestCase):
    def test_cutoff_is_13_calendar_months_at_midnight_utc(self):
        self.assertEqual(ops.retention_cutoff(NOW, 13), datetime.datetime(2025, 11, 30, tzinfo=UTC))
        self.assertEqual(ops.retention_cutoff(datetime.datetime(2027, 3, 31, 5, tzinfo=UTC), 13),
                         datetime.datetime(2026, 2, 28, tzinfo=UTC))  # no 31 February
        self.assertEqual(ops.retention_cutoff(datetime.datetime(2026, 1, 15, tzinfo=UTC), 13),
                         datetime.datetime(2024, 12, 15, tzinfo=UTC))

    def test_deletes_only_older_readings_in_batches(self):
        device = make_device(make_scheme(), 'Tap')
        cutoff = datetime.datetime(2025, 11, 30, tzinfo=UTC)
        for minutes in (1, 60, 24 * 60, 30 * 24 * 60, 300 * 24 * 60):
            reading(device, cutoff - datetime.timedelta(minutes=minutes))
        keep = [reading(device, cutoff), reading(device, NOW)]
        deleted, used = ops.purge_readings(now=NOW, batch=2)
        self.assertEqual((deleted, used), (5, cutoff))
        self.assertEqual(sorted(Reading.objects.values_list('pk', flat=True)), sorted(r.pk for r in keep))

    def test_task(self):
        device = make_device(make_scheme(), 'Tap')
        reading(device, NOW - datetime.timedelta(days=500))
        with mock.patch('telemetry.ops.timezone.now', return_value=NOW), self.assertLogs('telemetry.tasks') as logs:
            tasks.retention()
        self.assertFalse(Reading.objects.exists())
        self.assertIn('1 reading(s) received before 2025-11-30 deleted', logs.output[0])

    def test_tasks_are_scheduled(self):
        health = PeriodicTask.objects.get(name='telemetry.ingest_health')
        self.assertEqual((health.interval.every, health.interval.period), (5, 'minutes'))
        retention = PeriodicTask.objects.get(name='telemetry.retention')
        self.assertEqual((retention.crontab.hour, retention.crontab.minute, str(retention.crontab.timezone)),
                         ('2', '30', 'UTC'))


def write_certificate(not_after):
    """A self-signed certificate valid until not_after, in a temporary PEM file; returns its path."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'ams-test')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(not_after - datetime.timedelta(days=365)).not_valid_after(not_after)
            .sign(key, hashes.SHA256()))
    fd, path = tempfile.mkstemp(suffix='.crt')
    with os.fdopen(fd, 'wb') as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    return path


class CertificateTests(TestCase):
    def cert(self, days):
        path = write_certificate(NOW + datetime.timedelta(days=days))
        self.addCleanup(os.remove, path)
        return path

    def test_warning(self):
        self.assertIsNone(ops.certificate_warning(self.cert(31), NOW))
        self.assertIn('in 10 days', ops.certificate_warning(self.cert(10.5), NOW))
        self.assertIn('expired on', ops.certificate_warning(self.cert(-1), NOW))
        self.assertEqual(ops.certificate_expiry(self.cert(31)), NOW + datetime.timedelta(days=31))

    @override_settings(TELEMETRY_OPS_EMAILS=OPS)
    def test_service_mails_when_close_and_logs_otherwise(self):
        service = IngestService(_with_cert(self.cert(5)), store=mock.Mock())
        with mock.patch('telemetry.ops.timezone.now', return_value=NOW), self.assertLogs('telemetry.ops', 'ERROR'):
            self.assertIn('in 5 days', service.check_certificate())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('certificate', mail.outbox[0].subject)

        service = IngestService(_with_cert(self.cert(200)), store=mock.Mock())
        with mock.patch('telemetry.ops.timezone.now', return_value=NOW), self.assertLogs('telemetry.ingest') as logs:
            self.assertIsNone(service.check_certificate())
        self.assertIn('client certificate valid until', logs.output[0])
        self.assertEqual(len(mail.outbox), 1)

    def test_unreadable_certificate_does_not_stop_the_service(self):
        service = IngestService(_with_cert('/does/not/exist.crt'), store=mock.Mock())
        with self.assertLogs('telemetry.ingest', 'WARNING'):
            self.assertIsNone(service.check_certificate())


def _with_cert(path):
    import dataclasses
    return dataclasses.replace(SETTINGS, client_cert=path)


class HeartbeatTests(TestCase):
    def test_line_has_received_stored_rejected(self):
        service = IngestService(SETTINGS, store=mock.Mock())
        service._connected = True
        for outcome in ['stored'] * 10 + ['duplicate', 'rejected:bad_json', 'rejected:bad_topic']:
            service._count(outcome)
        with self.assertLogs('telemetry.ingest', logging.INFO) as logs:
            service._log_heartbeat(60)
        self.assertEqual(logs.records[0].getMessage(),
                         'heartbeat last 60 s: received 13, stored 10, rejected 2 '
                         '(duplicate 1, rejected:bad_json 1, rejected:bad_topic 1)')
        with self.assertLogs('telemetry.ingest', logging.INFO) as logs:
            service._log_heartbeat(60)
        self.assertEqual(logs.records[0].getMessage(), 'heartbeat last 60 s: received 0, stored 0, rejected 0')

    def test_failed_connection_is_logged_and_shown_in_the_heartbeat(self):
        service = IngestService(SETTINGS, store=mock.Mock())
        with self.assertLogs('telemetry.ingest', logging.WARNING) as logs:
            service.on_connect_fail(None, None)
        self.assertIn('could not connect to mosquitto:8883', logs.output[0])
        with self.assertLogs('telemetry.ingest', logging.INFO) as logs:
            service._log_heartbeat(60)
        self.assertTrue(logs.records[0].getMessage().endswith('; NOT CONNECTED to the broker'))

        service.on_connect(mock.Mock(), None, mock.Mock(session_present=False),
                           mock.Mock(is_failure=False), None)
        with self.assertLogs('telemetry.ingest', logging.INFO) as logs:
            service._log_heartbeat(60)
        self.assertNotIn('NOT CONNECTED', logs.records[0].getMessage())


class RollupCommandTests(TestCase):
    def test_days(self):
        out = io.StringIO()
        with mock.patch('telemetry.rollup.rollup', return_value=(7, 3)) as rollup:
            call_command('telemetry_rollup', '--days', '10', stdout=out)
        rollup.assert_called_once_with(days=10)
        self.assertIn('7 daily usage row(s) and 3 supply record(s) written for 10 day(s)', out.getvalue())
        with self.assertRaises(CommandError):
            call_command('telemetry_rollup', '--days', '0')
