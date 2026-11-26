"""Phase 6: admin-only comparison panel and CSV."""

import csv
from io import StringIO

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


@pytest.mark.django_db
def test_admin_dashboard_offers_comparison_controls(officer_client, shared):
    response = officer_client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert b"Compare algorithms" in response.content
    assert b"Run comparison" in response.content
    assert b"Download comparison CSV" in response.content


@pytest.mark.django_db
def test_comparison_partial_renders_rows_notes_and_chart_data(officer_client, shared):
    response = officer_client.get(reverse("comparison"))

    assert response.status_code == 200
    assert len(response.context["comparison_rows"]) == 7
    assert b"Smart vs First-Fit" in response.content
    assert b"What it means" in response.content
    assert b"waste-chart-data" in response.content
    assert b"Wasted seats: Smart vs First-Fit" in response.content


@pytest.mark.django_db
def test_comparison_csv_contains_the_same_seven_metrics(officer_client, shared):
    response = officer_client.get(reverse("comparison_csv"))
    rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))

    assert response.status_code == 200
    assert 'filename="algorithm-comparison-' in response["Content-Disposition"]
    assert rows[0] == ["Metric", "Smart", "First-Fit", "Delta", "Note"]
    assert len(rows) == 8
    assert any(row[0] == "Wasted seats" for row in rows)


@pytest.mark.django_db
def test_comparison_endpoints_are_admin_only(client, shared):
    client.force_login(User.objects.get(username="lecturer1"))

    assert client.get(reverse("comparison")).status_code == 403
    assert client.get(reverse("comparison_csv")).status_code == 403

    client.logout()
    login_url = reverse("login")
    assert client.get(reverse("comparison")).url.startswith(login_url)
    assert client.get(reverse("comparison_csv")).url.startswith(login_url)
