from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from accounts.mixins import AdminRequiredMixin

from .forms import BuildingForm, FacilityForm, VenueForm
from .models import Building, Facility, Venue, VenueType


class VenueListView(AdminRequiredMixin, ListView):
    model = Venue
    template_name = "venues/venue_list.html"
    context_object_name = "venues"
    paginate_by = 15

    def get_queryset(self):
        queryset = Venue.objects.select_related("building").prefetch_related("facilities")
        self.q = self.request.GET.get("q", "").strip()
        self.building = self.request.GET.get("building", "")
        self.venue_type = self.request.GET.get("venue_type", "")
        self.active = self.request.GET.get("active", "")

        if self.q:
            queryset = queryset.filter(name__icontains=self.q)
        if self.building.isdigit():
            queryset = queryset.filter(building_id=int(self.building))
        if self.venue_type in VenueType.values:
            queryset = queryset.filter(venue_type=self.venue_type)
        if self.active in ("1", "0"):
            queryset = queryset.filter(is_active=self.active == "1")
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "buildings": Building.objects.all(),
                "venue_types": VenueType.choices,
                "q": self.q,
                "building": self.building,
                "venue_type": self.venue_type,
                "active": self.active,
                "query_items": [
                    (key, value)
                    for key, value in self.request.GET.items()
                    if key != "page"
                ],
            }
        )
        return context


class VenueCreateView(AdminRequiredMixin, CreateView):
    model = Venue
    form_class = VenueForm
    template_name = "venues/venue_form.html"
    success_url = reverse_lazy("venues:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Venue {self.object.name} created.")
        return response


class VenueUpdateView(AdminRequiredMixin, UpdateView):
    model = Venue
    form_class = VenueForm
    template_name = "venues/venue_form.html"
    success_url = reverse_lazy("venues:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Venue {self.object.name} updated.")
        return response


class VenueToggleActiveView(AdminRequiredMixin, View):
    """Deactivate or reactivate a venue; venues are never hard-deleted."""

    http_method_names = ["post"]

    def post(self, request, pk):
        venue = get_object_or_404(Venue, pk=pk)
        venue.is_active = not venue.is_active
        venue.save(update_fields=["is_active"])
        state = "reactivated" if venue.is_active else "deactivated"
        messages.success(request, f"Venue {venue.name} {state}.")
        return redirect("venues:list")


class BuildingListCreateView(AdminRequiredMixin, CreateView):
    model = Building
    form_class = BuildingForm
    template_name = "venues/setup_list.html"

    def get_success_url(self):
        return reverse_lazy("venues:buildings")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Building {self.object.name} added.")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "heading": "Buildings",
                "singular": "building",
                "items": Building.objects.all(),
                "edit_url_name": "venues:building_edit",
            }
        )
        return context


class BuildingUpdateView(AdminRequiredMixin, UpdateView):
    model = Building
    form_class = BuildingForm
    template_name = "venues/setup_form.html"

    def get_success_url(self):
        return reverse_lazy("venues:buildings")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Building {self.object.name} updated.")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "heading": "Edit building",
                "singular": "building",
                "cancel_url": reverse_lazy("venues:buildings"),
            }
        )
        return context


class FacilityListCreateView(AdminRequiredMixin, CreateView):
    model = Facility
    form_class = FacilityForm
    template_name = "venues/setup_list.html"

    def get_success_url(self):
        return reverse_lazy("venues:facilities")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Facility {self.object.name} added.")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "heading": "Facilities",
                "singular": "facility",
                "items": Facility.objects.all(),
                "edit_url_name": "venues:facility_edit",
            }
        )
        return context


class FacilityUpdateView(AdminRequiredMixin, UpdateView):
    model = Facility
    form_class = FacilityForm
    template_name = "venues/setup_form.html"

    def get_success_url(self):
        return reverse_lazy("venues:facilities")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Facility {self.object.name} updated.")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "heading": "Edit facility",
                "singular": "facility",
                "cancel_url": reverse_lazy("venues:facilities"),
            }
        )
        return context
