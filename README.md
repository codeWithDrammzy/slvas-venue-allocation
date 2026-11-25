# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu — MAAUN/23/CSC/0011

SLVAS allocates lecture venues automatically using explicit rules, detects clashes,
explains every decision, and reports how well space is used. This repository is being
built phase by phase according to `AGENTS.md`; **Phase 3 (allocation engine) is complete**.

## Stack

- Django 5.2 + SQLite
- Django templates, Tailwind CSS (CDN), HTMX (CDN), Chart.js (Phase 6)
- pytest + pytest-django

## Setup on Windows (PowerShell)

Requires Python 3.12 (3.10+ should also work).

```powershell
cd path\to\LVAS

# 1. Create and activate the virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install pinned dependencies
python -m pip install -r requirements.txt

# 3. Create the database schema
python manage.py migrate

# 4. Create an admin account (see below), then start the server
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/> — anonymous requests redirect to `/login/`.

If PowerShell blocks the activation script, either allow it for this session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

or skip activation and call the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

## Creating an admin user

The custom user model (`accounts.User`) has a `role` of `admin` or `lecturer`
(default: `lecturer`). The custom user manager forces `role=admin` for every
superuser, so the standard command is all you need:

```powershell
python manage.py createsuperuser
```

To create a lecturer instead, use the Django admin at
<http://127.0.0.1:8000/admin/> and select **Role = Lecturer**, or create one in
the shell with `User.objects.create_user(..., role='lecturer')`.

A local demo superuser already exists in `db.sqlite3` (`admin` / `Admin123!`).
Change this password before using the project anywhere beyond a local demo.

To rebuild the database from scratch, delete `db.sqlite3` and re-run `migrate`.

## Seed demo data

```powershell
python manage.py seed_demo_data
python manage.py seed_demo_data --reset
```

The command is deterministic and safe to run twice: it creates 6 buildings, 13 venues
(12 active, 1 under maintenance), 14 lecturers (`lecturer1` ... `lecturer14`, password
`Lecturer123!`) and 70 courses with session requests. It prints a summary table with
the demand ratio (251 requested hours / 600 available hours = 41.8%) and the two
deliberate hard cases: `GST101` (480 students, projector + PA, 3 x 3h) and `CSC499`
(a computer lab for 150 students, which cannot be allocated). `--reset` deletes only
seeded records before recreating them; admin users are never deleted.

## Allocation engine (Phase 3)

```powershell
python manage.py generate_timetable --algorithm smart
python manage.py generate_timetable --algorithm first_fit --no-activate
```

`allocation/engine.py` is pure Python (no Django imports). It expands each
`SessionRequest` into weekly occurrences and places them with seven named hard
constraints (active venue, capacity, type, facilities, venue free, lecturer free,
course self-clash) and a weighted soft score
`0.5*fit + 0.2*day_pref + 0.2*proximity + 0.1*spread`. Every allocation stores a
human-readable `explanation`; every failure stores a specific `reason`.
`first_fit_allocate()` is the unscored baseline. Runs are persisted by
`allocation/services.py` as `TimetableRun` rows with `Allocation` and
`UnallocatedSession` children; `--no-activate` archives a run instead of making it
the single active timetable.

Measured on the seeded dataset (137 placed sessions, 2 unplaced `CSC499` occurrences):

| Metric | Smart | First-Fit |
|---|---:|---:|
| Allocated sessions | 137 | 137 |
| Unallocated sessions | 2 | 2 |
| Clashes | 0 | 0 |
| Seat utilisation | 77.31% | 68.32% |
| Wasted seats | 6,635 | 11,245 |
| Room-hour utilisation | 41.17% | 41.17% |
| Runtime | 563.45 ms | 66.18 ms |

Metrics are recomputed from the results by `find_clashes()` and
`compute_metrics()`; clash counts are never taken from allocator bookkeeping.
Room-hour utilisation is identical because both algorithms place the same number
of booked hours. Seat utilisation and wasted seats are percentages/counts over
placed sessions, so the unallocatable lab course is excluded from both.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

`pytest.ini` points pytest-django at `config.settings`. The suite covers the Phase 0
login/redirect checks, Phase 1 model validation/CRUD/permissions, Phase 2 seed
idempotency/reset/calibration, and Phase 3 engine tests (no database) plus seeded-data
integration tests for both algorithms.

## Current state

- Custom `accounts.User` with `role`; `createsuperuser` produces an admin
- Base layout with sidebar, top bar/user menu, Tailwind palette, HTMX and Inter
- Styled login page and a dashboard shell with four placeholder KPI cards
- Admin: venue list/search/filters, create/edit, deactivate/reactivate (no hard delete)
- Admin: building and facility lists with inline add/edit; course CRUD with session
  request fields on one form and a non-blocking "no suitable venue" warning
- Lecturers: read-only access to their own courses only; other pages return HTTP 403
- Deterministic `seed_demo_data` command with `--reset` (6 buildings, 13 venues,
  14 lecturers, 70 courses, two marked hard cases)
- Pure-Python allocation engine with named hard constraints, weighted scoring,
  explanations, clash checker, metrics and a first-fit baseline; runs persisted via
  `generate_timetable` service/command (no UI yet)
- Enabled sidebar links: Dashboard, Venues, Courses. Timetable, Bookings and Settings
  remain disabled until their phases

## Layout

```
config/       settings, urls
accounts/     custom user + role
venues/       Building, Venue, Facility models, forms and screens
courses/      Course, SessionRequest models, forms and screens
allocation/   engine.py (pure Python), services.py, run/allocation models, management command
dashboard/    metrics and charts (Phase 6)
templates/    base.html, registration/login.html, venues/, courses/, includes/
seed/         seed_demo_data management command
tests/        pytest suite
```
