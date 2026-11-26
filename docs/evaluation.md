# Evaluation

All numbers below are taken from the committed result files in `docs/results/`.
They are measured on the deterministic seed dataset (6 buildings, 13 venues with
12 active, 14 lecturers, 70 courses, 139 requested session occurrences).

## Reproduce the comparison

```powershell
# 1. Fresh data and one active smart run
python manage.py seed_demo_data --reset
python manage.py generate_timetable --algorithm smart

# 2. Read-only, in-memory comparison (does not change the active run)
python manage.py shell -c "from allocation.services import compare_algorithms; [print(k, v) for k, v in compare_algorithms().items()]"
```

The same service backs the dashboard **Run comparison** panel. The committed
snapshot is `docs/results/comparison.csv` / `docs/results/comparison.md`.

| Algorithm | Allocated | Unallocated | Clashes | Seat utilisation % | Wasted seats | Room-hour utilisation % | Runtime (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| smart | 137 | 2 | 0 | 77.31 | 6,635 | 41.17 | 2,395.39 |
| first_fit | 137 | 2 | 0 | 68.32 | 11,245 | 41.17 | 311.71 |

Derived results:

- Smart seat-utilisation gain: **8.99 percentage points**.
- Smart wasted-seat reduction: **4,610 seats**.
- Smart runtime overhead: **2,083.68 ms** on the measurement machine. Runtime is
  inherently machine-dependent; allocation counts, clashes and utilisation are
  deterministic for the same seed data.
- Both algorithms leave the same two `CSC499` occurrences unallocated: no active
  computer lab seats 150 students. This is a capacity/inventory limit, not a
  scheduling mistake.
- Room-hour utilisation is identical because both place the same number of booked
  hours (41.17% of 12 active venues × 5 days × 10 hours = 600 available hours).

## Reproduce the weight sensitivity experiment

```powershell
python manage.py weight_experiment
```

The command runs every preset in memory and rewrites
`docs/results/weight_sensitivity.csv` and `docs/results/weight_sensitivity.md`.
It never changes the active run. Weight order is
**fit / day preference / proximity / spread**.

| Preset | Allocated | Unallocated | Clashes | Seat utilisation % | Wasted seats | Preferred-day % | Same-building back-to-back % | Courses on different days % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| default | 137 | 2 | 0 | 77.31 | 6,635 | 91.67 | 94.67 | 36.23 |
| fit-heavy | 137 | 2 | 0 | 77.35 | 6,655 | 83.33 | 79.55 | 82.61 |
| proximity-heavy | 137 | 2 | 0 | 71.60 | 10,085 | 70.83 | 100.00 | 42.03 |
| day-pref-heavy | 137 | 2 | 0 | 74.05 | 8,605 | 93.75 | 97.62 | 43.48 |
| spread-heavy | 137 | 2 | 0 | 75.18 | 7,755 | 66.67 | 83.72 | 100.00 |
| equal | 137 | 2 | 0 | 72.79 | 9,095 | 89.58 | 91.80 | 84.06 |
| first_fit | 137 | 2 | 0 | 68.32 | 11,245 | 18.75 | 56.18 | 42.03 |

Interpretation:

1. Allocation count, unallocated count and clash count are invariant across all
   presets: the hard constraints, not the weights, decide feasibility.
2. `fit-heavy` has the highest seat utilisation (77.35%), but `default` wastes the
   fewest seats (6,635) because the two metrics are computed differently (mean
   per-session fit vs. a raw seat count).
3. Each soft objective responds to its own weight: `day-pref-heavy` reaches 93.75%
   preferred-day adherence, `proximity-heavy` reaches 100% same-building
   back-to-back placements, and `spread-heavy` reaches 100% course-day spread.

## Metric definitions

| Metric | Definition |
|---|---|
| Clash count | `find_clashes()` over the final allocations (venue/lecturer/course overlaps), never allocator bookkeeping. |
| Seat utilisation % | Mean of `min(1, expected_students / capacity)` over placed sessions × 100. |
| Wasted seats | Sum of `capacity - expected_students` over placed sessions. |
| Room-hour utilisation % | Booked hours ÷ (active venues × 5 days × 10 hours) × 100. |
| Unallocated sessions | Requests that failed all hard constraints, each with a diagnosis reason. |
| Allocation time | `time.perf_counter()` around the allocator, stored as `runtime_ms`. |

The Phase 7 work did **not** change `WEIGHTS`, `first_fit_allocate()` or any
metric definition.

## Tests supporting the numbers

```powershell
python -m pytest -q tests/test_engine.py tests/test_engine_metrics.py tests/test_comparison.py tests/test_weight_experiment.py --durations=5
```

These assert hard-constraint rejection, determinism, zero clashes, metric
definitions, read-only comparison and reproducible weight presets.
