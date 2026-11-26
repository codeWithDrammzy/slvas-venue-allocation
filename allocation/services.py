"""Thin Django adapter around the pure-Python allocation engine.

Views should call the functions here rather than the engine directly, so all
ORM conversion, validation and persistence stays in one place.
"""

from datetime import timedelta
from typing import Sequence

from django.db import IntegrityError, transaction
from django.utils import timezone

from courses.models import SessionRequest
from venues.models import Venue

from .engine import (
    DAY_END,
    DAY_LABELS,
    DAY_START,
    DAYS,
    AllocationResult,
    SessionData,
    UnallocatedResult,
    VenueData,
    check_placement,
    compute_metrics,
    expand_session_request,
    first_fit_allocate,
    smart_allocate,
    suggest_placements,
)
from .models import (
    Algorithm,
    Allocation,
    BookingRequest,
    BookingStatus,
    TimetableRun,
    UnallocatedSession,
)


class PlacementConflict(Exception):
    """Raised when a placement violates one or more hard constraints."""

    def __init__(self, violations):
        self.violations = list(violations)
        super().__init__("; ".join(self.violations))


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


def venue_data(venue: Venue) -> VenueData:
    """Public adapter for views that need engine input for one venue."""
    return _venue_data(venue)


def _session_from_request(session_request: SessionRequest, occurrence_index: int = 0) -> SessionData:
    """Convert one stored session request occurrence into engine input."""
    course = session_request.course
    return SessionData(
        course_code=course.code,
        lecturer_id=course.lecturer_id,
        expected_students=course.expected_students,
        required_type=course.required_type,
        required_facilities=tuple(
            sorted(course.required_facilities.values_list("name", flat=True))
        ),
        duration_hours=session_request.duration_hours,
        preferred_days=tuple(
            day.strip().lower()
            for day in session_request.preferred_days.split(",")
            if day.strip()
        ),
        occurrence_index=occurrence_index,
        sessions_total=session_request.sessions_per_week,
    )


def session_for_allocation(allocation: Allocation) -> SessionData:
    """Engine input for one stored placement (its course, duration and index)."""
    return _session_from_request(
        allocation.session_request, allocation.occurrence_index
    )


def allocation_result(allocation: Allocation) -> AllocationResult:
    """Convert a stored placement (or its request) to an engine result."""
    return AllocationResult(
        session=session_for_allocation(allocation),
        venue_id=allocation.venue_id,
        day=allocation.day,
        start=allocation.start_time,
        end=allocation.end_time,
        score=allocation.score,
        explanation=allocation.explanation,
    )


def active_allocations() -> list[AllocationResult]:
    """Every placement in the active weekly run, as engine dataclasses."""
    return [
        allocation_result(placed)
        for placed in Allocation.objects.filter(run__is_active=True).select_related(
            "session_request__course", "venue"
        )
    ]


def placement_violations(
    venue: Venue,
    session: SessionData,
    day: str,
    start: int,
    ignore: Allocation | None = None,
) -> list[str]:
    """Plain-English violations for a candidate placement in the active run."""
    return check_placement(
        _venue_data(venue),
        session,
        day,
        start,
        active_allocations(),
        ignore=allocation_result(ignore) if ignore is not None else None,
    )


def unallocated_results_for_run(run: TimetableRun) -> list[UnallocatedResult]:
    """Stored failures as engine dataclasses for live metric recomputation."""
    return [
        UnallocatedResult(
            _session_from_request(item.session_request, item.occurrence_index),
            item.reason,
        )
        for item in run.unallocated_sessions.select_related("session_request__course")
    ]


def recompute_run_metrics(run: TimetableRun) -> dict:
    """Recalculate all metrics from stored results; clash count is recomputed."""
    placed = [
        allocation_result(item)
        for item in run.allocations.select_related(
            "session_request__course", "session_request__course__lecturer", "venue"
        )
    ]
    failed = [
        UnallocatedResult(
            _session_from_request(item.session_request, item.occurrence_index),
            item.reason,
        )
        for item in run.unallocated_sessions.select_related("session_request__course")
    ]
    venues = [
        _venue_data(item)
        for item in Venue.objects.filter(is_active=True).select_related("building")
    ]
    run.metrics = compute_metrics(placed, failed, venues, run.runtime_ms)
    run.save(update_fields=["metrics"])
    return run.metrics


