"""Phase 7: environment-based settings, CSRF and password change."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client, override_settings
from django.urls import reverse

from accounts.models import User

ROOT = Path(__file__).resolve().parents[1]
ENV_KEYS = ('DJANGO_DEBUG', 'DJANGO_SECRET_KEY', 'DJANGO_ALLOWED_HOSTS')
SCRIPT = (
    'from config import settings; '
    'print(settings.DEBUG); print(settings.SECRET_KEY); '
    'print(",".join(settings.ALLOWED_HOSTS)); '
    'print(settings.SESSION_COOKIE_HTTPONLY, settings.CSRF_COOKIE_HTTPONLY)'
)


def _load_settings(env_overrides):
    env = os.environ.copy()
    for key in ENV_KEYS:
        env.pop(key, None)
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, '-c', SCRIPT],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_settings_have_safe_offline_defaults():
    result = _load_settings({})

    assert result.returncode == 0, result.stderr
    debug, key, hosts, cookies = result.stdout.strip().splitlines()
    assert debug == 'True'
    assert key.startswith('django-insecure-')
    assert 'localhost' in hosts.split(',')
    assert '127.0.0.1' in hosts.split(',')
    assert cookies == 'True True'


def test_settings_read_environment_overrides():
    secret = 'phase7-env-test-secret-9f1c7b2a4e6d8f0b3c5a7d9e1f2g4h6j8k0m'
    result = _load_settings({
        'DJANGO_DEBUG': '0',
        'DJANGO_SECRET_KEY': secret,
        'DJANGO_ALLOWED_HOSTS': 'example.org, testserver',
    })

    assert result.returncode == 0, result.stderr
    debug, key, hosts, _ = result.stdout.strip().splitlines()
    assert debug == 'False'
    assert key == secret
    assert hosts == 'example.org,testserver'


def test_production_settings_require_a_real_secret_key():
    result = _load_settings({'DJANGO_DEBUG': 'False'})

    assert result.returncode != 0
    assert 'DJANGO_SECRET_KEY must be set' in result.stderr


def test_csrf_middleware_and_cookie_settings_are_active():
    assert 'django.middleware.csrf.CsrfViewMiddleware' in settings.MIDDLEWARE
    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.CSRF_COOKIE_HTTPONLY is True
    assert settings.X_FRAME_OPTIONS == 'DENY'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@pytest.mark.django_db
def test_post_endpoints_reject_requests_without_csrf_token():
    admin = User.objects.create_superuser('csrfadmin', 'admin@example.org', 'Admin123!')
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin)

    assert client.post(reverse('venues:create'), {'name': 'No CSRF'}).status_code == 403
    assert client.post(reverse('timetable:generate'), {}).status_code == 403

    anonymous = Client(enforce_csrf_checks=True)
    assert anonymous.post(reverse('login'), {'username': 'x', 'password': 'y'}).status_code == 403


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@pytest.mark.django_db
def test_password_change_flow_requires_login_and_updates_password():
    user = User.objects.create_user('pwchange', 'pw@example.org', 'OldPass123!', role='admin')
    client = Client()

    assert client.get(reverse('password_change')).status_code == 302

    client.force_login(user)
    response = client.get(reverse('password_change'))
    assert response.status_code == 200
    assert b'name="csrfmiddlewaretoken"' in response.content
    assert b'name="old_password"' in response.content

    response = client.post(reverse('password_change'), {
        'old_password': 'OldPass123!',
        'new_password1': 'NewPass123!xyz',
        'new_password2': 'NewPass123!xyz',
    })
    assert response.status_code == 302
    assert response.url == reverse('password_change_done')
    user.refresh_from_db()
    assert user.check_password('NewPass123!xyz')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@pytest.mark.django_db
def test_password_change_done_page_is_available_to_staff():
    user = User.objects.create_user('pwdone', 'done@example.org', 'OldPass123!', role='lecturer')
    client = Client()
    client.force_login(user)

    response = client.get(reverse('password_change_done'))

    assert response.status_code == 200
    assert b'Your password has been changed' in response.content
