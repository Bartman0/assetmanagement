"""API contract snapshot: records every API call on one stack and replays it on another.

A safety net for upgrades of Python, Django, DRF and the other packages
(docs/plan-python-django-upgrade.md, step 1). The old code has few tests, and
the Android app and the React frontend depend on the API responses, so this
test calls every route under /api/v1/ as every role and compares the answers.

    API_CONTRACT=record python manage.py test asset_management_system.test_api_contract
        On the stack you trust (before the upgrade): build the test data, call
        every route, and write the requests and responses to api_contract.json.
    API_CONTRACT=check python manage.py test asset_management_system.test_api_contract
        On the new stack: send exactly the recorded requests, in the same order,
        and fail on any response that differs. API_CONTRACT_REPORT=<file>
        writes all differences to that file.
    API_CONTRACT_TRACEBACKS=1 prints the traceback of every server error.

Without API_CONTRACT the test is skipped: some responses depend on today's
date, so record and check belong to the same day, not to every test run.

How it works:
- The data is built through the ORM with fixed dates and, because of
  reset_sequences, fixed ids: two schemes, one in the English and one in the
  Nepali calendar, each with an administrator and a caretaker, plus a superuser.
- Every route is called as each role, with real JWT bearer tokens, in four
  passes: GET, POST, PUT and PATCH, DELETE. Write payloads are generated from
  the route's serializer when recording, and stored, so the check sends the
  same input even if the new DRF reads serializers differently.
- Responses are compared after masking what changes on every run: JWT tokens,
  timestamps of the moment the test runs, and the random suffix Django adds
  to uploaded file names.
"""
import base64
import datetime
import io
import json
import logging
import os
import platform
import re
import shutil
import tempfile
import unittest
import uuid
from importlib.metadata import version
from unittest import mock
from urllib.parse import urlencode

import nepali_datetime
from django.core.signals import got_request_exception
from django.test import TransactionTestCase, override_settings
from django.urls import URLResolver, get_resolver
from rest_framework import serializers as s
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.tokens import RefreshToken

from config_pannel.models import (MinimumUnitRange, YearsInterval, NotificationPeriod, NotificationStore, OtherExpense,
                                  OtherExpenseInflationRate, QualityTestParameter, UseBasedUnitRange,
                                  WaterScheme, WaterSchemeData, WaterSupplyRecord, WaterSupplySchedule,
                                  WaterTeriff, WaterTestResultParamters, WaterTestResults)
from finance.models import CashBookClosingMonth, ExpenseCategory, Expenditure, Income, IncomeCategory
from maintenance.models import AssetComponentCategory, ComponentInfo, ComponentInfoLog, Components
from telemetry.models import DailyUsage, Device, LatestValue, Reading
from users.models import Users

