import datetime
import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from config_pannel.models import WaterScheme
from users.models import Users

from .models import Alert, DailyUsage, Device, LatestValue, Reading

NOW = timezone.make_aware(datetime.datetime(2026, 12, 1, 6, 0))


def make_scheme(name='Scheme A'):
    return WaterScheme.objects.create(
        scheme_name=name, location='Test', tool_start_date=datetime.date(2026, 1, 1),
        period=1, system_date_format='en')


def make_device(scheme=None, label='', **fields):
    fields.setdefault('first_seen_at', NOW)
    return Device.objects.create(device_id=uuid.uuid4(), water_scheme=scheme, label=label, **fields)


def make_reading(device, *, source=Reading.EventAtSource.DEVICE, ts_raw=1795999999, sid=None, name='bat', value=3.91):
    return Reading.objects.create(
        device=device, sid=sid or uuid.UUID(int=1), kind=Reading.Kind.TELEMETRY, name=name, value=value,
        format_version=1, ts_raw=ts_raw, received_at=NOW, event_at=NOW, event_at_source=source)


class DeviceTests(TestCase):
    def test_str_and_assignment(self):
        device = make_device()
        self.assertEqual(str(device), str(device.device_id))
        self.assertFalse(device.is_assigned)
        device.water_scheme, device.label = make_scheme(), 'Tap at school'
        device.save()
        self.assertEqual(str(device), 'Tap at school')
        self.assertTrue(device.is_assigned)
        self.assertEqual(device.litres_per_token, 20)

    def test_device_id_is_unique(self):
        device = make_device()
        with self.assertRaises(IntegrityError):
            Device.objects.create(device_id=device.device_id)

    def test_deleting_a_scheme_unassigns_its_devices_and_keeps_their_history(self):
        scheme = make_scheme()
        device = make_device(scheme)
        make_reading(device)
        scheme.delete()
        device.refresh_from_db()
        self.assertIsNone(device.water_scheme)
        self.assertEqual(device.readings.count(), 1)


class ReadingTests(TestCase):
    def setUp(self):
        self.device = make_device(make_scheme())

    def test_duplicate_with_device_time_is_rejected(self):
        make_reading(self.device)
        with self.assertRaises(IntegrityError):
            make_reading(self.device)

    def test_same_ts_for_another_sensor_or_name_is_fine(self):
        make_reading(self.device)
        make_reading(self.device, sid=uuid.UUID(int=2))
        make_reading(self.device, name='solar')
        self.assertEqual(Reading.objects.count(), 3)

    def test_duplicates_with_receive_time_are_kept(self):
        # ts = 0 gives no key to deduplicate on; the rollup tolerates repeats instead.
        make_reading(self.device, source=Reading.EventAtSource.RECEIVED, ts_raw=0)
        make_reading(self.device, source=Reading.EventAtSource.RECEIVED, ts_raw=0)
        self.assertEqual(Reading.objects.count(), 2)

    def test_status_value_as_text(self):
        reading = Reading.objects.create(
            device=self.device, sid=uuid.uuid4(), kind=Reading.Kind.STATUS, name='fw', value=None,
            value_text='1.4.2', format_version=1, ts_raw=0, received_at=NOW, event_at=NOW,
            event_at_source=Reading.EventAtSource.RECEIVED)
        self.assertEqual(reading.display_value, '1.4.2')
        self.assertIn('st/fw=1.4.2', str(reading))


class LatestValueAndDailyUsageTests(TestCase):
    def setUp(self):
        self.device = make_device(make_scheme())

    def test_one_latest_value_per_device_kind_and_name(self):
        LatestValue.objects.create(device=self.device, kind='tel', name='bat', value=3.9, event_at=NOW)
        LatestValue.objects.create(device=self.device, kind='st', name='bat', value=1, event_at=NOW)
        with self.assertRaises(IntegrityError):
            LatestValue.objects.create(device=self.device, kind='tel', name='bat', value=3.8, event_at=NOW)

    def test_one_daily_usage_per_device_and_date(self):
        day = datetime.date(2026, 12, 1)
        DailyUsage.objects.create(device=self.device, date=day, date_np='2083-08-15', dispenses=5, litres=100)
        with self.assertRaises(IntegrityError):
            DailyUsage.objects.create(device=self.device, date=day, date_np='2083-08-15')


