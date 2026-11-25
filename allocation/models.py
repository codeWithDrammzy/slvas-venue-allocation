from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from courses.models import SessionRequest
from venues.models import Venue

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
