from django import forms
from django.db import transaction

from accounts.forms import StyledFormMixin
from venues.models import Venue

from .models import Course, SessionRequest, validate_preferred_days


class CourseForm(StyledFormMixin, forms.ModelForm):
    duration_hours = forms.IntegerField(
        min_value=1, max_value=4, help_text="1 to 4 hours per session."
    )
    sessions_per_week = forms.IntegerField(
        min_value=1, max_value=3, help_text="1 to 3 sessions each week."
    )
    preferred_days = forms.CharField(
        max_length=40,
        required=False,
        help_text="Optional weekdays: mon,tue,wed,thu,fri",
    )

    class Meta:
        model = Course
        fields = [
            "code",
            "title",
            "lecturer",
            "expected_students",
            "required_type",
            "required_facilities",
        ]
        widgets = {"required_facilities": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        session = getattr(self.instance, "session_request", None)
        self.fields["duration_hours"].initial = session.duration_hours if session else 1
        self.fields["sessions_per_week"].initial = (
            session.sessions_per_week if session else 1
        )
        self.fields["preferred_days"].initial = session.preferred_days if session else ""
        self.suitability_warning = self._find_suitability_warning()

    def clean_preferred_days(self):
        value = self.cleaned_data["preferred_days"].strip().lower()
        if value:
            validate_preferred_days(value)
            days = [day.strip() for day in value.split(",") if day.strip()]
            value = ",".join(dict.fromkeys(days))
        return value

    def _find_suitability_warning(self):
        """Warn (never block) when no active venue could fit this course."""
        if self.is_bound:
            try:
                expected = int(self.data.get("expected_students", ""))
            except (TypeError, ValueError):
                return None
            required_type = self.data.get("required_type", "")
            if hasattr(self.data, "getlist"):
                facility_ids = self.data.getlist("required_facilities")
            else:
                value = self.data.get("required_facilities", [])
                if isinstance(value, (list, tuple)):
                    facility_ids = value
                else:
                    facility_ids = [value] if value else []
        elif self.instance.pk:
            expected = self.instance.expected_students
            required_type = self.instance.required_type
            facility_ids = list(
                self.instance.required_facilities.values_list("pk", flat=True)
            )
        else:
            return None

        if not expected or not required_type:
            return None

        venues = Venue.objects.filter(
            is_active=True,
            capacity__gte=expected,
            venue_type=required_type,
        )
        for facility_id in facility_ids:
            if str(facility_id).isdigit():
                venues = venues.filter(facilities__pk=int(facility_id))

        if not venues.exists():
            return (
                "No active venue currently matches this course's size, type and "
                "facilities. You can still save; allocation will report it as "
                "unallocated."
            )
        return None

    @transaction.atomic
    def save(self, commit=True):
        course = super().save(commit=commit)
        if commit:
            SessionRequest.objects.update_or_create(
                course=course,
                defaults={
                    "duration_hours": self.cleaned_data["duration_hours"],
                    "sessions_per_week": self.cleaned_data["sessions_per_week"],
                    "preferred_days": self.cleaned_data["preferred_days"],
                },
            )
        return course
