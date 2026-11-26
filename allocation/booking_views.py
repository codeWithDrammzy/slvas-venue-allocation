"""Lecturer-facing booking request screens."""

from datetime import date

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView

from django.db.models import Case, IntegerField, Q, Value, When

from accounts.mixins import AdminRequiredMixin, LecturerRequiredMixin
from courses.models import Course
from venues.models import Facility, Venue, VenueType

from .engine import DAY_END, DAY_START, DAYS, SessionData
from .forms import BookingRequestForm
from .models import BookingRequest, BookingStatus
from .services import (
    PlacementConflict,
    alternative_times,
    approve_booking,
    booking_conflicts,
    booking_suggestions,
    cancel_booking,
    reject_booking,
    session_for_booking,
)


class BookingListView(LecturerRequiredMixin, ListView):
    model = BookingRequest
    template_name = "bookings/booking_list.html"
    context_object_name = "requests"

    def get_queryset(self):
        return (
            BookingRequest.objects.filter(lecturer=self.request.user)
            .select_related("course", "venue")
            .order_by("-created_at", "-pk")
        )


class BookingCreateView(LecturerRequiredMixin, CreateView):
    model = BookingRequest
    form_class = BookingRequestForm
    template_name = "bookings/booking_form.html"
    success_url = reverse_lazy("bookings:list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["lecturer"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["course_defaults"] = [
            {
                "id": course.pk,
                "code": course.code,
                "students": course.expected_students,
                "type": course.required_type,
                "facilities": ",".join(
                    str(pk) for pk in course.required_facilities.values_list("pk", flat=True)
                ),
            }
            for course in Course.objects.filter(lecturer=self.request.user).order_by("code")
        ]
        return context

    def form_valid(self, form):
        form.instance.lecturer = self.request.user
        messages.success(
            self.request,
            f"Extra class request for {form.instance.course.code} submitted for approval.",
        )
        return super().form_valid(form)


