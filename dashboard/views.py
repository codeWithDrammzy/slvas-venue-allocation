from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from allocation.models import TimetableRun


@login_required
def home(request):
    """Dashboard shell. Real metric cards are wired in Phase 6."""
    kpis = [
        {"label": "Clashes", "value": "—", "hint": "Venue and lecturer double-bookings"},
        {"label": "Seat utilisation", "value": "—", "hint": "Enrolled students / venue capacity"},
        {"label": "Room-hour utilisation", "value": "—", "hint": "Booked hours / available hours"},
        {"label": "Unallocated", "value": "—", "hint": "Session requests without a venue"},
    ]
    active_run = TimetableRun.objects.filter(is_active=True).first()
    return render(
        request,
        "dashboard/home.html",
        {"kpis": kpis, "active_run": active_run},
    )
