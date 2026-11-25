from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from venues.models import Facility, VenueType

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]


def validate_preferred_days(value):
    for day in (part.strip().lower() for part in value.split(",")):
        if day and day not in WEEKDAYS:
            raise ValidationError(
                f"Unknown weekday '{day}'. Use mon, tue, wed, thu, fri."
            )


class Course(models.Model):
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=150)
    lecturer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        limit_choices_to={"role": "lecturer"},
        related_name="courses",
    )
    expected_students = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    required_type = models.CharField(max_length=20, choices=VenueType.choices)
    required_facilities = models.ManyToManyField(
        Facility, blank=True, related_name="required_by_courses"
    )

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(expected_students__gte=1),
                name="course_expected_students_positive",
            )
        ]

    def __str__(self):
        return f"{self.code} — {self.title}"


class SessionRequest(models.Model):
    course = models.OneToOneField(
        Course, on_delete=models.CASCADE, related_name="session_request"
    )
    duration_hours = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(4)]
    )
    sessions_per_week = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(3)]
    )
    preferred_days = models.CharField(
        max_length=40, blank=True, validators=[validate_preferred_days]
    )

    class Meta:
        ordering = ["course__code"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_hours__gte=1, duration_hours__lte=4),
                name="session_duration_in_range",
            ),
            models.CheckConstraint(
                condition=models.Q(sessions_per_week__gte=1, sessions_per_week__lte=3),
                name="session_count_in_range",
            ),
        ]

    def __str__(self):
        return f"{self.course.code}: {self.sessions_per_week}x/week, {self.duration_hours}h"
