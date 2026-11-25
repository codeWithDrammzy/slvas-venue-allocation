"""Timetable screens: weekly grid, generation and CSV export (Phase 4)."""

import csv
from datetime import date
from hashlib import sha256

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.views import View

from accounts.mixins import AdminRequiredMixin
from accounts.models import User
from courses.models import Course
from venues.models import Venue

from .engine import DAY_END, DAY_START, DAYS, DAY_LABELS
from .models import Allocation, TimetableRun, UnallocatedSession
from .services import generate_timetable

VIEW_CHOICES = (
    ("venue", "By Venue"),
    ("lecturer", "By Lecturer"),
    ("course", "By Course"),
)

# Pale backgrounds with dark text: contrast-safe and consistent with Section 6.
COURSE_PALETTE = (
    ("bg-[#DBEAFE]", "text-[#1E3A8A]"),
    ("bg-[#CCFBF1]", "text-[#134E4A]"),
    ("bg-[#FEF3C7]", "text-[#78350F]"),
    ("bg-[#EDE9FE]", "text-[#4C1D95]"),
    ("bg-[#FFE4E6]", "text-[#881337]"),
    ("bg-[#D1FAE5]", "text-[#064E3B]"),
    ("bg-[#E0F2FE]", "text-[#0C4A6E]"),
    ("bg-[#F1F5F9]", "text-[#0F172A]"),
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
    """Stable per-course colour (SHA-256 avoids Python's randomised hash())."""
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


def _block(allocation, view):
    course = allocation.session_request.course
    venue = allocation.venue
    background, text_colour = _course_colour(course.code)
    day_index = DAYS.index(allocation.day)
    time_label = f"{allocation.start_time:02d}:00–{allocation.end_time:02d}:00"
    secondary = (
        _lecturer_label(course.lecturer) if view == "venue" else venue.name
    )
    return {
        "id": allocation.pk,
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
        # Header occupies row 1; hour 08:00 occupies row 2.
        "grid_column": day_index + 2,
        "grid_row": (
            f"{allocation.start_time - DAY_START + 2} / span "
            f"{allocation.end_time - allocation.start_time}"
        ),
    }


def _choices(allocations, view, user):
    """Return (options, query-param name) for the selected view."""
    if view == "venue":
        ids = {placed.venue_id for placed in allocations}
        items = Venue.objects.filter(pk__in=ids).order_by("name")
        return [{"id": item.pk, "label": item.name} for item in items], "venue"
    if view == "course":
        ids = {placed.session_request.course_id for placed in allocations}
        items = Course.objects.filter(pk__in=ids).order_by("code")
        return [
            {"id": item.pk, "label": f"{item.code} — {item.title}"} for item in items
        ], "course"

    ids = {placed.session_request.course.lecturer_id for placed in allocations}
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
    """Weekly grid with server-side filtering by role and selected entity."""
    is_admin = request.user.role == User.Role.ADMIN
    run = _active_run()

    if run is None:
        return render(
            request,
            "timetable/timetable.html",
            {"run": None, "is_admin": is_admin},
        )

    allocations = list(_visible_allocations(run, request.user))
    view = request.GET.get("view", "venue" if is_admin else "lecturer")
    if view not in dict(VIEW_CHOICES):
        view = "venue" if is_admin else "lecturer"

    options, param = _choices(allocations, view, request.user)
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
    elif view == "course":
        filtered = [
            placed
            for placed in allocations
            if placed.session_request.course_id == selected
        ]
    else:
        filtered = [
            placed
            for placed in allocations
            if placed.session_request.course.lecturer_id == selected
        ]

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
            "blocks": [_block(placed, view) for placed in filtered],
            "days": [
                {"key": day, "label": DAY_LABELS[day], "column": index + 2}
                for index, day in enumerate(DAYS)
            ],
            "hours": [
                {"hour": hour, "label": f"{hour:02d}:00", "row": hour - DAY_START + 2}
                for hour in range(DAY_START, DAY_END)
            ],
            "unallocated": _unallocated_rows(run, request.user),
        },
    )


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
