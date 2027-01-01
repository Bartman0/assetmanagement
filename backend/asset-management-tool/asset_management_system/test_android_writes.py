"""The maintenance log and water test saves of the Android app, with the requests it sends.

The app's requests are in the Retrofit services under mobile/access-management-app
(MaintenanceService, WaterService). Gson leaves null fields out, so a field the app
has no value for is missing from the request, not null.
"""
import base64
import datetime
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from config_pannel.models import QualityTestParameter, WaterTestResults
from maintenance.models import ComponentInfo, ComponentInfoLog

from .demo_data import build_data

PNG = base64.b64decode(  # 1x1 pixel
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


class AndroidWriteTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        media = override_settings(MEDIA_ROOT=self.media)
        media.enable()
        self.addCleanup(media.disable)

        self.roles = build_data()
        self.care, self.scheme = self.roles['care_en']
        self.other_scheme = self.roles['care_nep'][1]
        self.client = APIClient()
        self.client.force_authenticate(user=self.care)
        self.info = ComponentInfo.objects.filter(component__category__water_scheme=self.scheme).get()

    # ---------- maintenance log (multipart, see RemoteMaintenanceSource.getRequestBodyMap) ----------

    def log_request(self, **fields):
        body = {'component': str(self.info.pk), 'maintenance_date': '2025-09-01', 'possible_failure': 'Leak',
                'maintenance_action': 'Fixed the leak', 'duration': '1', 'remarks': 'Done',
                'componant_picture': SimpleUploadedFile('leak.png', PNG, content_type='image/png')}
        body.update(fields)
        return {k: v for k, v in body.items() if v is not None}

    def test_scheduled_log_with_a_total_cost(self):
        response = self.client.post('/api/v1/maintenance/component-info-log/en/create/',
                                    self.log_request(cost_total='300'), format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        log = ComponentInfoLog.objects.get(pk=response.json()['id'])
        self.assertEqual(log.log_type, 'Maintenance')
        self.assertEqual(log.component, self.info)
        self.assertEqual(log.component1, self.info.component)
        self.assertFalse(log.is_cost_seggregated)
        self.assertEqual((log.cost_total, log.labour_cost, log.material_cost, log.replacement_cost), (300, 0, 0, 0))
        self.assertTrue(log.componant_picture.name.startswith(f'asset-component-log/{self.scheme.slug}/'))

    def test_scheduled_log_with_separate_costs(self):
        # The app's "extra cost" box: cost_total 0 and the three parts.
        response = self.client.post('/api/v1/maintenance/component-info-log/en/create/',
                                    self.log_request(cost_total='0', labour_cost='100', material_cost='150',
                                                     replacement_cost='0'), format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        log = ComponentInfoLog.objects.get(pk=response.json()['id'])
        self.assertTrue(log.is_cost_seggregated)
        self.assertEqual((log.cost_total, log.labour_cost, log.material_cost, log.replacement_cost), (0, 100, 150, 0))
        self.assertEqual(log.total, 250)

    def test_unscheduled_log_is_an_issue(self):
        response = self.client.post('/api/v1/maintenance/component-info-log/en/create/?type=not-schedule',
                                    self.log_request(cost_total='300'), format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(ComponentInfoLog.objects.get(pk=response.json()['id']).log_type, 'Issue')

    def test_update_keeps_the_log_type(self):
        created = self.client.post('/api/v1/maintenance/component-info-log/en/create/?type=not-schedule',
                                   self.log_request(cost_total='300'), format='multipart').json()
        response = self.client.put(f'/api/v1/maintenance/component-info-log/en/update/{created["id"]}/',
                                   self.log_request(id=str(created['id']), cost_total='350', componant_picture=None),
                                   format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        log = ComponentInfoLog.objects.get(pk=created['id'])
        self.assertEqual((log.log_type, log.cost_total), ('Issue', 350))

    def test_nepali_edit_sends_the_date_back_in_devanagari(self):
        nep_client = APIClient()
        care_nep, nep_scheme = self.roles['care_nep']
        nep_client.force_authenticate(user=care_nep)
        info = ComponentInfo.objects.filter(component__category__water_scheme=nep_scheme).get()
        log = ComponentInfoLog.objects.get(component=info)
        url = f'/api/v1/maintenance/component-info-log/nep/update/{log.pk}/'
        shown = nep_client.get(url).json()
        self.assertEqual(shown['maintenance_date'], '२०२५-०८-१५')
        response = nep_client.put(url, self.log_request(
            id=str(log.pk), component=str(info.pk), maintenance_date=shown['maintenance_date'],
            duration=shown['duration'], cost_total='450', componant_picture=None), format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        log.refresh_from_db()
        self.assertEqual((log.maintenance_date, log.cost_total), (datetime.date(2025, 8, 15), 450))

    def test_issues_dont_count_towards_the_scheduled_limit(self):
        # Every 3 months: 4 scheduled logs a year. The demo data already has one.
        for _ in range(3):
            self.client.post('/api/v1/maintenance/component-info-log/en/create/?type=not-schedule',
                             self.log_request(cost_total='1'), format='multipart')
        for _ in range(3):
            response = self.client.post('/api/v1/maintenance/component-info-log/en/create/',
                                        self.log_request(cost_total='1'), format='multipart')
            self.assertEqual(response.status_code, 201, response.content)
        response = self.client.post('/api/v1/maintenance/component-info-log/en/create/',
                                    self.log_request(cost_total='1'), format='multipart')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('4 logs', str(response.json()))

    # ---------- water test result (JSON, see QualityTestViewModel.createWaterTestResult) ----------

    def post_result(self, **fields):
        ph = QualityTestParameter.objects.get(water_scheme=self.scheme, parameter_name='pH')
        body = {'date_from': '2025-08-20', 'test_result_parameter': [{'parameter': str(ph.pk), 'value': '7.1'}]}
        body.update(fields)
        return self.client.post('/api/v1/water-test-results/en/create/', body, format='json')

    def test_water_test_for_one_day(self):
        response = self.post_result()
        self.assertEqual(response.status_code, 201, response.content)
        result = WaterTestResults.objects.get(water_scheme=self.scheme, date=datetime.date(2025, 8, 20))
        self.assertEqual(result.test_result_parameter.get().value, 7.1)

    def test_water_test_for_a_range_of_days(self):
        response = self.post_result(date_to='2025-08-22', supply_belts='1')
        self.assertEqual(response.status_code, 201, response.content)
        days = WaterTestResults.objects.filter(water_scheme=self.scheme, date__gte=datetime.date(2025, 8, 20))
        self.assertEqual(sorted(r.date.day for r in days), [20, 21, 22])

    def test_water_test_replaces_only_this_schemes_result(self):
        other = WaterTestResults.objects.create(water_scheme=self.other_scheme, date=datetime.date(2025, 8, 20))
        self.assertEqual(self.post_result().status_code, 201)
        self.assertEqual(self.post_result().status_code, 201)
        self.assertTrue(WaterTestResults.objects.filter(pk=other.pk).exists())
        self.assertEqual(WaterTestResults.objects.filter(water_scheme=self.scheme,
                                                         date=datetime.date(2025, 8, 20)).count(), 1)
