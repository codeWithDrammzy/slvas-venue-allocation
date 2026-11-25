"""Integration tests on the deterministic seeded dataset."""

import time
from io import StringIO

import pytest
from django.core.management import call_command

from allocation.models import Allocation, TimetableRun, UnallocatedSession
from allocation.services import generate_timetable


@pytest.fixture
def seeded(db):
    call_command("seed_demo_data", stdout=StringIO())


@pytest.mark.django_db
def test_smart_run_on_seeded_data_has_no_clashes(seeded):
    run = generate_timetable(algorithm="smart")

    assert run.algorithm == "smart"
    assert run.metrics["clash_count"] == 0
    assert run.metrics["allocated_count"] == run.allocations.count() > 0
    assert run.metrics["unallocated_count"] == run.unallocated_sessions.count()


@pytest.mark.django_db
def test_all_gst101_sessions_use_the_500_seat_hall(seeded):
    run = generate_timetable(algorithm="smart")

    placements = list(
        Allocation.objects.filter(
            run=run, session_request__course__code="GST101"
        ).select_related("venue")
    )
    assert len(placements) == 3
    assert {placed.venue.name for placed in placements} == {"Main Auditorium"}
    assert {placed.venue.capacity for placed in placements} == {500}
    assert all(placed.venue.is_active for placed in placements)
    assert all("480 students" in placed.explanation for placed in placements)


@pytest.mark.django_db
def test_csc499_is_unallocated_with_a_clear_reason(seeded):
    run = generate_timetable(algorithm="smart")

    failures = list(
        UnallocatedSession.objects.filter(
            run=run, session_request__course__code="CSC499"
        )
    )
    assert len(failures) == 2
    assert all(failure.occurrence_index in (0, 1) for failure in failures)
    assert all(
        "capacity >= 150" in failure.reason and "computer lab" in failure.reason
        for failure in failures
    )


@pytest.mark.django_db
def test_first_fit_on_seeded_data_has_no_clashes(seeded):
    run = generate_timetable(algorithm="first_fit")

    assert run.algorithm == "first_fit"
    assert run.metrics["clash_count"] == 0
    assert run.metrics["allocated_count"] > 0
    assert run.allocations.count() == run.metrics["allocated_count"]


@pytest.mark.django_db
def test_smart_run_finishes_in_under_five_seconds(seeded):
    started = time.perf_counter()

    run = generate_timetable(algorithm="smart")

    elapsed = time.perf_counter() - started
    assert elapsed < 5, elapsed
    assert run.metrics["runtime_ms"] < 5000


@pytest.mark.django_db
def test_activation_keeps_only_the_selected_run_active(seeded):
    first = generate_timetable(algorithm="smart", activate=True)
    archived = generate_timetable(algorithm="first_fit", activate=False)
    latest = generate_timetable(algorithm="smart", activate=True)

    first.refresh_from_db()
    archived.refresh_from_db()
    assert first.is_active is False
    assert archived.is_active is False
    assert latest.is_active is True
    assert TimetableRun.objects.filter(is_active=True).count() == 1


@pytest.mark.django_db
def test_management_command_prints_metrics_and_unallocated_reasons(seeded):
    output = StringIO()

    call_command("generate_timetable", "--algorithm", "smart", stdout=output)

    text = output.getvalue()
    assert "Seat utilisation" in text
    assert "Room-hour utilisation" in text
    assert "Clashes" in text
    assert "CSC499 #0" in text
    assert "capacity >= 150" in text
