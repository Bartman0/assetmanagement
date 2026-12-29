from rest_framework import serializers

from ..alerts import tap_name
from ..models import Alert, DailyUsage, Reading
from ..status import ALL, device_status

# Latest values shown in the device list.
LIST_VALUES = ('bat', 'solar', 'rssi', 'lat', 'lon')


class DeviceSerializer(serializers.Serializer):
    """A tap in the scheme's list. Expects the prefetches made by DeviceListView."""

    device_id = serializers.UUIDField()
    name = serializers.SerializerMethodField(help_text='The label, or "Tap " and the start of the device ID.')
    label = serializers.CharField()
    status = serializers.SerializerMethodField(help_text=f'One of: {", ".join(ALL)}.')
    open_alerts = serializers.SerializerMethodField(help_text='Kinds of the open alerts.')
    last_seen_at = serializers.DateTimeField()
    bat = serializers.SerializerMethodField(help_text='Battery, V.')
    solar = serializers.SerializerMethodField(help_text='Solar panel, V.')
    rssi = serializers.SerializerMethodField(help_text='Signal strength, dBm.')
    lat = serializers.SerializerMethodField()
    lon = serializers.SerializerMethodField()
    dispenses_today = serializers.SerializerMethodField(
        help_text="Tokens dispensed so far today in the scheme's time zone; null until the daily rollup has run.")
    litres_today = serializers.SerializerMethodField(help_text='Litres so far today; null until the daily rollup has run.')

    def get_name(self, device):
        return tap_name(device)

    def _open_kinds(self, device):
        return sorted({a.kind for a in device.open_alerts})

    def get_open_alerts(self, device):
        return self._open_kinds(device)

    def get_status(self, device):
        return device_status(device, self._open_kinds(device), self.context.get('now'))

    def _value(self, device, name):
        for latest in device.latest_values.all():
            if latest.name == name:
                return latest.value
        return None

    def get_bat(self, device):
        return self._value(device, 'bat')

    def get_solar(self, device):
        return self._value(device, 'solar')

    def get_rssi(self, device):
        return self._value(device, 'rssi')

    def get_lat(self, device):
        return self._value(device, 'lat')

    def get_lon(self, device):
        return self._value(device, 'lon')

    def get_dispenses_today(self, device):
        return device.today_usage[0].dispenses if device.today_usage else None

    def get_litres_today(self, device):
        return device.today_usage[0].litres if device.today_usage else None


class DailyUsageSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyUsage
        fields = ['date', 'date_np', 'dispenses', 'litres', 'complete', 'counter_start', 'counter_end']


class ReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reading
        fields = ['event_at', 'kind', 'name', 'value', 'value_text', 'event_at_source', 'delayed']


class AlertSerializer(serializers.ModelSerializer):
    device_id = serializers.UUIDField(source='device.device_id')
    device_name = serializers.SerializerMethodField()
    kind_label = serializers.CharField(source='get_kind_display')
    is_open = serializers.BooleanField()

    class Meta:
        model = Alert
        fields = ['id', 'device_id', 'device_name', 'kind', 'kind_label', 'opened_at', 'resolved_at', 'is_open',
                  'notification']

    def get_device_name(self, alert):
        return tap_name(alert.device)
