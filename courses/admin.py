from django.contrib import admin

from .models import Course, SessionRequest


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "lecturer", "expected_students", "required_type")
    list_filter = ("required_type", "lecturer")
    search_fields = ("code", "title")
    filter_horizontal = ("required_facilities",)


@admin.register(SessionRequest)
class SessionRequestAdmin(admin.ModelAdmin):
    list_display = ("course", "duration_hours", "sessions_per_week", "preferred_days")