MODE = os.environ.get('API_CONTRACT', '')
GOLDEN = os.path.join(os.path.dirname(__file__), 'api_contract.json')
PASSWORD = 'Contract-pass-123'
ROLES = ['anon', 'super', 'admin_en', 'care_en', 'admin_nep', 'care_nep']
PASSES = [('GET',), ('POST',), ('PUT', 'PATCH'), ('DELETE',)]
START = datetime.date(2025, 7, 17)  # 2082-04-01 in Bikram Sambat
PNG = base64.b64decode(  # 1x1 pixel
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
JWT_RE = re.compile(r'^[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}$')
MEDIA_SUFFIX_RE = re.compile(r'(/media/\S+)_[A-Za-z0-9]{7}(\.\w+)$')  # Django's random suffix for taken names
DATETIME_RE = re.compile(r'^(\d{4}-\d{2}-\d{2})[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$')


def bs(date):
    return str(nepali_datetime.date.from_datetime_date(date))


# ---------- test data ----------

def build_data():
    """Fixed test data; returns {role: (user or None, scheme)}."""
    superuser = Users.objects.create_superuser('contract_super', PASSWORD, 'Contract Super', 'super@example.org')
    roles = {'anon': (None, None), 'super': (superuser, None)}
    for code, fmt in (('en', 'en'), ('nep', 'nep')):
        scheme = WaterScheme.objects.create(
            scheme_name=f'Contract {code.upper()}', water_source='Spring', location='Lamjung',
            system_built_date=datetime.date(2015, 3, 1), daily_target=5000, tool_start_date=START,
            period=3, system_date_format=fmt)
        WaterSchemeData.objects.create(water_scheme=scheme, household_connection=120, public_connection=4,
                                       commercial_connection=6, institutional_connection=2, apply_date=START)
        MinimumUnitRange.objects.create(water_scheme=scheme, lower_unit=0, higher_unit=10)
        WaterTeriff.objects.create(
            water_scheme=scheme, terif_type='Fixed', rate_for_institution=200, rate_for_household=100,
            rate_for_public=50, rate_for_commercial=150, apply_date=START,
            estimated_paying_connection_household=100, estimated_paying_connection_institution=2,
            estimated_paying_connection_public=4, estimated_paying_connection_commercial=5)
        use_based = WaterTeriff.objects.create(water_scheme=scheme, terif_type='Use Based', apply_date=START)
        UseBasedUnitRange.objects.create(tariff=use_based, unit_from=0, unit_to=10, rate=10, estimated_paying_connection=60)
        UseBasedUnitRange.objects.create(tariff=use_based, unit_from=11, unit_to=30, rate=15, estimated_paying_connection=40)
        WaterSupplySchedule.objects.create(water_scheme=scheme, day='Sunday', time_from=datetime.time(6),
                                           time_to=datetime.time(8), comment='Morning')
        for i in range(5):
            day = datetime.date(2025, 8, 1) + datetime.timedelta(days=i)
            WaterSupplyRecord.objects.create(water_scheme=scheme, supply_date=day, supply_date_np=bs(day),
                                             total_supply=4000 + 100 * i, is_daily=True)
        ph = QualityTestParameter.objects.create(water_scheme=scheme, parameter_name='pH', unit='-',
                                                 types='Chemical', NDWQS_standard='6.5-8.5')
        turbidity = QualityTestParameter.objects.create(water_scheme=scheme, parameter_name='Turbidity', unit='NTU',
                                                        types='Physical', NDWQS_standard='5')
        test_day = datetime.date(2025, 8, 10)
        result = WaterTestResults.objects.create(water_scheme=scheme, date=test_day, date_np=bs(test_day))
        WaterTestResultParamters.objects.create(test_result=result, parameter=ph, value=7.2)
        WaterTestResultParamters.objects.create(test_result=result, parameter=turbidity, value=1.5)
        OtherExpense.objects.create(category='Expenditure', water_scheme=scheme, title='Chlorine',
                                    yearly_expense=12000, apply_date=START)
        OtherExpenseInflationRate.objects.create(water_scheme=scheme, rate=5)
        NotificationPeriod.objects.create(water_scheme=scheme, initial_date=START, income_notification_period=7,
                                          expenditure_notification_period=7, test_result_notification_period=30,
                                          supply_record_notification_period=1)
        NotificationStore.objects.create(water_scheme=scheme, title='Reminder', title_np='सम्झना',
                                         message='Add the supply record', message_np='आपूर्ति रेकर्ड थप्नुहोस्',
                                         notf_type='supply')
        water_sales = IncomeCategory.objects.get(water_scheme=scheme, name='Water Sales')
        fees = IncomeCategory.objects.create(water_scheme=scheme, name='Connection fees')
        salaries = ExpenseCategory.objects.create(water_scheme=scheme, name='Salaries')
        for day, category, title, amount in ((datetime.date(2025, 8, 5), water_sales, 'August tariffs', 15000),
                                             (datetime.date(2025, 8, 20), fees, 'New connection', 3000),
                                             (datetime.date(2025, 9, 5), water_sales, 'September tariffs', 16000)):
            Income.objects.create(category=category, date=day, date_np=bs(day), title=title, income_amount=amount,
                                  water_supplied=100)
        for day, title, amount in ((datetime.date(2025, 8, 25), 'Operator salary', 8000),
                                   (datetime.date(2025, 9, 25), 'Operator salary', 8000)):
            Expenditure.objects.create(category=salaries, date=day, date_np=bs(day), title=title, income_amount=amount)
        CashBookClosingMonth.objects.create(water_scheme=scheme, date=datetime.date(2025, 8, 31))
        intake = AssetComponentCategory.objects.create(water_scheme=scheme, name='Intake')
        pipe = Components.objects.create(category=intake, name='Intake pipe')
        info = ComponentInfo.objects.create(
            component=pipe, possible_failure='Blockage', description='Main intake pipe', component_numbers=1,
            maintenance_cost=500, labour_cost=200, material_cost=300, replacement_cost=0,
            maintenance_action='Clean the screen', maintenance_interval=3, interval_unit='Month',
            impact_of_failure='Total Loss Of Function', possibility_of_failure='Medium', resulting_risk_score=12,
            mitigation='Preventive', responsible='Caretaker', next_action=datetime.date(2025, 10, 17),
            next_action_np=bs(datetime.date(2025, 10, 17)), apply_date=START)
        log_day = datetime.date(2025, 8, 15)
        ComponentInfoLog.objects.create(
            component=info, component1=pipe, maintenance_date=log_day, maintenance_date_np=bs(log_day),
            possible_failure='Blockage', maintenance_action='Cleaned the screen', duration=2, interval_unit='Day',
            cost_total=400, labour_cost=200, material_cost=200, replacement_cost=0, remarks='Leaves',
            log_type='Maintenance', log_status=True)
        device = Device.objects.create(device_id=uuid.UUID(int=0x100 + len(code)), water_scheme=scheme,
                                       label=f'Tap {code}', first_seen_at=datetime.datetime(2025, 8, 1, tzinfo=datetime.timezone.utc))
        at = datetime.datetime(2025, 8, 1, 6, 0, tzinfo=datetime.timezone.utc)
        reading = Reading.objects.create(device=device, sid=uuid.UUID(int=1), kind=Reading.Kind.TELEMETRY, name='bat',
                                         value=3.9, format_version=1, ts_raw=0, received_at=at, event_at=at,
                                         event_at_source=Reading.EventAtSource.RECEIVED)
        LatestValue.objects.create(device=device, kind=Reading.Kind.TELEMETRY, name='bat', value=reading.value,
                                   event_at=at)
        DailyUsage.objects.create(device=device, date=datetime.date(2025, 8, 1), date_np=bs(datetime.date(2025, 8, 1)),
                                  dispenses=40, litres=800)
        n = 1 if code == 'en' else 2
        admin = Users.objects.create(username=f'admin_{code}', name=f'Admin {code}', phone_number=f'98000000{n}1',
                                     water_scheme=scheme, is_administrative_staff=True, is_verified=True)
        care = Users.objects.create(username=f'care_{code}', name=f'Caretaker {code}', phone_number=f'98000000{n}2',
                                    water_scheme=scheme, is_care_taker=True, is_verified=True)
        for user in (admin, care):
            user.set_password(PASSWORD)
            user.save()
        roles[f'admin_{code}'] = (admin, scheme)
        roles[f'care_{code}'] = (care, scheme)
    roles['super'] = (superuser, roles['admin_en'][1])
    return roles


# ---------- routes ----------

def api_routes():
    """[(route, callback)] for every pattern under api/v1/, in a fixed order."""
    def walk(patterns, prefix=''):
        for p in patterns:
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns, prefix + str(p.pattern))
            else:
                yield prefix + str(p.pattern), p.callback
    return sorted(((r, cb) for r, cb in walk(get_resolver().url_patterns) if r.startswith('api/v1/')),
                  key=lambda item: item[0])


