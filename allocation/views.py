"""Timetable screens: weekly grid, generation and CSV export."""

import csv
from datetime import date, timedelta
from hashlib import sha256

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views import View

from accounts.mixins import AdminRequiredMixin
from accounts.models import User
from courses.models import Course
from venues.models import Venue

from .engine import DAY_END, DAY_START, DAYS, DAY_LABELS, suggest_placements
from .models import Allocation, TimetableRun, UnallocatedSession
from .services import (
    PlacementConflict,
    active_allocations,
    allocation_result,
    apply_manual_edit,
    approved_bookings_for_week,
    booking_conflicts,
    generate_timetable,
    placement_violations,
    session_for_allocation,
    venue_data,
    weekday_key,
)

VIEW_CHOICES = (
    ("venue", "By Venue"),
    ("lecturer", "By Lecturer"),
    ("course", "By Course"),
)

# (background, text, left-bar accent). Every text pair is at least 4.5:1.
COURSE_PALETTE = (
    ("#EAEFFD", "#1B2B4D", "#2B4FD8"),
    ("#E7F4EC", "#17784A", "#17784A"),
    ("#FDF3E3", "#A15C07", "#A15C07"),
    ("#EAEFFD", "#2342B8", "#2342B8"),
    ("#FCECEA", "#B42318", "#B42318"),
    ("#F1F3F7", "#0E1A33", "#55627A"),
    ("#E7F4EC", "#0F1A2E", "#17784A"),
    ("#FDF3E3", "#0F1A2E", "#A15C07"),
)

CSV_HEADER = [
    "Course Code",
    "Course Title",
    "Lecturer",
    "Venue",
    "Building",
    "Day",
    "Start",
    "End",
    "Expected Students",
    "Venue Capacity",
    "Explanation",
]


def _course_colour(code):
    """Stable per-course (background, text, accent) triple."""
    return COURSE_PALETTE[sha256(code.encode("utf-8")).digest()[0] % len(COURSE_PALETTE)]


def _active_run():
    return TimetableRun.objects.filter(is_active=True).first()


def _visible_allocations(run, user):
    """All placements for admins; only the lecturer's own placements otherwise."""
    queryset = Allocation.objects.filter(run=run).select_related(
        "session_request__course__lecturer", "venue__building"
    )
    if user.role != User.Role.ADMIN:
        queryset = queryset.filter(session_request__course__lecturer_id=user.pk)
    return queryset


def _lecturer_label(lecturer):
    return lecturer.get_full_name().strip() or lecturer.username


def _week_start(raw):
    """Normalise a week query value (YYYY-MM-DD) to its Monday."""
    if raw:
        try:
            chosen = date.fromisoformat(raw)
        except ValueError:
            chosen = timezone.localdate()
    else:
        chosen = timezone.localdate()
    return chosen - timedelta(days=chosen.weekday())


def _week_context(request, week_start):
    """Prev/next/today links that preserve the current view and selection."""
    today_start = timezone.localdate() - timedelta(
        days=timezone.localdate().weekday()
    )

    def link(target):
        params = request.GET.copy()
        params["week"] = target.isoformat()
        return f"{request.path}?{params.urlencode()}"

    return {
        "week_start": week_start,
        "week_end": week_start + timedelta(days=len(DAYS) - 1),
        "week_prev_url": link(week_start - timedelta(days=7)),
        "week_next_url": link(week_start + timedelta(days=7)),
        "week_today_url": link(today_start),
        "is_current_week": week_start == today_start,
    }


def _block(allocation, view):
    course = allocation.session_request.course
    venue = allocation.venue
    background, text_colour, accent = _course_colour(course.code)
    day_index = DAYS.index(allocation.day)
    time_label = f"{allocation.start_time:02d}:00–{allocation.end_time:02d}:00"
    secondary = (
        _lecturer_label(course.lecturer) if view == "venue" else venue.name
    )
    return {
        "id": allocation.pk,
        "venue_id": venue.pk,
        "day": allocation.day,
        "start": allocation.start_time,
        "is_manual": allocation.is_manual,
        "is_booking": False,
        "can_edit": True,
        "date_label": "",
        "conflicts": [],
        "code": course.code,
        "title": course.title,
        "lecturer": _lecturer_label(course.lecturer),
        "lecturer_id": course.lecturer_id,
        "venue": venue.name,
        "building": venue.building.name,
        "capacity": venue.capacity,
        "expected": course.expected_students,
        "day": allocation.day,
        "day_label": DAY_LABELS[allocation.day],
        "start": allocation.start_time,
        "end": allocation.end_time,
        "time": time_label,
        "score": f"{allocation.score:.2f}",
        "explanation": allocation.explanation,
        "secondary": secondary,
        "background": background,
        "text_colour": text_colour,
        "accent": accent,
        # Header occupies row 1; hour 08:00 occupies row 2.
        "grid_column": day_index + 2,
        "grid_row": (
            f"{allocation.start_time - DAY_START + 2} / span "
            f"{allocation.end_time - allocation.start_time}"
        ),
    }


