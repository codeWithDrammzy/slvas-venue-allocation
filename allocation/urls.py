from django.urls import path

from . import views

app_name = "timetable"

urlpatterns = [
    path("", views.timetable_view, name="home"),
    path("generate/", views.GenerateTimetableView.as_view(), name="generate"),
    path("export.csv", views.export_csv, name="export"),
    path(
        "allocation/<int:pk>/validate/",
        views.validate_allocation_edit,
        name="validate_edit",
    ),
    path(
        "allocation/<int:pk>/edit/",
        views.AllocationEditView.as_view(),
        name="edit_allocation",
    ),
]
