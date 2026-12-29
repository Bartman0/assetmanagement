import datetime
import json
import uuid
from types import SimpleNamespace
from unittest import mock

from django.db import OperationalError
from django.test import TestCase

from telemetry import ingest
from telemetry.ingest import Store
from telemetry.models import Device, LatestValue, Reading
from telemetry.parsing import parse
from telemetry.service import FatalError, IngestService, MqttSettings
from telemetry.tests import make_device, make_scheme

T0 = datetime.datetime(2026, 12, 29, 12, 0, tzinfo=datetime.timezone.utc)
SID = '019c5bbe-ed51-7cf4-ae01-6ba219920829'


def message(device, name='bat', val=3.91, ts=0, kind='tel', at=T0):
    topic = f't/post1/prac1/d/{device}/{kind}/{name}'
    payload = json.dumps({'v': 1, 'ts': ts, 'sid': SID, 'val': val}).encode()
    return topic, payload, at


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StoreTests(TestCase):
    def setUp(self):
        self.enqueued = []
        self.clock = FakeClock()
        self.store = Store(enqueue=self.enqueued.append, clock=self.clock)
        self.scheme = make_scheme()
        self.device = make_device(self.scheme, 'Tap at school')

    def save(self, *args, delayed=False, **kwargs):
        return self.store.save(parse(*message(*args, **kwargs)), delayed)

    def test_reading_from_assigned_device_is_stored(self):
        self.assertEqual(self.save(self.device.device_id), ingest.STORED)
        reading = Reading.objects.get()
        self.assertEqual((reading.device, reading.name, reading.value), (self.device, 'bat', 3.91))
        self.assertEqual((reading.event_at, reading.event_at_source, reading.delayed), (T0, 'received', False))
        self.assertEqual(self.enqueued, [reading.pk])
        latest = LatestValue.objects.get()
        self.assertEqual((latest.kind, latest.name, latest.value, latest.event_at), ('tel', 'bat', 3.91, T0))
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen_at, T0)

    def test_unknown_device_is_registered_without_readings(self):
        new_id = uuid.uuid4()
        self.assertEqual(self.save(new_id), ingest.NEW_DEVICE)
        self.assertEqual(self.save(new_id, name='solar'), ingest.UNASSIGNED)
        device = Device.objects.get(device_id=new_id)
        self.assertIsNone(device.water_scheme)
        self.assertEqual((device.first_seen_at, device.last_seen_at), (T0, T0))
        self.assertFalse(Reading.objects.exists())
        self.assertEqual(self.enqueued, [])

    def test_assignment_in_the_admin_is_picked_up_after_the_cache_expires(self):
        new_id = uuid.uuid4()
        self.save(new_id)
        Device.objects.filter(device_id=new_id).update(water_scheme=self.scheme)
        self.assertEqual(self.save(new_id), ingest.UNASSIGNED)  # still cached
        self.clock.now += 61
        self.assertEqual(self.save(new_id), ingest.STORED)

    def test_inactive_device_stores_nothing(self):
        Device.objects.filter(pk=self.device.pk).update(is_active=False)
        self.assertEqual(self.save(self.device.device_id), ingest.INACTIVE)
        self.assertFalse(Reading.objects.exists())

    def test_duplicate_with_device_time_is_skipped(self):
        ts = int(T0.timestamp()) - 60
        self.assertEqual(self.save(self.device.device_id, ts=ts), ingest.STORED)
        self.assertEqual(self.save(self.device.device_id, ts=ts), ingest.DUPLICATE)
        self.assertEqual(Reading.objects.count(), 1)
        self.assertEqual(len(self.enqueued), 1)

    def test_late_message_does_not_overwrite_the_latest_value(self):
        self.save(self.device.device_id, val=3.80, at=T0)
        self.save(self.device.device_id, val=3.95, ts=int(T0.timestamp()) - 3600, at=T0)  # measured an hour ago
        self.assertEqual(LatestValue.objects.get().value, 3.80)
        self.save(self.device.device_id, val=3.70, at=T0 + datetime.timedelta(minutes=15))
        self.assertEqual(LatestValue.objects.get().value, 3.70)

    def test_null_value_is_stored_but_keeps_the_latest_real_value(self):
        self.save(self.device.device_id, val=3.80)
        self.save(self.device.device_id, val=None, at=T0 + datetime.timedelta(minutes=15))
        self.assertEqual(Reading.objects.count(), 2)
        self.assertEqual(LatestValue.objects.get().value, 3.80)

    def test_status_text_goes_into_latest_values(self):
        self.save(self.device.device_id, kind='st', name='fw', val='1.4.2')
        latest = LatestValue.objects.get()
        self.assertEqual((latest.kind, latest.value, latest.value_text), ('st', None, '1.4.2'))

    def test_delayed_flag_is_stored(self):
        self.save(self.device.device_id, delayed=True)
        self.assertTrue(Reading.objects.get().delayed)

    def test_last_seen_is_written_at_most_once_a_minute(self):
        self.save(self.device.device_id, at=T0)
        self.save(self.device.device_id, at=T0 + datetime.timedelta(seconds=30))
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen_at, T0)
        self.save(self.device.device_id, at=T0 + datetime.timedelta(seconds=61))
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen_at, T0 + datetime.timedelta(seconds=61))

    def test_device_registered_ahead_of_time_gets_its_first_seen(self):
        Device.objects.filter(pk=self.device.pk).update(first_seen_at=None)
        self.save(self.device.device_id)
        self.device.refresh_from_db()
        self.assertEqual(self.device.first_seen_at, T0)

    def test_enqueue_failure_does_not_lose_the_reading(self):
        def broken(_):
            raise ConnectionError('redis down')

        store = Store(enqueue=broken)
        with self.assertLogs('telemetry.ingest', 'WARNING'):
            self.assertEqual(store.save(parse(*message(self.device.device_id))), ingest.STORED)
        self.assertEqual(Reading.objects.count(), 1)


