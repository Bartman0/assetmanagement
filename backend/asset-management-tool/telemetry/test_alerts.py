import datetime
import json
from unittest import mock

from django.test import TestCase, override_settings

from config_pannel.models import NotificationStore
from telemetry import alerts, tasks
from telemetry.ingest import Store
from telemetry.models import Alert, Device, Reading
from telemetry.parsing import parse
from telemetry.tests import make_device, make_scheme

T0 = datetime.datetime(2026, 12, 29, 12, 0, tzinfo=datetime.timezone.utc)
SID = '019c5bbe-ed51-7cf4-ae01-6ba219920829'
HOME = (27.7172, 85.3240)
H = datetime.timedelta(hours=1)

LOW, OK, BETWEEN = 3.42, 3.7, 3.55


@override_settings(TELEMETRY_PUSH=True)
class AlertTestCase(TestCase):
    def setUp(self):
        patcher = mock.patch('asset_management_system.pusher.sendPushNotification')
        self.send = patcher.start()
        self.addCleanup(patcher.stop)
        self.store = Store(enqueue=None)
        self.scheme = make_scheme()
        self.device = make_device(self.scheme, 'Tap at school')

    def feed(self, name, val, at=T0, delayed=False, device=None):
        """Store a message through the ingest code and run its task, as the worker would."""
        device = device or self.device
        topic = f't/post1/prac1/d/{device.device_id}/tel/{name}'
        payload = json.dumps({'v': 1, 'ts': 0, 'sid': SID, 'val': val}).encode()
        self.store.save(parse(topic, payload, at), delayed)
        reading = Reading.objects.filter(device=device, name=name).latest('id')
        tasks.process_reading(reading.pk)
        return reading

    def alerts(self, kind=None):
        qs = Alert.objects.filter(device=self.device)
        return qs.filter(kind=kind) if kind else qs

    def open_alerts(self):
        return list(Alert.objects.filter(resolved_at__isnull=True).values_list('device__label', 'kind'))


class LowBatteryTests(AlertTestCase):
    def test_low_reading_opens_one_alert_one_notification_one_push(self):
        self.feed('bat', LOW)

        alert = self.alerts().get()
        self.assertEqual((alert.kind, alert.opened_at, alert.resolved_at), ('low_battery', T0, None))
        notf = NotificationStore.objects.get()
        self.assertEqual(alert.notification, notf)
        self.assertEqual((notf.water_scheme, notf.notf_type, notf.title), (self.scheme, 'tap_alert', 'Tap battery low'))
        self.assertIn('Tap at school: battery at 3.42 V', notf.message)
        self.assertIn('3.42', notf.message_np)
        self.send.assert_called_once_with(
            notf.id, notf.created_date, notf.title, notf.message, notf.message_np, notf.title_np,
            self.scheme.slug, 'tap_alert')

    def test_repeating_the_low_reading_sends_nothing(self):
        self.feed('bat', LOW)
        self.feed('bat', 3.40, T0 + H)
        self.feed('bat', 3.38, T0 + 2 * H)
        self.assertEqual(self.alerts().count(), 1)
        self.assertEqual(NotificationStore.objects.count(), 1)
        self.assertEqual(self.send.call_count, 1)

    def test_good_reading_resolves_and_sends_nothing(self):
        self.feed('bat', LOW)
        self.feed('bat', OK, T0 + H)
        alert = self.alerts().get()
        self.assertEqual(alert.resolved_at, T0 + H)
        self.assertEqual(self.send.call_count, 1)

    def test_reading_just_above_the_threshold_does_not_resolve(self):
        self.feed('bat', LOW)
        self.feed('bat', BETWEEN, T0 + H)
        self.assertIsNone(self.alerts().get().resolved_at)

    def test_low_again_after_resolving_opens_a_new_alert(self):
        self.feed('bat', LOW)
        self.feed('bat', OK, T0 + H)
        self.feed('bat', LOW, T0 + 2 * H)
        self.assertEqual(self.alerts().count(), 2)
        self.assertEqual(self.send.call_count, 2)

    def test_delayed_reading_never_opens(self):
        self.feed('bat', LOW, delayed=True)
        self.assertFalse(Alert.objects.exists())
        self.send.assert_not_called()

    def test_delayed_reading_never_resolves(self):
        self.feed('bat', LOW)
        self.feed('bat', OK, T0 + H, delayed=True)
        self.assertIsNone(self.alerts().get().resolved_at)

    def test_reading_older_than_the_latest_value_is_ignored(self):
        self.feed('bat', OK, T0 + H)
        self.feed('bat', LOW, T0)  # processed late, out of order
        self.assertFalse(Alert.objects.exists())

    def test_unassigned_device_opens_nothing(self):
        reading = self.feed('bat', OK)
        Reading.objects.filter(pk=reading.pk).update(value=LOW)
        Device.objects.filter(pk=self.device.pk).update(water_scheme=None)
        tasks.process_reading(reading.pk)
        self.assertFalse(Alert.objects.exists())

    def test_inactive_device_opens_nothing(self):
        reading = self.feed('bat', OK)
        Reading.objects.filter(pk=reading.pk).update(value=LOW)
        Device.objects.filter(pk=self.device.pk).update(is_active=False)
        tasks.process_reading(reading.pk)
        self.assertFalse(Alert.objects.exists())

    def test_missing_reading_is_ignored(self):
        tasks.process_reading(999999)

    def test_other_devices_are_independent(self):
        other = make_device(self.scheme, 'Tap at temple')
        self.feed('bat', LOW)
        self.feed('bat', LOW, device=other)
        self.assertEqual(sorted(self.open_alerts()), [('Tap at school', 'low_battery'), ('Tap at temple', 'low_battery')])

    @override_settings(TELEMETRY_ALERTS={'LOW_BATTERY_VOLTS': 3.3, 'BATTERY_OK_VOLTS': 3.4})
    def test_thresholds_come_from_settings(self):
        self.feed('bat', LOW)
        self.assertFalse(Alert.objects.exists())


