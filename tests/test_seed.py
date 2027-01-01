from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.db.models import Count, F, Sum

from accounts.models import User
from courses.models import Course, SessionRequest
from seed.management.commands.seed_demo_data import (
    HARD_A_CODE,
    HARD_B_CODE,
    HARD_CASE_CODES,
    LECTURER_PASSWORD,
    demand_summary,
)
from venues.models import Building, Facility, Venue


@pytest.fixture
def seeded(seeded_module, db):
    return seeded_module


def _counts():
    return (
        Building.objects.count(),
        Venue.objects.count(),
        User.objects.filter(role=User.Role.LECTURER).count(),
        Course.objects.count(),
        SessionRequest.objects.count(),
    )


def _has_suitable_venue(course, venues):
    required = set(course.required_facilities.values_list("name", flat=True))
    return any(
        venue.capacity >= course.expected_students
        and venue.venue_type == course.required_type
        and required.issubset(venue.facility_names)
        for venue in venues
    )


@pytest.mark.django_db
def test_command_runs_and_prints_summary(seeded):
    text = seeded.seed_output

    assert "Demand ratio" in text
    assert LECTURER_PASSWORD in text
    assert HARD_A_CODE in text and HARD_B_CODE in text
    assert _counts()[3] == 70


@pytest.mark.django_db
def test_running_twice_gives_identical_counts(seeded):
    first = _counts()

    call_command("seed_demo_data", stdout=StringIO())

    assert _counts() == first


@pytest.mark.django_db
def test_reset_recreates_cleanly_without_deleting_admin(seeded):
    admin = User.objects.create_superuser(
        username="officer", email="officer@example.edu", password="Pass123!"
    )
    expected = _counts()

    call_command("seed_demo_data", "--reset", stdout=StringIO())

    assert User.objects.filter(pk=admin.pk, role=User.Role.ADMIN).exists()
    assert _counts() == expected


@pytest.mark.django_db
def test_seed_lecturers_have_role_and_password(seeded):
    for number in range(1, 15):
        lecturer = User.objects.get(username=f"lecturer{number}")
        assert lecturer.role == User.Role.LECTURER
        assert lecturer.check_password(LECTURER_PASSWORD)


@pytest.mark.django_db
def test_all_courses_have_valid_fields(seeded):
    courses = Course.objects.select_related("lecturer", "session_request").prefetch_related(
        "required_facilities"
    )
    for course in courses:
        course.full_clean()
        assert course.expected_students >= 25
        assert course.lecturer.role == User.Role.LECTURER
        session = course.session_request
        session.full_clean()
        assert 1 <= session.sessions_per_week <= 3
        assert 1 <= session.duration_hours <= 3
        assert all(day in {"mon", "tue", "wed", "thu", "fri"} for day in session.preferred_days.split(",") if day)


@pytest.mark.django_db
def test_demand_ratio_is_calibrated(seeded):
    requested, available, ratio = demand_summary()

    assert available == 12 * 5 * 10
    assert 0.40 <= ratio <= 0.55, (requested, available, ratio)


@pytest.mark.django_db
def test_exactly_two_deliberate_hard_cases(seeded):
    hard = [
        course
        for course in Course.objects.all()
        if course.expected_students >= 480
        or (course.required_type == "lab" and course.expected_students > 80)
    ]
    assert {course.code for course in hard} == HARD_CASE_CODES

    auditorium_case = Course.objects.get(code=HARD_A_CODE)
    assert auditorium_case.expected_students == 480
    assert set(auditorium_case.required_facilities.values_list("name", flat=True)) == {
        "Projector",
        "PA System",
    }
    assert (
        auditorium_case.session_request.sessions_per_week,
        auditorium_case.session_request.duration_hours,
    ) == (3, 3)

    impossible_lab = Course.objects.get(code=HARD_B_CODE)
    assert impossible_lab.required_type == "lab"
    assert impossible_lab.expected_students == 150

    venues = [
        SimpleNamespace(
            capacity=venue.capacity,
            venue_type=venue.venue_type,
            facility_names=set(venue.facilities.values_list("name", flat=True)),
        )
        for venue in Venue.objects.filter(is_active=True).prefetch_related("facilities")
    ]
    infeasible = {
        course.code
        for course in Course.objects.all()
        if not _has_suitable_venue(course, venues)
    }
    assert infeasible == {HARD_B_CODE}


@pytest.mark.django_db
def test_lecturer_workload_is_within_limits(seeded):
    lecturers = User.objects.filter(role=User.Role.LECTURER).annotate(
        hours=Sum(
            F("courses__session_request__sessions_per_week")
            * F("courses__session_request__duration_hours")
        ),
        course_count=Count("courses"),
    )

    for lecturer in lecturers:
        assert 4 <= lecturer.course_count <= 6
        assert lecturer.hours <= 18


