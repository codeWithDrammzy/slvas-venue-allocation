"""Pure engine tests: no database, no Django models."""

from allocation.engine import (
    DAY_END,
    AllocationResult,
    SessionData,
    VenueData,
    find_clashes,
    first_fit_allocate,
    score_candidate,
    smart_allocate,
)


def venue(
    venue_id=1,
    name="LT1",
    capacity=100,
    venue_type="lecture_hall",
    facilities=(),
    is_active=True,
    building_id=1,
):
    return VenueData(
        id=venue_id,
        name=name,
        capacity=capacity,
        venue_type=venue_type,
        facilities=tuple(facilities),
        is_active=is_active,
        building_id=building_id,
        building_name=f"Building {building_id}",
    )


def session(
    code="CSC101",
    lecturer=1,
    expected=90,
    required_type="lecture_hall",
    facilities=(),
    duration=1,
    days=(),
    occurrence=0,
):
    return SessionData(
        course_code=code,
        lecturer_id=lecturer,
        expected_students=expected,
        required_type=required_type,
        required_facilities=tuple(facilities),
        duration_hours=duration,
        preferred_days=tuple(days),
        occurrence_index=occurrence,
    )


def overlaps(first, second):
    return (
        first.day == second.day
        and first.start < second.end
        and second.start < first.end
    )


def test_capacity_rejection():
    result = smart_allocate([venue(capacity=50)], [session(expected=90)])

    assert result.allocations == []
    assert len(result.unallocated) == 1
    assert "capacity >= 90" in result.unallocated[0].reason
    assert result.metrics["allocated_count"] == 0


def test_wrong_type_rejection():
    result = smart_allocate(
        [venue(venue_type="lab")], [session(required_type="lecture_hall")]
    )

    assert result.allocations == []
    assert "no active lecture hall" in result.unallocated[0].reason


def test_missing_facility_rejection():
    result = smart_allocate(
        [venue(facilities=("Projector",))],
        [session(facilities=("Projector", "PA System"))],
    )

    assert result.allocations == []
    assert "PA System" in result.unallocated[0].reason
    assert "required facilities" in result.unallocated[0].reason


def test_inactive_venue_is_not_used():
    result = smart_allocate([venue(is_active=False)], [session()])

    assert result.allocations == []
    assert "no active lecture hall" in result.unallocated[0].reason


def test_venue_double_booking_is_prevented():
    venues = [venue()]
    sessions = [
        session(code="CSC101", lecturer=1, duration=2),
        session(code="MTH101", lecturer=2, duration=2),
    ]

    result = smart_allocate(venues, sessions)

    assert len(result.allocations) == 2
    assert not overlaps(result.allocations[0], result.allocations[1])
    assert result.metrics["clash_count"] == 0


def test_lecturer_clash_is_prevented():
    venues = [venue(1, "LT1", building_id=1), venue(2, "LT2", building_id=2)]
    sessions = [
        session(code="CSC101", lecturer=1, duration=2),
        session(code="MTH101", lecturer=1, duration=2),
    ]

    result = smart_allocate(venues, sessions)

    assert len(result.allocations) == 2
    assert not any(clash["type"] == "lecturer" for clash in find_clashes(result.allocations))
    assert result.metrics["clash_count"] == 0


def test_course_self_overlap_is_prevented():
    venues = [venue(1, "LT1"), venue(2, "LT2", building_id=2)]
    sessions = [
        session(code="CSC101", lecturer=1, duration=2, occurrence=0),
        session(code="CSC101", lecturer=1, duration=2, occurrence=1),
    ]

    result = smart_allocate(venues, sessions)

    assert len(result.allocations) == 2
    assert not any(clash["type"] == "course" for clash in find_clashes(result.allocations))
    assert result.metrics["clash_count"] == 0


def test_session_never_extends_past_day_end():
    venues = [venue()]
    sessions = [session(duration=4), session(code="MTH101", lecturer=2, duration=4)]

    result = smart_allocate(venues, sessions)

    assert result.allocations
    assert all(placed.end <= DAY_END for placed in result.allocations)
    assert all(placed.start >= 8 for placed in result.allocations)

    too_long = smart_allocate(venues, [session(duration=11)])
    assert too_long.allocations == []
    assert "cannot fit" in too_long.unallocated[0].reason


