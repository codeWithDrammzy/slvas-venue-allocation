"""Phase 5: manual override screens, live check and permissions."""

import pytest
from django.urls import reverse

from allocation.engine import DAYS, DAY_END, DAY_START, check_placement
from allocation.models import Allocation
from allocation.services import (
    active_allocations,
    allocation_result,
    apply_manual_edit,
    session_for_allocation,
    venue_data,
)
from accounts.models import User
from venues.models import Venue


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _valid_target(allocation):
    """Find an alternative slot with one engine pass, not one query per candidate."""
    session = session_for_allocation(allocation)
    existing = active_allocations()
    ignore = allocation_result(allocation)
    venues = list(Venue.objects.filter(is_active=True).select_related("building"))
    for venue in venues:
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
    pytest.fail("No alternative slot for manual edit test")


@pytest.mark.django_db
def test_admin_can_save_valid_edit_through_endpoint(officer_client, shared, admin_user):
    allocation = Allocation.objects.filter(run_id=shared.smart_id).first()
    venue, day, start = _valid_target(allocation)

    response = officer_client.post(
        reverse("timetable:edit_allocation", args=[allocation.pk]),
        {"venue": venue.pk, "day": day, "start": start},
    )

    allocation.refresh_from_db()
    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "allocationEdited"
    assert allocation.is_manual is True
    assert allocation.edited_by_id == admin_user.pk
    assert (allocation.venue_id, allocation.day, allocation.start_time) == (
        venue.pk, day, start
    )


@pytest.mark.django_db
def test_clashing_save_is_rejected_without_changing_data(officer_client, shared):
    first = Allocation.objects.filter(run_id=shared.smart_id).first()
    other = (
        Allocation.objects.filter(run_id=shared.smart_id, day=first.day)
        .exclude(pk=first.pk)
        .exclude(venue_id=first.venue_id)
        .first()
    )
    before = (first.venue_id, first.day, first.start_time)

    response = officer_client.post(
        reverse("timetable:edit_allocation", args=[first.pk]),
        {
            "venue": other.venue_id,
            "day": other.day,
            "start": max(first.start_time, other.start_time),
        },
    )

    first.refresh_from_db()
    assert response.status_code == 200
    assert b"conflict" in response.content.lower()
    assert b'data-valid="false"' in response.content
    assert (first.venue_id, first.day, first.start_time) == before
    assert first.is_manual is False


@pytest.mark.django_db
def test_live_validation_reports_conflicts_and_alternatives(officer_client, shared):
    allocation = Allocation.objects.filter(run_id=shared.smart_id).first()
    other = (
        Allocation.objects.filter(run_id=shared.smart_id, day=allocation.day)
        .exclude(pk=allocation.pk)
        .exclude(venue_id=allocation.venue_id)
        .first()
    )
    url = reverse("timetable:validate_edit", args=[allocation.pk])

    clashing = officer_client.get(
        url, {"venue": other.venue_id, "day": other.day, "start": other.start_time}
    )
    valid_venue, valid_day, valid_start = _valid_target(allocation)
    clean = officer_client.get(
        url, {"venue": valid_venue.pk, "day": valid_day, "start": valid_start}
    )

    assert clashing.status_code == 200
    assert b'data-valid="false"' in clashing.content
    assert b"already booked" in clashing.content
    assert b"Suggested alternatives" in clashing.content
    assert clean.status_code == 200
    assert b'data-valid="true"' in clean.content
    assert b"No conflicts" in clean.content


@pytest.mark.django_db
def test_lecturer_cannot_validate_or_edit(client, shared):
    lecturer = User.objects.get(username="lecturer1")
    client.force_login(lecturer)
    allocation = Allocation.objects.filter(run_id=shared.smart_id).first()

    assert client.get(reverse("timetable:validate_edit", args=[allocation.pk])).status_code == 403
    assert client.post(reverse("timetable:edit_allocation", args=[allocation.pk]), {}).status_code == 403


@pytest.mark.django_db
def test_manual_badge_and_generate_warning_show_real_count(officer_client, shared, admin_user):
    for allocation in list(Allocation.objects.filter(run_id=shared.smart_id)[:2]):
        venue, day, start = _valid_target(allocation)
        apply_manual_edit(allocation, venue, day, start, admin_user)

    manual = list(Allocation.objects.filter(run_id=shared.smart_id, is_manual=True))
    assert len(manual) == 2

    rendered = 0
    for venue_id in {item.venue_id for item in manual}:
        body = officer_client.get(
            reverse("timetable:home"), {"view": "venue", "venue": venue_id}
        ).content
        rendered += body.count(b'data-manual="true"')
        assert b">Manual<" in body  # visible badge on the block

    assert rendered == 2
    assert b"discards 2 manual edits" in body
