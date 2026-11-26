"""Phase 7: public, read-only student timetable."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from allocation.models import BookingRequest, BookingStatus, TimetableRun
from courses.models import Course
from venues.models import Venue

FORBIDDEN_TERMS = (
    "lecturer",
    "expected",
    "score",
    "why this venue",
    "manual",
    "unallocated",
    "explanation",
    "decision note",
    "reason",
    "capacity",
    "edited by",
    "booking",
    "pending",
    "approved",
    "clash",
    "utilisation",
)


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _urls(course_id, venue_id, monday):
    base = reverse("public_timetable")
    week = monday.isoformat()
    return [
        base,
        f"{base}?view=course",
        f"{base}?view=venue",
        f"{base}?view=course&course={course_id}&week={week}",
        f"{base}?view=venue&venue={venue_id}&week={week}",
        f"{base}?view=course&q=CSC&week={week}",
    ]


@pytest.mark.django_db
def test_public_page_is_anonymous_read_only_and_has_print_control(shared):
    client = Client()
    course = Course.objects.order_by("code").first()
    venue = Venue.objects.order_by("name").first()

    response = client.get(reverse("public_timetable"))

    assert response.status_code == 200
    assert b"Staff sign in" in response.content
    assert b"Print / Save as PDF" in response.content
    assert b"sidebar" not in response.content.lower()
    assert course.code.encode() in response.content
    assert venue.name.encode() in response.content or b"By Venue" in response.content


@pytest.mark.django_db
def test_public_only_supports_get(client, shared):
    url = reverse("public_timetable")

    assert client.post(url).status_code == 405
    assert client.put(url).status_code == 405
    assert client.delete(url).status_code == 405


@pytest.mark.django_db
def test_public_html_never_contains_staff_only_fields(shared):
    client = Client()
    course = Course.objects.order_by("code").first()
    venue = Venue.objects.order_by("name").first()
    monday = timezone.localdate() - timedelta(days=timezone.localdate().weekday())

    for url in _urls(course.pk, venue.pk, monday):
        response = client.get(url)
        body = response.content.decode("utf-8", "ignore").lower()
        assert response.status_code == 200, url
        for term in FORBIDDEN_TERMS:
            assert term not in body, (url, term)


@pytest.mark.django_db
def test_public_empty_state_when_no_active_run(shared):
    TimetableRun.objects.all().delete()

    response = Client().get(reverse("public_timetable"))

    assert response.status_code == 200
    assert b"Timetable not published yet" in response.content


@pytest.mark.django_db
def test_approved_extra_class_appears_without_staff_details(shared):
    client = Client()
    course = Course.objects.order_by("code").first()
    venue = Venue.objects.filter(is_active=True).order_by("name").first()
    monday = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
    lecturer = course.lecturer
    lecturer.first_name = "SecretPublicLecturer"
    lecturer.last_name = "SecretSurname"
    lecturer.save(update_fields=["first_name", "last_name"])

    BookingRequest.objects.create(
        lecturer=lecturer,
        course=course,
        date=monday,
        start_hour=12,
        duration_hours=1,
        expected_students=999999,
        required_type=course.required_type,
        reason="SecretBookingReason",
        status=BookingStatus.APPROVED,
        venue=venue,
        decided_by=User.objects.filter(role=User.Role.ADMIN).first(),
        decided_at=timezone.now(),
        decision_note="SecretDecisionNote",
    )

    response = client.get(
        reverse("public_timetable"),
        {"view": "course", "course": course.pk, "week": monday.isoformat()},
    )
    body = response.content.decode("utf-8", "ignore")

    assert response.status_code == 200
    assert course.code in body
    assert course.title in body
    assert monday.strftime("%d %b %Y") in body
    for token in (
        "SecretPublicLecturer",
        "SecretSurname",
        "SecretBookingReason",
        "SecretDecisionNote",
        "999999",
    ):
        assert token not in body
