"""Pure-Python, explainable venue allocation engine.

This module deliberately has **no Django imports**: it can be unit-tested and
explained on its own. Django code lives in ``allocation/services.py``.

Time model: Monday-Friday, hourly starts, 08:00-18:00. A session occupies the
half-open interval [start, end); ``end`` may be 18:00 but no start is later
than 17:00.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence, Tuple

# ---------------------------------------------------------------------------
# Time model and scoring weights (single constants block)
# ---------------------------------------------------------------------------

DAYS: Tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri")
DAY_START = 8
DAY_END = 18
START_HOURS: Tuple[int, ...] = tuple(range(DAY_START, DAY_END))
DAYS_PER_WEEK = len(DAYS)
HOURS_PER_DAY = DAY_END - DAY_START

WEIGHTS: Dict[str, float] = {
    "fit": 0.5,
    "day_pref": 0.2,
    "proximity": 0.2,
    "spread": 0.1,
}

DAY_LABELS = {
    "mon": "Mon",
    "tue": "Tue",
    "wed": "Wed",
    "thu": "Thu",
    "fri": "Fri",
}

VENUE_TYPE_LABELS = {
    "lecture_hall": "lecture hall",
    "lab": "lab",
    "seminar_room": "seminar room",
}


# ---------------------------------------------------------------------------
# Input/output data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VenueData:
    """A venue as seen by the engine (no ORM objects)."""

    id: int
    name: str
    capacity: int
    venue_type: str
    facilities: Tuple[str, ...] = ()
    is_active: bool = True
    building_id: int | None = None
    building_name: str = ""


@dataclass(frozen=True)
class SessionData:
    """One occurrence of a weekly session request."""

    course_code: str
    lecturer_id: int
    expected_students: int
    required_type: str
    required_facilities: Tuple[str, ...] = ()
    duration_hours: int = 1
    preferred_days: Tuple[str, ...] = ()
    occurrence_index: int = 0
    sessions_total: int = 1


@dataclass(frozen=True)
class Slot:
    """A candidate (day, start hour) slot; day is one of ``DAYS``."""

    day: str
    start_hour: int


@dataclass(frozen=True)
class AllocationResult:
    """A placed session occurrence, including its human-readable reason."""

    session: SessionData
    venue_id: int
    day: str
    start: int
    end: int
    score: float
    explanation: str


@dataclass(frozen=True)
class UnallocatedResult:
    """A session occurrence that could not be placed, with a specific reason."""

    session: SessionData
    reason: str


@dataclass
class EngineOutput:
    """Everything a caller needs to persist or display a run."""

    allocations: List[AllocationResult] = field(default_factory=list)
    unallocated: List[UnallocatedResult] = field(default_factory=list)
    metrics: Dict[str, float | int] = field(default_factory=dict)


@dataclass(frozen=True)
class Suggestion:
    """A ranked, validated candidate returned by ``suggest_placements``."""

    venue_id: int
    venue_name: str
    day: str
    start: int
    end: int
    score: float
    explanation: str


def expand_session_request(
    course_code: str,
    lecturer_id: int,
    expected_students: int,
    required_type: str,
    required_facilities: Sequence[str],
    duration_hours: int,
    sessions_per_week: int,
    preferred_days: Sequence[str] = (),
) -> List[SessionData]:
    """Expand one weekly request into ``sessions_per_week`` occurrences."""
    facilities = tuple(required_facilities)
    days = tuple(preferred_days)
    total = max(1, int(sessions_per_week))
    return [
        SessionData(
            course_code=course_code,
            lecturer_id=lecturer_id,
            expected_students=expected_students,
            required_type=required_type,
            required_facilities=facilities,
            duration_hours=duration_hours,
            preferred_days=days,
            occurrence_index=index,
            sessions_total=total,
        )
        for index in range(total)
    ]


# ---------------------------------------------------------------------------
# Hard constraints (one named function each, so they can be cited in the report)
# ---------------------------------------------------------------------------


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """True when two half-open hour intervals intersect."""
    return a_start < b_end and b_start < a_end


def venue_is_active(venue: VenueData) -> bool:
    return bool(venue.is_active)


def venue_has_capacity(venue: VenueData, session: SessionData) -> bool:
    return venue.capacity >= session.expected_students


def venue_type_matches(venue: VenueData, session: SessionData) -> bool:
    return venue.venue_type == session.required_type


def venue_has_required_facilities(venue: VenueData, session: SessionData) -> bool:
    return set(session.required_facilities).issubset(set(venue.facilities))


def venue_is_free_for_duration(
    venue: VenueData,
    day: str,
    start: int,
    duration: int,
    allocations: Sequence[AllocationResult],
) -> bool:
    end = start + duration
    return not any(
        placed.venue_id == venue.id
        and placed.day == day
        and _overlaps(start, end, placed.start, placed.end)
        for placed in allocations
    )


def lecturer_is_free_for_duration(
    lecturer_id: int,
    day: str,
    start: int,
    duration: int,
    allocations: Sequence[AllocationResult],
) -> bool:
    end = start + duration
    return not any(
        placed.session.lecturer_id == lecturer_id
        and placed.day == day
        and _overlaps(start, end, placed.start, placed.end)
        for placed in allocations
    )


def course_has_no_overlapping_session(
    course_code: str,
    day: str,
    start: int,
    duration: int,
    allocations: Sequence[AllocationResult],
) -> bool:
    end = start + duration
    return not any(
        placed.session.course_code == course_code
        and placed.day == day
        and _overlaps(start, end, placed.start, placed.end)
        for placed in allocations
    )


def _session_identity(session: SessionData | AllocationResult) -> Tuple[str, int]:
    """Sessions are the same occurrence when code and index match."""
    inner = session.session if isinstance(session, AllocationResult) else session
    return inner.course_code, inner.occurrence_index


def _is_ignored(placed: AllocationResult, ignore: object) -> bool:
    """``ignore`` may be the placement being moved or just its session."""
    if ignore is None:
        return False
    if isinstance(ignore, AllocationResult):
        return _session_identity(ignore) == _session_identity(placed)
    if isinstance(ignore, SessionData):
        return _session_identity(ignore) == _session_identity(placed)
    return False


def check_placement(
    venue: VenueData,
    session: SessionData,
    day: str,
    start_hour: int,
    existing_allocations: Sequence[AllocationResult],
    ignore: object = None,
) -> List[str]:
    """List every violated hard constraint in plain English (empty means valid).

    This is the single source of truth for the allocator, the live edit check and
    booking availability, so their rulings cannot differ. ``ignore`` excludes the
    placement being moved, preventing a session from clashing with itself.
    """
    violations: List[str] = []
    if not venue_is_active(venue):
        violations.append(f"{venue.name} is not active.")
    if not venue_has_capacity(venue, session):
        violations.append(
            f"Capacity {venue.capacity} < {session.expected_students} students."
        )
    if not venue_type_matches(venue, session):
        violations.append(
            f"{venue.name} is a {VENUE_TYPE_LABELS.get(venue.venue_type, venue.venue_type)}, "
            f"but a {VENUE_TYPE_LABELS.get(session.required_type, session.required_type)} is required."
        )
    if not venue_has_required_facilities(venue, session):
        missing = sorted(set(session.required_facilities) - set(venue.facilities))
        violations.append(f"{venue.name} is missing {_facility_list(missing)}.")
    if day not in DAYS:
        violations.append(f"'{day}' is not a weekday (mon-fri).")
    if start_hour < DAY_START or start_hour + session.duration_hours > DAY_END:
        violations.append(
            f"Session must fit inside {DAY_START:02d}:00-{DAY_END:02d}:00."
        )

    relevant = [
        placed
        for placed in existing_allocations
        if not _is_ignored(placed, ignore)
    ]
    end = start_hour + session.duration_hours

    venue_clash = next(
        (
            placed
            for placed in relevant
            if placed.venue_id == venue.id
            and placed.day == day
            and _overlaps(start_hour, end, placed.start, placed.end)
        ),
        None,
    )
    if venue_clash is not None:
        violations.append(
            f"{venue.name} is already booked "
            f"{venue_clash.start:02d}:00-{venue_clash.end:02d}:00 "
            f"by {venue_clash.session.course_code}."
        )

    if not lecturer_is_free_for_duration(
        session.lecturer_id, day, start_hour, session.duration_hours, relevant
    ):
        clash = next(
            placed
            for placed in relevant
            if placed.session.lecturer_id == session.lecturer_id
            and placed.day == day
            and _overlaps(start_hour, end, placed.start, placed.end)
        )
        violations.append(
            f"Lecturer is already teaching {clash.session.course_code} "
            f"at {clash.start:02d}:00-{clash.end:02d}:00."
        )

    if not course_has_no_overlapping_session(
        session.course_code, day, start_hour, session.duration_hours, relevant
    ):
        clash = next(
            placed
            for placed in relevant
            if placed.session.course_code == session.course_code
            and placed.day == day
            and _overlaps(start_hour, end, placed.start, placed.end)
        )
        violations.append(
            f"{session.course_code} already has a session "
            f"at {clash.start:02d}:00-{clash.end:02d}:00."
        )

    return violations


def passes_hard_constraints(
    venue: VenueData,
    session: SessionData,
    day: str,
    start: int,
    allocations: Sequence[AllocationResult],
) -> bool:
    """Fast boolean gate used by the allocator for every candidate slot.

    It short-circuits on the cheap venue/time checks, unlike ``check_placement``
    which must report *all* violations for the UI. Both call the same named hard
    constraint functions, so their rulings are identical.
    """
    return (
        venue_is_active(venue)
        and venue_has_capacity(venue, session)
        and venue_type_matches(venue, session)
        and venue_has_required_facilities(venue, session)
        and day in DAYS
        and start >= DAY_START
        and start + session.duration_hours <= DAY_END
        and venue_is_free_for_duration(
            venue, day, start, session.duration_hours, allocations
        )
        and lecturer_is_free_for_duration(
            session.lecturer_id, day, start, session.duration_hours, allocations
        )
        and course_has_no_overlapping_session(
            session.course_code, day, start, session.duration_hours, allocations
        )
    )


# ---------------------------------------------------------------------------
# Soft score
# ---------------------------------------------------------------------------


def _same_building(venue: VenueData, other: VenueData) -> bool:
    if venue.building_id is not None and other.building_id is not None:
        return venue.building_id == other.building_id
    return venue.building_name == other.building_name


def score_candidate(
    session: SessionData,
    venue: VenueData,
    day: str,
    start: int,
    allocations: Sequence[AllocationResult],
    venues_by_id: Dict[int, VenueData],
    weights: Dict[str, float] = WEIGHTS,
) -> Tuple[float, Dict[str, float]]:
    """Return (weighted score, component scores) for a feasible candidate."""
    fit = min(1.0, session.expected_students / venue.capacity) if venue.capacity else 0.0

    day_pref = 1.0 if not session.preferred_days or day in session.preferred_days else 0.0

    lecturer_sessions_today = [
        placed
        for placed in allocations
        if placed.session.lecturer_id == session.lecturer_id and placed.day == day
    ]
    if not lecturer_sessions_today:
        proximity = 0.5  # neutral: no other class that day
    else:
        end = start + session.duration_hours
        adjacent = [
            placed
            for placed in lecturer_sessions_today
            if placed.end == start or placed.start == end
        ]
        if adjacent:
            proximity = 1.0
            for placed in adjacent:
                neighbour = venues_by_id.get(placed.venue_id)
                if neighbour is None or not _same_building(venue, neighbour):
                    proximity = 0.0
                    break
        else:
            proximity = 0.0

    spread = 0.0 if any(
        placed.session.course_code == session.course_code and placed.day == day
        for placed in allocations
    ) else 1.0

    components = {
        "fit": fit,
        "day_pref": day_pref,
        "proximity": proximity,
        "spread": spread,
    }
    total = sum(weights.get(key, 0.0) * value for key, value in components.items())
    return round(total, 6), components


def _type_label(session: SessionData) -> str:
    label = VENUE_TYPE_LABELS.get(session.required_type, session.required_type)
    if session.required_type == "lab" and "Computers" in session.required_facilities:
        return "computer lab"
    return label


def _facility_list(names: Sequence[str]) -> str:
    return ", ".join(names) if names else "no specific facilities"


def build_explanation(
    session: SessionData,
    venue: VenueData,
    day: str,
    start: int,
    components: Dict[str, float],
) -> str:
    parts = [
        f"{venue.name} (cap {venue.capacity}) for {session.expected_students} students: "
        f"{components['fit']:.0%} seat fit"
    ]
    if session.required_facilities:
        parts.append(f"has {_facility_list(session.required_facilities)}")
    if session.preferred_days:
        if day in session.preferred_days:
            parts.append(f"preferred day ({DAY_LABELS.get(day, day.title())})")
    else:
        parts.append("no day preference")
    if components["proximity"] == 1.0:
        parts.append("same building as lecturer's adjacent class")
    elif components["proximity"] == 0.5:
        parts.append("first class of the day for this lecturer")
    parts.append(f"{session.duration_hours}h slot {start:02d}:00-{start + session.duration_hours:02d}:00")
    return "; ".join(parts) + "."


def suggest_placements(
    venues: Iterable[VenueData],
    session: SessionData,
    existing_allocations: Sequence[AllocationResult],
    limit: int = 5,
    ignore: object = None,
) -> List[Suggestion]:
    """Top-N validated candidates, ranked by the same score as ``smart_allocate``."""
    if limit <= 0:
        return []
    venue_list = list(venues)
    venues_by_id = {venue.id: venue for venue in venue_list}
    day_order = {day: index for index, day in enumerate(DAYS)}
    candidates: List[Suggestion] = []

    for day in DAYS:
        for start in range(DAY_START, DAY_END - session.duration_hours + 1):
            for venue in venue_list:
                if check_placement(venue, session, day, start, existing_allocations, ignore):
                    continue
                score, components = score_candidate(
                    session, venue, day, start, existing_allocations, venues_by_id
                )
                candidates.append(
                    Suggestion(
                        venue_id=venue.id,
                        venue_name=venue.name,
                        day=day,
                        start=start,
                        end=start + session.duration_hours,
                        score=score,
                        explanation=build_explanation(session, venue, day, start, components),
                    )
                )

    candidates.sort(
        key=lambda option: (
            -option.score,
            day_order[option.day],
            option.start,
            option.venue_name,
            option.venue_id,
        )
    )
    return candidates[:limit]


def diagnose_failure(
    session: SessionData,
    venues: Sequence[VenueData],
    allocations: Sequence[AllocationResult],
) -> str:
    """Explain why no candidate existed, in the documented diagnosis order."""
    code = session.course_code
    label = _type_label(session)

    if session.duration_hours > HOURS_PER_DAY:
        return (
            f"{code}: a {session.duration_hours}h session cannot fit inside "
            f"{DAY_START:02d}:00-{DAY_END:02d}:00."
        )

    active = [venue for venue in venues if venue_is_active(venue)]
    of_type = [venue for venue in active if venue_type_matches(venue, session)]
    if not of_type:
        return f"{code}: no active {label} is available."

    big_enough = [venue for venue in of_type if venue_has_capacity(venue, session)]
    if not big_enough:
        return (
            f"{code}: no active {label} with capacity >= {session.expected_students} "
            "is available."
        )

    required = set(session.required_facilities)
    suitable = [
        venue for venue in big_enough if required.issubset(set(venue.facilities))
    ]
    if not suitable:
        return (
            f"{code}: no {label} with capacity >= {session.expected_students} has "
            f"the required facilities ({_facility_list(session.required_facilities)})."
        )

    starts = range(DAY_START, DAY_END - session.duration_hours + 1)
    lecturer_has_slot = any(
        lecturer_is_free_for_duration(session.lecturer_id, day, start, session.duration_hours, allocations)
        for day in DAYS
        for start in starts
    )
    if not lecturer_has_slot:
        return (
            f"{code}: lecturer {session.lecturer_id} has no free "
            f"{session.duration_hours}h slot inside {DAY_START:02d}:00-{DAY_END:02d}:00."
        )

    return (
        f"{code}: all suitable {label}s for {session.expected_students} students "
        f"are booked at times lecturer {session.lecturer_id} is free."
    )


# ---------------------------------------------------------------------------
# Independent clash checker and metrics
# ---------------------------------------------------------------------------


def find_clashes(allocations: Sequence[AllocationResult]) -> List[Dict[str, object]]:
    """Independently scan results for venue, lecturer and course overlaps."""
    clashes: List[Dict[str, object]] = []
    items = list(allocations)
    for first_index in range(len(items)):
        for second_index in range(first_index + 1, len(items)):
            first, second = items[first_index], items[second_index]
            if first.day != second.day:
                continue
            if not _overlaps(first.start, first.end, second.start, second.end):
                continue
            pair = (first_index, second_index)
            if first.venue_id == second.venue_id:
                clashes.append(
                    {
                        "type": "venue",
                        "allocations": pair,
                        "message": (
                            f"Venue {first.venue_id} is double-booked on {first.day} "
                            f"from {max(first.start, second.start):02d}:00 to "
                            f"{min(first.end, second.end):02d}:00."
                        ),
                    }
                )
            if first.session.lecturer_id == second.session.lecturer_id:
                clashes.append(
                    {
                        "type": "lecturer",
                        "allocations": pair,
                        "message": (
                            f"Lecturer {first.session.lecturer_id} is double-booked "
                            f"on {first.day}."
                        ),
                    }
                )
            if first.session.course_code == second.session.course_code:
                clashes.append(
                    {
                        "type": "course",
                        "allocations": pair,
                        "message": (
                            f"Course {first.session.course_code} has overlapping "
                            f"sessions on {first.day}."
                        ),
                    }
                )
    return clashes


def compute_metrics(
    allocations: Sequence[AllocationResult],
    unallocated: Sequence[UnallocatedResult],
    venues: Sequence[VenueData],
    runtime_ms: float = 0.0,
) -> Dict[str, float | int]:
    """Compute report metrics; clash_count comes from ``find_clashes``."""
    venues_by_id = {venue.id: venue for venue in venues}
    fit_ratios: List[float] = []
    wasted_seats = 0
    booked_hours = 0

    for placed in allocations:
        venue = venues_by_id.get(placed.venue_id)
        if venue is None or venue.capacity <= 0:
            continue
        fit_ratios.append(min(1.0, placed.session.expected_students / venue.capacity))
        wasted_seats += max(0, venue.capacity - placed.session.expected_students)
        booked_hours += placed.end - placed.start

    mean_fit = sum(fit_ratios) / len(fit_ratios) if fit_ratios else 0.0
    available_hours = (
        sum(1 for venue in venues if venue_is_active(venue))
        * DAYS_PER_WEEK
        * HOURS_PER_DAY
    )
    room_hour_ratio = booked_hours / available_hours if available_hours else 0.0

    return {
        "allocated_count": len(allocations),
        "unallocated_count": len(unallocated),
        "clash_count": len(find_clashes(allocations)),
        # Percentages (0-100) are what the dashboard and report display.
        "seat_utilisation": round(mean_fit * 100, 2),
        "seat_utilisation_ratio": round(mean_fit, 6),
        "wasted_seats": wasted_seats,
        "room_hour_utilisation": round(room_hour_ratio * 100, 2),
        "room_hour_utilisation_ratio": round(room_hour_ratio, 6),
        "runtime_ms": round(runtime_ms, 2),
    }


# ---------------------------------------------------------------------------
# Weight-sensitivity metrics (pure, denominator-aware percentages)
# ---------------------------------------------------------------------------


def preferred_day_usage_percent(allocations: Sequence[AllocationResult]) -> float:
    """Percent of sessions with a stated preference that landed on one of those days.

    Sessions without a preference are excluded: they cannot be "on" a preferred
    day. Returns 0.0 when no allocation states a preference.
    """
    relevant = [item for item in allocations if item.session.preferred_days]
    if not relevant:
        return 0.0
    on_preferred = sum(
        1
        for item in relevant
        if item.day in item.session.preferred_days
    )
    return round(on_preferred / len(relevant) * 100, 2)


def same_building_back_to_back_percent(
    allocations: Sequence[AllocationResult], venues: Sequence[VenueData]
) -> float:
    """Percent of adjacent lecturer pairs that are in the same building.

    A pair is adjacent when one immediately ends as the other starts on the same
    day for the same lecturer. Pairs with an unknown venue are counted as not in
    the same building. Returns 0.0 when there are no adjacent pairs.
    """
    venues_by_id = {venue.id: venue for venue in venues}
    by_lecturer_day: Dict[Tuple[int, str], List[AllocationResult]] = {}
    for item in allocations:
        by_lecturer_day.setdefault((item.session.lecturer_id, item.day), []).append(item)

    pairs = 0
    same = 0
    for group in by_lecturer_day.values():
        ordered = sorted(group, key=lambda item: (item.start, item.end, item.venue_id))
        for first, second in zip(ordered, ordered[1:]):
            if first.end != second.start:
                continue
            pairs += 1
            first_venue = venues_by_id.get(first.venue_id)
            second_venue = venues_by_id.get(second.venue_id)
            if (
                first_venue is not None
                and second_venue is not None
                and _same_building(first_venue, second_venue)
            ):
                same += 1
    return round(same / pairs * 100, 2) if pairs else 0.0


def distinct_day_course_percent(allocations: Sequence[AllocationResult]) -> float:
    """Percent of courses whose allocated sessions all fall on different days.

    Courses with no allocated session are excluded. Returns 0.0 when there are
    no allocated courses.
    """
    by_course: Dict[str, List[str]] = {}
    for item in allocations:
        by_course.setdefault(item.session.course_code, []).append(item.day)
    if not by_course:
        return 0.0
    spread = sum(len(set(days)) == len(days) for days in by_course.values())
    return round(spread / len(by_course) * 100, 2)


# ---------------------------------------------------------------------------
# Algorithms
# ---------------------------------------------------------------------------


def _difficulty_key(session: SessionData) -> Tuple[object, ...]:
    """Most constrained first: size, facilities, duration, then stable codes."""
    return (
        -session.expected_students,
        -len(session.required_facilities),
        -session.duration_hours,
        session.course_code,
        session.occurrence_index,
    )


def smart_allocate(
    venues: Iterable[VenueData],
    sessions: Iterable[SessionData],
    weights: Dict[str, float] = WEIGHTS,
) -> EngineOutput:
    """Greedy, most-constrained-first allocation with explainable soft scoring."""
    started = time.perf_counter()
    venue_list = list(venues)
    venues_by_id = {venue.id: venue for venue in venue_list}
    allocations: List[AllocationResult] = []
    unallocated: List[UnallocatedResult] = []

    for session in sorted(sessions, key=_difficulty_key):
        candidates = []
        starts = range(DAY_START, DAY_END - session.duration_hours + 1)
        for day_index, day in enumerate(DAYS):
            for start in starts:
                for venue in venue_list:
                    if not passes_hard_constraints(venue, session, day, start, allocations):
                        continue
                    score, components = score_candidate(
                        session, venue, day, start, allocations, venues_by_id, weights
                    )
                    # Deterministic: score desc, day order, start asc, venue name asc, id.
                    sort_key = (-score, day_index, start, venue.name, venue.id)
                    candidates.append((sort_key, venue, day, score, components))

        if not candidates:
            unallocated.append(
                UnallocatedResult(session, diagnose_failure(session, venue_list, allocations))
            )
            continue

        candidates.sort(key=lambda item: item[0])
        _, venue, day, score, components = candidates[0]
        allocations.append(
            AllocationResult(
                session=session,
                venue_id=venue.id,
                day=day,
                start=candidates[0][0][2],
                end=candidates[0][0][2] + session.duration_hours,
                score=score,
                explanation=build_explanation(session, venue, day, candidates[0][0][2], components),
            )
        )

    runtime_ms = (time.perf_counter() - started) * 1000
    return EngineOutput(
        allocations=allocations,
        unallocated=unallocated,
        metrics=compute_metrics(allocations, unallocated, venue_list, runtime_ms),
    )


def first_fit_allocate(
    venues: Iterable[VenueData],
    sessions: Iterable[SessionData],
) -> EngineOutput:
    """Baseline: first feasible venue/slot in plain code order, no scoring."""
    started = time.perf_counter()
    venue_list = sorted(venues, key=lambda venue: (venue.name, venue.id))
    ordered_sessions = sorted(
        sessions, key=lambda session: (session.course_code, session.occurrence_index)
    )
    allocations: List[AllocationResult] = []
    unallocated: List[UnallocatedResult] = []

    for session in ordered_sessions:
        placed = None
        starts = range(DAY_START, DAY_END - session.duration_hours + 1)
        for day in DAYS:
            for start in starts:
                for venue in venue_list:
                    if not passes_hard_constraints(venue, session, day, start, allocations):
                        continue
                    explanation = (
                        f"First fit: {venue.name} (cap {venue.capacity}) for "
                        f"{session.expected_students} students, first free "
                        f"{session.duration_hours}h slot on {DAY_LABELS[day]} at "
                        f"{start:02d}:00."
                    )
                    placed = AllocationResult(
                        session=session,
                        venue_id=venue.id,
                        day=day,
                        start=start,
                        end=start + session.duration_hours,
                        score=0.0,
                        explanation=explanation,
                    )
                    break
                if placed is not None:
                    break
            if placed is not None:
                break

        if placed is None:
            unallocated.append(
                UnallocatedResult(session, diagnose_failure(session, venue_list, allocations))
            )
        else:
            allocations.append(placed)

    runtime_ms = (time.perf_counter() - started) * 1000
    return EngineOutput(
        allocations=allocations,
        unallocated=unallocated,
        metrics=compute_metrics(allocations, unallocated, venue_list, runtime_ms),
    )
