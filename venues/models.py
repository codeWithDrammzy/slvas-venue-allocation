from django.core.validators import MinValueValidator
from django.db import models


class VenueType(models.TextChoices):
    LECTURE_HALL = "lecture_hall", "Lecture Hall"
    LAB = "lab", "Lab"
    SEMINAR_ROOM = "seminar_room", "Seminar Room"


class Building(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Facility(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Venue(models.Model):
    name = models.CharField(max_length=100, unique=True)
    building = models.ForeignKey(Building, on_delete=models.PROTECT, related_name="venues")
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    venue_type = models.CharField(max_length=20, choices=VenueType.choices)
    facilities = models.ManyToManyField(Facility, blank=True, related_name="venues")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(capacity__gte=1),
                name="venue_capacity_positive",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.building.name})"
