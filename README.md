# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu — MAAUN/23/CSC/0011

SLVAS allocates lecture venues automatically using explicit rules, detects clashes,
explains every decision, and reports how well space is used. This repository is being
built phase by phase according to `AGENTS.md`; **Phase 1 (data management) is complete**.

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

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

`pytest.ini` points pytest-django at `config.settings`. The suite covers the Phase 0
login/redirect checks plus Phase 1 model validation, CRUD, role permissions and
venue deactivation.

## Current state

- Custom `accounts.User` with `role`; `createsuperuser` produces an admin
- Base layout with sidebar, top bar/user menu, Tailwind palette, HTMX and Inter
- Styled login page and a dashboard shell with four placeholder KPI cards
- Admin: venue list/search/filters, create/edit, deactivate/reactivate (no hard delete)
- Admin: building and facility lists with inline add/edit; course CRUD with session
  request fields on one form and a non-blocking "no suitable venue" warning
- Lecturers: read-only access to their own courses only; other pages return HTTP 403
- Enabled sidebar links: Dashboard, Venues, Courses. Timetable, Bookings and Settings
  remain disabled until their phases

## Layout

```
config/       settings, urls
accounts/     custom user + role
venues/       Building, Venue, Facility models, forms and screens
courses/      Course, SessionRequest models, forms and screens
allocation/   engine.py, services.py, Allocation, BookingRequest (Phase 3+)
dashboard/    metrics and charts (Phase 6)
templates/    base.html, registration/login.html, venues/, courses/, includes/
tests/        pytest suite
```
