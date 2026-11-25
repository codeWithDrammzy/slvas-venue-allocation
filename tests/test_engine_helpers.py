"""Pure tests for the manual-override/booking helpers (no Django, no DB)."""

from allocation.engine import (
    AllocationResult,
    SessionData,
    VenueData,
    check_placement,
    passes_hard_constraints,
    smart_allocate,
    suggest_placements,
)


def venue(venue_id=1, name="LT1", capacity=100, venue_type="lecture_hall",
          facilities=(), is_active=True, building_id=1):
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


def session(code="CSC101", lecturer=1, expected=90, required_type="lecture_hall",
            facilities=(), duration=2, days=(), occurrence=0):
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


def placement(placed_session=None, placed_venue=None, day="mon", start=10, end=12):
    return AllocationResult(
        session=placed_session or session(),
        venue_id=(placed_venue or venue()).id,
        day=day,
        start=start,
        end=end,
        score=0.5,
        explanation="existing",
    )


def test_valid_placement_has_no_violations():
    assert check_placement(venue(), session(), "mon", 10, []) == []


def test_check_placement_catches_each_hard_violation():
    required = session(expected=90, facilities=("Projector",), duration=2)
    clashes = [
        placement(placed_venue=venue(is_active=False)),
    ]

    assert any("not active" in item for item in check_placement(
        venue(is_active=False), session(), "mon", 9, []
    ))
    assert any("Capacity 50 < 90 students" in item for item in check_placement(
        venue(capacity=50), session(), "mon", 9, []
    ))
    assert any("lab is required" in item for item in check_placement(
        venue(venue_type="seminar_room"), session(required_type="lab"), "mon", 9, []
    ))
    assert any("missing Projector" in item for item in check_placement(
        venue(facilities=()), required, "mon", 9, []
    ))
    assert any("08:00-18:00" in item for item in check_placement(
        venue(), session(duration=3), "mon", 17, []
    ))
    assert any("not a weekday" in item for item in check_placement(
        venue(), session(), "sun", 9, []
    ))
    assert any(
        "LT1 is already booked 10:00-12:00 by CSC101" in item
        for item in check_placement(venue(), session(), "mon", 10, clashes)
    )
    other_venue = placement(
        placed_venue=venue(2, "LT2"), placed_session=session(code="MTH101"), start=11
    )
    assert any(
        "Lecturer is already teaching MTH101" in item
        for item in check_placement(venue(3, "LT3"), session(), "mon", 10, [other_venue])
    )
    other_course = placement(
        placed_venue=venue(2, "LT2"),
        placed_session=session(code="CSC101", lecturer=2, occurrence=1),
        start=11,
    )
    assert any(
        "CSC101 already has a session" in item
        for item in check_placement(venue(3, "LT3"), session(), "mon", 10, [other_course])
    )


def test_check_placement_and_allocator_agree_on_rulings():
    venues = [venue(), venue(2, "LT2", capacity=60)]
    existing = [placement(placed_venue=venues[0], start=9, end=11)]
    checked = session()

    for candidate_venue in venues:
        for day in ("mon", "tue"):
            for start in range(8, 17):
                valid = check_placement(candidate_venue, checked, day, start, existing) == []
                assert valid == passes_hard_constraints(
                    candidate_venue, checked, day, start, existing
                )

    # A candidate the allocator cannot place is rejected by the helper too.
    result = smart_allocate([venues[1]], [session(expected=90)])
    assert result.allocations == []
    assert check_placement(venues[1], session(expected=90), "mon", 9, [])


def test_ignore_excludes_the_placement_being_moved():
    own = placement(placed_session=session(), placed_venue=venue(2, "LT2"), start=11)
    target = session()

    before = check_placement(venue(3, "LT3"), target, "mon", 10, [own])
    after = check_placement(venue(3, "LT3"), target, "mon", 10, [own], ignore=own)

    assert any("Lecturer is already teaching" in item for item in before)
    assert any("CSC101 already has a session" in item for item in before)
    assert after == []

    # The session object is also accepted as an ignore key.
    assert check_placement(venue(3, "LT3"), target, "mon", 10, [own], ignore=target) == []


def test_suggestions_are_valid_ranked_limited_and_deterministic():
    venues = [venue(1, "LT1", capacity=500), venue(2, "LT2", capacity=100)]
    busy = [placement(placed_venue=venues[1], day="mon", start=9, end=11)]
    checked = session(expected=90, days=("tue",), occurrence=1)

    first = suggest_placements(venues, checked, busy, limit=5)
    second = suggest_placements(venues, checked, busy, limit=5)

    assert first == second
    assert 0 < len(first) <= 5
    assert all(
        check_placement(
            next(item for item in venues if item.id == option.venue_id),
            checked,
            option.day,
            option.start,
            busy,
        )
        == []
        for option in first
    )
    assert all(first[index].score >= first[index + 1].score
               for index in range(len(first) - 1))
    assert all(option.explanation for option in first)
    assert suggest_placements(venues, checked, busy, limit=0) == []


def test_top_suggestion_matches_smart_allocate():
    venues = [venue(1, "LT1", capacity=500), venue(2, "LT2", capacity=100)]
    checked = session(expected=90, days=("wed",), occurrence=1)

    best = suggest_placements(venues, checked, [], limit=1)[0]
    chosen = smart_allocate(venues, [checked]).allocations[0]

    assert (best.venue_id, best.day, best.start, best.end) == (
        chosen.venue_id, chosen.day, chosen.start, chosen.end
    )
    assert best.explanation == chosen.explanation