@pytest.mark.django_db
def test_reset_succeeds_after_booking_requests_exist_for_seeded_course(seeded):
    from datetime import timedelta

    from django.utils import timezone

    from allocation.models import BookingRequest, BookingStatus

    course = Course.objects.get(code="CSC101")
    lecturer = course.lecturer
    venue = Venue.objects.get(name="LT101")
    monday = timezone.localdate() + timedelta(days=(7 - timezone.localdate().weekday()) % 7)
    if monday.weekday() >= 5:
        monday += timedelta(days=7 - monday.weekday())

    pending = BookingRequest.objects.create(
        lecturer=lecturer,
        course=course,
        date=monday,
        start_hour=8,
        duration_hours=1,
        expected_students=course.expected_students,
        required_type=course.required_type,
        reason="Pending make-up class",
        status=BookingStatus.PENDING,
    )
    approved = BookingRequest.objects.create(
        lecturer=lecturer,
        course=course,
        date=monday + timedelta(days=1),
        start_hour=9,
        duration_hours=1,
        expected_students=course.expected_students,
        required_type=course.required_type,
        reason="Approved make-up class",
        status=BookingStatus.APPROVED,
        venue=venue,
    )

    call_command("seed_demo_data", "--reset", stdout=StringIO())

    assert not BookingRequest.objects.filter(pk__in=[pending.pk, approved.pk]).exists()
    assert _counts() == (6, 13, 14, 70, 70)


@pytest.mark.django_db
def test_reset_succeeds_after_timetable_generated_and_manual_edit(seeded):
    from allocation.models import Allocation, TimetableRun
    from allocation.services import apply_manual_edit, generate_timetable, placement_violations, session_for_allocation

    admin = User.objects.create_superuser(
        username="seedresetadmin", email="seedreset@example.edu", password="Pass123!"
    )
    run = generate_timetable(algorithm="smart", activate=True)

    edited = False
    for allocation in Allocation.objects.filter(run=run).select_related("venue", "session_request__course"):
        session = session_for_allocation(allocation)
        for venue in Venue.objects.filter(is_active=True).exclude(pk=allocation.venue_id):
            violations = placement_violations(venue, session, allocation.day, allocation.start_time, ignore=allocation)
            if not violations:
                apply_manual_edit(allocation, venue, allocation.day, allocation.start_time, admin)
                edited = True
                break
        if edited:
            break

    assert edited, "Expected at least one safe manual edit on seeded timetable"
    assert Allocation.objects.filter(run=run, is_manual=True).exists()

    call_command("seed_demo_data", "--reset", stdout=StringIO())

    assert TimetableRun.objects.count() == 0
    assert Allocation.objects.count() == 0
    assert _counts() == (6, 13, 14, 70, 70)


@pytest.mark.django_db
def test_running_seed_twice_with_reset_gives_identical_counts(seeded):
    expected = _counts()

    call_command("seed_demo_data", "--reset", stdout=StringIO())
    first = _counts()
    call_command("seed_demo_data", "--reset", stdout=StringIO())
    second = _counts()

    assert first == expected == second


@pytest.mark.django_db
def test_seed_creates_demo_admin_who_can_log_in(db, client):
    call_command("seed_demo_data", stdout=StringIO())

    admin = User.objects.get(username="admin")
    assert admin.role == User.Role.ADMIN
    assert admin.is_staff is True
    assert admin.is_superuser is True

    logged_in = client.login(username="admin", password="Admin123!")
    assert logged_in is True
    response = client.get("/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_seeding_twice_leaves_exactly_one_admin(db):
    call_command("seed_demo_data", stdout=StringIO())
    call_command("seed_demo_data", stdout=StringIO())

    assert User.objects.filter(username="admin").count() == 1
    admin = User.objects.get(username="admin")
    assert admin.role == User.Role.ADMIN


@pytest.mark.django_db
def test_reset_leaves_working_admin(seeded, client):
    call_command("seed_demo_data", "--reset", stdout=StringIO())

    admin = User.objects.get(username="admin")
    assert admin.role == User.Role.ADMIN
    assert admin.is_staff is True
    assert admin.is_superuser is True
    assert client.login(username="admin", password="Admin123!") is True


@pytest.mark.django_db
def test_create_superuser_sets_admin_role(db):
    user = User.objects.create_superuser(
        username="boss", email="boss@example.edu", password="Pass123!"
    )
    assert user.role == User.Role.ADMIN
    assert user.is_superuser is True
    assert user.is_staff is True
