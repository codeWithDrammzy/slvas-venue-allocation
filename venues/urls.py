from django.urls import path

from . import views

app_name = "venues"

urlpatterns = [
    path("", views.VenueListView.as_view(), name="list"),
    path("new/", views.VenueCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", views.VenueUpdateView.as_view(), name="edit"),
    path("<int:pk>/toggle/", views.VenueToggleActiveView.as_view(), name="toggle"),
    path("buildings/", views.BuildingListCreateView.as_view(), name="buildings"),
    path("buildings/<int:pk>/edit/", views.BuildingUpdateView.as_view(), name="building_edit"),
    path("facilities/", views.FacilityListCreateView.as_view(), name="facilities"),
    path("facilities/<int:pk>/edit/", views.FacilityUpdateView.as_view(), name="facility_edit"),
]
