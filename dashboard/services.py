"""Live, read-only dashboard data derived from the active timetable rows."""

from collections import defaultdict

from allocation.engine import (
    DAY_END,
    DAY_START,
    DAYS,
    DAYS_PER_WEEK,
    HOURS_PER_DAY,
    compute_metrics,
    find_clashes,
)
from allocation.models import Algorithm, BookingRequest, BookingStatus, TimetableRun
from allocation.services import (
    active_allocations,
    compare_algorithms,
    unallocated_results_for_run,
    venue_data,
)
from venues.models import Venue

FIT_BANDS = (
    ("under_40", "<40%", 0.0, 0.4),
    ("40_60", "40-60%", 0.4, 0.6),
    ("60_80", "60-80%", 0.6, 0.8),
    ("80_100", "80-100%", 0.8, 1.0),
)

VENUE_COLOURS = (
    "#1E3A8A",
    "#0D9488",
    "#16A34A",
    "#D97706",
    "#DC2626",
)


def active_snapshot() -> dict | None:
    """Recompute KPIs from current active-run rows; never trust stored metrics."""
    run = TimetableRun.objects.filter(is_active=True).first()
    if run is None:
        return None

    placements = active_allocations()
    failed = unallocated_results_for_run(run)
    venues = [
        venue_data(item)
        for item in Venue.objects.filter(is_active=True).select_related("building")
    ]
    metrics = compute_metrics(placements, failed, venues, run.runtime_ms)
    clashes = find_clashes(placements)
    # Explicit so the dashboard clash KPI is visibly tied to find_clashes().
    metrics["clash_count"] = len(clashes)

    return {
        "run": run,
        "placements": placements,
        "unallocated": failed,
        "venues": venues,
        "metrics": metrics,
        "clashes": clashes,
    }


def venue_utilisation(snapshot: dict) -> list[dict]:
    """Booked hours and utilisation for every active venue, highest first."""
    available = DAYS_PER_WEEK * HOURS_PER_DAY
    hours_by_venue = defaultdict(int)
    for placed in snapshot["placements"]:
        hours_by_venue[placed.venue_id] += placed.end - placed.start

    rows = [
        {
            "id": venue.id,
            "name": venue.name,
            "hours": hours_by_venue[venue.id],
            "available_hours": available,
            "percent": round(hours_by_venue[venue.id] / available * 100, 2)
            if available
            else 0.0,
        }
        for venue in snapshot["venues"]
    ]
    return sorted(rows, key=lambda row: (-row["percent"], row["name"]))


def most_and_least_used(venue_rows: list[dict]) -> tuple[list[dict], list[dict]]:
    most = venue_rows[:5]
    least = sorted(venue_rows, key=lambda row: (row["percent"], row["name"]))[:5]
    return most, least


def fit_bands(snapshot: dict) -> list[dict]:
    """Allocation counts by seat-fit band; bands are exhaustive up to 100%."""
    counts = {key: 0 for key, _label, _low, _high in FIT_BANDS}
    for placed in snapshot["placements"]:
        venue = next((item for item in snapshot["venues"] if item.id == placed.venue_id), None)
        if venue is None or venue.capacity <= 0:
            continue
        ratio = min(1.0, placed.session.expected_students / venue.capacity)
        for key, _label, low, high in FIT_BANDS:
            if low <= ratio < high or (high == 1.0 and ratio == 1.0):
                counts[key] += 1
                break

    return [
        {
            "key": key,
            "label": label,
            "count": counts[key],
            "colour": VENUE_COLOURS[index % len(VENUE_COLOURS)],
        }
        for index, (key, label, _low, _high) in enumerate(FIT_BANDS)
    ]


def peak_hours(snapshot: dict) -> list[dict]:
    """Sessions in progress in each clock hour, split by weekday."""
    counts = {
        (hour, day): 0 for hour in range(DAY_START, DAY_END) for day in DAYS
    }
    for placed in snapshot["placements"]:
        for hour in range(placed.start, min(placed.end, DAY_END)):
            if hour >= DAY_START and placed.day in DAYS:
                counts[(hour, placed.day)] += 1

    return [
        {
            "hour": hour,
            "label": f"{hour:02d}:00",
            **{day: counts[(hour, day)] for day in DAYS},
        }
        for hour in range(DAY_START, DAY_END)
    ]


def lecturer_summary(user) -> dict | None:
    """Only the signed-in lecturer's own teaching load and booking counts."""
    snapshot = active_snapshot()
    if snapshot is None:
        return None

    venues = {venue.id: venue for venue in snapshot["venues"]}
    mine = [
        placed
        for placed in snapshot["placements"]
        if placed.session.lecturer_id == user.pk
    ]
    buildings = sorted(
        {
            venues[placed.venue_id].building_name
            for placed in mine
            if placed.venue_id in venues and venues[placed.venue_id].building_name
        }
    )
    bookings = BookingRequest.objects.filter(lecturer=user)
    return {
        "run": snapshot["run"],
        "sessions_per_week": len(mine),
        "weekly_hours": sum(placed.end - placed.start for placed in mine),
        "buildings": buildings,
        "pending_bookings": bookings.filter(status=BookingStatus.PENDING).count(),
        "approved_bookings": bookings.filter(status=BookingStatus.APPROVED).count(),
    }


