"""Phase 5: booking services, availability, decisions and conflict flags."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import User
from allocation.engine import DAYS, DAY_END, SessionData, check_placement
from allocation.models import Allocation, BookingRequest, BookingStatus
from allocation.services import (
    PlacementConflict,
    active_allocations,
    approve_booking,
    booking_conflicts,
    booking_occupancy,
    booking_suggestions,
    booking_violations,
    cancel_booking,
    reject_booking,
    session_for_booking,
    venue_data,
    weekday_key,
)
from courses.models import Course
from venues.models import Venue


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _next_weekday(minimum_offset=1):
    value = timezone.localdate() + timedelta(days=minimum_offset)
    while value.weekday() >= len(DAYS):
        value += timedelta(days=1)
    return value


def _next_weekend():
    value = timezone.localdate()
    while value.weekday() < len(DAYS):
        value += timedelta(days=1)
    return value


def _lecturer(index=1):
    return User.objects.get(username=f"lecturer{index}")


def _course(index=1):
    return Course.objects.filter(lecturer=_lecturer(index)).order_by("code").first()


def _session(course, lecturer=None, duration=1):
    return SessionData(
        course_code=course.code,
        lecturer_id=(lecturer or course.lecturer).pk,
        expected_students=course.expected_students,
        required_type=course.required_type,
        required_facilities=tuple(
            course.required_facilities.values_list("name", flat=True)
        ),
        duration_hours=duration,
    )


def _booking(course, target_date, start=17, lecturer=None, status=BookingStatus.PENDING,
             venue=None):
    booking = BookingRequest.objects.create(
        lecturer=lecturer or course.lecturer,
        course=course,
        date=target_date,
        start_hour=start,
        duration_hours=1,
        expected_students=course.expected_students,
        required_type=course.required_type,
        reason="Make-up class",
        status=status,
        venue=venue,
        decided_at=timezone.now() if status != BookingStatus.PENDING else None,
    )
    booking.required_facilities.set(course.required_facilities.all())
    return booking


def _free_venue(target_date, start=17):
    course = _course()
    options = booking_suggestions(target_date, start, _session(course), limit=1)
    assert options, "The demo data should leave at least one free venue at 17:00"
    return options[0].venue_id


@pytest.mark.django_db
def test_booking_validation_rejects_foreign_course_bad_dates_and_late_finish(shared):
    course = _course()
    lecturer = _lecturer()
    other = _lecturer(2)
    weekend = _next_weekend()
    past = timezone.localdate() - timedelta(days=2)
    common = dict(
        course=course,
        date=timezone.localdate(),
        start_hour=9,
        duration_hours=1,
        expected_students=course.expected_students,
        required_type=course.required_type,
        reason="Make-up class",
    )

    with pytest.raises(ValidationError) as error:
        BookingRequest(lecturer=other, **common).full_clean()
    assert "your own course" in str(error.value)

    with pytest.raises(ValidationError) as error:
        BookingRequest(lecturer=lecturer, **{**common, "date": past}).full_clean()
    assert "past" in str(error.value)

    with pytest.raises(ValidationError) as error:
        BookingRequest(lecturer=lecturer, **{**common, "date": weekend}).full_clean()
    assert "Monday to Friday" in str(error.value)

    with pytest.raises(ValidationError) as error:
        BookingRequest(
            lecturer=lecturer, **{**common, "start_hour": DAY_END - 1, "duration_hours": 4}
        ).full_clean()
    assert "18:00" in str(error.value)


@pytest.mark.django_db
def test_occupancy_combines_weekly_allocations_and_approved_bookings(shared):
    target = _next_weekday()
    day = weekday_key(target)
    weekly = next(item for item in active_allocations() if item.day == day)
    assert any(
        item.day == day
        and item.venue_id == weekly.venue_id
        and item.start == weekly.start
        for item in booking_occupancy(target)
    )

    course = _course()
    venue_id = _free_venue(target)
    booking = _booking(
        course, target, venue=Venue.objects.get(pk=venue_id), status=BookingStatus.APPROVED
    )
    assert any(
        item.venue_id == venue_id and item.start == 17
        for item in booking_occupancy(target)
    )

    # The same venue at the same time is rejected as already booked.
    violations = booking_violations(target, 17, booking.venue, session_for_booking(booking))
    assert any("already booked" in item for item in violations)


@pytest.mark.django_db
def test_approve_revalidates_and_fails_if_venue_taken_meanwhile(shared, admin_user):
    target = _next_weekday()
    course = _course()
    venue_id = _free_venue(target)
    venue = Venue.objects.get(pk=venue_id)
    booking = _booking(course, target, venue=None)

    # A different request reaches the same slot after the admin form was loaded.
    _booking(
        _course(2), target, status=BookingStatus.APPROVED, venue=venue
    )

    with pytest.raises(PlacementConflict) as error:
        approve_booking(booking, venue, admin_user)

    booking.refresh_from_db()
    assert booking.status == BookingStatus.PENDING
    assert booking.venue_id is None
    assert any("already booked" in item for item in error.value.violations)


@pytest.mark.django_db
def test_approve_and_reject_store_decision_audit_and_require_note(shared, admin_user):
    target = _next_weekday()
    course = _course()
    venue_id = _free_venue(target)
    venue = Venue.objects.get(pk=venue_id)

    approved = approve_booking(
        _booking(course, target), venue, admin_user, note="Projector checked"
    )
    assert approved.status == BookingStatus.APPROVED
    assert approved.venue_id == venue_id
    assert approved.decided_by_id == admin_user.pk
    assert approved.decided_at is not None
    assert approved.decision_note == "Projector checked"

    rejected = _booking(_course(2), target, start=16)
    with pytest.raises(ValueError, match="note is required"):
        reject_booking(rejected, admin_user, "   ")
    rejected = reject_booking(rejected, admin_user, "Lab needed for this class")
    assert rejected.status == BookingStatus.REJECTED
    assert rejected.decision_note == "Lab needed for this class"
    assert rejected.decided_by_id == admin_user.pk


@pytest.mark.django_db
def test_cancel_is_pending_and_owner_only(shared):
    target = _next_weekday()
    course = _course()
    booking = _booking(course, target)
    wrong_lecturer = _lecturer(2)

    with pytest.raises(ValueError, match="your own"):
        cancel_booking(booking, wrong_lecturer)
    cancelled = cancel_booking(booking, course.lecturer)
    assert cancelled.status == BookingStatus.CANCELLED
    with pytest.raises(ValueError, match="pending"):
        cancel_booking(booking, course.lecturer)


@pytest.mark.django_db
def test_conflicts_are_computed_on_the_fly_after_timetable_changes(shared):
    target = _next_weekday()
    course = _course()
    venue_id = _free_venue(target)
    venue = Venue.objects.get(pk=venue_id)
    booking = _booking(course, target, status=BookingStatus.APPROVED, venue=venue)

    assert booking_conflicts(booking) == []

    # Simulate a regeneration that places a weekly class into the booked slot.
    source = (
        Allocation.objects.filter(run__is_active=True)
        .exclude(venue_id=venue_id, day=weekday_key(target), start_time=17)
        .first()
    )
    Allocation.objects.filter(pk=source.pk).update(
        venue_id=venue_id, day=weekday_key(target), start_time=17, end_time=18
    )

    conflicts = booking_conflicts(booking)
    assert conflicts
    assert any("already booked" in item for item in conflicts)

    # A fresh engine ruling and the on-the-fly flag agree.
    assert check_placement(
        venue_data(venue),
        session_for_booking(booking),
        weekday_key(target),
        17,
        active_allocations(),
    ) == conflicts
