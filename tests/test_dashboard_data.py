"""Phase 6: live dashboard data derived from active-run rows."""

import pytest

from allocation.engine import (
    DAYS,
    DAY_END,
    DAY_START,
    AllocationResult,
    SessionData,
    check_placement,
    compute_metrics,
)
from allocation.models import Allocation, TimetableRun
from allocation.services import (
    active_allocations,
    allocation_result,
    apply_manual_edit,
    session_for_allocation,
    unallocated_results_for_run,
    venue_data,
)
from dashboard import services as dashboard_services
from venues.models import Venue


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _valid_target_with_different_capacity(allocation):
    session = session_for_allocation(allocation)
    existing = active_allocations()
    ignore = allocation_result(allocation)
    for venue in Venue.objects.filter(is_active=True).select_related("building"):
        if venue.capacity == allocation.venue.capacity:
            continue
        data = venue_data(venue)
        for day in DAYS:
            for start in range(DAY_START, DAY_END - session.duration_hours + 1):
                if not check_placement(data, session, day, start, existing, ignore=ignore):
                    return venue, day, start
    return None


def _editable_allocation_with_different_capacity():
    for allocation in Allocation.objects.filter(run__is_active=True, is_manual=False):
        target = _valid_target_with_different_capacity(allocation)
        if target is not None:
            return allocation, target
    pytest.fail("No allocation could be moved to a different capacity")


@pytest.mark.django_db
def test_live_kpis_equal_engine_metrics_for_the_same_allocations(shared):
    snapshot = dashboard_services.active_snapshot()

    expected = compute_metrics(
        snapshot["placements"],
        snapshot["unallocated"],
        snapshot["venues"],
        snapshot["run"].runtime_ms,
    )
    for key, value in expected.items():
        assert snapshot["metrics"][key] == value


@pytest.mark.django_db
def test_clash_kpi_is_taken_from_find_clashes_not_stored_metrics(shared, monkeypatch):
    run = TimetableRun.objects.get(is_active=True)
    monkeypatch.setattr(
        dashboard_services, "find_clashes", lambda placements: [{"type": "venue"}] * 2
    )

    snapshot = dashboard_services.active_snapshot()

    assert snapshot["metrics"]["clash_count"] == 2
    assert run.metrics["clash_count"] == 0


@pytest.mark.django_db
def test_manual_edit_changes_dashboard_numbers(shared, admin_user):
    before = dashboard_services.active_snapshot()["metrics"]
    allocation, (venue, day, start) = _editable_allocation_with_different_capacity()

    apply_manual_edit(allocation, venue, day, start, admin_user)
    after = dashboard_services.active_snapshot()["metrics"]

    assert after["seat_utilisation"] != before["seat_utilisation"]
    assert after["wasted_seats"] != before["wasted_seats"]
    assert after["clash_count"] == 0


@pytest.mark.django_db
def test_venue_chart_hours_and_fit_bands_match_the_allocations(shared):
    snapshot = dashboard_services.active_snapshot()
    rows = dashboard_services.venue_utilisation(snapshot)
    bands = dashboard_services.fit_bands(snapshot)

    assert sum(row["hours"] for row in rows) == sum(
        placed.end - placed.start for placed in snapshot["placements"]
    )
    assert rows == sorted(rows, key=lambda row: (-row["percent"], row["name"]))
    assert sum(band["count"] for band in bands) == len(snapshot["placements"])
    assert {band["key"] for band in bands} == {"under_40", "40_60", "60_80", "80_100"}


def test_peak_hours_counts_sessions_in_progress_for_a_hand_built_example():
    def placement(code, lecturer, day, start, end):
        return AllocationResult(
            session=SessionData(
                course_code=code,
                lecturer_id=lecturer,
                expected_students=50,
                required_type="lecture_hall",
                duration_hours=end - start,
            ),
            venue_id=1,
            day=day,
            start=start,
            end=end,
            score=0.0,
            explanation="",
        )

    snapshot = {
        "placements": [
            placement("A", 1, "mon", 8, 10),
            placement("B", 2, "mon", 9, 11),
            placement("C", 3, "tue", 14, 15),
        ]
    }

    rows = dashboard_services.peak_hours(snapshot)
    by_hour = {row["hour"]: row for row in rows}

    assert by_hour[8]["mon"] == 1
    assert by_hour[9]["mon"] == 2
    assert by_hour[10]["mon"] == 1
    assert by_hour[11]["mon"] == 0
    assert by_hour[14]["tue"] == 1
    assert sum(row[day] for row in rows for day in DAYS) == 5
