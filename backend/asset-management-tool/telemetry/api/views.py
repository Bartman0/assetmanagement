"""Read API for TokenTap telemetry, under /api/v1/telemetry/.

Every endpoint shows only the logged-in user's scheme, the same way
NotificationStoreList does. Dates in query parameters are YYYY-MM-DD in the
scheme's own calendar: Bikram Sambat for schemes with system_date_format "nep",
like the rest of the API. Days are the scheme's local days.
"""
import datetime
import uuid

from django.db.models import Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from asset_management_system.utils import nep_to_eng_full_date
from users.models import Users

from ..models import Alert, DailyUsage, Device, LatestValue, Reading
from .serializers import LIST_VALUES, AlertSerializer, DailyUsageSerializer, DeviceSerializer, ReadingSerializer

TAG = 'telemetry'
DAILY_DEFAULT_DAYS = 30
READINGS_DEFAULT_DAYS = 7
RECENT_ALERT_DAYS = 30


def _date_param(name):
    return openapi.Parameter(
        name, openapi.IN_QUERY, type=openapi.TYPE_STRING,
        description="YYYY-MM-DD, in Bikram Sambat for schemes that use the Nepali calendar.")


class SchemeScoped(ListAPIView):
    """Base for the telemetry endpoints: the user's scheme, its devices, and date parameters."""

    permission_classes = [IsAuthenticated]
    filter_backends = []  # no generic ?ordering= or filters: each view filters explicitly
    pagination_class = None

    def scheme(self):
        if not hasattr(self, '_scheme'):
            user = Users.objects.select_related('water_scheme').filter(id=self.request.user.id).first()
            self._scheme = user.water_scheme if user else None
        return self._scheme

    def device(self):
        """The device in the URL, if it belongs to the user's scheme; otherwise 404."""
        scheme = self.scheme()
        if scheme is None:
            raise Http404
        return get_object_or_404(Device, device_id=self.kwargs['device_id'], water_scheme=scheme)

    def local_today(self):
        return timezone.localtime(timezone.now(), self.scheme().timezone).date()

    def date_range(self, default_days):
        """date_from and date_to as Gregorian dates; by default the last `default_days` days up to today."""
        date_to = self._parse_date('date_to') or self.local_today()
        date_from = self._parse_date('date_from') or date_to - datetime.timedelta(days=default_days - 1)
        if date_from > date_to:
            raise ValidationError({'date_from': 'must not be after date_to'})
        return date_from, date_to

    def _parse_date(self, name):
        text = self.request.query_params.get(name)
        if not text:
            return None
        try:
            if self.scheme().system_date_format == 'nep':
                return nep_to_eng_full_date(text)
            return datetime.date.fromisoformat(text)
        except (ValueError, IndexError, OverflowError):
            raise ValidationError({name: f'not a valid date: {text!r}; use YYYY-MM-DD'})

    def local_day_start(self, date):
        return timezone.make_aware(datetime.datetime.combine(date, datetime.time.min), self.scheme().timezone)


@method_decorator(name='get', decorator=swagger_auto_schema(
    tags=[TAG], operation_summary="The scheme's taps",
    operation_description='Active taps of the logged-in user\'s scheme, with status (ok, warning, silent), '
                          'open alerts, latest battery, solar, signal and position, and today\'s volume.'))
class DeviceListView(SchemeScoped):
    serializer_class = DeviceSerializer

    def get_queryset(self):
        scheme = self.scheme()
        if scheme is None:
            return Device.objects.none()
        today = self.local_today()
        return (Device.objects
                .filter(water_scheme=scheme, is_active=True)
                .prefetch_related(
                    Prefetch('latest_values', queryset=LatestValue.objects.filter(
                        kind=Reading.Kind.TELEMETRY, name__in=LIST_VALUES)),
                    Prefetch('alerts', queryset=Alert.objects.filter(resolved_at__isnull=True),
                             to_attr='open_alerts'),
                    Prefetch('daily_usage', queryset=DailyUsage.objects.filter(date=today), to_attr='today_usage'))
                .order_by('label', 'device_id'))

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'now': timezone.now()}


