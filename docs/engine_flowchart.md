# Allocation engine flowchart

`allocation/engine.py` is pure Python: no Django imports, no database access.
Views call `allocation/services.py`, which converts ORM rows into `VenueData`
and `SessionData`, calls the engine, and persists the result.

```mermaid
flowchart TD
    A[smart_allocate venues sessions weights=WEIGHTS] --> B[Sort sessions by difficulty]
    B --> B1[-expected_students<br/>-facility count<br/>-duration<br/>course code, occurrence]
    B1 --> C[For each session]
    C --> D[Enumerate day, start, venue candidates<br/>08:00-18:00, Mon-Fri]
    D --> E{passes_hard_constraints?}
    E -- no --> F[Discard candidate]
    E -- yes --> G[score_candidate<br/>four components x weights]
    G --> H[Add candidate with deterministic sort key<br/>-score, day order, start, venue name, id]
    H --> I{More candidates?}
    I -- yes --> D
    I -- no --> J{Candidate list empty?}
    J -- yes --> K[diagnose_failure<br/>first failing reason]
    K --> L[UnallocatedResult]
    J -- no --> M[Pick best candidate]
    M --> N[build_explanation<br/>fit %, facilities, building, day preference]
    N --> O[AllocationResult]
    L --> P[compute_metrics]
    O --> P
    P --> Q[EngineOutput: allocations, unallocated, metrics<br/>clash_count from find_clashes]
```

## Seven hard constraints

Every candidate must pass all seven named functions in
`passes_hard_constraints()` (plus day/time bounds).

| # | Function | Rule |
|---:|---|---|
| 1 | `venue_is_active` | Venue is active (not under maintenance). |
| 2 | `venue_has_capacity` | `venue.capacity >= session.expected_students`. |
| 3 | `venue_type_matches` | Venue type equals the required type (Lecture Hall / Lab / Seminar Room). |
| 4 | `venue_has_required_facilities` | Venue contains every required facility. |
| 5 | `venue_is_free_for_duration` | No overlapping allocation in that venue for the whole duration. |
| 6 | `lecturer_is_free_for_duration` | Lecturer has no other session overlapping in the same slot. |
| 7 | `course_has_no_overlapping_session` | The course has no other occurrence at that time (no self-clash). |

`check_placement()` calls the same seven functions but reports *all* violations in
plain English for manual-edit live checks; the server repeats it inside a
transaction before saving an edit.

## Four score components

Computed only for candidates that pass all hard constraints. Each component is
in `[0, 1]`; the weighted sum is rounded to six decimals.

| Component | Weight | Meaning |
|---|---:|---|
| `fit` | 0.5 | `min(1, expected_students / capacity)` — penalises wasted seats. |
| `day_pref` | 0.2 | `1` when the day is preferred (or no preference exists), otherwise `0`. |
| `proximity` | 0.2 | `1` for a back-to-back class in the same building as the lecturer's previous session that day; `0` otherwise; `0.5` neutral when the lecturer has no session that day. |
| `spread` | 0.1 | `1` when the course has no other session on that day, otherwise `0`. |

The default `WEIGHTS` dict is intentionally unchanged in Phase 7:

```python
WEIGHTS = {"fit": 0.5, "day_pref": 0.2, "proximity": 0.2, "spread": 0.1}
```

## Selection, explanation and diagnosis

- Candidates are sorted by `(-score, day_index, start, venue.name, venue.id)`, so
  identical inputs always produce identical output.
- The winner becomes an `AllocationResult` with a human-readable `explanation`
  (for example: chosen venue and capacity, fit percentage, facilities, building
  match and day preference). The UI shows it as **Why this venue?**.
- If no candidate passes, `diagnose_failure()` reports the first blocking reason
  (for example “No lab with capacity >= 150 and Computers is free”). It is stored as
  `UnallocatedSession.reason` and shown in the unallocated panel.

## Baseline

`first_fit_allocate()` uses the same hard constraints but sorts venues by name and
sessions by course code, takes the first feasible slot, and applies no soft score.
It exists only for comparison; the dashboard never changes the active run when it
runs a comparison.
