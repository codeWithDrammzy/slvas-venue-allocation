"""Phase 6: read-only smart vs first-fit comparison service."""

import pytest

from allocation.models import Algorithm, Allocation, TimetableRun
from allocation.services import compare_algorithms


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _run_snapshot():
    return {
        run.pk: (run.algorithm, run.is_active, dict(run.metrics))
        for run in TimetableRun.objects.all()
    }


def _allocation_snapshot():
    return list(
        Allocation.objects.order_by("pk").values_list(
            "pk", "run_id", "venue_id", "day", "start_time"
        )
    )


@pytest.mark.django_db
def test_compare_algorithms_returns_both_metric_sets_without_writing(shared):
    before_runs = _run_snapshot()
    before_allocations = _allocation_snapshot()

    result = compare_algorithms()

    assert set(result) == {Algorithm.SMART, Algorithm.FIRST_FIT}
    for metrics in result.values():
        assert metrics["allocated_count"] > 0
        assert metrics["clash_count"] == 0
        assert metrics["unallocated_count"] >= 0

    assert _run_snapshot() == before_runs
    assert _allocation_snapshot() == before_allocations
    assert TimetableRun.objects.filter(is_active=True).count() == 1


@pytest.mark.django_db
def test_smart_seat_utilisation_is_at_least_first_fit_on_seeded_data(shared):
    result = compare_algorithms()

    assert (
        result[Algorithm.SMART]["seat_utilisation"]
        >= result[Algorithm.FIRST_FIT]["seat_utilisation"]
    )
