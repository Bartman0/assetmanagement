"""Read API for TokenTap telemetry, under /api/v1/telemetry/.

Every endpoint shows only the logged-in user's scheme, the same way
NotificationStoreList does. Dates in query parameters are Gregorian,
YYYY-MM-DD, and days are UTC days (docs/plan-remove-nepali-calendar.md).
"""
import datetime
import uuid

from django.db.models import Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import Users

from ..models import Alert, DailyUsage, Device, LatestValue, Reading
from .serializers import LIST_VALUES, AlertSerializer, DailyUsageSerializer, DeviceSerializer, ReadingSerializer

TAG = 'telemetry'
DAILY_DEFAULT_DAYS = 30
READINGS_DEFAULT_DAYS = 7
RECENT_ALERT_DAYS = 30


def _date_param(name):
    return OpenApiParameter(
        name, OpenApiTypes.STR, OpenApiParameter.QUERY,
        description="YYYY-MM-DD (a UTC day).")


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

    def today(self):
        """Today's date in UTC."""
        return timezone.now().astimezone(datetime.timezone.utc).date()

    def date_range(self, default_days):
        """date_from and date_to as Gregorian dates; by default the last `default_days` days up to today."""
        date_to = self._parse_date('date_to') or self.today()
        date_from = self._parse_date('date_from') or date_to - datetime.timedelta(days=default_days - 1)
        if date_from > date_to:
            raise ValidationError({'date_from': 'must not be after date_to'})
        return date_from, date_to

    def _parse_date(self, name):
        text = self.request.query_params.get(name)
        if not text:
            return None
        try:
            return datetime.date.fromisoformat(text)
        except (ValueError, IndexError, OverflowError):
            raise ValidationError({name: f'not a valid date: {text!r}; use YYYY-MM-DD'})

    def day_start(self, date):
        """Midnight UTC at the start of `date`."""
        return datetime.datetime.combine(date, datetime.time.min, tzinfo=datetime.timezone.utc)


@extend_schema_view(get=extend_schema(
    tags=[TAG], summary="The scheme's taps",
    description='Active taps of the logged-in user\'s scheme, with status (ok, warning, silent), '
                          'open alerts, latest battery, solar, signal and position, and today\'s volume.'))
class DeviceListView(SchemeScoped):
    serializer_class = DeviceSerializer

    def get_queryset(self):
        scheme = self.scheme()
        if scheme is None:
            return Device.objects.none()
        today = self.today()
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


@extend_schema_view(get=extend_schema(
    tags=[TAG], summary='Daily volume of one tap',
    description=f'One row per UTC day. Without dates: the last {DAILY_DEFAULT_DAYS} days.',
    parameters=[_date_param('date_from'), _date_param('date_to')]))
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


@extend_schema_view(get=extend_schema(
    tags=[TAG], summary='Raw readings of one tap, for the detail chart',
    description=f'Oldest first, paginated. Without dates: the last {READINGS_DEFAULT_DAYS} days.',
    parameters=[
        OpenApiParameter('name', OpenApiTypes.STR, OpenApiParameter.QUERY,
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
            event_at__gte=self.day_start(date_from),
            event_at__lt=self.day_start(date_to + datetime.timedelta(days=1)))
        name = self.request.query_params.get('name')
        if name:
            readings = readings.filter(name=name)
        return readings.order_by('event_at', 'id')


@extend_schema_view(get=extend_schema(
    tags=[TAG], summary="The scheme's tap alerts",
    description=f'Open alerts and those opened in the last {RECENT_ALERT_DAYS} days, newest first. '
                          'With open=true only open ones, with open=false only resolved ones.',
    parameters=[
        OpenApiParameter('open', OpenApiTypes.BOOL, OpenApiParameter.QUERY),
        OpenApiParameter('device_id', OpenApiTypes.UUID, OpenApiParameter.QUERY)]))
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


class IngestHealthView(APIView):
    """Is TokenTap telemetry arriving, and does Celery beat run? For an uptime monitor; no login needed.

    200 {"status": "ok", ...}: a message arrived within INGEST_DOWN_MINUTES and beat runs.
    200 {"status": "no_data", ...}: no device ever reported (ingest not in use yet); beat runs.
    503 {"status": "down", ...}: no message from any device for longer, or beat stopped.
    "ingest" and "scheduler" say which. Nothing else is revealed. See docs/runbook-tokentap.md.
    """
    permission_classes = [AllowAny]
    authentication_classes = []  # a stale token in the request must not turn this into a 401

    @extend_schema(
        summary='TokenTap ingest health',
        responses={200: OpenApiResponse(description='{"status": "ok" | "no_data", "ingest": ..., "scheduler": "ok"}'),
                   503: OpenApiResponse(description='{"status": "down", "ingest": "ok" | "down" | "no_data", '
                                                    '"scheduler": "ok" | "stale"}')})
    def get(self, request):
        from ..ops import DOWN, health
        body = health()
        return Response(body, status=503 if body['status'] == DOWN else 200)
