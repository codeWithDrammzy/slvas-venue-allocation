"""Pure tests for the three weight-sensitivity helper metrics."""

from allocation.engine import (
    AllocationResult,
    SessionData,
    VenueData,
    distinct_day_course_percent,
    preferred_day_usage_percent,
    same_building_back_to_back_percent,
)


def _venue(venue_id, building_id):
    return VenueData(
        id=venue_id,
        name=f"V{venue_id}",
        capacity=100,
        venue_type="lecture_hall",
        building_id=building_id,
    )


def _allocation(code, lecturer, day, start, venue_id, days=()):
    session = SessionData(
        course_code=code,
        lecturer_id=lecturer,
        expected_students=60,
        required_type="lecture_hall",
        duration_hours=1,
        preferred_days=tuple(days),
    )
    return AllocationResult(
        session=session,
        venue_id=venue_id,
        day=day,
        start=start,
        end=start + 1,
        score=0.0,
        explanation="",
    )


def test_preferred_day_usage_ignores_sessions_without_a_preference():
    allocations = [
        _allocation("A", 1, "mon", 8, 1, days=("mon",)),
        _allocation("B", 2, "wed", 8, 1, days=("tue",)),
        _allocation("C", 3, "wed", 8, 1, days=("mon", "wed")),
        _allocation("D", 4, "fri", 8, 1),
    ]

    assert preferred_day_usage_percent(allocations) == 66.67


def test_preferred_day_usage_is_zero_without_any_preferences():
    assert preferred_day_usage_percent([_allocation("A", 1, "mon", 8, 1)]) == 0.0


def test_same_building_back_to_back_counts_only_adjacent_pairs():
    venues = [_venue(1, 10), _venue(2, 10), _venue(3, 20)]
    allocations = [
        _allocation("A", 1, "mon", 8, 1),
        _allocation("B", 1, "mon", 9, 2),
        _allocation("C", 1, "mon", 10, 3),
        _allocation("D", 2, "mon", 8, 1),
        _allocation("E", 2, "mon", 11, 3),
    ]

    assert same_building_back_to_back_percent(allocations, venues) == 50.0


def test_same_building_back_to_back_is_zero_without_adjacent_pairs():
    venues = [_venue(1, 10), _venue(2, 20)]
    allocations = [
        _allocation("A", 1, "mon", 8, 1),
        _allocation("B", 1, "mon", 10, 2),
    ]

    assert same_building_back_to_back_percent(allocations, venues) == 0.0


def test_distinct_day_course_percent_uses_courses_as_the_denominator():
    allocations = [
        _allocation("CSC1", 1, "mon", 8, 1),
        _allocation("CSC1", 1, "tue", 8, 1),
        _allocation("CSC2", 2, "mon", 9, 2),
        _allocation("CSC2", 2, "mon", 10, 2),
        _allocation("CSC3", 3, "wed", 8, 1),
    ]

    assert distinct_day_course_percent(allocations) == 66.67


def test_distinct_day_course_percent_is_zero_without_allocations():
    assert distinct_day_course_percent([]) == 0.0
