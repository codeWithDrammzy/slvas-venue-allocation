"""Public, read-only student timetable.

Only course code/title, venue/building, weekday and time are exposed. No staff
fields, scores, explanations, unallocated sessions or booking metadata leave
this module.
"""

from django.shortcuts import render
from django.views.decorators.http import require_GET

from courses.models import Course
from venues.models import Venue

from .engine import DAY_END, DAY_START, DAYS, DAY_LABELS
from .models import Allocation
from .services import approved_bookings_for_week, weekday_key
from .views import _active_run, _course_colour, _week_context, _week_start

PUBLIC_VIEWS = (("course", "By Course"), ("venue", "By Venue"))


def _public_allocations(run):
    return list(
        Allocation.objects.filter(run=run)
        .select_related("session_request__course", "venue__building")
    )


def _public_block(course, venue, day, start, end, date_label=""):
    """Whitelist the only fields a student is allowed to see."""
    background, text_colour, accent = _course_colour(course.code)
    return {
        "code": course.code,
        "title": course.title,
        "venue": venue.name,
        "building": venue.building.name,
        "day_label": DAY_LABELS[day],
        "time": f"{start:02d}:00–{end:02d}:00",
        "date_label": date_label,
        "background": background,
        "text_colour": text_colour,
        "accent": accent,
        "grid_column": DAYS.index(day) + 2,
        "grid_row": (
            f"{start - DAY_START + 2} / span {end - start}"
        ),
    }


def _public_options(allocations, bookings, view, query):
    if view == "venue":
        ids = {item.venue_id for item in allocations}
        ids.update(item.venue_id for item in bookings)
        items = Venue.objects.filter(pk__in=ids).order_by("name")
        options = [{"id": item.pk, "label": item.name} for item in items]
    else:
        ids = {item.session_request.course_id for item in allocations}
        ids.update(item.course_id for item in bookings)
        items = Course.objects.filter(pk__in=ids).order_by("code")
        options = [
            {"id": item.pk, "label": f"{item.code} — {item.title}"} for item in items
        ]
        if query:
            needle = query.casefold()
            options = [item for item in options if needle in item["label"].casefold()]
    return options, ("venue" if view == "venue" else "course")


def _public_tabs(request, view):
    tabs = []
    for key, label in PUBLIC_VIEWS:
        params = request.GET.copy()
        params["view"] = key
        for param in ("venue", "course"):
            params.pop(param, None)
        tabs.append(
            {
                "key": key,
                "label": label,
                "url": f"{request.path}?{params.urlencode()}",
                "active": key == view,
            }
        )
    return tabs


@require_GET
def student_timetable(request):
    """Weekly grid for students: no login and no staff-only fields."""
    run = _active_run()
    week_start = _week_start(request.GET.get("week"))
    week_context = _week_context(request, week_start)

    if run is None:
        return render(
            request,
            "public/timetable.html",
            {"run": None, **week_context},
        )

    allocations = _public_allocations(run)
    bookings = list(approved_bookings_for_week(week_start, None))

    view = request.GET.get("view", "course")
    if view not in dict(PUBLIC_VIEWS):
        view = "course"
    query = request.GET.get("q", "").strip()
    options, param = _public_options(allocations, bookings, view, query)
    option_ids = {option["id"] for option in options}

    raw = request.GET.get(param, "")
    selected = int(raw) if raw.isdigit() else None
    if selected not in option_ids:
        selected = options[0]["id"] if options else None

    if view == "venue":
        filtered = [item for item in allocations if item.venue_id == selected]
        week_bookings = [item for item in bookings if item.venue_id == selected]
    else:
        filtered = [
            item
            for item in allocations
            if item.session_request.course_id == selected
        ]
        week_bookings = [item for item in bookings if item.course_id == selected]

    blocks = [
        _public_block(
            item.session_request.course,
            item.venue,
            item.day,
            item.start_time,
            item.end_time,
        )
        for item in filtered
    ]
    blocks.extend(
        _public_block(
            item.course,
            item.venue,
            weekday_key(item.date),
            item.start_hour,
            item.start_hour + item.duration_hours,
            item.date.strftime("%d %b %Y"),
        )
        for item in week_bookings
    )

    return render(
        request,
        "public/timetable.html",
        {
            "run": run,
            "view": view,
            "tabs": _public_tabs(request, view),
            "options": options,
            "selection_param": param,
            "selected": selected,
            "query": query,
            "blocks": blocks,
            "days": [
                {"key": day, "label": DAY_LABELS[day], "column": index + 2}
                for index, day in enumerate(DAYS)
            ],
            "hours": [
                {"hour": hour, "label": f"{hour:02d}:00", "row": hour - DAY_START + 2}
                for hour in range(DAY_START, DAY_END)
            ],
            **week_context,
        },
    )