class AlertTests(TestCase):
    def setUp(self):
        self.device = make_device(make_scheme())

    def test_only_one_open_alert_per_kind(self):
        Alert.objects.create(device=self.device, kind=Alert.Kind.LOW_BATTERY, opened_at=NOW)
        Alert.objects.create(device=self.device, kind=Alert.Kind.SILENT, opened_at=NOW)
        with self.assertRaises(IntegrityError):
            Alert.objects.create(device=self.device, kind=Alert.Kind.LOW_BATTERY, opened_at=NOW)

    def test_a_resolved_alert_does_not_block_a_new_one(self):
        old = Alert.objects.create(device=self.device, kind=Alert.Kind.LOW_BATTERY, opened_at=NOW, resolved_at=NOW)
        new = Alert.objects.create(device=self.device, kind=Alert.Kind.LOW_BATTERY, opened_at=NOW)
        self.assertFalse(old.is_open)
        self.assertTrue(new.is_open)


class DeviceAdminTests(TestCase):
    url = '/admin/telemetry/device/'

    def setUp(self):
        self.scheme = make_scheme()
        self.assigned = make_device(self.scheme, 'Tap at school')
        self.unassigned = make_device()
        self.other_unassigned = make_device()
        admin_user = Users.objects.create_superuser(username='admin', password='pw', name='Admin', email='admin@example.com')
        self.client.force_login(admin_user)

    def changelist(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return set(response.context['cl'].result_list)

    def test_unassigned_filter(self):
        self.assertEqual(self.changelist(assigned='no'), {self.unassigned, self.other_unassigned})
        self.assertEqual(self.changelist(assigned='yes'), {self.assigned})

    def test_search_on_part_of_the_device_id_keeps_the_filter(self):
        part = str(self.unassigned.device_id)[-12:]
        self.assertEqual(self.changelist(q=part), {self.unassigned})
        self.assertEqual(self.changelist(q=str(self.assigned.device_id)[:13], assigned='no'), set())
        self.assertEqual(self.changelist(q='school'), {self.assigned})

    def test_assign_a_device_to_a_scheme(self):
        response = self.client.post(f'{self.url}{self.unassigned.pk}/change/', {
            'water_scheme': self.scheme.pk, 'label': 'Tap by the temple', 'litres_per_token': 20,
            'is_active': 'on',
            'latest_values-TOTAL_FORMS': 0, 'latest_values-INITIAL_FORMS': 0,
            'alerts-TOTAL_FORMS': 0, 'alerts-INITIAL_FORMS': 0,
        })
        self.assertEqual(response.status_code, 302, response.content[:2000])
        self.unassigned.refresh_from_db()
        self.assertEqual(self.unassigned.water_scheme, self.scheme)
        self.assertEqual(self.unassigned.label, 'Tap by the temple')

    def test_device_id_can_be_set_on_add_but_not_changed(self):
        add = self.client.get(f'{self.url}add/')
        self.assertContains(add, 'name="device_id"')
        change = self.client.get(f'{self.url}{self.assigned.pk}/change/')
        self.assertNotContains(change, 'name="device_id"')
        self.assertContains(change, str(self.assigned.device_id))

    def test_telemetry_pages_are_read_only(self):
        make_reading(self.assigned)
        for model in ['reading', 'dailyusage', 'alert']:
            self.assertEqual(self.client.get(f'/admin/telemetry/{model}/').status_code, 200, model)
            self.assertEqual(self.client.get(f'/admin/telemetry/{model}/add/').status_code, 403, model)