def test_preferred_day_is_scored_higher():
    venues = [venue(capacity=200)]
    preferred = session(expected=100, days=("wed",))

    result = smart_allocate(venues, [preferred])

    assert len(result.allocations) == 1
    assert result.allocations[0].day == "wed"
    assert "preferred day" in result.allocations[0].explanation
    wed_score, wed_components = score_candidate(
        preferred, venues[0], "wed", 8, [], {venues[0].id: venues[0]}
    )
    mon_score, mon_components = score_candidate(
        preferred, venues[0], "mon", 8, [], {venues[0].id: venues[0]}
    )
    assert wed_components["day_pref"] == 1.0
    assert mon_components["day_pref"] == 0.0
    assert wed_score > mon_score


def test_tight_fit_beats_oversized_venue():
    venues = [
        venue(1, "Small", capacity=100, building_id=1),
        venue(2, "Huge", capacity=300, building_id=1),
    ]

    result = smart_allocate(venues, [session(expected=90)])

    assert len(result.allocations) == 1
    assert result.allocations[0].venue_id == 1
    assert "90% seat fit" in result.allocations[0].explanation


def test_unallocatable_case_returns_specific_reason():
    venues = [venue(1, "CLAB1", capacity=80, venue_type="lab", facilities=("Computers", "Projector"))]
    impossible = session(
        code="CSC499",
        expected=150,
        required_type="lab",
        facilities=("Computers", "Projector"),
    )

    result = smart_allocate(venues, [impossible])

    assert result.allocations == []
    reason = result.unallocated[0].reason
    assert "computer lab" in reason
    assert "capacity >= 150" in reason


def test_smart_allocate_is_deterministic():
    venues = [
        venue(1, "LT1", capacity=100, building_id=1),
        venue(2, "LT2", capacity=300, building_id=2),
        venue(3, "CLAB1", capacity=60, venue_type="lab", facilities=("Computers",)),
    ]
    sessions = [
        session(code="CSC101", expected=90, duration=2, days=("mon",)),
        session(code="MTH101", lecturer=2, expected=150, duration=3),
        session(code="CSC201", lecturer=3, expected=55, required_type="lab", facilities=("Computers",)),
        session(code="STA101", lecturer=4, expected=80, duration=1),
    ]

    first = smart_allocate(venues, sessions)
    second = smart_allocate(venues, sessions)

    assert first.allocations == second.allocations
    assert first.unallocated == second.unallocated
    stable_metrics = lambda metrics: {k: v for k, v in metrics.items() if k != "runtime_ms"}
    assert stable_metrics(first.metrics) == stable_metrics(second.metrics)


def test_find_clashes_detects_hand_built_clashes():
    shared_session = session()
    first = AllocationResult(shared_session, 1, "mon", 8, 10, 0.0, "first")
    overlapping = AllocationResult(shared_session, 1, "mon", 9, 11, 0.0, "second")
    adjacent = AllocationResult(shared_session, 2, "mon", 10, 12, 0.0, "adjacent")

    clashes = find_clashes([first, overlapping])

    assert {clash["type"] for clash in clashes} == {"venue", "lecturer", "course"}
    assert find_clashes([first, adjacent]) == []


def test_first_fit_runs_and_yields_no_clashes():
    venues = [
        venue(2, "LT2", capacity=300, building_id=2),
        venue(1, "LT1", capacity=100, building_id=1),
    ]
    sessions = [
        session(code="CSC101", expected=90, duration=2),
        session(code="MTH101", lecturer=2, expected=150, duration=2),
        session(code="STA101", lecturer=2, expected=80, duration=1),
    ]

    result = first_fit_allocate(venues, sessions)

    assert len(result.allocations) == 3
    assert result.unallocated == []
    assert result.metrics["clash_count"] == 0
    assert all(placed.score == 0.0 for placed in result.allocations)
    assert all(placed.explanation for placed in result.allocations)
    # First venue in name order is tried first, regardless of fit.
    assert result.allocations[0].venue_id == 1


def test_every_allocation_has_an_explanation():
    venues = [venue(capacity=200, facilities=("Projector",))]
    sessions = [session(expected=90, facilities=("Projector",), days=("tue",))]

    result = smart_allocate(venues, sessions)

    placed = result.allocations[0]
    assert placed.score > 0
    assert placed.explanation.startswith("LT1 (cap 200) for 90 students")
