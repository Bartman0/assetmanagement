from django.contrib import admin
from django.db.models import CharField
from django.db.models.functions import Cast

from .models import Alert, DailyUsage, Device, IngestOutage, LatestValue, Reading


class AssignedFilter(admin.SimpleListFilter):
    """New devices arrive unassigned; this filter finds them so they can be given a scheme."""

    title = 'assigned to a scheme'
    parameter_name = 'assigned'

    def lookups(self, request, model_admin):
        return [('no', 'Unassigned'), ('yes', 'Assigned')]

    def queryset(self, request, queryset):
        if self.value() == 'no':
            return queryset.filter(water_scheme__isnull=True)
        if self.value() == 'yes':
            return queryset.filter(water_scheme__isnull=False)
        return queryset


class ReadOnlyMixin:
    """Telemetry rows are written by the ingest service and tasks, not by hand."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class LatestValueInline(ReadOnlyMixin, admin.TabularInline):
    model = LatestValue
    fields = ['kind', 'name', 'value', 'value_text', 'event_at']
    readonly_fields = fields
    extra = 0
    can_delete = False


class OpenAlertInline(ReadOnlyMixin, admin.TabularInline):
    model = Alert
    fields = ['kind', 'opened_at']
    readonly_fields = fields
    extra = 0
    can_delete = False
    verbose_name_plural = 'open alerts'

    def get_queryset(self, request):
        return super().get_queryset(request).filter(resolved_at__isnull=True)


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'device_id', 'water_scheme', 'label', 'is_active', 'last_seen_at']
    list_display_links = ['__str__']
    list_editable = ['water_scheme', 'label']
    list_filter = [AssignedFilter, 'water_scheme', 'is_active']
    list_select_related = ['water_scheme']
    search_fields = ['label']
    readonly_fields = ['first_seen_at', 'last_seen_at', 'created_at']
    inlines = [LatestValueInline, OpenAlertInline]
    fieldsets = [
        (None, {'fields': ['device_id', 'water_scheme', 'label', 'litres_per_token', 'is_active']}),
        ('Seen', {'fields': ['first_seen_at', 'last_seen_at', 'created_at']}),
        ('Location', {'fields': ['home_lat', 'home_lon']}),
    ]

    def get_readonly_fields(self, request, obj=None):
        # The ID comes from the device itself; it can be typed in when registering
        # a device ahead of time, but not changed afterwards.
        fields = list(super().get_readonly_fields(request, obj))
        return fields + ['device_id'] if obj else fields

    def get_search_results(self, request, queryset, search_term):
        # Allow searching on (part of) the device UUID as well as the label.
        # `queryset` already has the list filters applied; keep them for UUID matches.
        results, use_distinct = super().get_search_results(request, queryset, search_term)
        term = search_term.strip().lower()
        if term and all(c in '0123456789abcdef-' for c in term):
            matching = (self.model.objects
                        .annotate(device_id_text=Cast('device_id', CharField()))
                        .filter(device_id_text__contains=term)
                        .values('pk'))
            results |= queryset.filter(pk__in=matching)
        return results, use_distinct


@admin.register(Reading)
class ReadingAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ['event_at', 'device', 'kind', 'name', 'value', 'value_text', 'event_at_source', 'delayed']
    list_filter = ['kind', 'name', 'event_at_source', 'delayed']
    list_select_related = ['device']
    raw_id_fields = ['device']
    show_full_result_count = False  # the table grows by about 200,000 rows per device per year


@admin.register(DailyUsage)
class DailyUsageAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ['date', 'device', 'dispenses', 'litres', 'complete']
    list_filter = ['complete', 'device__water_scheme']
    list_select_related = ['device']
    date_hierarchy = 'date'


@admin.register(Alert)
class AlertAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ['opened_at', 'device', 'kind', 'resolved_at']
    list_filter = ['kind', ('resolved_at', admin.EmptyFieldListFilter), 'device__water_scheme']
    list_select_related = ['device']


@admin.register(IngestOutage)
class IngestOutageAdmin(ReadOnlyMixin, admin.ModelAdmin):
    """Periods without any TokenTap message (telemetry/ops.py); the operators got a mail for each."""
    list_display = ['opened_at', 'last_message_at', 'resumed_at', 'resolved_at']
    list_filter = [('resolved_at', admin.EmptyFieldListFilter)]
