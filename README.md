# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu — MAAUN/23/CSC/0011

SLVAS allocates lecture venues automatically using explicit rules, detects clashes,
explains every decision, and reports how well space is used. This repository is being
built phase by phase according to `AGENTS.md`; **Phase 0 (setup) is complete**.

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
(default: `lecturer`). The standard `createsuperuser` command does not prompt for
`role`, so set it explicitly:

```powershell
.\.venv\Scripts\python.exe manage.py shell -c "from accounts.models import User; User.objects.create_superuser(username='officer', email='officer@example.edu', password='choose-a-strong-password', role='admin')"
```

Alternatively, run `python manage.py createsuperuser` and then open
<http://127.0.0.1:8000/admin/> and set **Role = Admin** on the user record.

A local demo superuser already exists in `db.sqlite3` (`admin` / `Admin123!`).
Change this password before using the project anywhere beyond a local demo.

To rebuild the database from scratch, delete `db.sqlite3` and re-run `migrate`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

`pytest.ini` points pytest-django at `config.settings`. Phase 0 includes two tests
for the login page and the anonymous dashboard redirect.

## Current state

- Custom `accounts.User` with `role`, registered in the Django admin
- Base layout with sidebar, top bar/user menu, Tailwind palette, HTMX and Inter
- Admin-only sidebar items: Venues, Settings
- Styled login page and a dashboard shell with four placeholder KPI cards
- Navigation items for unbuilt screens are present but disabled until their phases

## Layout

```
config/       settings, urls
accounts/     custom user + role
venues/       Building, Venue, Facility (Phase 1)
courses/      Course, SessionRequest (Phase 1)
allocation/   engine.py, services.py, Allocation, BookingRequest (Phase 3+)
dashboard/    metrics and charts (Phase 6)
templates/    base.html, registration/login.html, dashboard/home.html
tests/        pytest suite
```
