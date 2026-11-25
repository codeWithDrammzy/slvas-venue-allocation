from django import forms

from accounts.forms import StyledFormMixin

from .models import Building, Facility, Venue


class BuildingForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Building
        fields = ["name"]


class FacilityForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Facility
        fields = ["name"]


class VenueForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Venue
        fields = ["name", "building", "capacity", "venue_type", "facilities", "is_active"]
        widgets = {"facilities": forms.CheckboxSelectMultiple}