def methods_of(callback):
    actions = getattr(callback, 'actions', None)  # viewsets
    if actions:
        return [m.upper() for m in actions]
    cls = getattr(callback, 'cls', None) or getattr(callback, 'view_class', None)
    return [m.upper() for m in ('get', 'post', 'put', 'patch', 'delete') if cls and hasattr(cls, m)]


SCHEME_PATHS = ['water_scheme', 'scheme', 'category__water_scheme', 'tariff__water_scheme',
                'test_result__water_scheme', 'closing_date__water_scheme', 'component__category__water_scheme',
                'component1__category__water_scheme', 'component__component__category__water_scheme']


def scheme_objects(model, scheme):
    qs = model.objects.all()
    for path in SCHEME_PATHS:
        try:
            return qs.filter(**{path: scheme}).order_by('pk')
        except Exception:
            continue
    return qs.order_by('pk')


def view_model(callback):
    cls = getattr(callback, 'cls', None) or getattr(callback, 'view_class', None)
    queryset = getattr(cls, 'queryset', None)
    if queryset is not None:
        return queryset.model
    serializer = getattr(cls, 'serializer_class', None)
    meta = getattr(serializer, 'Meta', None)
    return getattr(meta, 'model', None)


def fill_path(route, callback, role, roles):
    user, scheme = roles[role]
    scheme = scheme or roles['admin_en'][1]
    lang = 'nep' if scheme.system_date_format == 'nep' else 'en'
    model = view_model(callback)
    obj = scheme_objects(model, scheme).first() if model else None
    pk = str(obj.pk) if obj else '999999'
    device = Device.objects.filter(water_scheme=scheme).order_by('pk').first()

    def convert(match):
        kind, name = match.group(1), match.group(2)
        if name == 'lang':
            return lang
        if name in ('slug', 'water_scheme_slug'):
            return scheme.slug
        if name == 'username':
            return roles[f'admin_{lang}'][0].username
        if kind == 'uuid':
            return str(device.device_id)
        return pk
    path = re.sub(r'\(\?P<\w+>[^)]*\)', pk, route).replace('^', '').replace('$', '')
    path = re.sub(r'<(?:(\w+):)?(\w+)>', convert, path)
    return '/' + path


