# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu — MAAUN/23/CSC/0011  
**Status:** Phase 7 complete (polish and handover), with the Phase 6.5 UI redesign shipped. See `AGENTS.md` for the phase plan.

SLVAS allocates lecture venues automatically using explicit rules, detects clashes
instantly, explains every decision, and reports how well space is used. It replaces
manual semester timetabling with a one-click, testable, explainable workflow.

## Quick start (one command, Windows PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_demo.ps1
.\.venv\Scripts\python.exe manage.py runserver
```

The script creates `.venv` if missing, installs pinned requirements, migrates,
seeds deterministic demo data, creates the admin superuser **only if none exists**,
generates the active smart timetable, and prints the URLs and logins. It is safe to
run twice. Then open <http://127.0.0.1:8000/> (staff) or
<http://127.0.0.1:8000/public/> (students, no login).

## Impact numbers (from `docs/results/comparison.csv`)

Measured on the seeded dataset with the read-only `compare_algorithms()` service:

| Metric | Smart | First-Fit |
|---|---:|---:|
| Allocated sessions | 137 | 137 |
| Unallocated sessions | 2 | 2 |
| Clashes | 0 | 0 |
| Seat utilisation | 77.31% | 68.32% |
| Wasted seats | 6,635 | 11,245 |
| Room-hour utilisation | 41.17% | 41.17% |
| Runtime (ms) | 2395.39 | 311.71 |

Smart improves seat utilisation by **8.99 percentage points** and cuts wasted
seats by **4,610**, with zero clashes. The extra runtime is the cost of
evaluating and scoring every feasible slot. Runtime is machine-dependent;
allocation and utilisation figures are deterministic for the seed data. Full
definitions and reproduction commands are in `docs/evaluation.md`.

## Features

- **Roles:** Admin (timetable officer) and Lecturer; anonymous public student page.
- **Data management:** buildings, venues (capacity, type, facilities, maintenance),
  courses, lecturers, session requests; search, filters and validation.
- **Smart allocation:** seven hard constraints plus weighted soft scoring
  (`0.5*fit + 0.2*day_pref + 0.2*proximity + 0.1*spread`), deterministic greedy
  most-constrained-first order, and a stored “Why this venue?” explanation for every
  placement. Unallocatable sessions keep a specific reason.
- **Baseline:** unscored `first_fit_allocate()` for a read-only Smart vs First-Fit
  comparison on the dashboard.
- **Timetable UI:** weekly grid by venue/lecturer/course with a sticky day header
  and time column, week selector, CSV export, clash outlines, legend, and a
  sectioned detail dialog.
- **Manual override:** live HTMX clash check with plain-English violations and
  scored alternatives; clashing saves are blocked server-side in a transaction.
- **Bookings:** lecturer extra-class requests with live free-venue suggestions;
  admin approve/reject queue; approved classes appear on the grid in their week.
- **Analytics:** connected KPI strip, utilisation/peak-hour/fit charts, most/least
  used venues, and the comparison panel.
- **Public student timetable:** `/public/` shows only course code, title, venue,
  building, day and time; GET-only, print stylesheet, no staff-only fields.
- **Polish and handover:** custom 403/404/500 pages, offline vendored assets,
  accessible forms and focus rings, password change, environment-based config,
  and a token/component design system documented in `docs/design/`.

## Tech stack

- Django 5.2 + SQLite (Python 3.10+)
- Django templates, Tailwind CSS (vendored play script for the demo), HTMX,
  Chart.js, Public Sans woff2 — all local under `static/vendor/`
- pytest + pytest-django
- Pure allocation engine (`allocation/engine.py`) with no Django imports

The Tailwind play script is acceptable for this offline demo; a production build
would compile a small CSS file with the Tailwind CLI. No other frontend service is
required to run the project.

## Manual setup (alternative to the script)

Requires Python 3.10+ (3.12 recommended).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_data
.\.venv\Scripts\python.exe manage.py generate_timetable --algorithm smart
.\.venv\Scripts\python.exe manage.py runserver
```

`seed_demo_data` creates the demo admin (`admin` / `Admin123!`) and 14 lecturers
(`lecturer1`..`lecturer14` / `Lecturer123!`). To create a different admin account
instead, run `python manage.py createsuperuser` before or after seeding (superusers
are created with the `admin` role automatically).

If PowerShell blocks activation scripts, use `Set-ExecutionPolicy -Scope Process
-ExecutionPolicy Bypass` for the current session, or call
`.\.venv\Scripts\python.exe` directly as shown.

## Demo logins

| Role | Username | Password |
|---|---|---|
| Admin / timetable officer | `admin` | `Admin123!` |
| Lecturer | `lecturer1` | `Lecturer123!` |

Students do not log in; they use `/public/`. **Change these demo passwords before
using the project anywhere beyond a local demo.** Signed-in users can change their
own password from the user menu → **Change password**.

## Useful commands