class NotChargingTests(AlertTestCase):
    def feed_solar(self, values, start=T0):
        for i, v in enumerate(values):
            self.feed('solar', v, start + i * H)

    def test_no_solar_power_for_two_days_opens_once(self):
        self.feed_solar([0.0] * 50)
        alert = self.alerts().get()
        self.assertEqual((alert.kind, alert.opened_at), ('not_charging', T0 + 48 * H))
        self.assertIn('48 hours', alert.notification.message)
        self.assertEqual(self.send.call_count, 1)

    def test_power_inside_the_window_opens_nothing(self):
        self.feed_solar([0.0] * 10 + [4.8] + [0.0] * 39)
        self.assertFalse(Alert.objects.exists())

    def test_less_than_two_days_of_history_opens_nothing(self):
        self.feed_solar([0.0] * 48)  # 0 h .. 47 h
        self.assertFalse(Alert.objects.exists())

    def test_power_resolves(self):
        self.feed_solar([0.0] * 49 + [0.3, 5.1])
        alert = self.alerts().get()
        self.assertEqual(alert.resolved_at, T0 + 50 * H)


class MovedTests(AlertTestCase):
    def feed_position(self, lat, lon, at=T0):
        self.feed('lat', lat, at)
        self.feed('lon', lon, at)

    def test_first_position_becomes_home(self):
        self.feed_position(*HOME)
        self.device.refresh_from_db()
        self.assertEqual((self.device.home_lat, self.device.home_lon), HOME)
        self.assertFalse(Alert.objects.exists())

    def test_gps_jitter_opens_nothing(self):
        self.feed_position(*HOME)
        self.feed_position(HOME[0] + 0.00005, HOME[1] - 0.00005, T0 + H)  # about 7 m
        self.assertFalse(Alert.objects.exists())

    def test_a_jump_of_500_m_opens_once_and_returning_resolves(self):
        self.feed_position(*HOME)
        self.feed_position(HOME[0] + 0.0045, HOME[1], T0 + H)  # about 500 m north
        self.feed_position(HOME[0] + 0.0045, HOME[1], T0 + 2 * H)
        alert = self.alerts().get()
        self.assertEqual((alert.kind, alert.resolved_at), ('moved', None))
        self.assertIn('500 m', alert.notification.message)
        self.assertEqual(self.send.call_count, 1)

        self.feed_position(*HOME, T0 + 3 * H)
        alert.refresh_from_db()
        self.assertEqual(alert.resolved_at, T0 + 3 * H)

    def test_clearing_home_accepts_the_new_place(self):
        self.feed_position(*HOME)
        new_place = (HOME[0] + 0.0045, HOME[1])
        self.feed_position(*new_place, T0 + H)
        Device.objects.filter(pk=self.device.pk).update(home_lat=None, home_lon=None)
        self.feed_position(*new_place, T0 + 2 * H)
        self.device.refresh_from_db()
        self.assertEqual((self.device.home_lat, self.device.home_lon), new_place)
        self.assertIsNotNone(self.alerts().get().resolved_at)

    def test_no_fix_is_ignored(self):
        self.feed_position(0.0, 0.0)
        self.device.refresh_from_db()
        self.assertIsNone(self.device.home_lat)

    def test_distance(self):
        self.assertAlmostEqual(alerts.distance_m(27.0, 85.0, 28.0, 85.0), 111195, delta=1)
        self.assertEqual(alerts.distance_m(*HOME, *HOME), 0)


