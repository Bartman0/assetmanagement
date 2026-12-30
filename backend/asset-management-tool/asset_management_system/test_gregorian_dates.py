"""The API uses Gregorian dates only (docs/plan-remove-nepali-calendar.md, step 1)."""
import datetime

from django.test import TestCase
from rest_framework.test import APIClient

from config_pannel.models import WaterScheme, WaterSupplyRecord
from finance.models import Income, IncomeCategory
from users.models import Users


class GregorianDateTests(TestCase):
    def setUp(self):
        self.scheme = WaterScheme.objects.create(
            scheme_name='Scheme G', location='Test', tool_start_date=datetime.date(2025, 1, 1), period=1)
        self.caretaker = Users.objects.create(
            username='caretaker-g', name='Caretaker G', water_scheme=self.scheme, is_care_taker=True)
        self.client = APIClient()
        self.client.force_authenticate(user=self.caretaker)
        self.sales = IncomeCategory.objects.get(water_scheme=self.scheme, name='Water Sales')

    def test_new_schemes_are_gregorian(self):
        self.assertEqual(self.scheme.system_date_format, 'en')

    def test_supply_record_stores_the_picked_day_and_no_nepali_text(self):
        response = self.client.post('/api/v1/water-supply-record/nep/create/',
                                    {'date_from': '2026-12-01', 'total_supply': 100, 'is_daily': True}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        record = WaterSupplyRecord.objects.get(water_scheme=self.scheme)
        self.assertEqual(record.supply_date, datetime.date(2026, 12, 1))
        self.assertIsNone(record.supply_date_np)

    def test_income_responses_have_no_date_np(self):
        response = self.client.post('/api/v1/income/nep/create/',
                                    {'category': self.sales.pk, 'date': '2026-12-01', 'title': 'Tariffs',
                                     'income_amount': 100, 'water_supplied': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn('date_np', response.json())
        self.assertIsNone(Income.objects.get().date_np)

        rows = self.client.get(f'/api/v1/income/nep/list/{self.scheme.slug}/', {'year': 2026, 'month': 12}).json()
        self.assertEqual(len(rows), 1)
        self.assertNotIn('date_np', rows[0])
        self.assertEqual(rows[0]['date'], '2026-12-01')  # dates keep Latin digits, also for nep
        self.assertEqual(rows[0]['category']['name'], 'पानी बिक्री')  # the language follows <lang>

    def test_months_are_gregorian_months(self):
        for day in (datetime.date(2026, 11, 30), datetime.date(2026, 12, 1), datetime.date(2026, 12, 31)):
            Income.objects.create(category=self.sales, date=day, title=str(day), income_amount=1)
        rows = self.client.get(f'/api/v1/income/en/list/{self.scheme.slug}/', {'year': 2026, 'month': 12}).json()
        self.assertEqual([r['date'] for r in rows], ['2026-12-01', '2026-12-31'])


class RejectBikramSambatDatesTests(TestCase):
    """Old app versions may still send BS dates; the server answers 400 instead of storing them."""

    def setUp(self):
        self.scheme = WaterScheme.objects.create(
            scheme_name='Scheme B', location='Test', tool_start_date=datetime.date(2025, 1, 1), period=1)
        self.caretaker = Users.objects.create(
            username='caretaker-b', name='Caretaker B', water_scheme=self.scheme, is_care_taker=True)
        self.client = APIClient()
        self.client.force_authenticate(user=self.caretaker)

    def assertRejected(self, response):
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('Gregorian', response.json()['error'][0])

    def test_json_body(self):
        self.assertRejected(self.client.post('/api/v1/water-supply-record/nep/create/',
                                             {'date_from': '2082-08-15', 'total_supply': 100, 'is_daily': True},
                                             format='json'))
        self.assertFalse(WaterSupplyRecord.objects.exists())

    def test_nested_json_and_short_android_spelling(self):
        self.assertRejected(self.client.post('/api/v1/water-test-results/nep/create/',
                                             {'date_from': '2025-08-01', 'test_result_parameter': [{'date': '2082-4-1'}]},
                                             format='json'))

    def test_form_body(self):
        self.assertRejected(self.client.post('/api/v1/close-income-expense/nep/', {'date': '2082-08-30'}))

    def test_query_parameters(self):
        slug = self.scheme.slug
        self.assertRejected(self.client.get(f'/api/v1/income/nep/list/{slug}/', {'year': 2082, 'month': 4}))
        self.assertRejected(self.client.get(f'/api/v1/income/nep/list-all/{slug}/',
                                            {'date_from': '2082-04-01', 'date_to': '2082-04-31'}))

    def test_gregorian_dates_pass(self):
        response = self.client.get(f'/api/v1/income/nep/list/{self.scheme.slug}/', {'year': 2059, 'month': 4})
        self.assertEqual(response.status_code, 200)

    def test_far_next_action_is_not_mistaken_for_bs(self):
        from asset_management_system.middleware import _bs_year
        self.assertFalse(_bs_year('next_action', '2066-01-01'))
        self.assertTrue(_bs_year('apply_date', '2082-01-01'))

    def test_only_the_api(self):
        response = self.client.get('/admin/login/', {'date': '2082-01-01'})
        self.assertNotEqual(response.status_code, 400)
