from django.urls import path

from . import views

app_name = 'telemetry'

urlpatterns = [
    path('telemetry/devices/', views.DeviceListView.as_view(), name='devices'),
    path('telemetry/devices/<uuid:device_id>/daily/', views.DailyUsageListView.as_view(), name='device-daily'),
    path('telemetry/devices/<uuid:device_id>/readings/', views.ReadingListView.as_view(), name='device-readings'),
    path('telemetry/alerts/', views.AlertListView.as_view(), name='alerts'),
    path('telemetry/health/', views.IngestHealthView.as_view(), name='health'),
]