def _booking_block(booking, view, conflicts):
    """An approved extra class shown only in the week it occurs."""
    course = booking.course
    venue = booking.venue
    background, text_colour, accent = _course_colour(course.code)
    day = weekday_key(booking.date)
    end = booking.start_hour + booking.duration_hours
    time_label = f"{booking.start_hour:02d}:00–{end:02d}:00"
    explanation = f"Approved extra class. Reason: {booking.reason}"
    if booking.decision_note:
        explanation += f" Decision note: {booking.decision_note}"
    if conflicts:
        explanation += " Warning: " + "; ".join(conflicts)

    return {
        "id": booking.pk,
        "venue_id": venue.pk,
        "day": day,
        "start": booking.start_hour,
        "end": end,
        "code": course.code,
        "title": course.title,
        "lecturer": _lecturer_label(booking.lecturer),
        "lecturer_id": booking.lecturer_id,
        "venue": venue.name,
        "building": venue.building.name,
        "capacity": venue.capacity,
        "expected": booking.expected_students,
        "day_label": DAY_LABELS[day],
        "date_label": booking.date.strftime("%d %b %Y"),
        "time": time_label,
        "score": "—",
        "explanation": explanation,
        "secondary": (
            _lecturer_label(booking.lecturer) if view == "venue" else venue.name
        ),
        "background": background,
        "text_colour": text_colour,
        "accent": accent,
        "is_manual": False,
        "is_booking": True,
        "can_edit": False,
        "conflicts": conflicts,
        "grid_column": DAYS.index(day) + 2,
        "grid_row": (
            f"{booking.start_hour - DAY_START + 2} / span {booking.duration_hours}"
        ),
    }


def _choices(allocations, view, user, bookings=()):
    """Return (options, query-param name) for the selected view."""
    if view == "venue":
        ids = {placed.venue_id for placed in allocations}
        ids.update(booking.venue_id for booking in bookings)
        items = Venue.objects.filter(pk__in=ids).order_by("name")
        return [{"id": item.pk, "label": item.name} for item in items], "venue"
    if view == "course":
        ids = {placed.session_request.course_id for placed in allocations}
        ids.update(booking.course_id for booking in bookings)
        items = Course.objects.filter(pk__in=ids).order_by("code")
        return [
            {"id": item.pk, "label": f"{item.code} — {item.title}"} for item in items
        ], "course"

    ids = {placed.session_request.course.lecturer_id for placed in allocations}
    ids.update(booking.lecturer_id for booking in bookings)
    if user.role != User.Role.ADMIN:
        ids = {user.pk}  # By Lecturer is locked to the signed-in lecturer.
    items = User.objects.filter(pk__in=ids).order_by("username")
    return [
        {"id": item.pk, "label": _lecturer_label(item)} for item in items
    ], "lecturer"


def _tabs(request, view, is_admin):
    tabs = []
    for key, label in VIEW_CHOICES:
        params = request.GET.copy()
        params["view"] = key
        for param in ("venue", "lecturer", "course"):
            params.pop(param, None)
        if key == "lecturer" and not is_admin:
            params["lecturer"] = str(request.user.pk)
        tabs.append(
            {
                "key": key,
                "label": label,
                "url": f"{request.path}?{params.urlencode()}",
                "active": key == view,
            }
        )
    return tabs


def _unallocated_rows(run, user):
    queryset = UnallocatedSession.objects.filter(run=run).select_related(
        "session_request__course__lecturer"
    )
    if user.role != User.Role.ADMIN:
        queryset = queryset.filter(session_request__course__lecturer_id=user.pk)
    return [
        {
            "code": row.session_request.course.code,
            "title": row.session_request.course.title,
            "lecturer": _lecturer_label(row.session_request.course.lecturer),
            "students": row.session_request.course.expected_students,
            "reason": row.reason,
        }
        for row in queryset.order_by(
            "session_request__course__code", "occurrence_index"
        )
    ]