@transaction.atomic
def apply_manual_edit(
    allocation: Allocation, venue: Venue, day: str, start: int, admin_user
) -> Allocation:
    """Re-check inside a transaction and move one placement if still valid."""
    allocation = Allocation.objects.select_for_update().select_related(
        "run", "session_request__course", "venue"
    ).get(pk=allocation.pk)
    if not allocation.run.is_active:
        raise ValueError("Only the active timetable can be edited.")

    session = _session_from_request(allocation.session_request, allocation.occurrence_index)
    violations = placement_violations(venue, session, day, start, ignore=allocation)
    if violations:
        raise PlacementConflict(violations)

    end = start + session.duration_hours
    allocation.venue = venue
    allocation.day = day
    allocation.start_time = start
    allocation.end_time = end
    allocation.is_manual = True
    allocation.edited_by = admin_user
    allocation.edited_at = timezone.now()
    allocation.explanation = (
        f"Manually assigned by {admin_user.username}: {venue.name}, "
        f"{DAY_LABELS[day]} {start:02d}:00-{end:02d}:00"
    )
    try:
        allocation.save()
    except IntegrityError as error:
        raise PlacementConflict([f"{venue.name} is already booked at that time."]) from error
    recompute_run_metrics(allocation.run)
    return allocation


def current_engine_inputs():
    """Read the current venues/requests into pure engine inputs (no writes)."""
    venues = Venue.objects.filter(is_active=True).select_related("building")
    venue_inputs = [_venue_data(venue) for venue in venues]

    sessions: list[SessionData] = []
    request_by_key: dict[tuple[str, int], SessionRequest] = {}
    for session_request in SessionRequest.objects.select_related("course"):
        occurrences = _session_data(session_request)
        sessions.extend(occurrences)
        for occurrence in occurrences:
            request_by_key[(occurrence.course_code, occurrence.occurrence_index)] = (
                session_request
            )
    return venue_inputs, sessions, request_by_key


@transaction.atomic
def generate_timetable(algorithm: str = Algorithm.SMART, activate: bool = True) -> TimetableRun:
    """Generate and persist a timetable run; return the saved ``TimetableRun``."""
    if algorithm not in Algorithm.values:
        raise ValueError(f"Unknown algorithm: {algorithm!r}")

    venue_inputs, sessions, request_by_key = current_engine_inputs()
    engine = smart_allocate if algorithm == Algorithm.SMART else first_fit_allocate
    output = engine(venue_inputs, sessions)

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


def compare_algorithms() -> dict[str, dict]:
    """Run both algorithms in memory on the current data without changing the DB."""
    venues, sessions, _ = current_engine_inputs()
    return {
        Algorithm.SMART: dict(smart_allocate(venues, sessions).metrics),
        Algorithm.FIRST_FIT: dict(first_fit_allocate(venues, sessions).metrics),
    }


# ---------------------------------------------------------------------------
# Ad-hoc bookings: convert DB rows to engine dataclasses and reuse the rules
# ---------------------------------------------------------------------------


def weekday_key(target_date) -> str:
    """Map a Python weekday to the engine's day key (Mon-Fri only)."""
    return DAYS[target_date.weekday()]


def approved_bookings_for_week(week_start, lecturer_id: int | None = None):
    """Approved classes in Monday-Friday of one week, filtered by lecturer."""
    queryset = (
        BookingRequest.objects.filter(
            status=BookingStatus.APPROVED,
            date__range=(week_start, week_start + timedelta(days=len(DAYS) - 1)),
        )
        .exclude(venue_id=None)
        .select_related("course", "lecturer", "venue__building")
        .order_by("date", "start_hour", "pk")
    )
    if lecturer_id is not None:
        queryset = queryset.filter(lecturer_id=lecturer_id)
    return queryset


def session_for_booking(booking: BookingRequest) -> SessionData:
    """Engine input for an ad-hoc request, including lecturer-owned defaults."""
    return SessionData(
        course_code=booking.course.code,
        lecturer_id=booking.lecturer_id,
        expected_students=booking.expected_students,
        required_type=booking.required_type,
        required_facilities=tuple(
            sorted(booking.required_facilities.values_list("name", flat=True))
        ),
        duration_hours=booking.duration_hours,
        preferred_days=(),
    )


def booking_occupancy(target_date, exclude_pk: int | None = None) -> list[AllocationResult]:
    """Weekly placements on that weekday plus approved bookings on that date."""
    day = weekday_key(target_date)
    results = [item for item in active_allocations() if item.day == day]
    approved = (
        BookingRequest.objects.filter(status=BookingStatus.APPROVED, date=target_date)
        .exclude(pk=exclude_pk)
        .exclude(venue_id=None)
        .select_related("course", "venue")
    )
    for booking in approved:
        session = session_for_booking(booking)
        results.append(
            AllocationResult(
                session=session,
                venue_id=booking.venue_id,
                day=day,
                start=booking.start_hour,
                end=booking.start_hour + booking.duration_hours,
                score=0.0,
                explanation="Approved extra class",
            )
        )
    return results