def pending_booking_count() -> int:
    return BookingRequest.objects.filter(status=BookingStatus.PENDING).count()


COMPARISON_METRICS = (
    ("allocated_count", "Allocated sessions", True),
    ("unallocated_count", "Unallocated sessions", False),
    ("clash_count", "Clashes", False),
    ("seat_utilisation", "Seat utilisation", True),
    ("wasted_seats", "Wasted seats", False),
    ("room_hour_utilisation", "Room-hour utilisation", True),
    ("runtime_ms", "Runtime", False),
)
PERCENT_KEYS = {"seat_utilisation", "room_hour_utilisation"}


def _format_value(key, value) -> str:
    if key in PERCENT_KEYS:
        return f"{value:.2f}%"
    if key == "runtime_ms":
        return f"{value:.2f} ms"
    return f"{int(value):,}"


def _format_delta(key, delta) -> str:
    sign = "+" if delta > 0 else ""
    if key in PERCENT_KEYS:
        return f"{sign}{delta:.2f} pp"
    if key == "runtime_ms":
        return f"{sign}{delta:.2f} ms"
    return f"{sign}{int(delta):,}"


def _format_magnitude(key, delta) -> str:
    delta = abs(delta)
    if key in PERCENT_KEYS:
        return f"{delta:.2f} percentage points"
    if key == "runtime_ms":
        return f"{delta:.2f} ms"
    return f"{int(delta):,}"


def _comparison_note(key, label, smart, baseline, delta, higher_is_better) -> str:
    tolerance = 0.005 if key in PERCENT_KEYS or key == "runtime_ms" else 0
    if abs(delta) <= tolerance:
        return f"Both algorithms report the same {label.lower()}."

    smart_better = (delta > 0) == higher_is_better
    magnitude = _format_magnitude(key, delta)

    if key == "allocated_count":
        return (
            f"Smart allocates {magnitude} more sessions than First-Fit."
            if smart_better
            else f"Smart allocates {magnitude} fewer sessions than First-Fit; "
            "First-Fit is better on this metric."
        )
    if key == "unallocated_count":
        return (
            f"Smart leaves {magnitude} fewer sessions unallocated than First-Fit."
            if smart_better
            else f"Smart leaves {magnitude} more sessions unallocated than First-Fit; "
            "First-Fit is better on this metric."
        )
    if key == "clash_count":
        return (
            f"Smart reports {magnitude} fewer clashes than First-Fit."
            if smart_better
            else f"Smart reports {magnitude} more clashes than First-Fit; "
            "First-Fit is better on this metric."
        )
    if key == "wasted_seats":
        return (
            f"Smart wastes {magnitude} fewer seats than First-Fit."
            if smart_better
            else f"Smart wastes {magnitude} more seats than First-Fit; "
            "First-Fit is better on this metric."
        )
    if key == "runtime_ms":
        return (
            f"Smart runs {magnitude} faster than First-Fit."
            if smart_better
            else f"Smart runs {magnitude} slower than First-Fit; "
            "First-Fit is better on this metric."
        )

    direction = "higher" if smart_better else "lower"
    note = f"Smart achieves {magnitude} {direction} {label.lower()} than First-Fit."
    if not smart_better:
        note += " First-Fit is better on this metric."
    return note


def comparison_rows(metrics: dict[str, dict]) -> list[dict]:
    """Side-by-side rows with a computed delta and an honest plain-English note."""
    smart = metrics[Algorithm.SMART]
    baseline = metrics[Algorithm.FIRST_FIT]
    rows = []
    for key, label, higher_is_better in COMPARISON_METRICS:
        smart_value = smart[key]
        baseline_value = baseline[key]
        delta = smart_value - baseline_value
        rows.append(
            {
                "key": key,
                "label": label,
                "smart": _format_value(key, smart_value),
                "first_fit": _format_value(key, baseline_value),
                "delta": _format_delta(key, delta),
                "note": _comparison_note(
                    key, label, smart_value, baseline_value, delta, higher_is_better
                ),
                "smart_better": (delta > 0) == higher_is_better if delta else True,
            }
        )
    return rows


def comparison_data() -> tuple[dict[str, dict], list[dict], dict]:
    """Metrics, table rows and chart data for the comparison panel."""
    metrics = compare_algorithms()
    rows = comparison_rows(metrics)
    chart = {
        "labels": ["Smart", "First-Fit"],
        "values": [
            metrics[Algorithm.SMART]["wasted_seats"],
            metrics[Algorithm.FIRST_FIT]["wasted_seats"],
        ],
        "colours": ["#1E3A8A", "#D97706"],
    }
    return metrics, rows, chart

