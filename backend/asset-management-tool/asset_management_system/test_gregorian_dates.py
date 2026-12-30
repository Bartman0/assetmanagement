"""The API uses Gregorian dates only (docs/plan-remove-nepali-calendar.md)."""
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

    def test_supply_record_stores_the_picked_day(self):
        response = self.client.post('/api/v1/water-supply-record/nep/create/',
                                    {'date_from': '2026-12-01', 'total_supply': 100, 'is_daily': True}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        record = WaterSupplyRecord.objects.get(water_scheme=self.scheme)
        self.assertEqual(record.supply_date, datetime.date(2026, 12, 1))

    def test_income_responses_have_no_date_np(self):
        response = self.client.post('/api/v1/income/nep/create/',
                                    {'category': self.sales.pk, 'date': '2026-12-01', 'title': 'Tariffs',
                                     'income_amount': 100, 'water_supplied': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn('date_np', response.json())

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
