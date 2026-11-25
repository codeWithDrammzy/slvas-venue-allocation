"""Integration tests on one shared seeded dataset and two shared timetable runs."""

from io import StringIO
from time import perf_counter
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from allocation.models import Allocation, TimetableRun, UnallocatedSession
from allocation.services import generate_timetable


@pytest.fixture(scope="module")
def shared_runs(seeded_module, django_db_blocker):
    """Seed once and run each algorithm once; per-test rollback keeps assertions isolated."""
    with django_db_blocker.unblock():
        output = StringIO()
        started = perf_counter()
        call_command("generate_timetable", "--algorithm", "smart", stdout=output, verbosity=0)
        smart_elapsed_ms = (perf_counter() - started) * 1000
        smart_run = TimetableRun.objects.get(is_active=True)

        first_fit_run = generate_timetable("first_fit", activate=True)

        return SimpleNamespace(
            smart_id=smart_run.pk,
            smart_metrics=dict(smart_run.metrics),
            smart_elapsed_ms=smart_elapsed_ms,
            first_fit_id=first_fit_run.pk,
            first_fit_metrics=dict(first_fit_run.metrics),
            command_output=output.getvalue(),
        )


@pytest.fixture
def runs(shared_runs, db):
    return shared_runs


@pytest.mark.django_db
def test_smart_run_on_seeded_data_has_no_clashes(runs):
    run = TimetableRun.objects.get(pk=runs.smart_id)

    assert run.algorithm == "smart"
    assert run.metrics["clash_count"] == 0
    assert run.metrics["allocated_count"] == run.allocations.count() > 0
    assert run.metrics["unallocated_count"] == run.unallocated_sessions.count()


@pytest.mark.django_db
def test_all_gst101_sessions_use_the_500_seat_hall(runs):
    placements = list(
        Allocation.objects.filter(
            run_id=runs.smart_id, session_request__course__code="GST101"
        ).select_related("venue")
    )

    assert len(placements) == 3
    assert {placed.venue.name for placed in placements} == {"Main Auditorium"}
    assert {placed.venue.capacity for placed in placements} == {500}
    assert all(placed.venue.is_active for placed in placements)
    assert all("480 students" in placed.explanation for placed in placements)


@pytest.mark.django_db
def test_csc499_is_unallocated_with_a_clear_reason(runs):
    failures = list(
        UnallocatedSession.objects.filter(
            run_id=runs.smart_id, session_request__course__code="CSC499"
        )
    )

    assert len(failures) == 2
    assert all(failure.occurrence_index in (0, 1) for failure in failures)
    assert all(
        "capacity >= 150" in failure.reason and "computer lab" in failure.reason
        for failure in failures
    )


@pytest.mark.django_db
def test_first_fit_on_seeded_data_has_no_clashes(runs):
    run = TimetableRun.objects.get(pk=runs.first_fit_id)

    assert run.algorithm == "first_fit"
    assert run.metrics["clash_count"] == 0
    assert run.metrics["allocated_count"] > 0
    assert run.allocations.count() == run.metrics["allocated_count"]


@pytest.mark.django_db
def test_smart_run_finishes_in_under_five_seconds(runs):
    assert runs.smart_elapsed_ms < 5000, runs.smart_elapsed_ms
    assert runs.smart_metrics["runtime_ms"] < 5000


@pytest.mark.django_db
def test_activation_keeps_only_the_selected_run_active(runs):
    smart = TimetableRun.objects.get(pk=runs.smart_id)
    first_fit = TimetableRun.objects.get(pk=runs.first_fit_id)

    assert smart.is_active is False
    assert first_fit.is_active is True
    assert TimetableRun.objects.filter(is_active=True).count() == 1


@pytest.mark.django_db
def test_management_command_prints_metrics_and_unallocated_reasons(runs):
    text = runs.command_output

    assert "Seat utilisation" in text
    assert "Room-hour utilisation" in text
    assert "Clashes" in text
    assert "CSC499 #0" in text
    assert "capacity >= 150" in text
