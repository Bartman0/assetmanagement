"""Daily volume from the tach counter (telemetry/rollup.py; docs/plan-mqtt-ingestion.md, phase 5)."""
import datetime
import uuid
from unittest import mock

from django.test import TestCase
from django_celery_beat.models import PeriodicTask
from rest_framework.test import APIClient

from config_pannel.api.celery import supply_record_notify
from config_pannel.models import NotificationPeriod, NotificationStore, WaterSupplyRecord
from users.models import Users

from . import rollup, tasks
from .models import DailyUsage, Reading
from .tests import make_device, make_scheme

UTC = datetime.timezone.utc
DAY = datetime.date(2026, 12, 29)
TODAY = datetime.date(2026, 12, 30)
NOW = datetime.datetime(2026, 12, 30, 10, 0, tzinfo=UTC)  # DAY is over; TODAY is ten hours old


def at(day, hour, minute=0):
    return datetime.datetime.combine(day, datetime.time(hour, minute), tzinfo=UTC)


def tach(device, value, when, source=Reading.EventAtSource.RECEIVED):
    return Reading.objects.create(
        device=device, sid=uuid.UUID(int=1), kind=Reading.Kind.TELEMETRY, name='tach', value=value,
        format_version=1, ts_raw=0 if source == Reading.EventAtSource.RECEIVED else int(when.timestamp()),
        received_at=when, event_at=when, event_at_source=source)


def every_two_hours(device, day, values):
    for hour, value in zip(range(0, 24, 2), values):
        tach(device, value, at(day, hour, 30))


class ComputeDayTests(TestCase):
    def setUp(self):
        self.scheme = make_scheme()
        self.device = make_device(self.scheme, 'Tap at school')
        tach(self.device, 1000, at(DAY - datetime.timedelta(days=1), 23, 50))

    def usage(self, day=DAY, now=NOW):
        return rollup.rollup_device(self.device, day, now)

    def test_normal_day(self):
        every_two_hours(self.device, DAY, range(1000, 1120, 10))  # 12 readings, 1000 .. 1110
        usage = self.usage()
        self.assertEqual((usage.counter_start, usage.counter_end, usage.dispenses), (1000, 1110, 110))
        self.assertEqual(usage.litres, 2200)
        self.assertTrue(usage.complete)

    def test_litres_per_token_of_the_device(self):
        self.device.litres_per_token = 18.5
        self.device.save()
        every_two_hours(self.device, DAY, [1000, 1010])
        self.assertEqual(self.usage().litres, 185)

    def test_counter_reset(self):
        every_two_hours(self.device, DAY, [1005, 1010, 3, 10, 15])  # power loss after 1010
        usage = self.usage()
        self.assertEqual(usage.dispenses, 10 + 7 + 5)  # what happened between the reset and 3 is unknown
        self.assertEqual(usage.counter_end, 15)
        self.assertFalse(usage.complete)

    def test_stale_duplicate_is_not_a_reset(self):
        every_two_hours(self.device, DAY, [1010, 1020, 1010, 1030])  # 1010 delivered again after 1020
        usage = self.usage()
        self.assertEqual(usage.dispenses, 30)
        self.assertEqual(usage.counter_end, 1030)

    def test_duplicates_add_nothing(self):
        for value in (1010, 1010, 1020, 1020, 1020):
            tach(self.device, value, at(DAY, 8))
        self.assertEqual(self.usage().dispenses, 20)

    def test_day_with_a_gap(self):
        tach(self.device, 1010, at(DAY, 1))
        tach(self.device, 1050, at(DAY, 12))  # silent for 11 hours
        tach(self.device, 1060, at(DAY, 20))
        usage = self.usage()
        self.assertEqual(usage.dispenses, 60)  # a running counter loses nothing over a gap
        self.assertFalse(usage.complete)

    def test_late_message_after_midnight_lands_on_its_day(self):
        every_two_hours(self.device, DAY, range(1000, 1120, 10))  # last one 1110 at 22:30
        tach(self.device, 1112, at(TODAY, 1))
        first_run = at(TODAY, 1, 5)
        rollup.rollup(now=first_run)
        self.assertEqual(DailyUsage.objects.get(date=DAY).dispenses, 110)

        # A message with device time 23:50 arrives after the first run.
        tach(self.device, 1111, at(DAY, 23, 50), source=Reading.EventAtSource.DEVICE)
        rollup.rollup(now=at(TODAY, 2, 5))
        self.assertEqual(DailyUsage.objects.get(date=DAY).dispenses, 111)
        self.assertEqual(DailyUsage.objects.get(date=TODAY).dispenses, 1)

    def test_today_so_far_is_not_complete(self):
        every_two_hours(self.device, TODAY, [1000, 1005, 1012, 1020, 1030])
        usage = self.usage(TODAY)
        self.assertEqual(usage.dispenses, 30)
        self.assertFalse(usage.complete)

    def test_first_day_of_a_device(self):
        device = make_device(self.scheme, 'New tap')
        every_two_hours(device, DAY, range(500, 620, 10))
        usage = rollup.rollup_device(device, DAY, NOW)
        self.assertEqual((usage.counter_start, usage.dispenses), (500, 110))
        self.assertFalse(usage.complete)  # nothing before the day: dispenses before its first reading unknown

    def test_no_counter_reading_no_row(self):
        tach(self.device, None, at(DAY, 9))  # val null
        self.assertIsNone(self.usage())
        self.assertFalse(DailyUsage.objects.exists())

    def test_only_assigned_devices(self):
        loose = make_device(None, 'Not ours')
        every_two_hours(loose, DAY, [1, 2])
        every_two_hours(self.device, DAY, [1000, 1001])
        rollup.rollup(now=NOW)
        self.assertEqual(list(DailyUsage.objects.values_list('device__label', flat=True)), ['Tap at school'])

    def test_task_and_schedule(self):
        every_two_hours(self.device, DAY, [1000, 1001])
        with mock.patch('telemetry.rollup.timezone.now', return_value=NOW):
            tasks.daily_rollup()
        self.assertTrue(DailyUsage.objects.filter(date=DAY).exists())
        task = PeriodicTask.objects.get(name='telemetry.daily_rollup')
        self.assertEqual((task.interval.every, task.interval.period, task.enabled), (1, 'hours', True))


