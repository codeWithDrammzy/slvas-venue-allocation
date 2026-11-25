"""Thin Django adapter around the pure-Python allocation engine.

Views (Phase 4+) should call :func:`generate_timetable` rather than the engine
directly, so all ORM conversion and persistence stays in one place.
"""

from django.db import transaction

from courses.models import SessionRequest
from venues.models import Venue

from .engine import (
    SessionData,
    VenueData,
    expand_session_request,
    first_fit_allocate,
    smart_allocate,
)
from .models import Algorithm, Allocation, TimetableRun, UnallocatedSession


def _venue_data(venue: Venue) -> VenueData:
    return VenueData(
        id=venue.pk,
        name=venue.name,
        capacity=venue.capacity,
        venue_type=venue.venue_type,
        facilities=tuple(
            sorted(venue.facilities.values_list("name", flat=True))
        ),
        is_active=venue.is_active,
        building_id=venue.building_id,
        building_name=venue.building.name,
    )


def _session_data(session_request: SessionRequest) -> list[SessionData]:
    course = session_request.course
    return expand_session_request(
        course_code=course.code,
        lecturer_id=course.lecturer_id,
        expected_students=course.expected_students,
        required_type=course.required_type,
        required_facilities=sorted(
            course.required_facilities.values_list("name", flat=True)
        ),
        duration_hours=session_request.duration_hours,
        sessions_per_week=session_request.sessions_per_week,
        preferred_days=[
            day.strip().lower()
            for day in session_request.preferred_days.split(",")
            if day.strip()
        ],
    )


@transaction.atomic
def generate_timetable(algorithm: str = Algorithm.SMART, activate: bool = True) -> TimetableRun:
    """Generate and persist a timetable run; return the saved ``TimetableRun``."""
    if algorithm not in Algorithm.values:
        raise ValueError(f"Unknown algorithm: {algorithm!r}")

    venues = Venue.objects.filter(is_active=True).select_related("building")
    venue_data = [_venue_data(venue) for venue in venues]

    sessions: list[SessionData] = []
    request_by_key: dict[tuple[str, int], SessionRequest] = {}
    for session_request in SessionRequest.objects.select_related("course"):
        occurrences = _session_data(session_request)
        sessions.extend(occurrences)
        for occurrence in occurrences:
            request_by_key[(occurrence.course_code, occurrence.occurrence_index)] = (
                session_request
            )

    engine = smart_allocate if algorithm == Algorithm.SMART else first_fit_allocate
    output = engine(venue_data, sessions)

    if activate:
        TimetableRun.objects.filter(is_active=True).update(is_active=False)

    run = TimetableRun.objects.create(
        algorithm=algorithm,
        runtime_ms=output.metrics["runtime_ms"],
        metrics=output.metrics,
        is_active=activate,
    )

    Allocation.objects.bulk_create(
        [
            Allocation(
                run=run,
                session_request=request_by_key[
                    (placed.session.course_code, placed.session.occurrence_index)
                ],
                occurrence_index=placed.session.occurrence_index,
                venue_id=placed.venue_id,
                day=placed.day,
                start_time=placed.start,
                end_time=placed.end,
                score=placed.score,
                explanation=placed.explanation,
            )
            for placed in output.allocations
        ]
    )
    UnallocatedSession.objects.bulk_create(
        [
            UnallocatedSession(
                run=run,
                session_request=request_by_key[
                    (failed.session.course_code, failed.session.occurrence_index)
                ],
                occurrence_index=failed.session.occurrence_index,
                reason=failed.reason,
            )
            for failed in output.unallocated
        ]
    )
    return run
