"""Small counts shared by the sidebar and confirmation dialogs."""

from .models import Allocation, BookingRequest, BookingStatus


def workplace_counts(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {
        "manual_edit_count": Allocation.objects.filter(
            run__is_active=True, is_manual=True
        ).count(),
        "pending_booking_count": (
            BookingRequest.objects.filter(status=BookingStatus.PENDING).count()
            if user.role == "admin"
            else 0
        ),
    }
