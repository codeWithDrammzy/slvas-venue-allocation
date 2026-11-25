from django.contrib import admin

from .models import Allocation, BookingRequest, TimetableRun, UnallocatedSession


@admin.register(TimetableRun)
class TimetableRunAdmin(admin.ModelAdmin):
    list_display = ("id", "algorithm", "created_at", "runtime_ms", "is_active")
    list_filter = ("algorithm", "is_active")
    readonly_fields = ("created_at",)


@admin.register(Allocation)
class AllocationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "run",
        "session_request",
        "occurrence_index",
        "venue",
        "day",
        "start_time",
        "end_time",
        "is_manual",
    )
    list_filter = ("run", "day", "is_manual")
    search_fields = ("session_request__course__code", "venue__name")


@admin.register(UnallocatedSession)
class UnallocatedSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "session_request", "occurrence_index", "reason")
    list_filter = ("run",)
    search_fields = ("session_request__course__code",)


@admin.register(BookingRequest)
class BookingRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "course",
        "lecturer",
        "date",
        "start_hour",
        "duration_hours",
        "status",
        "venue",
    )
    list_filter = ("status", "date", "required_type")
    search_fields = (
        "course__code",
        "course__title",
        "lecturer__username",
        "lecturer__first_name",
        "lecturer__last_name",
    )
    readonly_fields = ("created_at", "decided_at")