@login_required
def timetable_view(request):
    """Weekly grid with role filtering, week selection and approved extras."""
    is_admin = request.user.role == User.Role.ADMIN
    run = _active_run()
    week_start = _week_start(request.GET.get("week"))
    week_context = _week_context(request, week_start)

    if run is None:
        return render(
            request,
            "timetable/timetable.html",
            {"run": None, "is_admin": is_admin, **week_context},
        )

    allocations = list(_visible_allocations(run, request.user))
    bookings = list(
        approved_bookings_for_week(
            week_start, None if is_admin else request.user.pk
        )
    )
    view = request.GET.get("view", "venue" if is_admin else "lecturer")
    if view not in dict(VIEW_CHOICES):
        view = "venue" if is_admin else "lecturer"

    options, param = _choices(allocations, view, request.user, bookings)
    option_ids = {option["id"] for option in options}
    if view == "lecturer" and not is_admin:
        selected = request.user.pk
    else:
        raw = request.GET.get(param, "")
        selected = int(raw) if raw.isdigit() else None
        if selected not in option_ids:
            selected = options[0]["id"] if options else None

    if view == "venue":
        filtered = [placed for placed in allocations if placed.venue_id == selected]
        week_bookings = [item for item in bookings if item.venue_id == selected]
    elif view == "course":
        filtered = [
            placed
            for placed in allocations
            if placed.session_request.course_id == selected
        ]
        week_bookings = [item for item in bookings if item.course_id == selected]
    else:
        filtered = [
            placed
            for placed in allocations
            if placed.session_request.course.lecturer_id == selected
        ]
        week_bookings = [
            item for item in bookings if item.lecturer_id == selected
        ]

    placements = active_allocations() if week_bookings else []
    blocks = [_block(placed, view) for placed in filtered]
    blocks.extend(
        _booking_block(item, view, booking_conflicts(item, placements))
        for item in week_bookings
    )

    return render(
        request,
        "timetable/timetable.html",
        {
            "run": run,
            "metrics": run.metrics,
            "is_admin": is_admin,
            "view": view,
            "tabs": _tabs(request, view, is_admin),
            "options": options,
            "selection_param": param,
            "selected": selected,
            "blocks": blocks,
            "days": [
                {"key": day, "label": DAY_LABELS[day], "column": index + 2}
                for index, day in enumerate(DAYS)
            ],
            "hours": [
                {"hour": hour, "label": f"{hour:02d}:00", "row": hour - DAY_START + 2}
                for hour in range(DAY_START, DAY_END)
            ],
            "unallocated": _unallocated_rows(run, request.user),
            "edit_venues": [
                {"id": item.pk, "name": item.name}
                for item in Venue.objects.filter(is_active=True).order_by("name")
            ],
            "edit_days": [
                {"key": day, "label": DAY_LABELS[day]} for day in DAYS
            ],
            "edit_start_hours": list(range(DAY_START, DAY_END)),
            **week_context,
        },
    )


def _edit_check_context(allocation, venue_id, day, start, violations=None):
    """Shared context for the live validation fragment and failed saves."""
    venues = list(Venue.objects.filter(is_active=True).select_related("building"))
    session = session_for_allocation(allocation)
    if violations is None:
        venue = next((item for item in venues if str(item.pk) == str(venue_id)), None)
        if venue is None or day not in DAYS or not str(start).isdigit():
            violations = ["Select an active venue, a weekday and a start time."]
            suggestions = []
        else:
            start_int = int(start)
            violations = placement_violations(
                venue, session, day, start_int, ignore=allocation
            )
            options = suggest_placements(
                [venue_data(item) for item in venues],
                session,
                active_allocations(),
                limit=5,
                ignore=allocation_result(allocation),
            )
            suggestions = [
                {
                    "venue_id": option.venue_id,
                    "venue_name": option.venue_name,
                    "day": option.day,
                    "day_label": DAY_LABELS[option.day],
                    "start": option.start,
                    "end": option.end,
                    "time": f"{option.start:02d}:00-{option.end:02d}:00",
                    "score": f"{option.score:.2f}",
                    "explanation": option.explanation,
                }
                for option in options
            ]
    else:
        suggestions = []
    return {
        "allocation": allocation,
        "violations": violations,
        "valid": not violations,
        "suggestions": suggestions,
        "days": [{"key": day, "label": DAY_LABELS[day]} for day in DAYS],
        "start_hours": list(range(DAY_START, DAY_END)),
        "venues": venues,
        "day": day,
        "start": start,
        "venue_id": venue_id,
    }