```powershell
# Data
python manage.py seed_demo_data
python manage.py seed_demo_data --reset
python manage.py generate_timetable --algorithm smart
python manage.py generate_timetable --algorithm first_fit --no-activate

# Evaluation
python manage.py weight_experiment
python -m pytest -q

# Checks
python manage.py check
python manage.py check --deploy
python manage.py makemigrations --check
```

`weight_experiment` rewrites `docs/results/weight_sensitivity.csv` and `.md`.
The committed sensitivity table is:

| Preset | Allocated | Unallocated | Clashes | Seat utilisation % | Wasted seats | Preferred-day % | Same-building % | Different-days % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| default | 137 | 2 | 0 | 77.31 | 6635 | 91.67 | 94.67 | 36.23 |
| fit-heavy | 137 | 2 | 0 | 77.35 | 6655 | 83.33 | 79.55 | 82.61 |
| proximity-heavy | 137 | 2 | 0 | 71.6 | 10085 | 70.83 | 100.0 | 42.03 |
| day-pref-heavy | 137 | 2 | 0 | 74.05 | 8605 | 93.75 | 97.62 | 43.48 |
| spread-heavy | 137 | 2 | 0 | 75.18 | 7755 | 66.67 | 83.72 | 100.0 |
| equal | 137 | 2 | 0 | 72.79 | 9095 | 89.58 | 91.8 | 84.06 |
| first_fit | 137 | 2 | 0 | 68.32 | 11245 | 18.75 | 56.18 | 42.03 |

Source: `docs/results/weight_sensitivity.md`. The default weights were not changed
in Phase 7.

## Configuration

`DJANGO_SECRET_KEY`, `DJANGO_DEBUG` and `DJANGO_ALLOWED_HOSTS` are read from the
environment; see `.env.example`. Without them the app uses safe offline-demo
defaults (`DEBUG=True`, localhost hosts, demo-only key). A real key is mandatory
when `DEBUG=False`. HTTPS-only warnings from `check --deploy` are documented and
explained in `docs/security_notes.md`; nothing was weakened to silence them.
No `.env` file is committed.

## Project layout

```text
LVAS/
  config/       settings, urls, WSGI, custom error views
  accounts/     custom User(role), auth forms, role mixin
  venues/       Building, Venue, Facility and CRUD
  courses/      Course, SessionRequest and CRUD
  allocation/   engine.py, services.py, models, staff views, public view
  dashboard/    metrics, charts, read-only comparison
  seed/         seed_demo_data management command
  templates/    base/public/error layouts and all screens
  static/       css, favicon, vendor assets (Tailwind, HTMX, Chart.js, Public Sans)
  tests/        pytest suites and shared fixtures
  docs/         design docs, audit, evaluation and results
  scripts/      setup_demo.ps1
```

## Documentation index

- `docs/erd.md` — entity–relationship diagram (Mermaid)
- `docs/engine_flowchart.md` — smart allocator flowchart, 7 constraints, 4 weights
- `docs/architecture.md` — layered architecture and app layout
- `docs/use_cases.md` — Admin, Lecturer and Student use cases
- `docs/evaluation.md` — measured results and exact reproduction commands
- `docs/demo_script.md` — 7-minute defence walkthrough
- `docs/ui_audit.md` — screen-by-screen empty/error/loading audit
- `docs/design/design_system.md` — palette, type scale, components and contrast ratios
- `docs/design/conformance.md` — item-by-item redesign conformance with file references
- `docs/design/redesign_proof.md` — final commands, screenshots and test-change record
- `docs/security_notes.md` — environment config, CSRF, `check --deploy` reasoning
- `docs/limitations.md` — honest MVP limits and future work
- `docs/results/` — committed comparison and weight-sensitivity data

## Limitations

Greedy allocation is fast and explainable but not globally optimal; results use one
synthetic dataset; regenerating does not automatically rebook approved extra
classes; only one semester is active at a time; notifications, portal integration
and multi-campus support are out of scope. See `docs/limitations.md`.

## Screenshots

Captured at 1440px width from the offline demo and stored in `docs/screenshots/`.
They show the shipped Phase 6.5 redesign: self-hosted Public Sans, the ink/cobalt/
`#F4F6FA` token set, the shared component layer, and the restyled staff and public
screens.

| Filename | Screen |
|---|---|
| `01-login.png` | Split-panel sign-in page |
| `02-dashboard.png` | Admin dashboard: connected KPI strip, charts and comparison run |
| `03-timetable-by-venue.png` | Weekly grid by venue with GST101 blocks in the 500-seat hall |
| `04-timetable-by-lecturer.png` | Weekly grid by lecturer |
| `05-manual-edit-clash.png` | Manual edit dialog with live clash feedback and alternatives |
| `06-booking-queue.png` | Admin approval queue |
| `07-venues-list.png` | Venues list with search and filters |
| `08-course-form.png` | Course form with sectioned, labelled fields |
| `09-public-timetable.png` | Public student timetable |

The full token list and contrast ratios are in `docs/design/design_system.md`;
the item-by-item conformance record is in `docs/design/conformance.md`, and the
screen-by-screen accessibility record is in `docs/ui_audit.md`.