def query_variants(callback, role, roles):
    """Query strings the clients send to this view, besides the plain call: [dict]."""
    cls = getattr(callback, 'cls', None) or getattr(callback, 'view_class', None)
    scheme = roles[role][1] or roles['admin_en'][1]
    nep = scheme.system_date_format == 'nep'
    d1, d2 = datetime.date(2025, 8, 1), datetime.date(2025, 9, 30)
    date_from, date_to = (bs(d1), bs(d2)) if nep else (str(d1), str(d2))
    year, month = (2082, 4) if nep else (2025, 8)
    interval = YearsInterval.objects.filter(scheme=scheme).order_by('pk').first()
    test_parameter = QualityTestParameter.objects.filter(water_scheme=scheme).order_by('pk').first()
    tariff = [{'tariff_type': 'fixed'}, {'tariff_type': 'use'}]
    date_range = [{'date_from': date_from, 'date_to': date_to}]
    this_year = [{'this_year': interval.pk}]
    month_list = [{'year': year, 'month': month}, {'week': 'True', 'start': str(d1), 'end': str(d2)}]
    table = {
        'WaterTariffListView': tariff, 'WaterTariffUpdateView': tariff, 'WaterTariffCreateView': tariff,
        'ConfigGetWaterResultsList': date_range, 'ConfigWaterSupplyRecordListView': date_range,
        'GetWaterResultsView': date_range, 'GetWaterSupplyRecordView': date_range,
        'ExpenditureTotalDateRange': date_range, 'IncomeTotalDateRange': date_range,
        'ExpenseAllListdView': date_range, 'IncomeAllListdView': date_range,
        'WaterSupplyReport': this_year + [{'year': year, 'this_month': month},
                                          {'this_week': 'true', 'date_from': date_from, 'date_to': date_to}],
        'WaterTestResultReport': this_year, 'ExpectedIncomeExpenseCumulativeCashReport': this_year,
        'IncomeExpenditureReport': this_year, 'MaintenanceCostReport': this_year,
        'IncomeListView': month_list, 'ExpenseListView': month_list,
        'MonthIncomeTotal': [{'year': year, 'month': month}], 'MonthExpenditureTotal': [{'year': year, 'month': month}],
        'CashBookImageView': [{'date': bs(datetime.date(2025, 8, 31)) if nep else '2025-08-31'}],
        'ComponentInfoListView': [{'year': interval.pk}, {'type': 'not-schedule', 'year': interval.pk},
                                  {'mitigation': 'Preventive'}, {'ordering': 'maintenance_cost'},
                                  {'ordering': 'resulting_risk_score'}, {'ordering': 'next_action'}],
        'QualityTestParameterView': [{'water_scheme_slug': scheme.slug}],
        'BulkDeleteQualityTestParameter': [{'id': test_parameter.pk}] if test_parameter else [],
    }
    return table.get(cls.__name__, []) if cls else []


