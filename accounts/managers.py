from django.contrib.auth.models import UserManager


class SLVASUserManager(UserManager):
    """Force admin role on superusers created by `createsuperuser`."""

    use_in_migrations = True

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = "admin"
        return super().create_superuser(username, email, password, **extra_fields)
