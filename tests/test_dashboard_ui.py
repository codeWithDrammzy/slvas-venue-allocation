"""Phase 6: dashboard screens, live KPIs and empty states."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from allocation.models import BookingRequest, BookingStatus, TimetableRun
from allocation.services import active_allocations
from courses.models import Course
from dashboard import services as dashboard_services


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


@pytest.mark.django_db
def test_admin_dashboard_shows_live_kpis_charts_and_json_data(officer_client, shared):
    snapshot = dashboard_services.active_snapshot()

    response = officer_client.get(reverse("dashboard"))
    body = response.content

    assert response.status_code == 200
    assert response.context["metrics"]["clash_count"] == snapshot["metrics"]["clash_count"]
    assert f"{snapshot['metrics']['seat_utilisation']:.2f}%".encode() in body
    assert b"dashboard-chart-data" in body
    assert b"/static/vendor/chart.umd.min.js" in body
    assert b"Room-hour utilisation by venue" in body
    assert b"Peak hours" in body
    assert b"Seat-fit distribution" in body
    assert b"Most and least used venues" in body


@pytest.mark.django_db
def test_clash_kpi_is_red_when_find_clashes_reports_one(officer_client, shared, monkeypatch):
    monkeypatch.setattr(
        dashboard_services, "find_clashes", lambda placements: [{"type": "venue"}]
    )

    response = officer_client.get(reverse("dashboard"))

    assert response.context["kpis"][0]["value"] == "1"
    assert response.context["kpis"][0]["tone"] == "danger"
    assert b"border-danger" in response.content
    assert b"text-danger" in response.content


@pytest.mark.django_db
def test_admin_dashboard_empty_state_offers_generation(officer_client, shared):
    TimetableRun.objects.all().delete()

    response = officer_client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert response.context["active_run"] is None
    assert b"No timetable generated yet" in response.content
    assert b"Generate Timetable" in response.content


def _booking(lecturer, course, status):
    return BookingRequest.objects.create(
        lecturer=lecturer,
        course=course,
        date=timezone.localdate() + timedelta(days=1),
        start_hour=17,
        duration_hours=1,
        expected_students=course.expected_students,
        required_type=course.required_type,
        reason="Extra class",
        status=status,
        decided_at=timezone.now() if status != BookingStatus.PENDING else None,
    )


@pytest.mark.django_db
def test_lecturer_dashboard_is_separate_and_shows_only_own_data(client, shared):
    lecturer = User.objects.get(username="lecturer1")
    other = User.objects.get(username="lecturer2")
    other_course = Course.objects.filter(lecturer=other).order_by("code").first()
    own_course = Course.objects.filter(lecturer=lecturer).order_by("code").first()
    _booking(lecturer, own_course, BookingStatus.PENDING)
    _booking(lecturer, own_course, BookingStatus.APPROVED)
    _booking(other, other_course, BookingStatus.PENDING)
    client.force_login(lecturer)

    response = client.get(reverse("dashboard"))
    summary = response.context["summary"]
    expected_sessions = sum(
        item.session.lecturer_id == lecturer.pk for item in active_allocations()
    )

    assert response.status_code == 200
    assert response.templates[0].name == "dashboard/lecturer.html"
    assert summary["sessions_per_week"] == expected_sessions
    assert summary["pending_bookings"] == 1
    assert summary["approved_bookings"] == 1
    assert other_course.code.encode() not in response.content
    assert b"dashboard-chart-data" not in response.content
    assert b"chart.js@4" not in response.content
    assert b"Comparison" not in response.content
    assert b"View my timetable" in response.content