def client_flows(roles):
    """The main writes of the Android app, with the request bodies it sends (see the Retrofit services)."""
    flows = []
    for code in ('en', 'nep'):
        care, scheme = roles[f'care_{code}']
        nep = code == 'nep'

        def day(d):
            return bs(d) if nep else str(d)
        ph = QualityTestParameter.objects.filter(water_scheme=scheme, parameter_name='pH').get()
        sales = IncomeCategory.objects.get(water_scheme=scheme, name='Water Sales')
        salaries = ExpenseCategory.objects.get(water_scheme=scheme, name='Salaries')
        info = ComponentInfo.objects.filter(component__category__water_scheme=scheme).order_by('pk').first()
        role, api = f'care_{code}', f'/api/v1'
        supply = {'estimated_household': '120', 'estimated_beneficiaries': '600', 'supply_belts': ''}
        log = {'component': str(info.pk), 'maintenance_date': day(datetime.date(2025, 9, 1)),
               'possible_failure': 'Leak', 'maintenance_action': 'Fixed the leak', 'duration': '1',
               'cost_total': '300', 'labour_cost': '100', 'material_cost': '100', 'replacement_cost': '0',
               'remarks': 'Done', 'componant_picture': '<png:leak.png>'}
        flows += [
            (role, 'POST', f'{api}/water-supply-record/{code}/create/',
             {'date_from': day(datetime.date(2025, 8, 10)), 'date_to': None, 'total_supply': '4200',
              'is_daily': True, **supply}),
            (role, 'POST', f'{api}/water-supply-record/{code}/create/',
             {'date_from': day(datetime.date(2025, 8, 11)), 'date_to': day(datetime.date(2025, 8, 13)),
              'total_supply': '12000', 'is_daily': False, **supply}),
            (role, 'GET', f'{api}/water-supply-record/{code}/get/?date_from={day(datetime.date(2025, 8, 10))}', {}),
            (role, 'POST', f'{api}/water-test-results/{code}/create/',
             {'date_from': day(datetime.date(2025, 8, 12)), 'date_to': None, 'supply_belts': None,
              'test_result_parameter': [{'parameter': str(ph.pk), 'value': '7.1'}]}),
            (role, 'GET', f'{api}/water-test-results/{code}/get/?date_from={day(datetime.date(2025, 8, 12))}', {}),
            (role, 'POST', f'{api}/income/{code}/create/',
             {'category': str(sales.pk), 'date': day(datetime.date(2025, 9, 10)), 'title': 'Tariffs',
              'income_amount': 1500.0, 'water_supplied': 10}),
            (role, 'POST', f'{api}/expenditure/{code}/create/',
             {'category': str(salaries.pk), 'date': day(datetime.date(2025, 9, 12)), 'title': 'Valve repair',
              'income_amount': 700.0, 'remarks': 'Leaking valve'}),
            # Exactly what the app sends: no log_type, which the backend requires (400 before the upgrade too).
            (role, 'POST', f'{api}/maintenance/component-info-log/{code}/create/', log),
            (role, 'POST', f'{api}/maintenance/component-info-log/{code}/create/', {**log, 'log_type': 'Maintenance'}),
            (role, 'POST', f'{api}/maintenance/component-info-log/{code}/create/?type=not-schedule',
             {**log, 'log_type': 'Issue'}),
            (role, 'POST', f'{api}/close-income-expense/{code}/',
             {'date': day(datetime.date(2025, 9, 30)), 'image': '<png:cashbook.png>'}),
            # React frontend: maintenance log with a photo, which goes through Pillow (maintenance/api/utils.compress).
            (f'admin_{code}', 'POST', f'{api}/config-component-log/create/{code}/',
             {'component_info': str(info.pk), 'component1': str(info.component.pk),
              'maintenance_date': day(datetime.date(2025, 9, 2)), 'possible_failure': 'Leak',
              'maintenance_action': 'Replaced the valve', 'duration': '2', 'interval_unit': 'Day', 'cost_total': '500',
              'labour_cost': '0', 'material_cost': '0', 'replacement_cost': '0', 'remarks': 'Old valve',
              'is_cost_seggregated': 'false', 'log_type': 'Maintenance', 'componant_picture': '<png:valve.png>'}),
        ]
    # Gson leaves out null fields, so the app never sends them.
    return [(r, m, p, {k: v for k, v in body.items() if v is not None}) for r, m, p, body in flows]


