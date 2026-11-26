"""URLconf used only by the custom 403 page test."""

from django.core.exceptions import PermissionDenied
from django.urls import path

handler403 = 'config.error_views.permission_denied'


def denied(request):
    raise PermissionDenied("Phase 7 test")


def placeholder(request):
    return None


urlpatterns = [
    path('denied/', denied),
    path('', placeholder, name='dashboard'),
    path('login/', placeholder, name='login'),
    path('public/', placeholder, name='public_timetable'),
]
