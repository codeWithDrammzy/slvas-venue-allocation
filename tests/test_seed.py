from io import StringIO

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
def seeded(db):
    call_command("seed_demo_data", stdout=StringIO())


def _counts():
    return (
        Building.objects.count(),
        Venue.objects.count(),
        User.objects.filter(role=User.Role.LECTURER).count(),
        Course.objects.count(),
        SessionRequest.objects.count(),
    )


def _has_suitable_venue(course):
    required = set(course.required_facilities.values_list("name", flat=True))
    candidates = Venue.objects.filter(
        is_active=True,
        capacity__gte=course.expected_students,
        venue_type=course.required_type,
    )
    return any(
        required.issubset(set(venue.facilities.values_list("name", flat=True)))
        for venue in candidates
    )


@pytest.mark.django_db
def test_command_runs_and_prints_summary():
    output = StringIO()

    call_command("seed_demo_data", stdout=output)

    text = output.getvalue()
    assert "Demand ratio" in text
    assert LECTURER_PASSWORD in text
    assert HARD_A_CODE in text and HARD_B_CODE in text
    assert _counts()[3] == 70


@pytest.mark.django_db
def test_running_twice_gives_identical_counts():
    call_command("seed_demo_data", stdout=StringIO())
    first = _counts()

    call_command("seed_demo_data", stdout=StringIO())

    assert _counts() == first


@pytest.mark.django_db
def test_reset_recreates_cleanly_without_deleting_admin():
    admin = User.objects.create_superuser(
        username="officer", email="officer@example.edu", password="Pass123!"
    )
    call_command("seed_demo_data", stdout=StringIO())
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
    for course in Course.objects.all():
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

    infeasible = {
        course.code for course in Course.objects.all() if not _has_suitable_venue(course)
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