class SilenceTests(AlertTestCase):
    NOW = T0 + 10 * H

    def setUp(self):
        super().setUp()
        self.foreign = make_device(None, 'Foreign tap')

    def seen(self, device, at):
        Device.objects.filter(pk=device.pk).update(last_seen_at=at)

    def check(self, at):
        """Run the check while the ingest service works: another device was heard from just before."""
        self.seen(self.foreign, at - datetime.timedelta(minutes=5))
        return alerts.check_silence(at)

    def test_device_without_messages_for_six_hours_opens_once(self):
        self.seen(self.device, self.NOW - 7 * H)
        self.assertEqual(self.check(self.NOW), 1)
        self.assertEqual(self.check(self.NOW + H), 0)
        alert = self.alerts().get()
        self.assertEqual((alert.kind, alert.opened_at), ('silent', self.NOW))
        self.assertIn('no messages for 7 hours', alert.notification.message)
        self.assertEqual(self.send.call_count, 1)

    def test_recent_device_opens_nothing(self):
        self.seen(self.device, self.NOW - 5 * H)
        self.assertEqual(self.check(self.NOW), 0)

    def test_unassigned_and_inactive_devices_are_skipped(self):
        make_device(None, 'Unassigned', last_seen_at=self.NOW - 7 * H)
        inactive = make_device(self.scheme, 'Inactive', last_seen_at=self.NOW - 7 * H)
        Device.objects.filter(pk=inactive.pk).update(is_active=False)
        self.seen(self.device, self.NOW)
        self.assertEqual(self.check(self.NOW), 0)

    def test_nothing_opens_when_no_device_at_all_was_heard_recently(self):
        Device.objects.update(last_seen_at=self.NOW - 7 * H)
        self.assertEqual(alerts.check_silence(self.NOW), 0)
        self.assertFalse(Alert.objects.exists())

    def test_a_message_resolves(self):
        self.seen(self.device, self.NOW - 7 * H)
        self.check(self.NOW)
        self.feed('bat', OK, self.NOW + H)
        self.assertEqual(self.alerts().get().resolved_at, self.NOW + H)

    def test_a_delayed_message_also_resolves(self):
        self.seen(self.device, self.NOW - 7 * H)
        self.check(self.NOW)
        self.feed('bat', OK, self.NOW + H, delayed=True)
        self.assertIsNotNone(self.alerts().get().resolved_at)

    def test_a_message_received_before_the_alert_opened_does_not_resolve(self):
        self.seen(self.device, self.NOW - 7 * H)
        self.check(self.NOW)
        self.feed('bat', OK, self.NOW - 7 * H)  # its task ran late
        self.assertIsNone(self.alerts().get().resolved_at)

    def test_next_check_resolves_when_the_device_was_seen_since(self):
        self.seen(self.device, self.NOW - 7 * H)
        self.check(self.NOW)
        self.seen(self.device, self.NOW + H)
        self.check(self.NOW + 2 * H)
        self.assertEqual(self.alerts().get().resolved_at, self.NOW + 2 * H)

    def test_silence_check_task_is_scheduled_every_15_minutes(self):
        from django_celery_beat.models import PeriodicTask
        task = PeriodicTask.objects.get(name='telemetry.silence_check')
        self.assertEqual((task.task, task.enabled), ('telemetry.silence_check', True))
        self.assertEqual((task.interval.every, task.interval.period), (15, 'minutes'))


class OpeningTests(AlertTestCase):
    def test_a_racing_second_open_creates_nothing(self):
        alerts.open_alert(self.device, Alert.Kind.LOW_BATTERY, T0, volts=LOW)
        with mock.patch.object(alerts, 'has_open', return_value=False):
            self.assertIsNone(alerts.open_alert(self.device, Alert.Kind.LOW_BATTERY, T0, volts=LOW))
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(NotificationStore.objects.count(), 1)
        self.assertEqual(self.send.call_count, 1)

    def test_texts_fit_the_notification_fields(self):
        Device.objects.filter(pk=self.device.pk).update(label='x' * 100)
        self.device.refresh_from_db()
        details = {'volts': LOW, 'hours': 48, 'metres': 12345}
        for kind in Alert.Kind.values:
            alerts.open_alert(self.device, kind, T0, **details)
        for notf in NotificationStore.objects.all():
            self.assertLessEqual(len(notf.title), 50)
            self.assertLessEqual(len(notf.title_np), 50)
            self.assertLessEqual(len(notf.message), 250)
            self.assertLessEqual(len(notf.message_np), 250)
        self.assertEqual(NotificationStore.objects.count(), 4)

    def test_device_without_label_is_named_by_its_id(self):
        Device.objects.filter(pk=self.device.pk).update(label='')
        self.device.refresh_from_db()
        self.feed('bat', LOW)
        self.assertIn(f'Tap {str(self.device.device_id)[:8]}: battery', NotificationStore.objects.get().message)

    @override_settings(TELEMETRY_PUSH=False)
    def test_push_can_be_switched_off(self):
        self.feed('bat', LOW)
        self.assertEqual(NotificationStore.objects.count(), 1)
        self.send.assert_not_called()