def booking_violations(
    target_date, start_hour: int, venue: Venue, session: SessionData,
    exclude_pk: int | None = None,
) -> list[str]:
    """Every hard constraint violated by an extra class at this date/time."""
    return check_placement(
        venue_data(venue),
        session,
        weekday_key(target_date),
        start_hour,
        booking_occupancy(target_date, exclude_pk),
    )


def booking_suggestions(
    target_date, start_hour: int, session: SessionData, limit: int = 5,
    exclude_pk: int | None = None,
) -> list:
    """Top free, suitable venues ranked by the same score as the smart allocator."""
    venues = [
        venue_data(item)
        for item in Venue.objects.filter(is_active=True).select_related("building")
    ]
    return suggest_placements(
        venues,
        session,
        booking_occupancy(target_date, exclude_pk),
        limit=limit,
    )


def alternative_times(
    target_date, requested_start: int, session: SessionData, limit: int = 3
) -> list[dict]:
    """Nearest other start times on the same date with at least one free venue."""
    venues = [
        venue_data(item)
        for item in Venue.objects.filter(is_active=True).select_related("building")
    ]
    occupancy = booking_occupancy(target_date)
    day = weekday_key(target_date)
    options = []
    for start in range(DAY_START, DAY_END - session.duration_hours + 1):
        if start == requested_start:
            continue
        free = sum(
            1
            for venue in venues
            if not check_placement(venue, session, day, start, occupancy)
        )
        if free:
            options.append(
                {"start": start, "count": free, "distance": abs(start - requested_start)}
            )
    options.sort(key=lambda item: (item["distance"], item["start"]))
    return options[:limit]


def booking_conflicts(
    booking: BookingRequest, placements: Sequence[AllocationResult] | None = None
) -> list[str]:
    """Compute (never store) clashes with the current weekly timetable."""
    if booking.status != BookingStatus.APPROVED or booking.venue_id is None:
        return []
    return check_placement(
        venue_data(booking.venue),
        session_for_booking(booking),
        weekday_key(booking.date),
        booking.start_hour,
        active_allocations() if placements is None else placements,
    )


@transaction.atomic
def approve_booking(
    booking: BookingRequest, venue: Venue, admin_user, note: str = ""
) -> BookingRequest:
    """Re-validate at approval time inside a transaction; never trust the form."""
    booking = BookingRequest.objects.select_for_update().select_related(
        "course", "lecturer"
    ).get(pk=booking.pk)
    if booking.status != BookingStatus.PENDING:
        raise ValueError("Only pending bookings can be approved.")
    venue = Venue.objects.select_for_update().get(pk=venue.pk)
    violations = booking_violations(
        booking.date, booking.start_hour, venue, session_for_booking(booking)
    )
    if violations:
        raise PlacementConflict(violations)
    booking.status = BookingStatus.APPROVED
    booking.venue = venue
    booking.decided_by = admin_user
    booking.decided_at = timezone.now()
    booking.decision_note = note
    booking.save()
    return booking


@transaction.atomic
def reject_booking(booking: BookingRequest, admin_user, note: str) -> BookingRequest:
    """A rejection must carry a plain-English note."""
    if not note.strip():
        raise ValueError("A rejection note is required.")
    booking = BookingRequest.objects.select_for_update().get(pk=booking.pk)
    if booking.status != BookingStatus.PENDING:
        raise ValueError("Only pending bookings can be rejected.")
    booking.status = BookingStatus.REJECTED
    booking.decided_by = admin_user
    booking.decided_at = timezone.now()
    booking.decision_note = note.strip()
    booking.save()
    return booking


@transaction.atomic
def cancel_booking(booking: BookingRequest, lecturer) -> BookingRequest:
    """Lecturers may cancel only their own pending requests."""
    booking = BookingRequest.objects.select_for_update().get(pk=booking.pk)
    if booking.lecturer_id != lecturer.pk:
        raise ValueError("You can only cancel your own requests.")
    if booking.status != BookingStatus.PENDING:
        raise ValueError("Only pending requests can be cancelled.")
    booking.status = BookingStatus.CANCELLED
    booking.decided_at = timezone.now()
    booking.decision_note = "Cancelled by lecturer."
    booking.save()
    return booking
