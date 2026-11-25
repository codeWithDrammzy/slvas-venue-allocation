import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_login_page_returns_200(client):
    response = client.get(reverse("login"))

    assert response.status_code == 200
    assert b"Sign in" in response.content


@pytest.mark.django_db
def test_anonymous_dashboard_redirects_to_login(client):
    response = client.get(reverse("dashboard"))

    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))
    assert "next=/" in response.url
