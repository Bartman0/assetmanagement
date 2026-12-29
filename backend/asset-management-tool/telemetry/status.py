"""One status per device, worked out on the server so every app shows the same thing."""
from datetime import timedelta

from django.utils import timezone

from .alerts import limits
from .models import Alert

OK = 'ok'
WARNING = 'warning'
SILENT = 'silent'
UNASSIGNED = 'unassigned'
ALL = (OK, WARNING, SILENT, UNASSIGNED)


def device_status(device, open_kinds, now=None):
    """Return ok, warning, silent or unassigned.

    - unassigned: the device has no scheme.
    - silent: a "silent" alert is open, or nothing was heard for SILENT_HOURS.
      The second part covers the minutes before the next silence check, and
      never-seen devices.
    - warning: any other alert is open.
    """
    if device.water_scheme_id is None:
        return UNASSIGNED
    now = now or timezone.now()
    silent_after = timedelta(hours=limits()['SILENT_HOURS'])
    if (Alert.Kind.SILENT in open_kinds or device.last_seen_at is None
            or device.last_seen_at < now - silent_after):
        return SILENT
    if open_kinds:
        return WARNING
    return OK
