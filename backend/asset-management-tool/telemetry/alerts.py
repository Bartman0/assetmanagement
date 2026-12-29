"""Alert rules for TokenTap devices.

An alert opens once per condition: it creates an Alert row, a NotificationStore
row with notf_type "tap_alert", and one push to the scheme's Firebase topic.
While it is open the same condition sends nothing; a good value resolves it.
See docs/plan-mqtt-ingestion.md, phase 3.

- check_reading() runs for every stored reading (task telemetry.process_reading).
- check_silence() runs every 15 minutes (task telemetry.silence_check).

Rules:
- Readings marked delayed (the backlog after our own reconnect) never open or
  resolve an alert, because they describe the past. They do prove the device is
  alive, so they resolve "silent".
- A reading older than the device's latest value for the same name is skipped:
  the newer value decides.
"""
import logging
import math
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Exists, F, Max, OuterRef
from django.utils import timezone

from config_pannel.models import NotificationStore

from .models import Alert, Device, LatestValue, Reading

log = logging.getLogger(__name__)

NOTF_TYPE = 'tap_alert'
TITLE_LENGTH = 50
MESSAGE_LENGTH = 250

DEFAULTS = {
    'LOW_BATTERY_VOLTS': 3.5,
    'BATTERY_OK_VOLTS': 3.6,
    'SOLAR_MIN_VOLTS': 0.5,
    'NOT_CHARGING_HOURS': 48,
    'SILENT_HOURS': 6,
    'MOVED_METRES': 200,
    'INGEST_STALE_MINUTES': 30,
}


def limits():
    return {**DEFAULTS, **getattr(settings, 'TELEMETRY_ALERTS', {})}


# Texts per alert kind: title, title_np, message, message_np. The message gets
# the tap's name and the detail values. The Nepali texts need a check by a native speaker.
TEXTS = {
    Alert.Kind.LOW_BATTERY: (
        'Tap battery low',
        'ट्यापको ब्याट्री कम छ',
        '{tap}: battery at {volts:.2f} V. Check the solar panel and the tap.',
        '{tap}: ब्याट्री {volts:.2f} V मा छ। सोलार प्यानल र ट्याप जाँच गर्नुहोस्।',
    ),
    Alert.Kind.NOT_CHARGING: (
        'Tap not charging',
        'ट्याप चार्ज भइरहेको छैन',
        '{tap}: the solar panel has given no power for {hours} hours. '
        'Check that it is clean, connected and not in the shade.',
        '{tap}: सोलार प्यानलबाट {hours} घण्टादेखि बिजुली आएको छैन। '
        'प्यानल सफा, जोडिएको र छायामा नभएको जाँच गर्नुहोस्।',
    ),
    Alert.Kind.SILENT: (
        'Tap not reporting',
        'ट्यापबाट सन्देश आएको छैन',
        "{tap}: no messages for {hours} hours. Check the tap's power and signal.",
        '{tap}: {hours} घण्टादेखि कुनै सन्देश आएको छैन। ट्यापको बिजुली र सिग्नल जाँच गर्नुहोस्।',
    ),
    Alert.Kind.MOVED: (
        'Tap moved',
        'ट्याप सारिएको छ',
        '{tap}: the tap is {metres} m from where it was installed.',
        '{tap}: ट्याप जडान गरिएको ठाउँबाट {metres} मिटर टाढा छ।',
    ),
}


# ---------- per reading ----------

def check_reading(reading: Reading) -> None:
    """Open or resolve alerts for one newly stored reading."""
    device = reading.device
    if not device.is_active or device.water_scheme_id is None:
        return

    resolve(device, Alert.Kind.SILENT, reading.received_at)
    if reading.delayed or reading.kind != Reading.Kind.TELEMETRY or reading.value is None:
        return
    if _is_stale(reading):
        return

    rule = RULES.get(reading.name)
    if rule:
        rule(device, reading)


def _is_stale(reading):
    return LatestValue.objects.filter(
        device_id=reading.device_id, kind=reading.kind, name=reading.name, event_at__gt=reading.event_at).exists()


def _battery(device, reading):
    lim = limits()
    volts = reading.value
    if volts < lim['LOW_BATTERY_VOLTS']:
        open_alert(device, Alert.Kind.LOW_BATTERY, reading.event_at, volts=volts)
    elif volts >= lim['BATTERY_OK_VOLTS']:
        resolve(device, Alert.Kind.LOW_BATTERY, reading.event_at)


def _solar(device, reading):
    lim = limits()
    if reading.value > lim['SOLAR_MIN_VOLTS']:
        resolve(device, Alert.Kind.NOT_CHARGING, reading.event_at)
        return
    if has_open(device, Alert.Kind.NOT_CHARGING):
        return

    # No power for the whole window, and the device has been reporting solar
    # for at least that long (a newly installed tap at night is not a fault).
    hours = lim['NOT_CHARGING_HOURS']
    window_start = reading.event_at - timedelta(hours=hours)
    solar = Reading.objects.filter(device=device, kind=Reading.Kind.TELEMETRY, name='solar')
    long_enough = solar.filter(event_at__lte=window_start).exists()
    if not long_enough:
        return
    had_power = solar.filter(
        event_at__gt=window_start, event_at__lte=reading.event_at, value__gt=lim['SOLAR_MIN_VOLTS']).exists()
    if not had_power:
        open_alert(device, Alert.Kind.NOT_CHARGING, reading.event_at, hours=hours)


