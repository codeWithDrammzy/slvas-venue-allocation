from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.db import transaction
from django.test import override_settings

from accounts.models import User
from allocation.services import generate_timetable
from courses.models import Course, SessionRequest
from venues.models import Building, Facility, Venue


@pytest.fixture(scope="session")
def seeded_module(django_db_setup, django_db_blocker):
    """Seed the test DB once per session; function rollback isolates each test."""
    # MD5 hashing is test-only: 14 PBKDF2 password hashes dominate seed time.
    with django_db_blocker.unblock(), override_settings(
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
    ):
        with transaction.atomic():
            output = StringIO()
            call_command("seed_demo_data", stdout=output, verbosity=0)
            yield SimpleNamespace(seed_output=output.getvalue())
            # Roll back the session-level seed after the final test.
            transaction.set_rollback(True)


@pytest.fixture(scope="session")
def generated_runs(seeded_module, django_db_blocker):
    """One smart (active) and one archived run shared by all integration tests."""
    with django_db_blocker.unblock():
        smart_run = generate_timetable(algorithm="smart", activate=True)
        archived = generate_timetable(algorithm="first_fit", activate=False)
        return SimpleNamespace(smart_id=smart_run.pk, archived_id=archived.pk)


@pytest.fixture
def shared(generated_runs, db):
    """Alias used by UI tests that need one smart and one first-fit run."""
    return generated_runs


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        username="officer",
        email="officer@example.edu",
        password="Pass123!",
    )


@pytest.fixture
def lecturer(db):
    return User.objects.create_user(
        username="lecturer_one", password="Pass123!", role=User.Role.LECTURER
    )


@pytest.fixture
def other_lecturer(db):
    return User.objects.create_user(
        username="lecturer_two", password="Pass123!", role=User.Role.LECTURER
    )


@pytest.fixture
def officer_client(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.fixture
def building(db):
    return Building.objects.create(name="Test Block")


@pytest.fixture
def facility(db):
    return Facility.objects.create(name="Test Projector")


@pytest.fixture
def venue(db, building, facility):
    venue = Venue.objects.create(
        name="Test LT1",
        building=building,
        capacity=300,
        venue_type="lecture_hall",
    )
    venue.facilities.add(facility)
    return venue


@pytest.fixture
def course(db, lecturer):
    course = Course.objects.create(
        code="TEST101",
        title="Introduction to Computing",
        lecturer=lecturer,
        expected_students=120,
        required_type="lecture_hall",
    )
    SessionRequest.objects.create(
        course=course,
        duration_hours=2,
        sessions_per_week=2,
        preferred_days="mon,wed",
    )
    return course


@pytest.fixture
def other_course(db, other_lecturer):
    return Course.objects.create(
        code="TEST201",
        title="Calculus",
        lecturer=other_lecturer,
        expected_students=80,
        required_type="seminar_room",
    )
