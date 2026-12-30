"""TokenTap telemetry: devices, raw readings and what we derive from them.

See docs/plan-mqtt-ingestion.md, "Database changes in detail".
"""
from django.contrib.postgres.indexes import BrinIndex
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from config_pannel.models import NotificationStore, WaterScheme

NAME_LENGTH = 32
VALUE_TEXT_LENGTH = 64


class Device(models.Model):
    """A Tap&Track tracker, identified by the UUID in its MQTT topic.

    The ingest service creates a device the first time it hears from it, without
    a scheme. Readings are only stored once a superuser assigns it to a scheme.
    """

    device_id = models.UUIDField(unique=True, help_text='The device UUID from the MQTT topic.')
    water_scheme = models.ForeignKey(
        WaterScheme, null=True, blank=True, on_delete=models.SET_NULL, related_name='telemetry_devices',
        help_text='Empty while the device is not assigned to one of our schemes.')
    label = models.CharField(max_length=100, blank=True, help_text='Name shown in the apps, e.g. "Tap at school".')
    litres_per_token = models.FloatField(default=20, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)
    first_seen_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    home_lat = models.FloatField(
        null=True, blank=True, verbose_name='home latitude',
        help_text='Where the tap is installed. Set from its first position; '
                  'clear both to take the next position as the new home.')
    home_lon = models.FloatField(null=True, blank=True, verbose_name='home longitude')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['label', 'device_id']

    def __str__(self):
        return self.label or str(self.device_id)

    @property
    def is_assigned(self):
        return self.water_scheme_id is not None


class Reading(models.Model):
    """One MQTT message from an assigned device."""

    class Kind(models.TextChoices):
        TELEMETRY = 'tel', 'Measurement'
        STATUS = 'st', 'Status'

    class EventAtSource(models.TextChoices):
        DEVICE = 'device', 'Device time (ts)'
        RECEIVED = 'received', 'Receive time'

    id = models.BigAutoField(primary_key=True)
    # No separate index: tel_reading_device_name_at starts with device.
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='readings', db_index=False)
    sid = models.UUIDField(help_text='Sensor ID from the message body.')
    kind = models.CharField(max_length=3, choices=Kind.choices)
    name = models.CharField(max_length=NAME_LENGTH)
    value = models.FloatField(null=True, blank=True, help_text='Numeric value; empty when val is null or not a number.')
    value_text = models.CharField(
        max_length=VALUE_TEXT_LENGTH, blank=True,
        help_text='The value as text when it is not a number, e.g. a status string.')
    format_version = models.PositiveSmallIntegerField(help_text='The message format version, v.')
    ts_raw = models.BigIntegerField(null=True, blank=True, help_text='ts as sent; 0 or empty when the device has no time.')
    received_at = models.DateTimeField()
    event_at = models.DateTimeField(help_text='ts when usable, otherwise the receive time.')
    event_at_source = models.CharField(max_length=8, choices=EventAtSource.choices)
    delayed = models.BooleanField(
        default=False, help_text='Arrived in the burst after a reconnect: counts for volume, never opens alerts.')

    class Meta:
        indexes = [
            models.Index(fields=['device', 'name', 'event_at'], name='tel_reading_device_name_at'),
            # For retention (telemetry/ops.py): rows arrive in received_at order, so a BRIN index
            # of a few pages finds the old ones without a B-tree on this busy table.
            BrinIndex(fields=['received_at'], name='tel_reading_received_brin'),
        ]
        constraints = [
            # QoS 1 can deliver a message twice. With a device time the second copy
            # has the same key and is skipped; with a receive time there is no key.
            models.UniqueConstraint(
                fields=['device', 'sid', 'name', 'ts_raw'],
                condition=Q(event_at_source='device'),
                name='tel_reading_unique_device_ts'),
        ]

    def __str__(self):
        return f'{self.device} {self.kind}/{self.name}={self.display_value} at {self.event_at:%Y-%m-%d %H:%M}'

    @property
    def display_value(self):
        return self.value if self.value is not None else (self.value_text or None)


class LatestValue(models.Model):
    """The most recent value per device and name, so the apps don't have to scan Reading."""

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='latest_values')
    kind = models.CharField(max_length=3, choices=Reading.Kind.choices)
    name = models.CharField(max_length=NAME_LENGTH)
    value = models.FloatField(null=True, blank=True)
    value_text = models.CharField(max_length=VALUE_TEXT_LENGTH, blank=True)
    event_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['device', 'kind', 'name']
        constraints = [
            models.UniqueConstraint(fields=['device', 'kind', 'name'], name='tel_latest_unique_device_name'),
        ]

    def __str__(self):
        value = self.value if self.value is not None else (self.value_text or None)
        return f'{self.device} {self.kind}/{self.name}={value}'


class DailyUsage(models.Model):
    """Dispenses and litres per device per UTC day."""

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='daily_usage')
    date = models.DateField(help_text='The UTC day.')
    counter_start = models.BigIntegerField(null=True, blank=True)
    counter_end = models.BigIntegerField(null=True, blank=True)
    dispenses = models.PositiveIntegerField(default=0)
    litres = models.FloatField(default=0)
    complete = models.BooleanField(
        default=False, help_text='False if the device was silent for part of the day or the counter reset.')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'device']
        verbose_name_plural = 'daily usage'
        constraints = [
            models.UniqueConstraint(fields=['device', 'date'], name='tel_daily_unique_device_date'),
        ]

    def __str__(self):
        return f'{self.device} {self.date}: {self.litres:g} L'


class Alert(models.Model):
    """An alert condition on a device, so the same condition pushes only one notification."""

    class Kind(models.TextChoices):
        LOW_BATTERY = 'low_battery', 'Low battery'
        NOT_CHARGING = 'not_charging', 'Not charging'
        SILENT = 'silent', 'Silent'
        MOVED = 'moved', 'Moved'

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='alerts')
    kind = models.CharField(max_length=20, choices=Kind.choices)
    opened_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    notification = models.ForeignKey(
        NotificationStore, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-opened_at']
        constraints = [
            models.UniqueConstraint(
                fields=['device', 'kind'], condition=Q(resolved_at__isnull=True), name='tel_alert_one_open_per_kind'),
        ]

    def __str__(self):
        state = 'open' if self.is_open else 'resolved'
        return f'{self.device}: {self.get_kind_display()} ({state})'

    @property
    def is_open(self):
        return self.resolved_at is None


class IngestOutage(models.Model):
    """A period without messages from any device: our ingest service or its broker connection was down.

    Opened and resolved by telemetry.ops.check_ingest, which mails the operators each time.
    """
    opened_at = models.DateTimeField(help_text='When the check noticed.')
    last_message_at = models.DateTimeField(help_text='The newest message before the silence.')
    resolved_at = models.DateTimeField(null=True, blank=True, help_text='When the check saw messages again.')
    resumed_at = models.DateTimeField(null=True, blank=True, help_text='The first message time seen after it.')

    class Meta:
        ordering = ['-opened_at']

    def __str__(self):
        state = 'open' if self.resolved_at is None else f'until {self.resumed_at:%Y-%m-%d %H:%M}'
        return f'No messages since {self.last_message_at:%Y-%m-%d %H:%M} ({state})'