@login_required
def validate_allocation_edit(request, pk):
    """Read-only live check; lecturers receive HTTP 403."""
    allocation = get_object_or_404(
        Allocation.objects.select_related("session_request__course"),
        pk=pk,
        run__is_active=True,
    )
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied("Only admins can edit allocations.")
    context = _edit_check_context(
        allocation,
        request.GET.get("venue", ""),
        request.GET.get("day", ""),
        request.GET.get("start", ""),
    )
    return render(request, "timetable/edit_check.html", context)


class AllocationEditView(AdminRequiredMixin, View):
    """POST-only save; the engine is re-checked inside a transaction."""

    http_method_names = ["post"]

    def post(self, request, pk):
        allocation = get_object_or_404(
            Allocation.objects.select_related("session_request__course"),
            pk=pk,
            run__is_active=True,
        )
        venue_id = request.POST.get("venue", "")
        day = request.POST.get("day", "")
        start = request.POST.get("start", "")
        try:
            venue = Venue.objects.get(pk=int(venue_id), is_active=True)
            start_int = int(start)
        except (TypeError, ValueError, Venue.DoesNotExist):
            context = _edit_check_context(
                allocation, venue_id, day, start, violations=["Choose an active venue and a valid start time."]
            )
            return render(request, "timetable/edit_check.html", context)

        try:
            updated = apply_manual_edit(allocation, venue, day, start_int, request.user)
        except (PlacementConflict, ValueError) as error:
            violations = getattr(error, "violations", [str(error)])
            messages.error(request, "Allocation was not changed: " + violations[0])
            context = _edit_check_context(
                allocation, venue_id, day, start, violations=violations
            )
            return render(request, "timetable/edit_check.html", context)

        messages.success(
            request,
            f"{updated.session_request.course.code} moved to {venue.name} "
            f"({DAY_LABELS[updated.day]} {updated.start_time:02d}:00).",
        )
        return HttpResponse(status=204, headers={"HX-Trigger": "allocationEdited"})


class GenerateTimetableView(AdminRequiredMixin, View):
    """POST-only HTMX endpoint; lecturers receive HTTP 403."""

    http_method_names = ["post"]

    def post(self, request):
        try:
            run = generate_timetable(algorithm="smart", activate=True)
            messages.success(
                request,
                "Timetable generated: "
                f"{run.metrics['allocated_count']} placed, "
                f"{run.metrics['unallocated_count']} unallocated, "
                f"{run.metrics['clash_count']} clashes, "
                f"{run.metrics['seat_utilisation']:.1f}% seat utilisation.",
            )
            trigger = "timetableGenerated"
        except Exception as error:  # keep the UI responsive with a clear toast
            messages.error(request, f"Could not generate timetable: {error}")
            trigger = "timetableGenerationFailed"
        return HttpResponse(status=204, headers={"HX-Trigger": trigger})


def _csv_cell(value):
    """Neutralise spreadsheet formula injection."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@login_required
def export_csv(request):
    """Export the active run; lecturers receive only their own rows."""
    run = _active_run()
    allocations = (
        _visible_allocations(run, request.user).order_by(
            "day", "start_time", "venue__name"
        )
        if run
        else []
    )

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="timetable-{date.today().isoformat()}.csv"'
    )
    writer = csv.writer(response, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for placed in allocations:
        course = placed.session_request.course
        writer.writerow(
            [
                _csv_cell(course.code),
                _csv_cell(course.title),
                _csv_cell(_lecturer_label(course.lecturer)),
                _csv_cell(placed.venue.name),
                _csv_cell(placed.venue.building.name),
                _csv_cell(DAY_LABELS[placed.day]),
                _csv_cell(f"{placed.start_time:02d}:00"),
                _csv_cell(f"{placed.end_time:02d}:00"),
                _csv_cell(course.expected_students),
                _csv_cell(placed.venue.capacity),
                _csv_cell(placed.explanation),
            ]
        )
    return response
