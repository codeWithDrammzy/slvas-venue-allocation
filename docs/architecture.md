# Architecture

```mermaid
flowchart TD
    subgraph Presentation[Templates and browser]
        T[Django templates + Tailwind + HTMX]
        JS[Chart.js / small inline handlers]
    end
    subgraph Web[Views and URLs]
        V[accounts / venues / courses / allocation / dashboard views]
        P[allocation/public_views.py<br/>GET-only student view]
        E[config/error_views.py<br/>403, 404, 500]
    end
    subgraph Services[Service layer]
        S[allocation/services.py<br/>ORM -> engine data, persistence, metrics, bookings]
        DS[dashboard/services.py<br/>read-only metric rows]
    end
    subgraph Pure[Pure engine - no Django imports]
        ENG[allocation/engine.py<br/>constraints, scoring, greedy, first_fit, metrics]
    end
    subgraph Data[Persistence]
        ORM[Django ORM models<br/>SQLite]
    end

    T --> V
    T --> P
    T --> E
    V --> S
    P --> S
    V --> DS
    S --> ENG
    DS --> ENG
    S --> ORM
    DS --> ORM
    JS --> T
```

## Layering rules

- Templates never query the ORM; views pass explicit context dictionaries.
- Views call the thin service layer; they do not import engine internals for
  allocation decisions.
- `allocation/engine.py` has no Django imports. It operates on frozen dataclasses
  and is unit-tested directly with pytest.
- The service layer is the only place that persists runs, allocations, manual
  edits and booking decisions, and the only place that re-checks a manual edit
  before saving.
- The public view whitelists fields into plain dictionaries before passing them to
  the shared grid partial, so staff-only fields cannot leak into student HTML.
- Front-end assets are vendored under `static/vendor/` and referenced with
  `{% static %}`. No template contains a CDN URL.

## App layout

```text
slvas/
  config/            settings, urls, WSGI, custom error views
  accounts/          custom User(role), auth forms, role mixin
  venues/            Building, Venue, Facility + CRUD views
  courses/           Course, SessionRequest + CRUD views
  allocation/        engine.py, services.py, models, staff views, public view
  dashboard/         metrics, comparison, charts
  seed/              seed_demo_data management command
  templates/         base/public/error layouts and all screens
  static/            css/slv.css, favicon.svg, vendor/ (Tailwind, HTMX, Chart.js, Public Sans)
  tests/             pytest suites, shared fixtures, test URLconf
  docs/              ERD, flowchart, architecture, use cases, evaluation, audit
  docs/results/      committed comparison and weight-sensitivity results
  scripts/           setup_demo.ps1 (one-command offline demo)
```

## Request flows

| Flow | Path |
|---|---|
| Generate timetable | Admin clicks **Generate** → `GenerateTimetableView` → `generate_timetable()` → `smart_allocate()` → `TimetableRun` + children → toast with metrics. |
| Live manual-edit check | HTMX → `validate_allocation_edit` → `check_placement()` + `suggest_placements()` → HTML fragment with violations/alternatives. Save repeats the check transactionally. |
| Booking approval | Admin queue → `BookingApproveView` → re-validate against weekly allocations and approved bookings → set `venue`, `status`, `decided_by`, `decided_at`. |
| Public timetable | Anonymous GET `/public/` → `student_timetable()` → active run + approved bookings for week → whitelisted blocks → shared `_week_grid.html` with `public_mode=True`. |
| Dashboard metrics | Read active run → recompute from `Allocation` rows → `compute_metrics()` → KPI cards, Chart.js charts, read-only comparison panel. |
