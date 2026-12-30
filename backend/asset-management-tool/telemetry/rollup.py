"""Daily volume per tap from the `tach` counter (docs/plan-mqtt-ingestion.md, phase 5).

`tach` is a running (cumulative) counter of dispensed tokens. A day's dispenses are the counter's
increase over that UTC day: from the last reading before the day to the last reading in it. So
duplicate messages, which repeat a value, add nothing.

- **Counter reset.** When the counter goes down (power loss, battery swap) counting starts again
  from the new value, and the day is marked incomplete: the dispenses between the reset and the
  first reading after it are unknown.
- **Stale duplicates.** A message delivered again after newer ones repeats a value already seen.
  That is not a reset, and it is skipped.
- **Complete** means the day is over, there was a reading before it, the counter didn't reset, and
  the device never went quiet for longer than SILENT_HOURS.

`rollup()` recalculates today and yesterday, so messages that arrive late still count on their day.
For schemes with `supply_from_telemetry` the devices' litres per day go into the scheme's
`WaterSupplyRecord` with `source="telemetry"`. A record entered by hand is never overwritten.
"""
import datetime
import logging

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from config_pannel.models import WaterScheme, WaterSupplyRecord

from .models import DailyUsage, Device, Reading

log = logging.getLogger(__name__)
UTC = datetime.timezone.utc
COUNTER = 'tach'
DAY = datetime.timedelta(days=1)


def day_start(day):
    return datetime.datetime.combine(day, datetime.time.min, tzinfo=UTC)


def _max_gap():
    return datetime.timedelta(hours=settings.TELEMETRY_ALERTS['SILENT_HOURS'])


def _counter_readings(device):
    return (Reading.objects
            .filter(device=device, kind=Reading.Kind.TELEMETRY, name=COUNTER, value__isnull=False)
            .order_by('event_at', 'id'))


def compute_day(device, day, now=None):
    """The DailyUsage values of `device` on UTC `day`, or None if it sent no counter reading that day."""
    now = now or timezone.now()
    start, end = day_start(day), day_start(day) + DAY
    readings = list(_counter_readings(device).filter(event_at__gte=start, event_at__lt=end)
                    .values_list('event_at', 'value'))
    if not readings:
        return None
    before = _counter_readings(device).filter(event_at__lt=start).values_list('event_at', 'value').last()

    if before:
        previous, counter_start = int(before[1]), int(before[1])
        seen = {previous}
    else:
        previous, counter_start = None, int(readings[0][1])
        seen = set()
    dispenses, reset = 0, False
    for _, value in readings:
        value = int(value)
        if previous is None or value == previous:
            pass
        elif value > previous:
            dispenses += value - previous
        elif value in seen:
            continue  # an older message delivered again: keep counting from the newer value
        else:
            reset = True  # counting starts again from the new value
        seen.add(value)
        previous = value

    # Silent stretches, from the reading before the day to the end of the day (or now). A long
    # silence just before midnight also counts: its dispenses land on this day, maybe wrongly.
    times = [before[0] if before else start] + [at for at, _ in readings] + [min(end, now)]
    longest_gap = max(b - a for a, b in zip(times, times[1:]))
    complete = end <= now and before is not None and not reset and longest_gap <= _max_gap()

    return {'counter_start': counter_start, 'counter_end': previous, 'dispenses': dispenses,
            'litres': round(dispenses * device.litres_per_token, 2), 'complete': complete}


def rollup_device(device, day, now=None):
    values = compute_day(device, day, now)
    if values is None:
        return None
    usage, _ = DailyUsage.objects.update_or_create(device=device, date=day, defaults=values)
    return usage


def write_supply_record(scheme, day):
    """Write the scheme's litres on `day` to its WaterSupplyRecord. Returns the record, or None if not written."""
    total = (DailyUsage.objects.filter(device__water_scheme=scheme, date=day)
             .aggregate(litres=Sum('litres'))['litres'])
    if total is None:  # no tap reported that day
        return None
    with transaction.atomic():
        record = WaterSupplyRecord.objects.select_for_update().filter(water_scheme=scheme, supply_date=day).first()
        if record is None:
            return WaterSupplyRecord.objects.create(
                water_scheme=scheme, supply_date=day, total_supply=round(total, 2), is_daily=True,
                source=WaterSupplyRecord.Source.TELEMETRY)
        if record.source != WaterSupplyRecord.Source.TELEMETRY:
            log.info('rollup: %s already has a supply record entered by hand on %s; left as it is', scheme, day)
            return None
        record.total_supply, record.is_daily = round(total, 2), True
        record.save(update_fields=['total_supply', 'is_daily'])
        return record


def rollup(now=None, days=2):
    """Recalculate the last `days` UTC days (today and yesterday by default) for every assigned device."""
    now = now or timezone.now()
    today = now.astimezone(UTC).date()
    dates = [today - datetime.timedelta(days=n) for n in range(days - 1, -1, -1)]
    rows = 0
    for device in Device.objects.filter(water_scheme__isnull=False):
        for day in dates:
            rows += rollup_device(device, day, now) is not None
    records = 0
    for scheme in WaterScheme.objects.filter(supply_from_telemetry=True):
        for day in dates:
            records += write_supply_record(scheme, day) is not None
    return rows, records
