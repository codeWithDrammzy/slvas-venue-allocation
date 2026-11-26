import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from accounts.models import User
from courses.forms import CourseForm
from courses.models import Course, SessionRequest
from venues.models import Venue


@pytest.mark.django_db
def test_superuser_gets_admin_role():
    user = User.objects.create_superuser(
        username="new_officer", email="new@example.edu", password="Pass123!"
    )
    assert user.role == "admin"


@pytest.mark.django_db
def test_venue_capacity_must_be_positive(building):
    venue = Venue(
        name="TooSmall", building=building, capacity=0, venue_type="lecture_hall"
    )
    with pytest.raises(ValidationError) as error:
        venue.full_clean()
    assert "capacity" in error.value.message_dict


@pytest.mark.django_db
def test_course_expected_students_must_be_positive(lecturer):
    course = Course(
        code="TEST999",
        title="Invalid",
        lecturer=lecturer,
        expected_students=0,
        required_type="lecture_hall",
    )
    with pytest.raises(ValidationError) as error:
        course.full_clean()
    assert "expected_students" in error.value.message_dict


@pytest.mark.django_db
def test_session_request_bounds_and_weekdays(course):
    session = course.session_request

    session.duration_hours = 5
    with pytest.raises(ValidationError) as error:
        session.full_clean()
    assert "duration_hours" in error.value.message_dict

    session.duration_hours = 2
    session.sessions_per_week = 4
    with pytest.raises(ValidationError) as error:
        session.full_clean()
    assert "sessions_per_week" in error.value.message_dict

    session.sessions_per_week = 2
    session.preferred_days = "sun"
    with pytest.raises(ValidationError) as error:
        session.full_clean()
    assert "preferred_days" in error.value.message_dict


@pytest.mark.django_db
def test_admin_can_create_venue(officer_client, building, facility):
    response = officer_client.post(
        reverse("venues:create"),
        {
            "name": "LT3",
            "building": building.pk,
            "capacity": "250",
            "venue_type": "lecture_hall",
            "facilities": [facility.pk],
            "is_active": "on",
        },
    )

    assert response.status_code == 302
    venue = Venue.objects.get(name="LT3")
    assert venue.capacity == 250
    assert list(venue.facilities.all()) == [facility]


@pytest.mark.django_db
def test_admin_can_create_course_with_session(officer_client, lecturer, facility):
    response = officer_client.post(
        reverse("courses:create"),
        {
            "code": "TEST301",
            "title": "Data Structures",
            "lecturer": lecturer.pk,
            "expected_students": "120",
            "required_type": "lab",
            "required_facilities": [facility.pk],
            "duration_hours": "2",
            "sessions_per_week": "2",
            "preferred_days": "mon, wed",
        },
    )

    assert response.status_code == 302
    created = Course.objects.get(code="TEST301")
    assert created.session_request.duration_hours == 2
    assert created.session_request.sessions_per_week == 2
    assert created.session_request.preferred_days == "mon,wed"


@pytest.mark.django_db
def test_lecturer_is_forbidden_from_admin_pages(client, lecturer, course):
    client.force_login(lecturer)

    forbidden = [
        reverse("venues:list"),
        reverse("venues:create"),
        reverse("venues:buildings"),
        reverse("venues:facilities"),
        reverse("courses:create"),
        reverse("courses:edit", args=[course.pk]),
        reverse("courses:delete", args=[course.pk]),
    ]
    for url in forbidden:
        assert client.get(url).status_code == 403, url


@pytest.mark.django_db
def test_lecturer_sees_only_own_courses(client, lecturer, course, other_course):
    client.force_login(lecturer)

    response = client.get(reverse("courses:list"))

    assert response.status_code == 200
    listed = list(response.context["courses"])
    assert listed == [course]
    assert client.get(reverse("courses:detail", args=[course.pk])).status_code == 200
    assert client.get(reverse("courses:detail", args=[other_course.pk])).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    ["/venues/", "/venues/new/", "/courses/", "/courses/new/"],
)
def test_anonymous_redirected_to_login(client, url):
    response = client.get(url)

    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.django_db
def test_venue_deactivation_does_not_delete(officer_client, venue):
    response = officer_client.post(reverse("venues:toggle", args=[venue.pk]))
    assert response.status_code == 302

    venue.refresh_from_db()
    assert venue.is_active is False
    assert Venue.objects.filter(pk=venue.pk).exists()

    officer_client.post(reverse("venues:toggle", args=[venue.pk]))
    venue.refresh_from_db()
    assert venue.is_active is True


@pytest.mark.django_db
def test_course_form_warns_but_does_not_block_without_a_fit(lecturer):
    form = CourseForm(
        data={
            "code": "TEST401",
            "title": "Large Class",
            "lecturer": lecturer.pk,
            "expected_students": "900",
            "required_type": "lecture_hall",
            "duration_hours": "1",
            "sessions_per_week": "1",
        }
    )

    assert form.is_valid(), form.errors
    assert "No active venue" in form.suitability_warning


@pytest.mark.django_db
def test_course_form_has_no_warning_when_a_venue_fits(lecturer, venue, facility):
    form = CourseForm(
        data={
            "code": "TEST402",
            "title": "Small Class",
            "lecturer": lecturer.pk,
            "expected_students": "200",
            "required_type": "lecture_hall",
            "required_facilities": [facility.pk],
            "duration_hours": "1",
            "sessions_per_week": "1",
        }
    )

    assert form.is_valid(), form.errors
    assert form.suitability_warning is None
