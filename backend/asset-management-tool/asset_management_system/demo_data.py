"""Fixed demo data: two water schemes with every kind of record, and six roles.

Used by the API contract test (test_api_contract.py) and, through
`manage.py seed_demo`, to fill an empty development database for the
browser smoke run of the web app (docs/plan-react-upgrade.md, step 0).
All dates are fixed, so pages look the same on every run.
"""
import datetime
import uuid

from config_pannel.models import (MinimumUnitRange, NotificationPeriod, NotificationStore, OtherExpense,
                                  OtherExpenseInflationRate, QualityTestParameter, UseBasedUnitRange,
                                  WaterScheme, WaterSchemeData, WaterSupplyRecord, WaterSupplySchedule,
                                  WaterTeriff, WaterTestResultParamters, WaterTestResults)
from finance.models import CashBookClosingMonth, ExpenseCategory, Expenditure, Income, IncomeCategory
from maintenance.models import AssetComponentCategory, ComponentInfo, ComponentInfoLog, Components
from telemetry.models import DailyUsage, Device, LatestValue, Reading
from users.models import Users

PASSWORD = 'Contract-pass-123'
START = datetime.date(2025, 7, 17)


def build_data():
    """Fixed test data; returns {role: (user or None, scheme)}."""
    superuser = Users.objects.create_superuser('contract_super', PASSWORD, 'Contract Super', 'super@example.org')
    roles = {'anon': (None, None), 'super': (superuser, None)}
    for code in ('en', 'nep'):
        scheme = WaterScheme.objects.create(
            scheme_name=f'Contract {code.upper()}', water_source='Spring', location='Lamjung',
            system_built_date=datetime.date(2015, 3, 1), daily_target=5000, tool_start_date=START,
            period=3)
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
            WaterSupplyRecord.objects.create(water_scheme=scheme, supply_date=day,
                                             total_supply=4000 + 100 * i, is_daily=True)
        ph = QualityTestParameter.objects.create(water_scheme=scheme, parameter_name='pH', unit='-',
                                                 types='Chemical', NDWQS_standard='6.5-8.5')
        turbidity = QualityTestParameter.objects.create(water_scheme=scheme, parameter_name='Turbidity', unit='NTU',
                                                        types='Physical', NDWQS_standard='5')
        test_day = datetime.date(2025, 8, 10)
        result = WaterTestResults.objects.create(water_scheme=scheme, date=test_day)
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
            Income.objects.create(category=category, date=day, title=title, income_amount=amount,
                                  water_supplied=100)
        for day, title, amount in ((datetime.date(2025, 8, 25), 'Operator salary', 8000),
                                   (datetime.date(2025, 9, 25), 'Operator salary', 8000)):
            Expenditure.objects.create(category=salaries, date=day, title=title, income_amount=amount)
        CashBookClosingMonth.objects.create(water_scheme=scheme, date=datetime.date(2025, 8, 31))
        intake = AssetComponentCategory.objects.create(water_scheme=scheme, name='Intake')
        pipe = Components.objects.create(category=intake, name='Intake pipe')
        info = ComponentInfo.objects.create(
            component=pipe, possible_failure='Blockage', description='Main intake pipe', component_numbers=1,
            maintenance_cost=500, labour_cost=200, material_cost=300, replacement_cost=0,
            maintenance_action='Clean the screen', maintenance_interval=3, interval_unit='Month',
            impact_of_failure='Total Loss Of Function', possibility_of_failure='Medium', resulting_risk_score=12,
            mitigation='Preventive', responsible='Caretaker', next_action=datetime.date(2025, 10, 17),
            apply_date=START)
        log_day = datetime.date(2025, 8, 15)
        ComponentInfoLog.objects.create(
            component=info, component1=pipe, maintenance_date=log_day,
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
        DailyUsage.objects.create(device=device, date=datetime.date(2025, 8, 1),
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
