"""Forms for ad-hoc booking requests."""

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.forms import StyledFormMixin
from courses.models import Course
from venues.models import Facility, VenueType

from .engine import DAY_END, DAYS
from .models import BookingRequest

START_CHOICES = tuple((hour, f"{hour:02d}:00") for hour in range(8, DAY_END))


class BookingRequestForm(StyledFormMixin, forms.ModelForm):
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    start_hour = forms.TypedChoiceField(choices=START_CHOICES, coerce=int)
    duration_hours = forms.IntegerField(min_value=1, max_value=4)
    expected_students = forms.IntegerField(min_value=1, required=False)
    required_type = forms.ChoiceField(choices=VenueType.choices, required=False)
    required_facilities = forms.ModelMultipleChoiceField(
        queryset=Facility.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))

    class Meta:
        model = BookingRequest
        fields = [
            "course",
            "date",
            "start_hour",
            "duration_hours",
            "expected_students",
            "required_type",
            "required_facilities",
            "reason",
        ]

    def __init__(self, *args, lecturer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.lecturer = lecturer
        self.fields["date"].initial = timezone.localdate()
        courses = Course.objects.all().order_by("code")
        if lecturer is not None:
            courses = courses.filter(lecturer=lecturer)
        self.fields["course"].queryset = courses

    def clean_course(self):
        course = self.cleaned_data["course"]
        if self.lecturer is not None and course.lecturer_id != self.lecturer.pk:
            raise ValidationError("You can only request a booking for your own course.")
        return course

    def clean_date(self):
        value = self.cleaned_data["date"]
        if value < timezone.localdate():
            raise ValidationError("The booking date cannot be in the past.")
        if value.weekday() >= len(DAYS):
            raise ValidationError("Bookings are available Monday to Friday only.")
        return value

    def clean(self):
        data = super().clean()
        course = data.get("course")
        if course is not None:
            # Course values are defaults; the lecturer may change them in the form.
            if not data.get("expected_students"):
                data["expected_students"] = course.expected_students
            if not data.get("required_type"):
                data["required_type"] = course.required_type
            if not data.get("required_facilities"):
                data["required_facilities"] = course.required_facilities.all()
        else:
            data.setdefault("expected_students", 1)
            data.setdefault("required_type", VenueType.LECTURE_HALL)

        start = data.get("start_hour")
        duration = data.get("duration_hours")
        if start is not None and duration is not None and start + duration > DAY_END:
            self.add_error("start_hour", "The session must end by 18:00.")
        return data