class BookingCancelView(LecturerRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        booking = get_object_or_404(
            BookingRequest, pk=pk, lecturer=request.user
        )
        try:
            cancel_booking(booking, request.user)
            messages.success(request, "Booking request cancelled.")
        except ValueError as error:
            messages.error(request, str(error))
        return redirect("bookings:list")


def _session_from_query(request):
    """Parse the live-preview form values into engine input (no DB writes)."""
    course = Course.objects.filter(
        pk=request.GET.get("course", ""), lecturer=request.user
    ).first()
    if course is None:
        return None, None, "Choose one of your courses first."

    try:
        target_date = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return None, None, "Choose a valid date."
    if target_date < timezone.localdate():
        return None, None, "The booking date cannot be in the past."
    if target_date.weekday() >= len(DAYS):
        return None, None, "Bookings are available Monday to Friday only."

    try:
        start = int(request.GET.get("start_hour", ""))
        duration = int(request.GET.get("duration_hours", ""))
        students = int(request.GET.get("expected_students") or course.expected_students)
    except (TypeError, ValueError):
        return None, None, "Enter a valid start time, duration and student count."
    if not DAY_START <= start < DAY_END:
        return None, None, f"Start must be between {DAY_START:02d}:00 and 17:00."
    if not 1 <= duration <= 4 or start + duration > DAY_END:
        return None, None, "Duration must be 1-4 hours and end by 18:00."
    if students < 1:
        return None, None, "Expected students must be at least 1."

    required_type = request.GET.get("required_type") or course.required_type
    if required_type not in VenueType.values:
        return None, None, "Choose a valid venue type."

    ids = [
        int(value) for value in request.GET.getlist("required_facilities") if value.isdigit()
    ]
    facilities = (
        tuple(Facility.objects.filter(pk__in=ids).values_list("name", flat=True))
        if ids
        else tuple(course.required_facilities.values_list("name", flat=True))
    )
    session = SessionData(
        course_code=course.code,
        lecturer_id=request.user.pk,
        expected_students=students,
        required_type=required_type,
        required_facilities=facilities,
        duration_hours=duration,
    )
    return target_date, session, None


class BookingSuggestionsView(LecturerRequiredMixin, View):
    """Read-only HTMX fragment: free venues plus nearest alternative times."""

    def get(self, request):
        target_date, session, error = _session_from_query(request)
        context = {"error": error, "suggestions": [], "alternatives": []}
        if error is None:
            start = int(request.GET.get("start_hour"))
            context["suggestions"] = [
                {
                    "venue_id": option.venue_id,
                    "venue_name": option.venue_name,
                    "day": option.day,
                    "time": f"{option.start:02d}:00-{option.end:02d}:00",
                    "score": f"{option.score:.2f}",
                    "explanation": option.explanation,
                }
                for option in booking_suggestions(target_date, start, session, limit=5)
            ]
            context["alternatives"] = [
                {
                    "start": item["start"],
                    "label": f"{item['start']:02d}:00",
                    "count": item["count"],
                }
                for item in alternative_times(target_date, start, session)
            ]
            context["requested_start"] = start
        return render(request, "bookings/_suggestions.html", context)


class BookingQueueView(AdminRequiredMixin, ListView):
    """Pending-first queue with status filter, search and live conflict flags."""

    model = BookingRequest
    template_name = "bookings/booking_queue.html"
    context_object_name = "requests"

    def get_queryset(self):
        self.status = self.request.GET.get("status", "")
        self.q = self.request.GET.get("q", "").strip()
        queryset = BookingRequest.objects.select_related(
            "course", "lecturer", "venue"
        ).annotate(
            pending_first=Case(
                When(status=BookingStatus.PENDING, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        if self.status in BookingStatus.values:
            queryset = queryset.filter(status=self.status)
        if self.q:
            queryset = queryset.filter(
                Q(lecturer__username__icontains=self.q)
                | Q(lecturer__first_name__icontains=self.q)
                | Q(lecturer__last_name__icontains=self.q)
                | Q(course__code__icontains=self.q)
                | Q(course__title__icontains=self.q)
            )
        return queryset.order_by("pending_first", "date", "start_hour", "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rows = []
        for booking in context["requests"]:
            suggestions = []
            if booking.status == BookingStatus.PENDING:
                suggestions = [
                    {
                        "id": option.venue_id,
                        "name": option.venue_name,
                        "time": f"{option.start:02d}:00-{option.end:02d}:00",
                        "score": f"{option.score:.2f}",
                    }
                    for option in booking_suggestions(
                        booking.date,
                        booking.start_hour,
                        session_for_booking(booking),
                        limit=5,
                    )
                ]
            rows.append(
                {
                    "booking": booking,
                    "suggestions": suggestions,
                    "conflicts": booking_conflicts(booking),
                }
            )
        context.update(
            {
                "rows": rows,
                "statuses": BookingStatus.choices,
                "status": self.status,
                "q": self.q,
            }
        )
        return context


class BookingApproveView(AdminRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        booking = get_object_or_404(BookingRequest, pk=pk)
        try:
            venue = Venue.objects.get(pk=request.POST.get("venue", ""))
            updated = approve_booking(
                booking, venue, request.user, request.POST.get("note", "")
            )
            messages.success(
                request,
                f"Approved {updated.course.code} on {updated.date} in {venue.name}.",
            )
        except (Venue.DoesNotExist, ValueError, TypeError) as error:
            messages.error(request, f"Booking was not approved: {error}")
        except PlacementConflict as error:
            messages.error(
                request, "Booking was not approved: " + "; ".join(error.violations)
            )
        return redirect("bookings:queue")


class BookingRejectView(AdminRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        booking = get_object_or_404(BookingRequest, pk=pk)
        try:
            reject_booking(booking, request.user, request.POST.get("note", ""))
            messages.success(request, "Booking request rejected.")
        except ValueError as error:
            messages.error(request, str(error))
        return redirect("bookings:queue")
