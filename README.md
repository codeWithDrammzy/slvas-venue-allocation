# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu — MAAUN/23/CSC/0011

SLVAS allocates lecture venues automatically using explicit rules, detects clashes,
explains every decision, and reports how well space is used. This repository is being
built phase by phase according to `AGENTS.md`; **Phase 6 (dashboard, comparison and
weight sensitivity) is complete**.

## Stack

- Django 5.2 + SQLite
- Django templates, Tailwind CSS (CDN), HTMX (CDN), Chart.js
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
| Runtime | 1480.18 ms | 151.00 ms |

Metrics are recomputed from the results by `find_clashes()` and
`compute_metrics()`; clash counts are never taken from allocator bookkeeping.
Room-hour utilisation is identical because both algorithms place the same number
of booked hours. Seat utilisation and wasted seats are percentages/counts over
placed sessions, so the unallocatable lab course is excluded from both.

## Using the timetable (Phase 4)

Open <http://127.0.0.1:8000/timetable/> (the **Timetable** sidebar link). If no active
run exists, admins see a **Generate Timetable** call to action and lecturers see a
"no timetable generated yet" message.

- **Generate Timetable** (admin only) asks for confirmation, replaces the active run
  with a new smart run, and reports the metrics in a toast. The same button is on the
  dashboard. Lecturers receive HTTP 403 from the endpoint.
- **View tabs** — *By Venue*, *By Lecturer*, *By Course* — each with a selector.
  The selection is in the URL query string, so views are linkable. Lecturers are
  locked to their own sessions in every view.
- **Weekly grid** — Mon–Fri, 08:00–18:00. Blocks span their full duration, are
  coloured consistently per course, and show the course code, venue or lecturer, and
  time. Click or focus a block and press Enter for course, lecturer, venue/building,
  capacity, expected students, time, score and the stored **Why this venue?**
  explanation. Esc or the backdrop closes the dialog. On tablets the grid scrolls
  horizontally.
- **Unallocated sessions** appears below the grid on every view, showing the course,
  lecturer, student count and reason (admins see all; lecturers only their own).
- **CSV export**: <http://127.0.0.1:8000/timetable/export.csv> downloads the active
  run for today's date, with one row per placement. Admins get all rows, lecturers
  only their own. Cells beginning with `=`, `+`, `-` or `@` are prefixed with `'` to
  block spreadsheet formula injection.

## Manual edits and booking requests (Phase 5)

### Manual edits (admin only)

Open a timetable block and choose **Edit** in the detail dialog. The form shows the
venue, day and start; duration stays fixed by the session. Every change triggers an
HTMX check against `check_placement()` in `allocation/engine.py`:

- a green **No conflicts** message when the move is valid, or
- a red list of every violated hard constraint in plain English, plus up to five
  scored alternatives from `suggest_placements()` that fill the form when clicked.

**Save** stays disabled while any violation is shown. The server re-runs the same
engine check inside `transaction.atomic` before saving, so a stale live check cannot
write a clash. A saved move sets `is_manual`, `edited_by` and `edited_at`, rewrites the
explanation as `Manually assigned by <admin>: <venue>, <Day> HH:00-HH:00`, and
recomputes and stores all run metrics (the clash count comes from `find_clashes()`).
Edited blocks and the detail dialog show a **Manual** badge. The **Generate
Timetable** confirmation now states how many manual edits the new run will discard.

The validation and suggestion helpers are pure Python and share the same hard and
soft rules as `smart_allocate()`, so the engine, the live check and the server-side
save cannot disagree.

### Booking requests

Lecturers use the **Bookings** sidebar link for **My requests** and **New request**.
Course values (students, venue type, facilities) are defaults and may be changed.
Requests are accepted only for the lecturer's own course, on a Mon–Fri date from
today onward, ending by 18:00. The form previews suitable free venues live via
HTMX; if none is free, it offers the nearest times with space. Lecturers can cancel
only their own **pending** requests.

Admins use **Bookings → approval queue** (pending first, with status filter and
lecturer/course search). The queue badge in the sidebar shows the pending count.
**Approve** chooses one of the current suggestions (top score by default) and
re-validates inside a transaction; **Reject** requires a note. Approval availability
combines the active weekly timetable on that weekday and already-approved bookings
on that exact date.

The timetable now has a week selector (**Previous week**, **This week**, **Next
week**). Regular sessions repeat every week; approved bookings appear as
dashed-border **Extra class** blocks only in their week, in *By Venue*, *By
Lecturer* and *By Course*, and in the detail popover. If a later generation or
manual edit makes an approved future booking clash with the weekly timetable, a
red **Conflicts with timetable** badge is computed on the fly (never stored) in
both the queue and the grid.

## Dashboard and evaluation (Phase 6)

Open <http://127.0.0.1:8000/> (the **Dashboard** sidebar link). It always reads the
active run and recomputes metrics from the current `Allocation` rows, so manual edits
are reflected immediately. Clash counts come from `find_clashes()`, never from stored
run metrics.

