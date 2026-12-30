import datetime
import os
from unittest import mock

from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from config_pannel.models import WaterScheme, WaterSupplyRecord
from users.models import Users


class CreateWaterSupplyRecordTests(TestCase):
	"""Saving a supply record must only touch the caretaker's own scheme."""

	url = '/api/v1/water-supply-record/en/create/'
	day = datetime.date(2026, 12, 1)

	def setUp(self):
		self.scheme_a = self.make_scheme('Scheme A')
		self.scheme_b = self.make_scheme('Scheme B')
		self.caretaker_a = Users.objects.create(
			username='caretaker-a', name='Caretaker A', water_scheme=self.scheme_a, is_care_taker=True)
		self.client = APIClient()
		self.client.force_authenticate(user=self.caretaker_a)

	@staticmethod
	def make_scheme(name):
		return WaterScheme.objects.create(
			scheme_name=name, location='Test', tool_start_date=datetime.date(2026, 1, 1),
			period=1, system_date_format='en')

	def make_record(self, scheme, date, total_supply):
		return WaterSupplyRecord.objects.create(
			water_scheme=scheme, supply_date=date, supply_date_np='2083-08-15',
			total_supply=total_supply, is_daily=True)

	def post(self, **data):
		return self.client.post(self.url, {'is_daily': True, **data}, format='json')

	def test_single_day_leaves_other_scheme_unchanged(self):
		record_b = self.make_record(self.scheme_b, self.day, 500)

		response = self.post(date_from='2026-12-01', total_supply=120)

		self.assertEqual(response.status_code, 201, response.content)
		record_b.refresh_from_db()
		self.assertEqual(record_b.water_scheme, self.scheme_b)
		self.assertEqual(record_b.total_supply, 500)
		record_a = WaterSupplyRecord.objects.get(water_scheme=self.scheme_a, supply_date=self.day)
		self.assertEqual(record_a.total_supply, 120)
		self.assertEqual(response.json()['id'], record_a.id)

	def test_date_range_leaves_other_scheme_unchanged(self):
		record_b = self.make_record(self.scheme_b, self.day + datetime.timedelta(days=1), 500)

		response = self.post(date_from='2026-12-01', date_to='2026-12-03', total_supply=120)

		self.assertEqual(response.status_code, 201, response.content)
		record_b.refresh_from_db()
		self.assertEqual(record_b.water_scheme, self.scheme_b)
		self.assertEqual(record_b.total_supply, 500)
		self.assertEqual(WaterSupplyRecord.objects.filter(water_scheme=self.scheme_a).count(), 3)

	def test_updates_own_record_for_same_day(self):
		record_a = self.make_record(self.scheme_a, self.day, 80)
		self.make_record(self.scheme_b, self.day, 500)

		response = self.post(date_from='2026-12-01', total_supply=120)

		self.assertEqual(response.status_code, 201, response.content)
		record_a.refresh_from_db()
		self.assertEqual(record_a.total_supply, 120)
		self.assertEqual(WaterSupplyRecord.objects.filter(water_scheme=self.scheme_a).count(), 1)


class TelemetryFieldTests(TestCase):
	"""Fields added for TokenTap telemetry (docs/plan-mqtt-ingestion.md, phase 1)."""

	def test_scheme_defaults(self):
		scheme = CreateWaterSupplyRecordTests.make_scheme('Scheme A')
		scheme.refresh_from_db()
		self.assertEqual(str(scheme.timezone), 'Asia/Kathmandu')
		self.assertFalse(scheme.supply_from_telemetry)

	def test_scheme_api_shows_timezone_as_text(self):
		from rest_framework.renderers import JSONRenderer
		from rest_framework.test import APIRequestFactory
		from config_pannel.api.serializers import WaterSchemeListSerializer

		scheme = CreateWaterSupplyRecordTests.make_scheme('Scheme A')
		request = APIRequestFactory().get('/')
		with mock.patch.dict(os.environ, {'FRONTEND_DOMAIN_URL': 'http://frontend.test'}):
			data = WaterSchemeListSerializer(scheme, context={'request': request}).data
		self.assertIn(b'"timezone":"Asia/Kathmandu"', JSONRenderer().render(data))

	def test_supply_record_source_defaults_to_manual(self):
		scheme = CreateWaterSupplyRecordTests.make_scheme('Scheme A')
		record = WaterSupplyRecord.objects.create(
			water_scheme=scheme, supply_date=datetime.date(2026, 12, 1), supply_date_np='2083-08-15', total_supply=1)
		self.assertEqual(record.source, WaterSupplyRecord.Source.MANUAL)

	def test_one_supply_record_per_scheme_and_day(self):
		from django.db import IntegrityError

		scheme = CreateWaterSupplyRecordTests.make_scheme('Scheme A')
		other = CreateWaterSupplyRecordTests.make_scheme('Scheme B')
		day = datetime.date(2026, 12, 1)
		fields = dict(supply_date=day, supply_date_np='2083-08-15', total_supply=1)
		WaterSupplyRecord.objects.create(water_scheme=scheme, is_daily=True, **fields)
		WaterSupplyRecord.objects.create(water_scheme=other, is_daily=True, **fields)
		with self.assertRaises(IntegrityError):
			WaterSupplyRecord.objects.create(water_scheme=scheme, is_daily=False, **fields)

	def test_scheme_form_and_admin_offer_the_timezone(self):
		from config_pannel.forms import WaterSchemeForm

		form = WaterSchemeForm(data={
			'scheme_name': 'Scheme C', 'location': 'Test', 'tool_start_date': '2026-01-01', 'period': 1,
			'system_date_format': 'en', 'daily_target': 0, 'currency': 'Rs', 'timezone': 'Asia/Kathmandu'})
		self.assertTrue(form.is_valid(), form.errors)
		self.assertEqual(str(form.save().timezone), 'Asia/Kathmandu')

		admin_user = Users.objects.create_superuser(
			username='admin', password='pw', name='Admin', email='admin@example.com')
		self.client.force_login(admin_user)
		response = self.client.get('/admin/config_pannel/waterscheme/add/')
		self.assertContains(response, 'name="timezone"')
		self.assertContains(response, 'name="supply_from_telemetry"')

