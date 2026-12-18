"""Phase 5: booking services, availability, decisions and conflict flags."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import User
from allocation.engine import DAYS, DAY_END, DAY_START, SessionData, check_placement
from allocation.models import Allocation, BookingRequest, BookingStatus
from allocation.services import (
    PlacementConflict,
    active_allocations,
    approve_booking,
    booking_conflicts,
    booking_occupancy,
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


def _find_free_slot(course, target_date, duration=1):
    """Return the first (start, venue) genuinely free for this course on this date."""
    session = SessionData(
        course_code=course.code,
        lecturer_id=course.lecturer_id,
        expected_students=course.expected_students,
        required_type=course.required_type,
        required_facilities=tuple(
            sorted(course.required_facilities.values_list("name", flat=True))
        ),
        duration_hours=duration,
    )
    day = weekday_key(target_date)
    occupancy = booking_occupancy(target_date)
    venues = Venue.objects.filter(is_active=True).select_related("building").order_by("pk")

    for start in range(DAY_START, DAY_END - duration + 1):
        for venue in venues:
            if not check_placement(venue_data(venue), session, day, start, occupancy):
                return start, venue
    return None


def _free_booking(course, minimum_offset=1, duration=1):
    """Pick a future weekday with a slot free of weekly classes and bookings."""
    value = timezone.localdate() + timedelta(days=minimum_offset)
    for _ in range(14):
        if value.weekday() < len(DAYS):
            slot = _find_free_slot(course, value, duration)
            if slot is not None:
                start, venue = slot
                return value, start, venue
        value += timedelta(days=1)
    pytest.fail(f"No free valid slot for {course.code} in the next two weeks.")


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
    course = _course()
    target, start, venue = _free_booking(course)
    day = weekday_key(target)
    weekly = next(item for item in active_allocations() if item.day == day)
    assert any(
        item.day == day
        and item.venue_id == weekly.venue_id
        and item.start == weekly.start
        for item in booking_occupancy(target)
    )

    booking = _booking(
        course, target, start=start, venue=venue, status=BookingStatus.APPROVED
    )
    assert any(
        item.venue_id == venue.pk and item.start == start
        for item in booking_occupancy(target)
    )

    # The same venue at the same time is rejected as already booked.
    violations = booking_violations(
        target, start, booking.venue, session_for_booking(booking)
    )
    assert any("already booked" in item for item in violations)


@pytest.mark.django_db
def test_approve_revalidates_and_fails_if_venue_taken_meanwhile(shared, admin_user):
    course = _course()
    target, start, venue = _free_booking(course)
    booking = _booking(course, target, start=start, venue=None)

    # A different request reaches the same slot after the admin form was loaded.
    _booking(_course(2), target, start=start, status=BookingStatus.APPROVED, venue=venue)

    with pytest.raises(PlacementConflict) as error:
        approve_booking(booking, venue, admin_user)

    booking.refresh_from_db()
    assert booking.status == BookingStatus.PENDING
    assert booking.venue_id is None
    assert any("already booked" in item for item in error.value.violations)


@pytest.mark.django_db
def test_approve_and_reject_store_decision_audit_and_require_note(shared, admin_user):
    course = _course()
    target, start, venue = _free_booking(course)

    approved = approve_booking(
        _booking(course, target, start=start), venue, admin_user, note="Projector checked"
    )
    assert approved.status == BookingStatus.APPROVED
    assert approved.venue_id == venue.pk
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
    course = _course()
    target, start, venue = _free_booking(course)
    booking = _booking(
        course, target, start=start, status=BookingStatus.APPROVED, venue=venue
    )

    assert booking_conflicts(booking) == []

    # Simulate a regeneration that places a weekly class into the booked slot.
    source = (
        Allocation.objects.filter(run__is_active=True)
        .exclude(venue_id=venue.pk, day=weekday_key(target), start_time=start)
        .first()
    )
    Allocation.objects.filter(pk=source.pk).update(
        venue_id=venue.pk,
        day=weekday_key(target),
        start_time=start,
        end_time=start + 1,
    )

    conflicts = booking_conflicts(booking)
    assert conflicts
    assert any("already booked" in item for item in conflicts)

    # A fresh engine ruling and the on-the-fly flag agree.
    assert check_placement(
        venue_data(venue),
        session_for_booking(booking),
        weekday_key(target),
        start,
        active_allocations(),
    ) == conflicts