- **Admin dashboard** — four KPI cards (clashes, seat utilisation, room-hour
  utilisation and unallocated sessions), wasted-seat and pending-booking chips,
  room-hour utilisation by venue, sessions in progress by hour and weekday, seat-fit
  distribution, and the five most/least used venues. Charts use Chart.js, receive
  data through `json_script`, include titles/axis labels/tooltips and have accessible
  text summaries. Without an active run, admins see a **Generate Timetable** call to
  action.
- **Lecturer dashboard** — a separate server-rendered summary limited to that
  lecturer's own sessions, hours, buildings and booking counts. It has no charts or
  comparison controls.
- **Smart vs First-Fit** — the admin-only **Run comparison** button re-runs both
  algorithms in memory on the current data. It shows allocated/unallocated counts,
  clashes, seat utilisation, wasted seats, room-hour utilisation and runtime, with a
  computed delta and plain-English note for each metric, plus a wasted-seats chart.
  Nothing is written to the database and the active run does not change. The same
  numbers are available through **Download comparison CSV**; lecturers get HTTP 403
  on both endpoints.

A measured in-memory comparison on the current seed data returned:

| Metric | Smart | First-Fit |
|---|---:|---:|
| Allocated sessions | 137 | 137 |
| Unallocated sessions | 2 | 2 |
| Clashes | 0 | 0 |
| Seat utilisation | 77.31% | 68.32% |
| Wasted seats | 6,635 | 11,245 |
| Room-hour utilisation | 41.17% | 41.17% |
| Runtime | 1480.18 ms | 151.00 ms |

### Commands

```powershell
python manage.py generate_timetable --algorithm smart
python manage.py weight_experiment
```

`generate_timetable` creates and activates a persisted run for the dashboard.
`weight_experiment` runs six scoring-weight presets plus the unscored `first_fit`
baseline in memory and prints a table. It is read-only on the database and writes
`docs/results/weight_sensitivity.csv` and `docs/results/weight_sensitivity.md`; the
default weights and the baseline are unchanged. Those committed files contain the
full measured table and generated three-sentence summary.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

`pytest.ini` points pytest-django at `config.settings`. The suite covers the Phase 0
login/redirect checks, Phase 1 model validation/CRUD/permissions, Phase 2 seed
idempotency/reset/calibration, Phase 3 engine tests (no database) plus seeded-data
integration tests for both algorithms, Phase 4 timetable pages, role filtering,
generation, CSV export and empty states, Phase 5 engine helpers, manual-edit
revalidation/audit/metrics, booking availability, approvals, cancellations, role
enforcement and grid integration, and Phase 6 live dashboard data/UI, lecturer
isolation, read-only algorithm comparison and the weight experiment. Demo seed data
is shared once per test session and generated runs per module, with per-test rollback,
to keep the full suite under 60 seconds.

## Current state

- Custom `accounts.User` with `role`; `createsuperuser` produces an admin
- Base layout with sidebar, top bar/user menu, Tailwind palette, HTMX and Inter
- Styled login page and a live dashboard with four KPI cards and three Chart.js charts
- Admin: venue list/search/filters, create/edit, deactivate/reactivate (no hard delete)
- Admin: building and facility lists with inline add/edit; course CRUD with session
  request fields on one form and a non-blocking "no suitable venue" warning
- Lecturers: read-only access to their own courses only; other pages return HTTP 403
- Deterministic `seed_demo_data` command with `--reset` (6 buildings, 13 venues,
  14 lecturers, 70 courses, two marked hard cases)
- Pure-Python allocation engine with named hard constraints, weighted scoring,
  explanations, clash checker, metrics and a first-fit baseline; runs persisted via
  `generate_timetable` service/command and the **Generate Timetable** UI action
- Weekly timetable with stable per-course colours, accessible detail dialog,
  unallocated panel and CSV export (admins see all; lecturers only their own)
- Admin-only manual override with live clash check, ranked alternatives, atomic
  server revalidation, audit fields, recomputed metrics and a real manual-edit count
- Lecturer booking requests with live free-venue preview and cancellation; admin
  approval queue with revalidated approve and noted reject
- Week selector and approved extra-class blocks in all three timetable views, with
  on-the-fly conflict badges
- Live admin dashboard with KPIs, utilisation/fit/peak charts, venue rankings and a
  lecturer-only summary; admin-only in-memory comparison panel and CSV
- Read-only weight sensitivity command with committed CSV/Markdown results
- Enabled sidebar links: Dashboard, Timetable, Venues, Courses, Bookings. Settings
  remains disabled until a later phase

## Layout

```
config/       settings, urls
accounts/     custom user + role
venues/       Building, Venue, Facility models, forms and screens
courses/      Course, SessionRequest models, forms and screens
allocation/   engine.py (pure Python), services.py, models, views, booking views/forms/urls, commands
dashboard/    live metrics, charts, comparison panel and CSV
templates/    base.html, registration/login.html, venues/, courses/, timetable/, bookings/, dashboard/, includes/
docs/results/ generated weight sensitivity CSV and Markdown tables
seed/         seed_demo_data management command
tests/        pytest suite
```
