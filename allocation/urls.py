from django.urls import path

from . import views

app_name = "timetable"

urlpatterns = [
    path("", views.timetable_view, name="home"),
    path("generate/", views.GenerateTimetableView.as_view(), name="generate"),
    path("export.csv", views.export_csv, name="export"),
]
