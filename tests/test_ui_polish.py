"""Phase 7: offline assets, accessible markup and UI states."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

from allocation.models import TimetableRun

ROOT = Path(__file__).resolve().parents[1]


class IdCollector(HTMLParser):
    """Collect element ids and control/label relationships from rendered HTML."""

    def __init__(self):
        super().__init__()
        self.ids = []
        self.control_ids = set()
        self.label_for = set()
        self.icon_buttons = 0
        self.labelled_buttons = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag in {'input', 'select', 'textarea'} and attrs.get('type') != 'hidden':
            if 'id' in attrs:
                self.control_ids.add(attrs['id'])
        if tag == 'label' and attrs.get('for'):
            self.label_for.add(attrs['for'])
        if tag == 'button' and 'data-detail-open' in attrs:
            self.icon_buttons += 1
            if attrs.get('aria-label'):
                self.labelled_buttons += 1


def _parse(body):
    parser = IdCollector()
    parser.feed(body)
    return parser


def _shared_checks(body):
    assert '<meta name="viewport"' in body
    assert 'favicon.svg' in body
    assert 'css/slv.css' in body
    assert 'vendor/fonts/public-sans.css' in body
    assert 'Public Sans' in body
    assert 'vendor/fonts/inter.css' not in body
    assert "'Inter'" not in body
    assert 'http://' not in body and 'https://' not in body
    parsed = _parse(body)
    assert len(parsed.ids) == len(set(parsed.ids)), 'duplicate element ids'
    assert parsed.control_ids <= parsed.label_for, 'control without a label'
    return parsed


def test_login_page_has_accessible_markup_and_no_external_assets(client):
    response = client.get(reverse('login'))

    assert response.status_code == 200
    _shared_checks(response.content.decode('utf-8', 'ignore'))


@pytest.mark.django_db
def test_public_page_is_print_ready_and_accessible(shared):
    response = Client().get(reverse('public_timetable'))
    body = response.content.decode('utf-8', 'ignore')

    _shared_checks(body)
    assert 'Print / Save as PDF' in body
    assert 'size: A4 landscape' in (ROOT / 'static/css/slv.css').read_text(encoding='utf-8')


@pytest.mark.django_db
def test_staff_timetable_has_unique_ids_and_labelled_grid_blocks(officer_client, shared):
    response = officer_client.get(reverse('timetable:home'))
    body = response.content.decode('utf-8', 'ignore')

    parsed = _shared_checks(body)
    assert parsed.icon_buttons > 0
    assert parsed.icon_buttons == parsed.labelled_buttons


@pytest.mark.django_db
def test_empty_timetable_state_has_one_generate_control(officer_client, shared):
    TimetableRun.objects.all().delete()

    response = officer_client.get(reverse('timetable:home'))
    body = response.content.decode('utf-8', 'ignore')

    assert response.status_code == 200
    assert 'No timetable generated yet' in body
    assert body.count('id="generate-modal"') == 1


@pytest.mark.django_db
def test_dashboard_has_unique_ids_and_empty_state_support(officer_client):
    response = officer_client.get(reverse('dashboard'))
    body = response.content.decode('utf-8', 'ignore')

    assert response.status_code == 200
    _shared_checks(body)
    assert 'No timetable generated yet' in body or 'Key metrics' in body


def test_small_text_uses_accessible_contrast_colours():
    templates = (ROOT / 'templates').rglob('*.html')
    combined = '\n'.join(path.read_text(encoding='utf-8') for path in templates)

    assert 'text-accent' not in combined
    assert 'text-success' not in combined
    assert 'text-teal-700' in combined
    assert 'text-green-700' in combined


def test_public_sans_font_files_are_local_and_complete():
    font_dir = ROOT / 'static/vendor/fonts'
    css = (font_dir / 'public-sans.css').read_text(encoding='utf-8')

    assert 'http://' not in css and 'https://' not in css
    for weight in (400, 500, 600, 700):
        filename = f'public-sans-{weight}.woff2'
        assert (font_dir / filename).stat().st_size > 0
        assert filename in css
        assert f'font-weight: {weight}' in css


def test_templates_and_css_have_no_inter_references():
    sources = list((ROOT / 'templates').rglob('*.html'))
    sources += list((ROOT / 'static/css').rglob('*.css'))
    sources += list((ROOT / 'static/vendor/fonts').rglob('*.css'))
    combined = '\n'.join(path.read_text(encoding='utf-8') for path in sources)

    assert "'Inter'" not in combined
    assert 'vendor/fonts/inter.css' not in combined
    assert not list((ROOT / 'static/vendor/fonts').glob('inter-*'))


def test_error_pages_use_public_sans(client):
    response = client.get('/definitely-not-a-real-slvas-page/')
    body = response.content.decode('utf-8', 'ignore')

    assert response.status_code == 404
    assert 'vendor/fonts/public-sans.css' in body
    assert 'Public Sans' in body
    assert 'vendor/fonts/inter.css' not in body
    assert "'Inter'" not in body
    assert 'bg-primary-dark' in body


@pytest.mark.django_db
def test_password_change_page_uses_new_design(officer_client):
    response = officer_client.get(reverse('password_change'))
    body = response.content.decode('utf-8', 'ignore')

    assert response.status_code == 200
    assert 'vendor/fonts/public-sans.css' in body
    assert 'bg-primary-dark' in body
    assert 'Choose a new password' in body


def test_tailwind_config_and_component_layer_are_valid():
    layouts = ('base.html', 'public/base.html', 'errors/base.html')
    for name in layouts:
        text = (ROOT / 'templates' / name).read_text(encoding='utf-8')
        assert "'primary-dark': '#172E6B'" in text
        assert '@layer components {' in text