# ---------- write payloads ----------

def sample(field, name, user, scheme):
    """A plausible value for one serializer field, or None to leave it out."""
    if field.read_only or isinstance(field, (s.HiddenField, s.SerializerMethodField)):
        return None
    if isinstance(field, s.ListSerializer):
        child = payload_from(field.child, user, scheme)
        return [child] if child else []
    if isinstance(field, s.BaseSerializer):
        return payload_from(field, user, scheme)
    if isinstance(field, s.ManyRelatedField):
        one = sample(field.child_relation, name, user, scheme)
        return [one] if one is not None else []
    if isinstance(field, s.PrimaryKeyRelatedField):
        if field.queryset is None:
            return None
        if field.queryset.model is WaterScheme:
            return scheme.pk
        if field.queryset.model is Users:
            return user.pk if user else None
        obj = scheme_objects(field.queryset.model, scheme).first()
        return obj.pk if obj else None
    if isinstance(field, s.SlugRelatedField):
        obj = scheme_objects(field.queryset.model, scheme).first() if field.queryset is not None else None
        return getattr(obj, field.slug_field) if obj else None
    if isinstance(field, s.ImageField) or isinstance(field, s.FileField):
        return f'<png:{name}.png>'
    if isinstance(field, s.BooleanField):
        return True
    if isinstance(field, s.ChoiceField):
        return next(iter(field.choices), None)
    if isinstance(field, s.EmailField):
        return f'{name}@example.org'
    if isinstance(field, s.DateTimeField):
        return '2025-08-15T07:00:00+05:45'
    if isinstance(field, s.DateField):
        return '2025-08-15'
    if isinstance(field, s.TimeField):
        return '07:00:00'
    if isinstance(field, s.IntegerField):
        return 5
    if isinstance(field, (s.FloatField, s.DecimalField)):
        return 12.5
    if isinstance(field, s.ListField):
        one = sample(field.child, name, user, scheme)
        return [one] if one is not None else []
    if isinstance(field, (s.DictField, s.JSONField)):
        return {}
    if isinstance(field, s.CharField):
        if name.endswith('_np') or name in ('date', 'supply_date', 'maintenance_date'):
            return bs(datetime.date(2025, 8, 15)) if name.endswith('_np') else '2025-08-15'
        if 'username' in name:
            return f'new_{scheme.system_date_format}_{name}'
        if 'phone' in name:
            return '9800000009'
        if 'password' in name:
            return PASSWORD
        value = f'Contract {name}'
        return value[:field.max_length] if field.max_length else value
    return None


