"""Phase 7: custom 403/404/500 pages in the SLVAS design."""

import pytest
from django.test import Client, RequestFactory, override_settings

from config.error_views import server_error


def test_404_uses_custom_template_and_offers_a_way_back(client):
    response = client.get('/definitely-not-a-real-slvas-page/')

    assert response.status_code == 404
    body = response.content.decode('utf-8', 'ignore')
    assert '404 · Not found' in body
    assert 'We could not find that page' in body
    assert '<title>Page not found · SLVAS</title>' in body
    assert 'name="viewport"' in body
    assert 'favicon.svg' in body
    assert 'Back to dashboard' in body or 'Go to sign in' in body
    assert 'View student timetable' in body
    assert 'http://' not in body and 'https://' not in body


@pytest.mark.django_db
@override_settings(ROOT_URLCONF='tests.error_urls')
def test_403_uses_custom_template():
    response = Client().get('/denied/')

    assert response.status_code == 403
    body = response.content.decode('utf-8', 'ignore')
    assert '403 · Access denied' in body
    assert 'You do not have access to this page' in body
    assert 'Go to sign in' in body
    assert 'View student timetable' in body


def test_500_handler_renders_custom_template():
    response = server_error(RequestFactory().get('/'))

    assert response.status_code == 500
    body = response.content.decode('utf-8', 'ignore')
    assert '500 · Server error' in body
    assert 'Something went wrong on our side' in body
    assert 'Go to sign in' in body
