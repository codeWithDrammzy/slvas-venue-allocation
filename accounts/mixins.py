from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied

from .models import User


class AdminRequiredMixin(AccessMixin):
    """Anonymous users go to login; authenticated non-admins get HTTP 403."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or request.user.role != User.Role.ADMIN:
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)


class LecturerRequiredMixin(AccessMixin):
    """Lecturer-only screens; admins get HTTP 403 and anonymous users log in."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.role != User.Role.LECTURER:
            raise PermissionDenied("This page is for lecturers only.")
        return super().dispatch(request, *args, **kwargs)


class CourseReadAccessMixin(AccessMixin):
    """Read-only course access: admins see all, lecturers only their own."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            raise PermissionDenied("Lecturers cannot change courses.")
        return super().dispatch(request, *args, **kwargs)

    def get_object(self, queryset=None):
        obj = super().get_object(queryset=queryset)
        if (
            self.request.user.role == User.Role.LECTURER
            and obj.lecturer_id != self.request.user.pk
        ):
            raise PermissionDenied("You can only view your own courses.")
        return obj