def payload_from(serializer, user, scheme):
    data = {}
    for name, field in serializer.fields.items():
        value = sample(field, name, user, scheme)
        if value is not None:
            data[name] = value
    return data


def write_payload(callback, method, path, role, roles):
    user, scheme = roles[role]
    scheme = scheme or roles['admin_en'][1]
    cls = getattr(callback, 'cls', None) or getattr(callback, 'view_class', None)
    match = get_resolver().resolve(path.split('?')[0])
    try:
        view = cls()
        view.request = Request(APIRequestFactory().generic(method, path))
        view.request.user = user
        view.format_kwarg, view.args, view.kwargs = None, (), match.kwargs
        actions = getattr(callback, 'actions', None)
        if actions:
            view.action = actions.get(method.lower())
        serializer_cls = view.get_serializer_class()
        return payload_from(serializer_cls(context={'request': view.request, 'view': view}), user, scheme)
    except Exception:
        return {}


def encode(payload):
    """Request kwargs for APIClient: multipart when the payload has a file."""
    if any(isinstance(v, str) and v.startswith('<png:') for v in payload.values()):
        data = {}
        for key, value in payload.items():
            if isinstance(value, str) and value.startswith('<png:'):
                f = io.BytesIO(PNG)
                f.name = value[5:-1]
                data[key] = f
            elif isinstance(value, (dict, list)):
                continue  # nested data can't go in a multipart form
            else:
                data[key] = value
        return {'data': data, 'format': 'multipart'}
    return {'data': payload, 'format': 'json'}


# ---------- responses ----------

