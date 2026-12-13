import datetime

from django.test import TestCase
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