def _position(device, reading):
    lat, lon = _latest_position(device)
    if lat is None:
        return
    if device.home_lat is None or device.home_lon is None:
        # First position, or the admin cleared home after a planned move.
        Device.objects.filter(pk=device.pk).update(home_lat=lat, home_lon=lon)
        device.home_lat, device.home_lon = lat, lon
        resolve(device, Alert.Kind.MOVED, reading.event_at)
        return

    metres = distance_m(device.home_lat, device.home_lon, lat, lon)
    if metres > limits()['MOVED_METRES']:
        open_alert(device, Alert.Kind.MOVED, reading.event_at, metres=round(metres))
    else:
        resolve(device, Alert.Kind.MOVED, reading.event_at)


def _latest_position(device):
    """The device's latest lat and lon, or (None, None) if either is missing or not a real fix.

    lat and lon arrive as separate messages, so for a moment after a move one
    of them is still old. That can only make the distance smaller, never larger.
    """
    values = dict(LatestValue.objects.filter(
        device=device, kind=Reading.Kind.TELEMETRY, name__in=('lat', 'lon'), value__isnull=False,
    ).values_list('name', 'value'))
    lat, lon = values.get('lat'), values.get('lon')
    if lat is None or lon is None:
        return None, None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None, None
    return lat, lon


RULES = {'bat': _battery, 'solar': _solar, 'lat': _position, 'lon': _position}


def distance_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres (haversine)."""
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1, math.sqrt(a)))


# ---------- silence ----------

def check_silence(now=None) -> int:
    """Open "silent" for assigned devices without messages for SILENT_HOURS; return how many opened.

    If no device at all, ours or foreign, was heard from recently, the problem
    is on our side (ingest service or broker connection down). Then nothing
    opens, so an outage of ours doesn't page every scheme.
    """
    now = now or timezone.now()
    lim = limits()

    # Backstop for the resolve in check_reading: a device heard from since the alert opened.
    Alert.objects.filter(
        kind=Alert.Kind.SILENT, resolved_at__isnull=True, device__last_seen_at__gt=F('opened_at'),
    ).update(resolved_at=now)

    newest = Device.objects.aggregate(newest=Max('last_seen_at'))['newest']
    if newest is None or newest < now - timedelta(minutes=lim['INGEST_STALE_MINUTES']):
        log.warning('silence check skipped: no messages from any device since %s', newest)
        return 0

    open_silent = Alert.objects.filter(device=OuterRef('pk'), kind=Alert.Kind.SILENT, resolved_at__isnull=True)
    silent = (Device.objects
              .filter(is_active=True, water_scheme__isnull=False,
                      last_seen_at__lt=now - timedelta(hours=lim['SILENT_HOURS']))
              .exclude(Exists(open_silent))
              .select_related('water_scheme'))
    opened = 0
    for device in silent:
        hours = int((now - device.last_seen_at).total_seconds() // 3600)
        if open_alert(device, Alert.Kind.SILENT, now, hours=hours):
            opened += 1
    return opened


# ---------- opening and resolving ----------

def has_open(device, kind) -> bool:
    return Alert.objects.filter(device=device, kind=kind, resolved_at__isnull=True).exists()


def open_alert(device, kind, at, **detail):
    """Open an alert unless one is open already; on open, store a notification and push it.

    Returns the new Alert, or None if one was already open. Two workers racing
    on the same device can't both open one: the partial unique index stops the second.
    """
    if has_open(device, kind):
        return None
    scheme = device.water_scheme
    title, title_np, message, message_np = TEXTS[kind]
    tap = tap_name(device)
    try:
        with transaction.atomic():
            alert = Alert.objects.create(device=device, kind=kind, opened_at=at)
            alert.notification = NotificationStore.objects.create(
                water_scheme=scheme, notf_type=NOTF_TYPE,
                title=title[:TITLE_LENGTH], title_np=title_np[:TITLE_LENGTH],
                message=message.format(tap=tap, **detail)[:MESSAGE_LENGTH],
                message_np=message_np.format(tap=tap, **detail)[:MESSAGE_LENGTH])
            alert.save(update_fields=['notification'])
    except IntegrityError:
        return None
    log.info('alert opened: %s on %s (%s)', kind, device.device_id, scheme.slug)
    push(alert.notification, scheme)
    return alert


def resolve(device, kind, at) -> int:
    """Resolve the open alert of this kind, if it opened at or before `at`. Resolving sends nothing.

    A reading from before the alert opened (a late task) says nothing about whether it is over.
    """
    n = Alert.objects.filter(
        device=device, kind=kind, resolved_at__isnull=True, opened_at__lte=at).update(resolved_at=at)
    if n:
        log.info('alert resolved: %s on %s', kind, device.device_id)
    return n


def tap_name(device):
    return device.label or f'Tap {str(device.device_id)[:8]}'


def push(notification, scheme):
    """Send one push to the scheme's Firebase topic, as the existing reminders do."""
    if not getattr(settings, 'TELEMETRY_PUSH', True):
        log.info('push switched off (TELEMETRY_PUSH): %s to %s', notification.title, scheme.slug)
        return
    # Imported here: importing pusher initialises Firebase.
    from asset_management_system.pusher import sendPushNotification
    sendPushNotification(
        notification.id, notification.created_date, notification.title, notification.message,
        notification.message_np, notification.title_np, scheme.slug, NOTF_TYPE)