def mask(value, today):
    if isinstance(value, dict):
        return {k: mask(v, today) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [mask(v, today) for v in value]
    if isinstance(value, str):
        if JWT_RE.match(value):
            return '<jwt>'
        value = MEDIA_SUFFIX_RE.sub(r'\1_<random>\2', value)
        m = DATETIME_RE.match(value)
        if m and m.group(1) in today:
            return f'<now{m.group(3) or ""}>'
    return value


def describe(response, exceptions, today):
    entry = {'status': response.status_code}
    if exceptions:
        entry['exception'] = exceptions[-1]
    body = response.content.decode('utf-8', 'replace') if response.content else ''
    if body:
        try:
            entry['body'] = mask(json.loads(body), today)
        except ValueError:
            entry['text'] = body[:300]
    return entry


@unittest.skipUnless(MODE in ('record', 'check'), 'set API_CONTRACT=record or API_CONTRACT=check')
def stack():
    """The versions that decide what the API returns, stored with the snapshot."""
    return {'python': platform.python_version(),
            **{name: version(name) for name in ('Django', 'djangorestframework', 'nepali-datetime')}}


class ApiContractTest(TransactionTestCase):
    reset_sequences = True
    maxDiff = None

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        logging.getLogger('django.request').setLevel(logging.CRITICAL)
        self.addCleanup(logging.getLogger('django.request').setLevel, logging.NOTSET)
        # The scheme serializer builds the dashboard link from this setting; .env.dev doesn't set it.
        env = mock.patch.dict(os.environ, {'FRONTEND_DOMAIN_URL': 'https://dashboard.example.org'})
        env.start()
        self.addCleanup(env.stop)
        # Nothing may leave the machine.
        patcher = mock.patch('firebase_admin.messaging.send', return_value='contract-test')
        patcher.start()
        self.addCleanup(patcher.stop)

    def client_for(self, role, roles):
        client = APIClient(HTTP_HOST='testserver')  # real clients always send Host; some views read it
        client.raise_request_exception = False
        user = roles[role][0]
        if user is not None:
            client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
        return client

    def call(self, client, method, path, payload, today):
        exceptions = []

        def catch(sender, request, **kwargs):
            import sys
            import traceback
            exceptions.append(type(sys.exc_info()[1]).__name__)
            if os.environ.get('API_CONTRACT_TRACEBACKS'):
                print(f'\n== {method} {path}\n{traceback.format_exc()}')
        got_request_exception.connect(catch)
        try:
            kwargs = encode(payload) if method != 'GET' else {}
            response = getattr(client, method.lower())(path, **kwargs)
        finally:
            got_request_exception.disconnect(catch)
        return describe(response, exceptions, today)

    def test_api_contract(self):
        with override_settings(MEDIA_ROOT=self.media):
            roles = build_data()
            clients = {role: self.client_for(role, roles) for role in ROLES}
            now = datetime.datetime.now(datetime.timezone.utc)
            today = {str(now.date()), str(datetime.date.today()), str((now - datetime.timedelta(hours=12)).date()),
                     str((now + datetime.timedelta(hours=12)).date())}
            logins = [('POST', '/api/v1/web-login/', 'anon', {'username': 'admin_en', 'password': PASSWORD}),
                      ('POST', '/api/v1/mobile-login/', 'anon', {'phone_number': '9800000022', 'password': PASSWORD}),
                      ('POST', '/api/v1/mobile-login/', 'anon', {'phone_number': '9800000022', 'password': 'wrong-pass'}),
                      ('POST', '/api/v1/web-login/', 'anon', {'username': 'admin_en', 'password': 'wrong-pass'})]
            if MODE == 'record':
                calls = []
                for role, method, path, payload in client_flows(roles):
                    logins.append((method, path, role, payload))
                for method, path, role, payload in logins:
                    calls.append({'method': method, 'path': path, 'role': role, 'payload': payload,
                                  **self.call(clients[role], method, path, payload, today)})
                routes = api_routes()
                for methods in PASSES:
                    for route, callback in routes:
                        for method in methods_of(callback):
                            if method not in methods:
                                continue
                            for role in ROLES:
                                if role == 'anon' and method != 'GET':
                                    continue
                                base = fill_path(route, callback, role, roles)
                                queries = [{}] + query_variants(callback, role, roles)
                                for query in queries:
                                    path = base + ('?' + urlencode(query) if query else '')
                                    payload = {} if method in ('GET', 'DELETE') else \
                                        write_payload(callback, method, path, role, roles)
                                    calls.append({'method': method, 'path': path, 'role': role, 'payload': payload,
                                                  **self.call(clients[role], method, path, payload, today)})
                with open(GOLDEN, 'w') as f:
                    json.dump({'recorded_on': str(datetime.date.today()), 'recorded_with': stack(), 'calls': calls},
                              f, indent=1,
                              ensure_ascii=False, sort_keys=True)
                    f.write('\n')
                print(f'\nAPI contract: recorded {len(calls)} calls in {GOLDEN}')
                return

            with open(GOLDEN) as f:
                golden = json.load(f)
            differences = []
            for expected in golden['calls']:
                got = self.call(clients[expected['role']], expected['method'], expected['path'],
                                expected['payload'], today)
                want = {k: expected[k] for k in ('status', 'exception', 'body', 'text') if k in expected}
                if got != want:
                    differences.append((expected, got))
            report = os.environ.get('API_CONTRACT_REPORT')
            if report:
                with open(report, 'w') as f:
                    for expected, got in differences:
                        want = {k: expected[k] for k in ('status', 'exception', 'body', 'text') if k in expected}
                        f.write(f"== {expected['method']} {expected['path']} as {expected['role']}\n"
                                f"payload: {json.dumps(expected['payload'], ensure_ascii=False)}\n"
                                f"recorded: {json.dumps(want, ensure_ascii=False, sort_keys=True)}\n"
                                f"now:      {json.dumps(got, ensure_ascii=False, sort_keys=True)}\n\n")
            summary = '\n'.join(f"{e['method']} {e['path']} as {e['role']}: recorded {e['status']}, now {g['status']}"
                                for e, g in differences[:40])
            if differences:
                self.fail(f"{len(differences)} of {len(golden['calls'])} calls differ "
                          f"(recorded on {golden['recorded_on']} with {golden.get('recorded_with')}, "
                          f"now {stack()}):\n{summary}")
