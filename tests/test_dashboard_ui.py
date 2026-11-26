"""Phase 6: dashboard screens, live KPIs and empty states."""

import pytest
from django.urls import reverse

from allocation.models import TimetableRun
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
    assert b"chart.js@4" in body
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
