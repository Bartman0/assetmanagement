import datetime
import uuid

import nepali_datetime
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from config_pannel.models import WaterScheme
from telemetry.models import Alert, DailyUsage, Device, LatestValue, Reading
from telemetry.tests import make_device, make_scheme
from users.models import Users

H = datetime.timedelta(hours=1)
D = datetime.timedelta(days=1)
UTC = datetime.timezone.utc
BASE = '/api/v1/telemetry'


def make_user(scheme, username):
    return Users.objects.create(username=username, name=username, water_scheme=scheme)


def local_today(scheme):
    return timezone.localtime(timezone.now(), scheme.timezone).date()


def add_reading(device, name, value, event_at):
    return Reading.objects.create(
        device=device, sid=uuid.UUID(int=1), kind='tel', name=name, value=value, format_version=1, ts_raw=0,
        received_at=event_at, event_at=event_at, event_at_source='received')


def add_latest(device, name, value, at=None):
    LatestValue.objects.create(device=device, kind='tel', name=name, value=value, event_at=at or timezone.now())


def add_alert(device, kind, opened_at=None, resolved_at=None):
    return Alert.objects.create(device=device, kind=kind, opened_at=opened_at or timezone.now(), resolved_at=resolved_at)


class ApiTestCase(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.scheme_a = make_scheme('Scheme A')
        self.scheme_b = make_scheme('Scheme B')
        self.user_a = make_user(self.scheme_a, 'alice')
        self.user_b = make_user(self.scheme_b, 'bob')
        self.tap_a = make_device(self.scheme_a, 'Tap at school', last_seen_at=self.now - 10 * 60 * datetime.timedelta(seconds=1))
        self.tap_b = make_device(self.scheme_b, 'Tap at temple', last_seen_at=self.now)
        self.client = self.client_for(self.user_a)

    def client_for(self, user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION='Bearer ' + user.tokens()['access'])
        return client

    def get(self, path, client=None, **params):
        response = (client or self.client).get(BASE + path, params)
        return response

    def ok(self, path, **params):
        response = self.get(path, **params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()


class SchemeScopeTests(ApiTestCase):
    """Done when: a user of scheme A cannot see scheme B's devices."""

    def test_device_list_shows_only_own_scheme(self):
        self.assertEqual([d['device_id'] for d in self.ok('/devices/')], [str(self.tap_a.device_id)])
        bob = self.get('/devices/', self.client_for(self.user_b)).json()
        self.assertEqual([d['device_id'] for d in bob], [str(self.tap_b.device_id)])

    def test_other_schemes_device_details_are_not_found(self):
        for path in ('daily', 'readings'):
            response = self.get(f'/devices/{self.tap_b.device_id}/{path}/')
            self.assertEqual(response.status_code, 404, path)

    def test_unknown_device_is_not_found(self):
        self.assertEqual(self.get(f'/devices/{uuid.uuid4()}/readings/').status_code, 404)

    def test_alerts_show_only_own_scheme(self):
        own = add_alert(self.tap_a, 'low_battery')
        add_alert(self.tap_b, 'low_battery')
        self.assertEqual([a['id'] for a in self.ok('/alerts/')], [own.id])
        self.assertEqual(self.ok('/alerts/', device_id=str(self.tap_b.device_id)), [])

    def test_user_without_scheme_sees_nothing(self):
        client = self.client_for(make_user(None, 'nobody'))
        self.assertEqual(self.get('/devices/', client).json(), [])
        self.assertEqual(self.get('/alerts/', client).json(), [])
        self.assertEqual(self.get(f'/devices/{self.tap_a.device_id}/daily/', client).status_code, 404)

    def test_login_is_required(self):
        for path in ('/devices/', '/alerts/', f'/devices/{self.tap_a.device_id}/readings/'):
            self.assertEqual(APIClient().get(BASE + path).status_code, 401, path)

    def test_unassigned_devices_are_not_listed(self):
        make_device(None, 'Foreign', last_seen_at=self.now)
        self.assertEqual(len(self.ok('/devices/')), 1)


class DeviceListTests(ApiTestCase):
    def test_fields(self):
        for name, value in (('bat', 3.91), ('solar', 4.2), ('rssi', -85), ('lat', 27.6), ('lon', 85.5)):
            add_latest(self.tap_a, name, value)
        add_latest(self.tap_a, 'tach', 1234)
        DailyUsage.objects.create(device=self.tap_a, date=local_today(self.scheme_a), date_np='x', dispenses=12, litres=240)
        DailyUsage.objects.create(device=self.tap_a, date=local_today(self.scheme_a) - D, date_np='x', dispenses=99, litres=1980)

        [tap] = self.ok('/devices/')
        self.assertEqual(tap['name'], 'Tap at school')
        self.assertEqual((tap['status'], tap['open_alerts']), ('ok', []))
        self.assertEqual((tap['bat'], tap['solar'], tap['rssi'], tap['lat'], tap['lon']), (3.91, 4.2, -85, 27.6, 85.5))
        self.assertNotIn('tach', tap)
        self.assertEqual((tap['dispenses_today'], tap['litres_today']), (12, 240))
        self.assertIsNotNone(tap['last_seen_at'])

    def test_missing_values_are_null(self):
        [tap] = self.ok('/devices/')
        self.assertEqual((tap['bat'], tap['litres_today'], tap['dispenses_today']), (None, None, None))

    def test_device_without_label_gets_a_name(self):
        Device.objects.filter(pk=self.tap_a.pk).update(label='')
        [tap] = self.ok('/devices/')
        self.assertEqual(tap['name'], f'Tap {str(self.tap_a.device_id)[:8]}')

    def test_inactive_devices_are_not_listed(self):
        Device.objects.filter(pk=self.tap_a.pk).update(is_active=False)
        self.assertEqual(self.ok('/devices/'), [])

    def test_status(self):
        cases = [
            ('ok', [], self.now),
            ('warning', ['low_battery'], self.now),
            ('warning', ['moved', 'not_charging'], self.now),
            ('silent', ['silent'], self.now - 7 * H),
            ('silent', ['low_battery', 'silent'], self.now - 7 * H),
            ('silent', [], self.now - 7 * H),  # before the next silence check
            ('silent', [], None),              # never heard from
        ]
        for expected, kinds, last_seen in cases:
            with self.subTest(expected=expected, kinds=kinds, last_seen=last_seen):
                Alert.objects.all().delete()
                Device.objects.filter(pk=self.tap_a.pk).update(last_seen_at=last_seen)
                for kind in kinds:
                    add_alert(self.tap_a, kind)
                add_alert(self.tap_a, 'moved', self.now - D, resolved_at=self.now)  # resolved: doesn't count
                [tap] = self.ok('/devices/')
                self.assertEqual(tap['status'], expected)
                self.assertEqual(tap['open_alerts'], sorted(kinds))

    def test_query_count_does_not_grow_with_devices(self):
        def queries():
            with CaptureQueriesContext(connection) as ctx:
                self.ok('/devices/')
            return len(ctx)

        few = queries()
        for i in range(5):
            tap = make_device(self.scheme_a, f'Tap {i}', last_seen_at=self.now)
            add_latest(tap, 'bat', 3.9)
            add_alert(tap, 'low_battery')
        self.assertEqual(queries(), few)


class DailyUsageTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.today = local_today(self.scheme_a)
        for days_ago in range(40):
            date = self.today - days_ago * D
            DailyUsage.objects.create(device=self.tap_a, date=date, date_np=f'np-{days_ago}', dispenses=days_ago,
                                      litres=days_ago * 20, complete=True)
        self.path = f'/devices/{self.tap_a.device_id}/daily/'

    def test_default_is_the_last_30_days_oldest_first(self):
        rows = self.ok(self.path)
        self.assertEqual(len(rows), 30)
        self.assertEqual((rows[0]['date'], rows[-1]['date']), (str(self.today - 29 * D), str(self.today)))
        self.assertEqual(set(rows[0]), {'date', 'date_np', 'dispenses', 'litres', 'complete', 'counter_start', 'counter_end'})

    def test_date_range(self):
        rows = self.ok(self.path, date_from=str(self.today - 3 * D), date_to=str(self.today - 2 * D))
        self.assertEqual([r['dispenses'] for r in rows], [3, 2])

    def test_nepali_dates_for_nep_schemes(self):
        WaterScheme.objects.filter(pk=self.scheme_a.pk).update(system_date_format='nep')
        date_from = nepali_datetime.date.from_datetime_date(self.today - 3 * D)
        date_to = nepali_datetime.date.from_datetime_date(self.today - 2 * D)
        rows = self.ok(self.path, date_from=str(date_from), date_to=str(date_to))
        self.assertEqual([r['dispenses'] for r in rows], [3, 2])

    def test_bad_dates_are_rejected(self):
        for params in ({'date_from': '29-12-2026'}, {'date_to': '2026-13-01'}, {'date_from': 'yesterday'},
                       {'date_from': str(self.today), 'date_to': str(self.today - D)}):
            with self.subTest(params=params):
                self.assertEqual(self.get(self.path, **params).status_code, 400)


class ReadingTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.path = f'/devices/{self.tap_a.device_id}/readings/'

    def test_name_filter_and_order(self):
        add_reading(self.tap_a, 'bat', 3.9, self.now - 2 * H)
        add_reading(self.tap_a, 'bat', 3.8, self.now - 3 * H)
        add_reading(self.tap_a, 'solar', 4.0, self.now - H)
        page = self.ok(self.path, name='bat')
        self.assertEqual(page['count'], 2)
        self.assertEqual([r['value'] for r in page['results']], [3.8, 3.9])
        self.assertEqual(set(page['results'][0]),
                         {'event_at', 'kind', 'name', 'value', 'value_text', 'event_at_source', 'delayed'})
        self.assertEqual(self.ok(self.path)['count'], 3)

    def test_days_are_the_schemes_local_days(self):
        # Asia/Kathmandu is UTC+5:45: 2026-12-28 18:15 UTC is 2026-12-29 00:00 local.
        inside = [datetime.datetime(2026, 12, 28, 18, 15, tzinfo=UTC), datetime.datetime(2026, 12, 29, 18, 14, tzinfo=UTC)]
        outside = [datetime.datetime(2026, 12, 28, 18, 14, tzinfo=UTC), datetime.datetime(2026, 12, 29, 18, 15, tzinfo=UTC)]
        for at in inside + outside:
            add_reading(self.tap_a, 'bat', 3.9, at)
        page = self.ok(self.path, date_from='2026-12-29', date_to='2026-12-29')
        self.assertEqual([r['event_at'] for r in page['results']],
                         ['2026-12-28T18:15:00Z', '2026-12-29T18:14:00Z'])

    def test_default_is_the_last_7_days(self):
        add_reading(self.tap_a, 'bat', 3.9, self.now - 3 * D)
        add_reading(self.tap_a, 'bat', 3.9, self.now - 8 * D)
        self.assertEqual(self.ok(self.path)['count'], 1)

    def test_pagination(self):
        for i in range(5):
            add_reading(self.tap_a, 'bat', 3.0 + i / 10, self.now - (5 - i) * H)
        page = self.ok(self.path, page_size=2)
        self.assertEqual((page['count'], len(page['results'])), (5, 2))
        self.assertIn('page=2', page['next'])
        self.assertEqual(len(self.ok(self.path, page_size=2, page=3)['results']), 1)


class AlertListTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.open_old = add_alert(self.tap_a, 'silent', self.now - 60 * D)
        self.resolved_recent = add_alert(self.tap_a, 'low_battery', self.now - 2 * D, resolved_at=self.now - D)
        self.resolved_old = add_alert(self.tap_a, 'low_battery', self.now - 40 * D, resolved_at=self.now - 39 * D)
        self.open_new = add_alert(self.tap_a, 'moved', self.now - H)

    def ids(self, **params):
        return [a['id'] for a in self.ok('/alerts/', **params)]

    def test_default_is_open_and_recent_newest_first(self):
        self.assertEqual(self.ids(), [self.open_new.id, self.resolved_recent.id, self.open_old.id])

    def test_open_filter(self):
        self.assertEqual(self.ids(open='true'), [self.open_new.id, self.open_old.id])
        self.assertEqual(self.ids(open='false'), [self.resolved_recent.id])

    def test_fields(self):
        alert = self.ok('/alerts/', open='true')[0]
        self.assertEqual(alert['device_id'], str(self.tap_a.device_id))
        self.assertEqual((alert['device_name'], alert['kind'], alert['kind_label'], alert['is_open']),
                         ('Tap at school', 'moved', 'Moved', True))

    def test_bad_parameters_are_rejected(self):
        self.assertEqual(self.get('/alerts/', open='maybe').status_code, 400)
        self.assertEqual(self.get('/alerts/', device_id='not-a-uuid').status_code, 400)


class SwaggerTests(ApiTestCase):
    def test_endpoints_are_documented(self):
        schema = APIClient().get('/schema/?format=json').json()
        paths = {path: spec for path, spec in schema['paths'].items() if path.startswith('/api/v1/telemetry/')}
        self.assertEqual(set(paths), {
            '/api/v1/telemetry/devices/', '/api/v1/telemetry/devices/{device_id}/daily/',
            '/api/v1/telemetry/devices/{device_id}/readings/', '/api/v1/telemetry/alerts/'})
        params = {p['name'] for p in paths['/api/v1/telemetry/devices/{device_id}/readings/']['get']['parameters']}
        self.assertTrue({'name', 'date_from', 'date_to', 'page', 'page_size'} <= params, params)
        self.assertEqual(paths['/api/v1/telemetry/alerts/']['get']['tags'], ['telemetry'])