SETTINGS = MqttSettings(host='mosquitto', port=8883, client_id='test', topic='t/post1/prac1/#',
                        ca_cert='ca', client_cert='crt', client_key='key')


class ServiceTests(TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.store = Store(enqueue=None, clock=self.clock)
        self.service = IngestService(SETTINGS, self.store, clock=self.clock, sleep=lambda s: None)
        self.device = make_device(make_scheme(), 'Tap')
        self.client = mock.Mock()

    def connect(self, session_present):
        flags = SimpleNamespace(session_present=session_present)
        self.service.on_connect(self.client, None, flags, SimpleNamespace(is_failure=False), None)

    def deliver(self, topic, payload, mid=7):
        self.service.on_message(self.client, None, SimpleNamespace(topic=topic, payload=payload, mid=mid, qos=1))

    def test_subscribes_on_every_connect(self):
        self.connect(False)
        self.connect(True)
        self.assertEqual(self.client.subscribe.call_args_list, [mock.call('t/post1/prac1/#', qos=1)] * 2)

    def test_backlog_after_a_resumed_session_is_marked_delayed(self):
        self.connect(True)
        topic, payload, _ = message(self.device.device_id)
        self.deliver(topic, payload)
        self.clock.now += 31
        self.deliver(topic, payload)
        self.assertEqual(list(Reading.objects.order_by('id').values_list('delayed', flat=True)), [True, False])

    def test_a_new_session_has_no_backlog(self):
        self.connect(False)
        self.deliver(*message(self.device.device_id)[:2])
        self.assertFalse(Reading.objects.get().delayed)

    def test_messages_are_acknowledged_after_storing_and_after_rejecting(self):
        self.connect(False)
        self.deliver(*message(self.device.device_id)[:2], mid=1)
        with self.assertLogs('telemetry.ingest', 'WARNING'):
            self.deliver('t/post1/prac1/d/oops/tel/bat', b'{}', mid=2)
        self.assertEqual(self.client.ack.call_args_list, [mock.call(1, 1), mock.call(2, 1)])
        counts = self.service.take_counts()
        self.assertEqual((counts['received'], counts['stored'], counts['rejected:bad_topic']), (2, 1, 1))

    def test_database_outage_stops_without_acknowledging(self):
        self.connect(False)
        with mock.patch.object(self.store, 'save', side_effect=OperationalError('server closed the connection')), \
                mock.patch('telemetry.service.connection'), self.assertLogs('telemetry.ingest', 'WARNING'):
            self.deliver(*message(self.device.device_id)[:2])
        self.client.ack.assert_not_called()
        self.assertIsInstance(self.service.fatal, FatalError)
        self.assertTrue(self.service.stop.is_set())

    def test_database_hiccup_is_retried(self):
        self.connect(False)
        real_save = self.store.save
        calls = []

        def flaky(*args):
            calls.append(1)
            if len(calls) == 1:
                raise OperationalError('connection reset')
            return real_save(*args)

        with mock.patch.object(self.store, 'save', side_effect=flaky), mock.patch('telemetry.service.connection'), \
                self.assertLogs('telemetry.ingest', 'WARNING'):
            self.deliver(*message(self.device.device_id)[:2])
        self.assertEqual(Reading.objects.count(), 1)
        self.client.ack.assert_called_once()

    def test_unexpected_error_drops_the_message_but_keeps_running(self):
        self.connect(False)
        with mock.patch.object(self.store, 'save', side_effect=KeyError('bug')), \
                self.assertLogs('telemetry.ingest', 'ERROR'):
            self.deliver(*message(self.device.device_id)[:2])
        self.client.ack.assert_called_once()
        self.assertIsNone(self.service.fatal)