class SupplyRecordTests(TestCase):
    def setUp(self):
        self.scheme = make_scheme()
        self.scheme.supply_from_telemetry = True
        self.scheme.save()
        self.taps = [make_device(self.scheme, 'Tap 1'), make_device(self.scheme, 'Tap 2', litres_per_token=10)]
        for tap in self.taps:
            tach(tap, 0, at(DAY - datetime.timedelta(days=1), 23))
            every_two_hours(tap, DAY, [0, 50, 100])
            tach(tap, 120, at(TODAY, 3))

    def record(self, day=DAY):
        return WaterSupplyRecord.objects.get(water_scheme=self.scheme, supply_date=day)

    def test_scheme_total_per_day(self):
        rollup.rollup(now=NOW)
        record = self.record()
        self.assertEqual((record.total_supply, record.is_daily, record.source), (100 * 20 + 100 * 10, True, 'telemetry'))
        self.assertEqual(self.record(TODAY).total_supply, 20 * 20 + 20 * 10)  # so far

    def test_updated_on_the_next_run(self):
        rollup.rollup(now=NOW)
        tach(self.taps[0], 130, at(TODAY, 9))
        rollup.rollup(now=NOW)
        self.assertEqual(self.record(TODAY).total_supply, 30 * 20 + 20 * 10)
        self.assertEqual(WaterSupplyRecord.objects.filter(water_scheme=self.scheme).count(), 2)

    def test_a_record_entered_by_hand_is_kept(self):
        WaterSupplyRecord.objects.create(water_scheme=self.scheme, supply_date=DAY, total_supply=999, is_daily=True)
        rollup.rollup(now=NOW)
        record = self.record()
        self.assertEqual((record.total_supply, record.source), (999, 'manual'))

    def test_only_for_schemes_that_opted_in(self):
        self.scheme.supply_from_telemetry = False
        self.scheme.save()
        rollup.rollup(now=NOW)
        self.assertEqual(DailyUsage.objects.count(), 4)
        self.assertFalse(WaterSupplyRecord.objects.exists())

    def test_the_supply_report_shows_telemetry_days(self):
        rollup.rollup(now=NOW)
        client = APIClient()
        client.force_authenticate(Users.objects.create(username='admin-a', name='Admin', water_scheme=self.scheme,
                                                       is_administrative_staff=True))
        rows = client.get('/api/v1/config/water-supply-record/list/en/').json()
        self.assertEqual([(r['supply_date'], r['total_supply'], r['source']) for r in rows],
                         [('2026-12-29', 3000.0, 'telemetry'), ('2026-12-30', 600.0, 'telemetry')])

    def test_source_cannot_be_set_by_a_client(self):
        client = APIClient()
        client.force_authenticate(Users.objects.create(username='admin-b', name='Admin', water_scheme=self.scheme,
                                                       is_administrative_staff=True))
        response = client.post('/api/v1/config/water-supply-record/en/create/',
                               {'supply_date': '2026-12-01', 'total_supply': 5, 'source': 'telemetry'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(WaterSupplyRecord.objects.get(supply_date='2026-12-01').source, 'manual')


class ManualEntryTests(TestCase):
    """Supply measured by TokenTap can't be changed by hand; other days still can."""

    def setUp(self):
        self.scheme = make_scheme()
        self.telemetry = WaterSupplyRecord.objects.create(
            water_scheme=self.scheme, supply_date=DAY, total_supply=3000, is_daily=True, source='telemetry')
        self.client = APIClient()
        self.client.force_authenticate(Users.objects.create(
            username='care-a', name='Caretaker', water_scheme=self.scheme, is_care_taker=True))

    def assertRefused(self, response):
        self.assertEqual(response.status_code, 400, response.content)
        # The Android app reads this format (apiErrorMessage in NetworkWrapper.kt).
        self.assertIn('measured by TokenTap', response.json()['error'][0])
        self.telemetry.refresh_from_db()
        self.assertEqual(self.telemetry.total_supply, 3000)

    def test_app_entry_for_a_measured_day(self):
        self.assertRefused(self.client.post('/api/v1/water-supply-record/en/create/',
                                            {'date_from': str(DAY), 'total_supply': 5, 'is_daily': True}, format='json'))

    def test_app_entry_for_a_range_with_a_measured_day(self):
        self.assertRefused(self.client.post('/api/v1/water-supply-record/en/create/',
                                            {'date_from': '2026-12-27', 'date_to': '2026-12-30', 'total_supply': 5,
                                             'is_daily': False}, format='json'))
        self.assertEqual(WaterSupplyRecord.objects.count(), 1)

    def test_dashboard_create_and_update(self):
        self.assertRefused(self.client.post('/api/v1/config/water-supply-record/en/create/',
                                            {'supply_date': str(DAY), 'total_supply': 5}, format='json'))
        self.assertRefused(self.client.put(f'/api/v1/config/water-supply-record/en/{self.telemetry.pk}/',
                                           {'supply_date': str(DAY), 'total_supply': 5}, format='json'))

    def test_other_days_still_by_hand(self):
        response = self.client.post('/api/v1/water-supply-record/en/create/',
                                    {'date_from': '2026-12-28', 'total_supply': 5, 'is_daily': True}, format='json')
        self.assertEqual(response.status_code, 201, response.content)


@mock.patch('asset_management_system.pusher.sendPushNotification')
class SupplyReminderTests(TestCase):
    def test_no_supply_reminder_for_schemes_measured_by_tokentap(self, send):
        measured, manual = make_scheme('Measured'), make_scheme('Manual')
        measured.supply_from_telemetry = True
        measured.save()
        for scheme in (measured, manual):
            NotificationPeriod.objects.create(
                water_scheme=scheme, initial_date=datetime.date(2026, 1, 1), income_notification_period=7,
                expenditure_notification_period=7, test_result_notification_period=30,
                supply_record_notification_period=1)
            Users.objects.create(username=f'care-{scheme.pk}', name='Caretaker', water_scheme=scheme, is_care_taker=True)
        with mock.patch('time.sleep'):
            supply_record_notify()
        self.assertEqual(list(NotificationStore.objects.values_list('water_scheme__scheme_name', flat=True)), ['Manual'])


class SupplySourceInAppTests(TestCase):
    """The app's supply lookup says whether a day was measured by TokenTap (phase 6)."""

    def test_get_returns_the_source(self):
        scheme = make_scheme()
        WaterSupplyRecord.objects.create(water_scheme=scheme, supply_date=DAY, total_supply=3000, is_daily=True,
                                         source='telemetry')
        WaterSupplyRecord.objects.create(water_scheme=scheme, supply_date=TODAY, total_supply=5, is_daily=True)
        client = APIClient()
        client.force_authenticate(Users.objects.create(
            username='care-s', name='Caretaker', water_scheme=scheme, is_care_taker=True))
        for day, source in ((DAY, 'telemetry'), (TODAY, 'manual')):
            response = client.get('/api/v1/water-supply-record/en/get/', {'date_from': str(day)})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()['source'], source)