class MigrationTestCase(TransactionTestCase):
	"""Runs migrations back and forth; subclasses set before and after."""

	def migrate(self, targets):
		from django.db import connection
		from django.db.migrations.executor import MigrationExecutor

		executor = MigrationExecutor(connection)
		executor.loader.build_graph()
		executor.migrate(targets)
		executor.loader.build_graph()
		return executor.loader.project_state([t for t in targets if t[1]]).apps

	def tearDown(self):
		# Leave the database fully migrated for the tests that follow.
		self.migrate(self.migrate_all_targets())

	@staticmethod
	def migrate_all_targets():
		from django.db import connection
		from django.db.migrations.executor import MigrationExecutor

		return MigrationExecutor(connection).loader.graph.leaf_nodes()


class SupplyRecordConstraintMigrationTests(MigrationTestCase):
	"""Migration 0064 stops, and lists the duplicates, instead of failing halfway."""

	before = [('config_pannel', '0063_telemetry_fields'), ('telemetry', None)]
	after = [('config_pannel', '0064_supply_record_one_per_scheme_day')]

	def test_duplicates_stop_the_migration_until_cleaned_up(self):
		apps = self.migrate(self.before)
		Scheme = apps.get_model('config_pannel', 'WaterScheme')
		Record = apps.get_model('config_pannel', 'WaterSupplyRecord')
		scheme = Scheme.objects.create(
			scheme_name='Scheme A', slug='scheme-a', location='Test',
			tool_start_date=datetime.date(2026, 1, 1), period=1, system_date_format='en')
		fields = dict(water_scheme=scheme, supply_date=datetime.date(2026, 12, 1), supply_date_np='2083-08-15')
		keep = Record.objects.create(total_supply=1, is_daily=True, **fields)
		extra = Record.objects.create(total_supply=2, is_daily=False, **fields)

		with self.assertRaisesRegex(RuntimeError, r'scheme \d+, 2026-12-01: 2 records'):
			self.migrate(self.after)

		extra.delete()
		self.migrate(self.after)
		self.assertTrue(Record.objects.filter(pk=keep.pk).exists())


class NepaliTextMigrationTests(MigrationTestCase):
	"""Migration 0065 rewrites stored Nepali text from the 1.0.7 calendar to the current one."""

	before = [('config_pannel', '0064_supply_record_one_per_scheme_day')]
	after = [('config_pannel', '0065_nepali_text_for_new_calendar')]

	def test_rewrites_only_old_calendar_text_and_reverses(self):
		apps = self.migrate(self.before)
		Scheme = apps.get_model('config_pannel', 'WaterScheme')
		Record = apps.get_model('config_pannel', 'WaterSupplyRecord')
		scheme = Scheme.objects.create(
			scheme_name='Scheme N', slug='scheme-n', location='Test',
			tool_start_date=datetime.date(2025, 1, 1), period=1, system_date_format='nep')

		def record(day, text):
			return Record.objects.create(water_scheme=scheme, supply_date=day, supply_date_np=text,
										 total_supply=1, is_daily=True).pk

		shifted = record(datetime.date(2025, 7, 16), '2082-4-1')       # 1.0.7 text, as the Android app spells it
		month_end = record(datetime.date(2025, 8, 16), '2082-04-32')   # a date the new calendar does not have
		by_hand = record(datetime.date(2025, 7, 17), 'not a date')     # unexpected text: left alone
		unaffected = record(datetime.date(2025, 9, 1), '2082-5-16')    # both calendars agree on this day

		def texts():
			return dict(Record.objects.values_list('pk', 'supply_date_np'))

		self.migrate(self.after)
		self.assertEqual(texts(), {shifted: '2082-03-32', month_end: '2082-04-31',
								   by_hand: 'not a date', unaffected: '2082-5-16'})

		self.migrate(self.before)
		self.assertEqual(texts(), {shifted: '2082-04-01', month_end: '2082-04-32',
								   by_hand: 'not a date', unaffected: '2082-5-16'})
