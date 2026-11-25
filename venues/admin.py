from django.contrib import admin

from .models import Building, Facility, Venue


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "building", "capacity", "venue_type", "is_active")
    list_filter = ("venue_type", "is_active", "building")
    search_fields = ("name",)
    filter_horizontal = ("facilities",)
