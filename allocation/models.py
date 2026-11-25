from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from courses.models import Course, SessionRequest
from venues.models import Facility, Venue, VenueType

from .engine import DAYS, DAY_END, DAY_START

DAY_CHOICES = tuple((day, day.upper()) for day in DAYS)


class Algorithm(models.TextChoices):
    SMART = "smart", "Smart (scored greedy)"
    FIRST_FIT = "first_fit", "First-Fit (baseline)"


class TimetableRun(models.Model):
    """One generated timetable, with the measured metrics frozen as JSON."""

    algorithm = models.CharField(max_length=20, choices=Algorithm.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    runtime_ms = models.FloatField(default=0)
    metrics = models.JSONField(default=dict)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        state = "active" if self.is_active else "archived"
        return f"{self.get_algorithm_display()} run #{self.pk} ({state})"


class Allocation(models.Model):
    """A placed session occurrence belonging to a particular run."""

    run = models.ForeignKey(TimetableRun, on_delete=models.CASCADE, related_name="allocations")
    session_request = models.ForeignKey(
        SessionRequest, on_delete=models.CASCADE, related_name="allocations"
    )
    occurrence_index = models.PositiveIntegerField(default=0)
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT, related_name="allocations")
    day = models.CharField(max_length=3, choices=DAY_CHOICES)
    start_time = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(DAY_START), MaxValueValidator(DAY_END - 1)]
    )
    end_time = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(DAY_START + 1), MaxValueValidator(DAY_END)]
    )
    score = models.FloatField(default=0)
    explanation = models.TextField()
    is_manual = models.BooleanField(default=False)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="manual_edits",
    )
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["run_id", "day", "start_time", "venue__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["run", "venue", "day", "start_time"],
                name="allocation_unique_venue_slot",
            ),
            models.UniqueConstraint(
                fields=["run", "session_request", "occurrence_index"],
                name="allocation_unique_session_occurrence",
            ),
        ]

    def __str__(self):
        return (
            f"{self.session_request.course.code} #{self.occurrence_index}: "
            f"{self.venue.name} {self.day} {self.start_time:02d}:00-{self.end_time:02d}:00"
        )


class UnallocatedSession(models.Model):
    """A session occurrence the engine could not place, with its reason."""

    run = models.ForeignKey(
        TimetableRun, on_delete=models.CASCADE, related_name="unallocated_sessions"
    )
    session_request = models.ForeignKey(
        SessionRequest, on_delete=models.CASCADE, related_name="unallocated_sessions"
    )
    occurrence_index = models.PositiveIntegerField(default=0)
    reason = models.TextField()

    class Meta:
        ordering = ["run_id", "session_request__course__code", "occurrence_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["run", "session_request", "occurrence_index"],
                name="unallocated_unique_session_occurrence",
            )
        ]

    def __str__(self):
        return f"{self.session_request.course.code} #{self.occurrence_index}: {self.reason[:60]}"


class BookingStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class BookingRequest(models.Model):
    """An ad-hoc extra class requested by a lecturer and decided by an admin."""

    lecturer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        limit_choices_to={"role": "lecturer"},
        related_name="booking_requests",
    )
    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, related_name="booking_requests"
    )
    date = models.DateField()
    start_hour = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(DAY_START), MaxValueValidator(DAY_END - 1)]
    )
    duration_hours = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(4)]
    )
    expected_students = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    required_type = models.CharField(max_length=20, choices=VenueType.choices)
    required_facilities = models.ManyToManyField(
        Facility, blank=True, related_name="booking_requests"
    )
    status = models.CharField(
        max_length=12, choices=BookingStatus.choices, default=BookingStatus.PENDING
    )
    reason = models.TextField()
    venue = models.ForeignKey(
        Venue,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_requests",
    )
    decision_note = models.TextField(blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_hour", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_hour__gte=DAY_START, start_hour__lte=DAY_END - 1),
                name="booking_start_in_day",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_hours__gte=1, duration_hours__lte=4),
                name="booking_duration_in_range",
            ),
            models.CheckConstraint(
                condition=models.Q(expected_students__gte=1),
                name="booking_students_positive",
            ),
        ]

    def clean(self):
        """Validate the date/time rules that a database constraint cannot express."""
        errors = {}
        if self.date is not None:
            if self.date < timezone.localdate():
                errors["date"] = "The booking date cannot be in the past."
            elif self.date.weekday() >= len(DAYS):
                errors["date"] = "Bookings are only available Monday to Friday."
        if self.start_hour is not None and self.duration_hours is not None:
            if not DAY_START <= self.start_hour < DAY_END:
                errors["start_hour"] = f"Start must be between {DAY_START:02d}:00 and {DAY_END - 1:02d}:00."
            elif self.start_hour + self.duration_hours > DAY_END:
                errors["start_hour"] = "The session must end by 18:00."
        if self.course_id and self.lecturer_id and self.course.lecturer_id != self.lecturer_id:
            errors["course"] = "You can only request a booking for your own course."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.course.code} extra class on {self.date} ({self.status})"
