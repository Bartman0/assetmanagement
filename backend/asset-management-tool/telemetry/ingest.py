"""Store parsed readings: the Django half of the ingest service. No MQTT here.

What happens to a parsed message depends on its device:

- unknown: a Device row is created without a scheme, so an admin can assign it;
  the reading itself is not stored;
- known but unassigned or inactive: only last_seen_at is updated;
- assigned: the Reading is stored, LatestValue is updated, and the reading is
  handed to Celery (telemetry.process_reading).

Device lookups are cached for a minute, so a device assigned in the admin is
picked up within that time.
"""
import datetime
import logging
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Device, LatestValue, Reading
from .parsing import ParsedReading

log = logging.getLogger('telemetry.ingest')

STORED = 'stored'
DUPLICATE = 'duplicate'
NEW_DEVICE = 'new_device'
UNASSIGNED = 'unassigned'
INACTIVE = 'inactive'


@dataclass
class _CachedDevice:
    pk: int
    scheme_id: Optional[int]
    is_active: bool
    loaded_at: float  # monotonic seconds
    last_seen_written: Optional[datetime.datetime] = None


def enqueue_with_celery(reading_id: int) -> None:
    from .tasks import process_reading

    process_reading.delay(reading_id)


class Store:
    def __init__(self, enqueue: Optional[Callable[[int], None]] = enqueue_with_celery,
                 cache_seconds: float = 60, last_seen_every: datetime.timedelta = datetime.timedelta(minutes=1),
                 clock: Callable[[], float] = time.monotonic):
        self.enqueue = enqueue
        self.cache_seconds = cache_seconds
        self.last_seen_every = last_seen_every
        self.clock = clock
        self._devices: Dict[object, _CachedDevice] = {}

    def save(self, reading: ParsedReading, delayed: bool = False) -> str:
        """Store one parsed reading; return what happened (STORED, DUPLICATE, ...)."""
        device = self._device(reading.device_id)
        if device is None:
            self._create_device(reading)
            return NEW_DEVICE
        self._touch(device, reading.received_at)
        if not device.is_active:
            return INACTIVE
        if device.scheme_id is None:
            return UNASSIGNED

        try:
            with transaction.atomic():
                row = Reading.objects.create(
                    device_id=device.pk, sid=reading.sid, kind=reading.kind, name=reading.name,
                    value=reading.value, value_text=reading.value_text, format_version=reading.format_version,
                    ts_raw=reading.ts_raw, received_at=reading.received_at, event_at=reading.event_at,
                    event_at_source=reading.event_at_source, delayed=delayed)
        except IntegrityError:
            # The same message with the same device time is already stored (QoS 1
            # redelivery). Forget the device too, in case it was deleted meanwhile.
            self._devices.pop(reading.device_id, None)
            return DUPLICATE

        self._update_latest(device.pk, reading)
        if self.enqueue:
            try:
                self.enqueue(row.pk)
            except Exception:  # Redis down: the reading is stored, only its checks are skipped
                log.warning('could not enqueue reading %s for processing', row.pk, exc_info=True)
        return STORED

    def forget(self) -> None:
        """Drop the device cache (e.g. after a database reconnect)."""
        self._devices.clear()

    # ---------- devices ----------

    def _device(self, device_id) -> Optional[_CachedDevice]:
        cached = self._devices.get(device_id)
        if cached and self.clock() - cached.loaded_at < self.cache_seconds:
            return cached
        row = Device.objects.filter(device_id=device_id).values('pk', 'water_scheme_id', 'is_active').first()
        if row is None:
            self._devices.pop(device_id, None)
            return None
        fresh = _CachedDevice(row['pk'], row['water_scheme_id'], row['is_active'], self.clock(),
                              cached.last_seen_written if cached else None)
        self._devices[device_id] = fresh
        return fresh

    def _create_device(self, reading: ParsedReading) -> None:
        device, created = Device.objects.get_or_create(
            device_id=reading.device_id,
            defaults={'first_seen_at': reading.received_at, 'last_seen_at': reading.received_at})
        if created:
            log.info('new device %s: assign it to a scheme in the admin to store its readings', reading.device_id)
        self._devices[reading.device_id] = _CachedDevice(
            device.pk, device.water_scheme_id, device.is_active, self.clock(), reading.received_at)

    def _touch(self, device: _CachedDevice, received_at: datetime.datetime) -> None:
        """Update last_seen_at, at most once a minute per device."""
        if device.last_seen_written and received_at - device.last_seen_written < self.last_seen_every:
            return
        Device.objects.filter(pk=device.pk).update(
            last_seen_at=received_at, first_seen_at=Coalesce('first_seen_at', Value(received_at)))
        device.last_seen_written = received_at

    # ---------- latest values ----------

    def _update_latest(self, device_pk: int, reading: ParsedReading) -> None:
        """Keep the newest value per device, kind and name. A null value doesn't replace a real one."""
        if reading.value is None and not reading.value_text:
            return
        fields = {'value': reading.value, 'value_text': reading.value_text, 'event_at': reading.event_at}
        updated = LatestValue.objects.filter(
            device_id=device_pk, kind=reading.kind, name=reading.name, event_at__lte=reading.event_at,
        ).update(updated_at=timezone.now(), **fields)
        if updated:
            return
        try:
            with transaction.atomic():
                LatestValue.objects.create(device_id=device_pk, kind=reading.kind, name=reading.name, **fields)
        except IntegrityError:
            pass  # a newer value is already there: this one arrived late
