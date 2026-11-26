from django.urls import path

from . import booking_views

app_name = "bookings"

urlpatterns = [
    path("", booking_views.BookingListView.as_view(), name="list"),
    path("new/", booking_views.BookingCreateView.as_view(), name="new"),
    path("<int:pk>/cancel/", booking_views.BookingCancelView.as_view(), name="cancel"),
    path("suggestions/", booking_views.BookingSuggestionsView.as_view(), name="suggestions"),
    path("queue/", booking_views.BookingQueueView.as_view(), name="queue"),
    path("<int:pk>/approve/", booking_views.BookingApproveView.as_view(), name="approve"),
    path("<int:pk>/reject/", booking_views.BookingRejectView.as_view(), name="reject"),
]
