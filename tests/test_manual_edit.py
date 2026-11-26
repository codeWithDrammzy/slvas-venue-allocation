"""Phase 5: server-side manual override rules (service layer)."""

import pytest
from django.urls import reverse

from allocation.engine import DAYS, DAY_END, DAY_START, check_placement, find_clashes
from allocation.models import Allocation, TimetableRun
from allocation.services import (
    PlacementConflict,
    active_allocations,
    allocation_result,
    apply_manual_edit,
    placement_violations,
    recompute_run_metrics,
    session_for_allocation,
    venue_data,
)
from venues.models import Venue


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _session_for(allocation, admin_user):
    return session_for_allocation(allocation)


def _valid_target(allocation, admin_user):
    """Find a genuinely different slot with zero violations for this session."""
    session = session_for_allocation(allocation)
    existing = active_allocations()
    ignore = allocation_result(allocation)
    for venue in Venue.objects.filter(is_active=True).select_related("building"):
        data = venue_data(venue)
        for day in DAYS:
            for start in range(DAY_START, DAY_END - session.duration_hours + 1):
                if (
                    venue.pk == allocation.venue_id
                    and day == allocation.day
                    and start == allocation.start_time
                ):
                    continue
                if not check_placement(data, session, day, start, existing, ignore=ignore):
                    return venue, day, start
    pytest.fail("No valid alternative slot found for the test placement")


@pytest.mark.django_db
def test_valid_edit_sets_manual_fields_and_explanation(shared, admin_user):
    allocation = Allocation.objects.filter(
        run_id=shared.smart_id, is_manual=False
    ).first()
    venue, day, start = _valid_target(allocation, admin_user)

    updated = apply_manual_edit(allocation, venue, day, start, admin_user)

    assert updated.is_manual is True
    assert updated.edited_by_id == admin_user.pk
    assert updated.edited_at is not None
    assert (updated.venue_id, updated.day, updated.start_time) == (venue.pk, day, start)
    assert updated.explanation.startswith(
        f"Manually assigned by {admin_user.username}: {venue.name}"
    )
    assert updated.end_time == start + allocation.session_request.duration_hours


@pytest.mark.django_db
def test_clashing_edit_is_rejected_without_changing_the_original(shared, admin_user):
    first = Allocation.objects.filter(run_id=shared.smart_id).first()
    other = (
        Allocation.objects.filter(run_id=shared.smart_id, day=first.day)
        .exclude(pk=first.pk)
        .exclude(venue_id=first.venue_id)
        .first()
    )
    original_venue, original_day, original_start = (
        first.venue_id,
        first.day,
        first.start_time,
    )

    with pytest.raises(PlacementConflict) as error:
        apply_manual_edit(
            first,
            other.venue,
            other.day,
            max(first.start_time, other.start_time),
            admin_user,
        )

    assert any("already booked" in item for item in error.value.violations)
    first.refresh_from_db()
    assert (first.venue_id, first.day, first.start_time) == (
        original_venue,
        original_day,
        original_start,
    )
    assert first.is_manual is False


@pytest.mark.django_db
def test_stale_live_check_is_revalidated_at_save(shared, admin_user):
    allocation = Allocation.objects.filter(run_id=shared.smart_id).first()
    venue, day, start = _valid_target(allocation, admin_user)
    session = _session_for(allocation, admin_user)
    assert placement_violations(venue, session, day, start, ignore=allocation) == []

    # Another edit lands after the live check but before save.
    victim = (
        Allocation.objects.filter(run_id=shared.smart_id)
        .exclude(pk=allocation.pk)
        .order_by("pk")
        .first()
    )
    Allocation.objects.filter(pk=victim.pk).update(
        venue=venue, day=day, start_time=start, end_time=start + 1
    )

    with pytest.raises(PlacementConflict):
        apply_manual_edit(allocation, venue, day, start, admin_user)

    allocation.refresh_from_db()
    assert allocation.is_manual is False


@pytest.mark.django_db
def test_metrics_recomputed_from_find_clashes(shared, admin_user):
    run = TimetableRun.objects.get(pk=shared.smart_id)
    allocation = Allocation.objects.filter(run=run).first()
    venue, day, start = _valid_target(allocation, admin_user)

    apply_manual_edit(allocation, venue, day, start, admin_user)
    run.refresh_from_db()

    results = [allocation_result(item) for item in run.allocations.all()]
    assert run.metrics["clash_count"] == len(find_clashes(results)) == 0
    assert run.metrics["allocated_count"] == len(results)

    # Deliberately overlap two stored rows in one venue (different starts, so
    # the DB unique constraint is not violated) and confirm recompute sees it.
    first, second = list(run.allocations.all()[:2])
    free = next(
        item
        for item in Venue.objects.filter(is_active=True)
        if not run.allocations.filter(venue=item, day="mon", start_time__in=(9, 10)).exists()
    )
    run.allocations.filter(pk=first.pk).update(
        venue=free, day="mon", start_time=9, end_time=11
    )
    run.allocations.filter(pk=second.pk).update(
        venue=free, day="mon", start_time=10, end_time=12
    )
    recompute_run_metrics(run)
    run.refresh_from_db()
    assert run.metrics["clash_count"] > 0


@pytest.mark.django_db
def test_active_allocations_only_come_from_the_active_run(shared):
    results = active_allocations()

    assert results
    assert all(
        Allocation.objects.get(
            session_request__course__code=item.session.course_code,
            occurrence_index=item.session.occurrence_index,
            run__is_active=True,
        )
        for item in results
    )
