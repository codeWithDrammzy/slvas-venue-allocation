from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import SLVASUserManager


class User(AbstractUser):
    """Custom user with a role used to drive permissions and navigation."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        LECTURER = "lecturer", "Lecturer"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.LECTURER,
    )

    objects = SLVASUserManager()