@method_decorator(name='get', decorator=swagger_auto_schema(
    tags=[TAG], operation_summary='Daily volume of one tap',
    operation_description=f'One row per local day. Without dates: the last {DAILY_DEFAULT_DAYS} days.',
    manual_parameters=[_date_param('date_from'), _date_param('date_to')]))
class DailyUsageListView(SchemeScoped):
    serializer_class = DailyUsageSerializer

    def get_queryset(self):
        device = self.device()
        date_from, date_to = self.date_range(DAILY_DEFAULT_DAYS)
        return DailyUsage.objects.filter(device=device, date__gte=date_from, date__lte=date_to).order_by('date')


class ReadingPagination(PageNumberPagination):
    page_size = 1000
    page_size_query_param = 'page_size'
    max_page_size = 5000


@method_decorator(name='get', decorator=swagger_auto_schema(
    tags=[TAG], operation_summary='Raw readings of one tap, for the detail chart',
    operation_description=f'Oldest first, paginated. Without dates: the last {READINGS_DEFAULT_DAYS} days.',
    manual_parameters=[
        openapi.Parameter('name', openapi.IN_QUERY, type=openapi.TYPE_STRING,
                          description='Only this value, e.g. bat, solar, rssi, tach.'),
        _date_param('date_from'), _date_param('date_to')]))
class ReadingListView(SchemeScoped):
    serializer_class = ReadingSerializer
    pagination_class = ReadingPagination

    def get_queryset(self):
        device = self.device()
        date_from, date_to = self.date_range(READINGS_DEFAULT_DAYS)
        readings = Reading.objects.filter(
            device=device,
            event_at__gte=self.local_day_start(date_from),
            event_at__lt=self.local_day_start(date_to + datetime.timedelta(days=1)))
        name = self.request.query_params.get('name')
        if name:
            readings = readings.filter(name=name)
        return readings.order_by('event_at', 'id')


@method_decorator(name='get', decorator=swagger_auto_schema(
    tags=[TAG], operation_summary="The scheme's tap alerts",
    operation_description=f'Open alerts and those opened in the last {RECENT_ALERT_DAYS} days, newest first. '
                          'With open=true only open ones, with open=false only resolved ones.',
    manual_parameters=[
        openapi.Parameter('open', openapi.IN_QUERY, type=openapi.TYPE_BOOLEAN),
        openapi.Parameter('device_id', openapi.IN_QUERY, type=openapi.TYPE_STRING, format=openapi.FORMAT_UUID)]))
class AlertListView(SchemeScoped):
    serializer_class = AlertSerializer

    def get_queryset(self):
        scheme = self.scheme()
        if scheme is None:
            return Alert.objects.none()
        alerts = Alert.objects.filter(device__water_scheme=scheme).select_related('device')

        is_open = self._bool_param('open')
        recent = Q(opened_at__gte=timezone.now() - datetime.timedelta(days=RECENT_ALERT_DAYS))
        if is_open is True:
            alerts = alerts.filter(resolved_at__isnull=True)
        elif is_open is False:
            alerts = alerts.filter(recent, resolved_at__isnull=False)
        else:
            alerts = alerts.filter(recent | Q(resolved_at__isnull=True))

        device_id = self.request.query_params.get('device_id')
        if device_id:
            try:
                alerts = alerts.filter(device__device_id=uuid.UUID(device_id))
            except ValueError:
                raise ValidationError({'device_id': 'not a valid device ID'})
        return alerts.order_by('-opened_at', '-id')

    def _bool_param(self, name):
        text = self.request.query_params.get(name)
        if text is None or text == '':
            return None
        if text.lower() in ('true', '1', 'yes'):
            return True
        if text.lower() in ('false', '0', 'no'):
            return False
        raise ValidationError({name: 'use true or false'})
