"""Phase 4: timetable pages, permissions, generation and CSV export."""

import csv
from io import StringIO

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from allocation.models import Allocation, TimetableRun
from allocation.views import CSV_HEADER
from courses.models import Course
from venues.models import Venue


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


@pytest.mark.django_db
def test_timetable_page_loads_for_admin(officer_client, shared):
    response = officer_client.get(reverse("timetable:home"))

    assert response.status_code == 200
    assert response.context["run"] is not None
    assert "By Venue" in response.content.decode()
    assert "Why this venue?" in response.content.decode()


@pytest.mark.django_db
def test_timetable_page_loads_for_lecturer(client, shared):
    lecturer = User.objects.get(username="lecturer1")
    client.force_login(lecturer)

    response = client.get(reverse("timetable:home"))

    assert response.status_code == 200
    assert {block["lecturer_id"] for block in response.context["blocks"]} == {lecturer.pk}


@pytest.mark.django_db
def test_lecturer_cannot_see_another_lecturers_blocks(client, shared):
    lecturer = User.objects.get(username="lecturer1")
    other = User.objects.get(username="lecturer2")
    client.force_login(lecturer)

    response = client.get(reverse("timetable:home"))
    locked = client.get(
        reverse("timetable:home"), {"view": "lecturer", "lecturer": other.pk}
    )

    body = response.content.decode()
    assert b"CSC105" not in response.content  # belongs to lecturer2
    assert b"CSC499" not in response.content  # unallocated, belongs to lecturer2
    assert locked.context["selected"] == lecturer.pk
    assert "By Lecturer" in body
    assert response.context["unallocated"] == []


@pytest.mark.django_db
def test_anonymous_is_redirected_to_login(client, shared):
    response = client.get(reverse("timetable:home"))

    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.django_db
def test_lecturer_gets_403_on_generate_endpoint(client, shared):
    lecturer = User.objects.get(username="lecturer1")
    client.force_login(lecturer)
    before = TimetableRun.objects.count()

    response = client.post(reverse("timetable:generate"))

    assert response.status_code == 403
    assert TimetableRun.objects.count() == before


@pytest.mark.django_db
def test_generate_creates_new_run_and_leaves_exactly_one_active(officer_client, shared):
    before = TimetableRun.objects.count()

    response = officer_client.post(reverse("timetable:generate"))

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "timetableGenerated"
    assert TimetableRun.objects.count() == before + 1
    assert TimetableRun.objects.filter(is_active=True).count() == 1
    assert TimetableRun.objects.get(is_active=True).algorithm == "smart"


@pytest.mark.django_db
def test_csv_has_correct_header_and_row_count(officer_client, shared):
    response = officer_client.get(reverse("timetable:export"))
    rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))
    active = TimetableRun.objects.get(is_active=True)

    assert response.status_code == 200
    assert 'filename="timetable-' in response["Content-Disposition"]
    assert rows[0] == CSV_HEADER
    assert len(rows) - 1 == active.allocations.count()


@pytest.mark.django_db
def test_csv_escapes_formula_injection_cells(officer_client, shared):
    active = TimetableRun.objects.get(pk=shared.smart_id)
    placement = Allocation.objects.filter(run=active).first()
    placement.explanation = '=HYPERLINK("http://example.test")'
    placement.save(update_fields=["explanation"])
    Course.objects.filter(pk=placement.session_request.course_id).update(
        title="+Unsafe title"
    )

    response = officer_client.get(reverse("timetable:export"))
    rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))
    body = rows[1:]

    assert any(row[1] == "'+Unsafe title" for row in body)
    assert any(row[10] == "'=HYPERLINK(\"http://example.test\")" for row in body)


@pytest.mark.django_db
def test_grid_renders_every_allocation_of_selected_venue_once(officer_client, shared):
    active = TimetableRun.objects.get(pk=shared.smart_id)
    venue = Venue.objects.filter(allocations__run=active).distinct().first()
    expected = Allocation.objects.filter(run=active, venue=venue).count()

    response = officer_client.get(
        reverse("timetable:home"), {"view": "venue", "venue": venue.pk}
    )
    blocks = response.context["blocks"]

    assert expected > 0
    assert len(blocks) == expected
    assert len({block["id"] for block in blocks}) == expected
    # data-code appears only on rendered blocks (the JS uses a different selector).
    assert response.content.count(b'data-code="') == expected


@pytest.mark.django_db
def test_empty_state_when_no_run_exists(officer_client, shared):
    TimetableRun.objects.all().delete()
    lecturer = User.objects.get(username="lecturer1")
    lecturer_client = Client()
    lecturer_client.force_login(lecturer)

    admin_page = officer_client.get(reverse("timetable:home"))
    lecturer_page = lecturer_client.get(reverse("timetable:home"))

    assert admin_page.status_code == 200
    assert b"No timetable generated yet" in admin_page.content
    assert b"Generate timetable" in admin_page.content
    assert lecturer_page.status_code == 200
    assert b"No timetable has been generated yet" in lecturer_page.content
