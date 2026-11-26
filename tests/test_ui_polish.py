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
    css = (ROOT / 'static/css/components.css').read_text(encoding='utf-8')
    tokens = (ROOT / 'static/css/tokens.css').read_text(encoding='utf-8')
    design = (ROOT / 'docs/design/design_system.md').read_text(encoding='utf-8')
    sources = combined + css + tokens

    assert 'text-accent' not in combined
    assert 'text-success' not in combined
    assert 'text-teal-700' not in combined
    assert 'text-green-700' not in combined
    assert '#0D9488' not in sources
    assert '#16A34A' not in sources
    assert '--teal: #0E8A8A' in tokens
    assert '--success: #17784A' in tokens
    assert '.kpi-value.success { color: var(--success); }' in css
    assert '.kpi-value.danger { color: var(--danger); }' in css
    assert '.delta-good { color: var(--success); font-weight: 600; }' in css
    assert '.delta-bad { color: var(--danger); font-weight: 600; }' in css
    assert '| `#17784A` success | `#E7F4EC` soft | 4.85:1 |' in design
    assert '| `#A15C07` warning | `#FDF3E3` soft | 4.72:1 |' in design
    assert '| `#2342B8` info | `#EAEFFD` soft | 7.18:1 |' in design


def _relative_luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(foreground, background):
    first, second = _relative_luminance(foreground), _relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def test_every_grid_palette_pair_meets_aa_and_is_recorded():
    source = (ROOT / 'allocation/views.py').read_text(encoding='utf-8')
    block = re.search(r'COURSE_PALETTE = \((.*?)\n\)', source, re.S).group(1)
    pairs = re.findall(r'\("(#[0-9A-F]{6})", "(#[0-9A-F]{6})",', block)
    design = (ROOT / 'docs/design/design_system.md').read_text(encoding='utf-8')

    assert len(pairs) == 8
    for foreground, background in pairs:
        assert _contrast_ratio(foreground, background) >= 4.5, (foreground, background)
        recorded = [
            line for line in design.splitlines()
            if foreground in line and background in line
        ]
        assert recorded, f'{foreground} on {background} missing from design system'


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
    assert 'css/tokens.css' in body
    assert 'css/components.css' in body
    assert 'public-header' in body
    assert 'error-code' in body
    assert 'bg-primary-dark' not in body


@pytest.mark.django_db
def test_password_change_page_uses_new_design(officer_client):
    response = officer_client.get(reverse('password_change'))
    body = response.content.decode('utf-8', 'ignore')

    assert response.status_code == 200
    assert 'vendor/fonts/public-sans.css' in body
    assert 'css/components.css' in body
    assert 'form-section' in body
    assert 'form-stack' in body
    assert 'form-actions' in body
    assert 'Choose a new password' in body
    assert 'bg-primary-dark' not in body


def test_tailwind_config_and_component_layer_are_valid():
    layouts = ('base.html', 'public/base.html', 'errors/base.html')
    for name in layouts:
        text = (ROOT / 'templates' / name).read_text(encoding='utf-8')
        assert 'css/tokens.css' in text
        assert 'css/components.css' in text
        assert '@layer components' not in text
        assert '@apply' not in text

    base = (ROOT / 'templates/base.html').read_text(encoding='utf-8')
    assert "'primary-hover': '#2342B8'" in base
    assert "'primary-soft': '#EAEFFD'" in base
    assert "'primary-dark': '#1B2B4D'" in base
    assert "['Public Sans', 'ui-sans-serif', 'system-ui', 'sans-serif']" in base

    components = (ROOT / 'static/css/components.css').read_text(encoding='utf-8')
    for selector in (
        '.btn-primary {',
        '.card {',
        '.data-table th {',
        '.dialog-header {',
        '.toast,',
        '.empty-state {',
        '.kpi-strip {',
        '.timetable-grid {',
    ):
        assert selector in components
    assert '.print-full .timetable-grid' in (ROOT / 'static/css/slv.css').read_text(encoding='utf-8')


def test_shared_copy_uses_sentence_case_and_no_arrow_glyphs():
    combined = '\n'.join(
        path.read_text(encoding='utf-8') for path in (ROOT / 'templates').rglob('*.html')
    )

    assert 'uppercase' not in combined
    assert 'tracking-widest' not in combined
    assert '&rarr;' not in combined
    assert '→' not in combined
    assert 'Generate Timetable' not in combined
    for stale_class in (
        'bg-primary-dark',
        'text-blue-',
        'text-amber-',
        'text-green-',
        'text-red-',
        'bg-green-',
        'bg-amber-',
    ):
        assert stale_class not in combined


def test_redesign_components_are_wired_into_templates():
    home = (ROOT / 'templates/dashboard/home.html').read_text(encoding='utf-8')
    lecturer = (ROOT / 'templates/dashboard/lecturer.html').read_text(encoding='utf-8')
    week_grid = (ROOT / 'templates/timetable/_week_grid.html').read_text(encoding='utf-8')
    timetable = (ROOT / 'templates/timetable/timetable.html').read_text(encoding='utf-8')
    public = (ROOT / 'templates/public/timetable.html').read_text(encoding='utf-8')

    assert 'kpi-strip' in home
    assert 'kpi-strip' in lecturer
    assert 'grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4' not in home
    assert 'grid-auto-rows: 56px' in week_grid
    assert '--block-bg:' in week_grid
    assert '--block-accent:' in week_grid
    assert 'data-detail-open' in week_grid
    assert 'tt-legend' in timetable
    assert 'tt-legend' in public
