"""Phase 5: booking screens, approval queue, permissions and grid integration."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from allocation.engine import DAYS, DAY_END, DAY_START, SessionData, check_placement
from allocation.models import Allocation, BookingRequest, BookingStatus
from allocation.services import booking_occupancy, venue_data, weekday_key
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


def _form_data(course, target_date, start=17, reason="Make-up class"):
    return {
        "course": course.pk,
        "date": target_date.isoformat(),
        "start_hour": start,
        "duration_hours": 1,
        "expected_students": course.expected_students,
        "required_type": course.required_type,
        "reason": reason,
    }


def _booking(course, target_date, start=17, status=BookingStatus.PENDING, venue=None):
    booking = BookingRequest.objects.create(
        lecturer=course.lecturer,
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
def test_lecturer_can_request_own_course_and_sees_validation_errors(client, shared):
    lecturer = _lecturer()
    client.force_login(lecturer)
    own = _course()
    other = _course(2)
    target = _next_weekday()

    wrong = client.post(reverse("bookings:new"), _form_data(other, target))
    good = client.post(
        reverse("bookings:new"), _form_data(own, target, reason="Extra revision class")
    )

    assert wrong.status_code == 200
    assert BookingRequest.objects.filter(lecturer=lecturer, course=other).count() == 0
    assert good.status_code == 302
    created = BookingRequest.objects.get(lecturer=lecturer, course=own)
    assert created.status == BookingStatus.PENDING
    assert created.reason == "Extra revision class"
    assert BookingRequest.objects.filter(course=other).count() == 0


@pytest.mark.django_db
def test_weekend_and_past_requests_are_rejected(client, shared):
    client.force_login(_lecturer())
    own = _course()

    weekend = client.post(reverse("bookings:new"), _form_data(own, _next_weekend()))
    past = client.post(
        reverse("bookings:new"), _form_data(own, timezone.localdate() - timedelta(days=2))
    )

    assert weekend.status_code == 200
    assert b"Monday to Friday" in weekend.content
    assert past.status_code == 200
    assert b"past" in past.content
    assert BookingRequest.objects.filter(course=own).count() == 0


@pytest.mark.django_db
def test_live_suggestions_are_role_filtered_and_show_free_venues(client, shared):
    client.force_login(_lecturer())
    own = _course()
    other = _course(2)
    target = _next_weekday()

    response = client.get(reverse("bookings:suggestions"), _form_data(own, target))
    forbidden = client.get(
        reverse("bookings:suggestions"), _form_data(other, target)
    )

    assert response.status_code == 200
    assert response.context["suggestions"]
    assert b"Suitable venues free" in response.content
    assert forbidden.context["error"] == "Choose one of your courses first."


@pytest.mark.django_db
def test_admin_queue_approves_rejects_and_shows_pending_badge(officer_client, shared):
    course = _course()
    target, start, venue = _free_booking(course)
    pending = _booking(course, target, start=start)

    queue = officer_client.get(reverse("bookings:queue"))
    approved = officer_client.post(
        reverse("bookings:approve", args=[pending.pk]),
        {"venue": venue.pk, "note": "Checked with lecturer"},
    )
    pending.refresh_from_db()

    assert queue.status_code == 200
    assert b"pending requests" in queue.content
    assert approved.status_code == 302
    assert pending.status == BookingStatus.APPROVED
    assert pending.venue_id == venue.pk

    second = _booking(_course(2), target, start=16)
    no_note = officer_client.post(reverse("bookings:reject", args=[second.pk]), {"note": " "})
    second.refresh_from_db()
    assert no_note.status_code == 302
    assert second.status == BookingStatus.PENDING

    with_note = officer_client.post(
        reverse("bookings:reject", args=[second.pk]), {"note": "Hall is reserved"}
    )
    second.refresh_from_db()
    assert with_note.status_code == 302
    assert second.status == BookingStatus.REJECTED
    assert second.decision_note == "Hall is reserved"


@pytest.mark.django_db
def test_approval_revalidates_a_slot_taken_since_the_form_was_loaded(
    officer_client, shared
):
    target = _next_weekday()
    day = weekday_key(target)
    occupied = next(
        item
        for item in Allocation.objects.filter(run__is_active=True, day=day)
        .select_related("venue", "session_request__course")
        if item.end_time <= 18
    )
    booking = _booking(_course(), target, start=occupied.start_time)

    response = officer_client.post(
        reverse("bookings:approve", args=[booking.pk]), {"venue": occupied.venue_id}
    )
    booking.refresh_from_db()

    assert response.status_code == 302
    assert booking.status == BookingStatus.PENDING
    assert booking.venue_id is None


@pytest.mark.django_db
def test_lecturers_only_see_and_cancel_their_own_requests(client, shared):
    mine = _booking(_course(), _next_weekday())
    theirs = _booking(_course(2), _next_weekday())
    client.force_login(_lecturer())

    listing = client.get(reverse("bookings:list"))
    cancel_mine = client.post(reverse("bookings:cancel", args=[mine.pk]))
    cancel_theirs = client.post(reverse("bookings:cancel", args=[theirs.pk]))
    cancel_again = client.post(reverse("bookings:cancel", args=[mine.pk]))
    mine.refresh_from_db()
    theirs.refresh_from_db()

    assert listing.status_code == 200
    assert mine.course.code.encode() in listing.content
    assert theirs.course.code.encode() not in listing.content
    assert cancel_mine.status_code == 302
    assert cancel_theirs.status_code == 404
    assert cancel_again.status_code == 302
    assert mine.status == BookingStatus.CANCELLED
    assert theirs.status == BookingStatus.PENDING


@pytest.mark.django_db
def test_admin_and_lecturer_booking_screens_are_role_protected(
    client, admin_user, shared
):
    lecturer = _lecturer()
    admin = Client()
    admin.force_login(admin_user)
    client.force_login(lecturer)

    assert client.get(reverse("bookings:queue")).status_code == 403
    assert admin.get(reverse("bookings:list")).status_code == 403
    assert client.post(
        reverse("bookings:approve", args=[1]), {"venue": 1}
    ).status_code == 403

    client.logout()
    response = client.get(reverse("bookings:list"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.django_db
def test_approved_booking_shows_in_all_views_only_for_its_week(officer_client, shared):
    course = _course()
    target, start, venue = _free_booking(course)
    booking = _booking(
        course, target, start=start, status=BookingStatus.APPROVED, venue=venue
    )
    week = target - timedelta(days=target.weekday())
    next_week = week + timedelta(days=7)

    urls = [
        reverse("timetable:home"),
        reverse("timetable:home"),
        reverse("timetable:home"),
    ]
    params = [
        {"week": week.isoformat(), "view": "venue", "venue": venue.pk},
        {"week": week.isoformat(), "view": "lecturer", "lecturer": course.lecturer_id},
        {"week": week.isoformat(), "view": "course", "course": course.pk},
    ]
    for url, query in zip(urls, params):
        response = officer_client.get(url, query)
        booking_blocks = [item for item in response.context["blocks"] if item["is_booking"]]
        assert response.status_code == 200
        assert any(item["id"] == booking.pk for item in booking_blocks)
        assert b'data-booking="true"' in response.content
        assert b"Extra class" in response.content

    later = officer_client.get(
        reverse("timetable:home"),
        {"week": next_week.isoformat(), "view": "venue", "venue": venue.pk},
    )
    assert not [item for item in later.context["blocks"] if item["is_booking"]]
    assert b'data-booking="true"' not in later.content


@pytest.mark.django_db
def test_conflict_badge_appears_on_grid_and_queue_after_timetable_change(
    officer_client, shared
):
    course = _course()
    target, start, venue = _free_booking(course)
    booking = _booking(
        course, target, start=start, status=BookingStatus.APPROVED, venue=venue
    )
    week = target - timedelta(days=target.weekday())

    clean = officer_client.get(
        reverse("timetable:home"),
        {"week": week.isoformat(), "view": "venue", "venue": venue.pk},
    )
    assert all(not item["conflicts"] for item in clean.context["blocks"])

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

    grid = officer_client.get(
        reverse("timetable:home"),
        {"week": week.isoformat(), "view": "venue", "venue": venue.pk},
    )
    queue = officer_client.get(reverse("bookings:queue"))
    flagged = [item for item in grid.context["blocks"] if item["id"] == booking.pk]

    assert flagged and flagged[0]["conflicts"]
    assert b"Conflicts with timetable" in grid.content
    assert b"Conflicts with timetable" in queue.content
