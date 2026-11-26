import csv
from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render

from accounts.models import User
from allocation.engine import DAYS, DAY_LABELS

from . import services as dashboard_services


def _kpis(metrics):
    clash_count = metrics["clash_count"]
    return [
        {
            "label": "Clashes",
            "value": f"{clash_count}",
            "tone": "danger" if clash_count else "success",
            "hint": "Venue, lecturer or course double-bookings in the active timetable.",
        },
        {
            "label": "Seat utilisation",
            "value": f"{metrics['seat_utilisation']:.2f}%",
            "tone": "primary",
            "hint": "Average enrolled students divided by the assigned venue capacity.",
        },
        {
            "label": "Room-hour utilisation",
            "value": f"{metrics['room_hour_utilisation']:.2f}%",
            "tone": "primary",
            "hint": "Booked hours divided by all available active-venue hours.",
        },
        {
            "label": "Unallocated sessions",
            "value": f"{metrics['unallocated_count']}",
            "tone": "warning" if metrics["unallocated_count"] else "primary",
            "hint": "Session occurrences with no suitable free venue.",
        },
    ]


def _chart_data(venue_rows, fit_bands, peak_rows):
    return {
        "venue": {
            "labels": [row["name"] for row in venue_rows],
            "values": [row["percent"] for row in venue_rows],
            "hours": [row["hours"] for row in venue_rows],
        },
        "fit": {
            "labels": [band["label"] for band in fit_bands],
            "values": [band["count"] for band in fit_bands],
            "colours": [band["colour"] for band in fit_bands],
        },
        "peak": {
            "hours": [row["label"] for row in peak_rows],
            "days": [DAY_LABELS[day] for day in DAYS],
            "datasets": [
                {"label": DAY_LABELS[day], "values": [row[day] for row in peak_rows]}
                for day in DAYS
            ],
        },
    }


def _chart_summaries(venue_rows, fit_bands, peak_rows):
    top_venue = venue_rows[0] if venue_rows else None
    top_band = max(fit_bands, key=lambda band: band["count"], default=None)
    busiest = max(
        peak_rows,
        key=lambda row: max((row[day] for day in DAYS), default=0),
        default=None,
    )
    return {
        "venue": (
            f"{top_venue['name']} has the highest room-hour utilisation at "
            f"{top_venue['percent']}% ({top_venue['hours']} of "
            f"{top_venue['available_hours']} hours)."
            if top_venue
            else "No active venues to chart."
        ),
        "fit": (
            f"{top_band['count']} allocations fall in the {top_band['label']} seat-fit band."
            if top_band
            else "No allocations to chart."
        ),
        "peak": (
            f"The busiest hour is {busiest['label']}, led by "
            f"{DAY_LABELS[max(DAYS, key=lambda day: busiest[day])]} with "
            f"{max(busiest[day] for day in DAYS)} sessions in progress."
            if busiest
            else "No sessions to chart."
        ),
    }


@login_required
def home(request):
    """Admin dashboard: live KPIs and charts; lecturers get their own summary."""
    if request.user.role != User.Role.ADMIN:
        return render(
            request,
            "dashboard/lecturer.html",
            {"summary": dashboard_services.lecturer_summary(request.user)},
        )

    snapshot = dashboard_services.active_snapshot()
    if snapshot is None:
        return render(
            request,
            "dashboard/home.html",
            {
                "kpis": [],
                "active_run": None,
                "is_admin": True,
                "pending_booking_count": dashboard_services.pending_booking_count(),
            },
        )

    venue_rows = dashboard_services.venue_utilisation(snapshot)
    most_used, least_used = dashboard_services.most_and_least_used(venue_rows)
    fit_bands = dashboard_services.fit_bands(snapshot)
    peak_rows = dashboard_services.peak_hours(snapshot)

    return render(
        request,
        "dashboard/home.html",
        {
            "is_admin": True,
            "active_run": snapshot["run"],
            "kpis": _kpis(snapshot["metrics"]),
            "metrics": snapshot["metrics"],
            "venue_rows": venue_rows,
            "most_used": most_used,
            "least_used": least_used,
            "fit_bands": fit_bands,
            "peak_rows": peak_rows,
            "chart_data": _chart_data(venue_rows, fit_bands, peak_rows),
            "chart_summaries": _chart_summaries(venue_rows, fit_bands, peak_rows),
            "pending_booking_count": dashboard_services.pending_booking_count(),
        },
    )


def _admin_only(user):
    if user.role != User.Role.ADMIN:
        raise PermissionDenied("Only admins can compare allocation algorithms.")


@login_required
def compare_algorithms(request):
    """HTMX partial: run both algorithms in memory and show the comparison."""
    _admin_only(request.user)
    _metrics, rows, chart = dashboard_services.comparison_data()
    return render(
        request,
        "dashboard/_comparison_result.html",
        {"comparison_rows": rows, "waste_chart": chart},
    )


def _csv_cell(value):
    """Neutralise spreadsheet formula injection."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@login_required
def comparison_csv(request):
    """Download the same computed comparison as CSV (admin only)."""
    _admin_only(request.user)
    _metrics, rows, _chart = dashboard_services.comparison_data()

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="algorithm-comparison-{date.today().isoformat()}.csv"'
    )
    writer = csv.writer(response, lineterminator="\n")
    writer.writerow(["Metric", "Smart", "First-Fit", "Delta", "Note"])
    for row in rows:
        writer.writerow(
            [
                _csv_cell(row["label"]),
                _csv_cell(row["smart"]),
                _csv_cell(row["first_fit"]),
                _csv_cell(row["delta"]),
                _csv_cell(row["note"]),
            ]
        )
    return response
