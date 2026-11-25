from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def home(request):
    """Dashboard shell. Real metrics are wired in Phase 6."""
    kpis = [
        {"label": "Clashes", "value": "—", "hint": "Venue and lecturer double-bookings"},
        {"label": "Seat utilisation", "value": "—", "hint": "Enrolled students / venue capacity"},
        {"label": "Room-hour utilisation", "value": "—", "hint": "Booked hours / available hours"},
        {"label": "Unallocated", "value": "—", "hint": "Session requests without a venue"},
    ]
    return render(request, "dashboard/home.html", {"kpis": kpis})
