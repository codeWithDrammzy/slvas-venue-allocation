# Smart Lecture Venue Allocation System (SLVAS)

**Student:** Yakubu Adam Adamu | **Matric No:** MAAUN/23/CSC/0011
**Project title:** Design and Implementation of a Smart Lecture Venue Allocation System
**Roles:** Claude = mentor/architect (reviews, decides scope). opencode = developer (builds, tests, reports).

---

## 1. Problem and Impact (keep this visible in the UI and the report)

Universities allocate lecture venues manually. This causes:
- double-booked halls and lecturer clashes,
- small classes in huge halls (wasted seats) and large classes squeezed into small rooms,
- courses needing a projector/computers placed in rooms without them,
- hours of work every semester for the timetable officer.

**SLVAS automatically allocates venues using clear rules, detects clashes instantly, explains every decision, and reports how well the space is used.**

Impact metrics the system must be able to show (these become Chapter 4/5 results):
| Metric | Meaning |
|---|---|
| Clash count | Venue or lecturer double-bookings (target: 0) |
| Seat utilisation % | Enrolled students / venue capacity, averaged over sessions |
| Room-hour utilisation % | Booked hours / available hours per venue |
| Unallocated sessions | Requests that could not be placed (with reason) |
| Allocation time | Seconds for the system vs. a manual/first-fit baseline |

---

## 2. Scope (deliberately NOT too complicated)

### In scope (MVP)
1. **Auth + roles:** Admin (timetable officer), Lecturer. Students get a public read-only timetable page (no login).
2. **Venue management:** name, building, capacity, type (Lecture Hall / Lab / Seminar Room), facilities (projector, AC, PA system, computers, wheelchair access), active/under-maintenance.
3. **Course/session requests:** course code + title, lecturer, expected students, required venue type, required facilities, duration (hours), sessions per week, optional preferred days.
4. **Smart allocation engine** (Section 4): one click "Generate Timetable" for a semester.
5. **Manual override with live clash check:** admin drags/edits an allocation; system warns and suggests alternatives.
6. **Timetable views:** weekly grid by venue, by lecturer, by course. CSV export.
7. **Ad-hoc booking requests:** lecturer requests a make-up/extra class; system suggests free suitable venues; admin approves/rejects.
8. **Analytics dashboard:** the impact metrics above, plus peak-hour chart and most/least used venues.

### Out of scope (do NOT build)
Machine learning, mobile app, email/SMS notifications, payment, integration with a school portal, multi-campus support, student accounts. Mention these as "Future Work" in the report only.

---

## 3. Tech Stack (chosen for simplicity + defendability)

- **Django 5 + SQLite** (one codebase, built-in auth and admin, easy to demo offline)
- **Django templates + HTMX** for interactivity (no separate SPA)
- **Tailwind CSS via CDN** for styling; **Chart.js** for charts
- **pytest + pytest-django** for tests
- The allocation engine lives in `allocation/engine.py` as **pure Python with no Django imports**, so it is unit-testable and easy to explain in the report.

Project layout:
```
slvas/
  config/            # settings, urls
  accounts/          # custom user + role
  venues/            # Building, Venue, Facility
  courses/           # Course, SessionRequest
  allocation/        # engine.py, services.py, models (Allocation, BookingRequest)
  dashboard/         # metrics + charts
  templates/  static/
  tests/
  seed/              # seed_demo_data management command
```

---

## 4. Allocation Engine (the academic core: simple and explainable)

**Time model:** Monday to Friday, hourly slots 08:00 to 18:00 (configurable constant).

**Hard constraints (must pass, otherwise the venue/slot is rejected):**
1. Venue is active.
2. `venue.capacity >= expected_students`.
3. Venue type matches required type.
4. Venue has all required facilities.
5. Venue is free for the whole duration (no overlap).
6. Lecturer has no other session at that time.
7. Course has no other session at that time (no self-clash).

**Soft score (higher is better), computed only for candidates that pass all hard constraints:**
```
score = 0.5 * fit_score        # expected/capacity, closer to 1 = better (penalise waste)
      + 0.2 * day_pref_score   # 1 if on a preferred day
      + 0.2 * proximity_score  # same building as lecturer's previous session that day
      + 0.1 * spread_score     # avoid stacking all sessions of a course on one day
```
Weights live in one config dict so they can be tuned and discussed in the report.

**Algorithm (greedy, most-constrained-first):**
```
1. Sort session requests by difficulty: largest enrollment first, then most facilities required, then longest duration.
2. For each request:
     candidates = all (venue, day, start_time) passing the hard constraints
     if none: mark UNALLOCATED with the first failing reason (e.g. "No hall with capacity >= 450 and projector is free")
     else: pick the highest score, save the Allocation, and store a human-readable reason
           (e.g. "Chosen: LT2 (cap 300) for 270 students: 90% fit, has projector, same building as previous class")
3. Return allocations, unallocated list, and metrics.
```
Every allocation stores an `explanation` string shown in the UI ("Why this venue?"). This is the "smart" part and must not be skipped.

**Baseline for evaluation:** also implement `first_fit()` (take the first venue that passes the hard constraints, no scoring). The dashboard has a "Compare: Smart vs First-Fit" panel. This gives the project measurable results.

---

## 5. Data Model (minimum)

- `User(role: admin|lecturer)`
- `Building(name)`
- `Facility(name)`
- `Venue(name, building FK, capacity, venue_type, facilities M2M, is_active)`
- `Course(code, title, lecturer FK, expected_students, required_type, required_facilities M2M)`
- `SessionRequest(course FK, duration_hours, sessions_per_week, preferred_days)`
- `Allocation(session_request FK, venue FK, day, start_time, end_time, explanation, is_manual)`
- `BookingRequest(lecturer FK, course FK, date, start_time, end_time, expected_students, status: pending|approved|rejected, suggested_venue FK)`

Add DB-level protection where practical (unique/index on venue+day+start) in addition to engine checks.

---

## 6. UI/UX Design System (professional, clean, minimal)

- **Feel:** calm, institutional, data-first. Lots of whitespace, no clutter, no gradients or emojis.
- **Colours:** cobalt `#2B4FD8` (hover `#2342B8`, soft `#EAEFFD`), ink `#0E1A33` / `#1B2B4D`, muted `#55627A`, page `#F4F6FA`, card `#FFFFFF`, line `#E2E7EF`, text `#0F1A2E`, success `#17784A`, warning `#A15C07`, danger `#B42318`; teal `#0E8A8A` is chart fills only. Full ratios and rules are in `docs/design/design_system.md`.
- **Type:** Public Sans (self-hosted woff2). Page title 24px semibold, section 18px, body 14-16px.
- **Layout:** left sidebar (Dashboard, Timetable, Venues, Courses, Bookings, Settings) + top bar with user menu. Content in a max-width container with cards.
- **Components:** consistent buttons (primary/secondary/danger), tables with sticky headers + search + filters, status badges, modal forms, toast messages.
- **Timetable grid:** days as columns, hours as rows, coloured blocks per course, hover shows venue, lecturer, and "Why this venue?". Clash cells outlined in red.
- **Every screen needs:** empty state with a clear call to action, loading indicator for generation, friendly error messages, keyboard-accessible forms, and responsive down to tablet.
- **Dashboard first view:** 4 KPI cards (Clashes, Seat utilisation, Room-hour utilisation, Unallocated), then a utilisation-by-venue bar chart and a peak-hours chart.

---

## 7. Build Phases and Acceptance Criteria

opencode: complete ONE phase at a time. Stop at the end of each phase, run the tests, and report using the format in Section 8. Do not start the next phase until the mentor confirms.

**Phase 0: Setup**
Django project, apps created, base template with sidebar/topbar, Tailwind + HTMX wired, role-based login, `README.md` with run instructions.
*Done when:* `python manage.py runserver` shows a styled login page and, after login, an empty dashboard shell.

**Phase 1: Data management (CRUD)**
Venues, buildings, facilities, courses, session requests. Search/filter on lists. Form validation.
*Done when:* an admin can add/edit/deactivate venues and add courses, and lecturers can only see their own courses.

**Phase 2: Seed data**
`python manage.py seed_demo_data`: about 15 venues (mix of capacities 30-500, types, facilities), about 6 buildings, about 12 lecturers, about 45 courses with realistic enrollments.
*Done when:* one command gives a believable demo dataset.

**Phase 3: Allocation engine (most important)**
`allocation/engine.py` with hard constraints, scoring, greedy algorithm, explanations, `first_fit()` baseline, and metrics calculation. Pytest tests covering: capacity rejection, facility rejection, venue clash, lecturer clash, preferred-day scoring, unallocatable case with reason, and determinism (same input gives same output).
*Done when:* tests pass and generating the seed dataset yields **0 clashes**.

**Phase 4: Timetable UI**
"Generate Timetable" button (with confirmation and progress state), weekly grid by venue/lecturer/course, "Why this venue?" popover, CSV export.
*Done when:* an admin can generate and view a full timetable in under 3 clicks.

**Phase 5: Manual override + booking requests**
Edit an allocation with live clash check and suggested alternatives. Lecturer booking requests with suggested free venues, and an admin approve/reject queue.
*Done when:* creating a clashing manual edit is blocked with a clear message, and an approved booking appears on the grid.

**Phase 6: Dashboard and comparison**
KPI cards, charts, and the Smart vs First-Fit comparison table.
*Done when:* numbers on the dashboard match what the tests compute for the same data.

**Phase 7: Polish and handover**
Empty/error states, favicon and title, public read-only student timetable page, final README with screenshots, a `docs/` folder with an ERD and algorithm flowchart (Mermaid is fine).
*Done when:* a fresh clone plus 3 commands runs the full demo.

---

## 8. Working Rules for opencode

1. Small, reviewable steps. Commit after each logical unit with a clear message (`feat:`, `fix:`, `test:`).
2. Keep the engine free of Django imports. Views call a thin service layer.
3. No new dependencies beyond Section 3 without asking the mentor.
4. Write tests with the feature, not after. Never delete or weaken a failing test to make it pass; fix the cause.
5. No hard-coded demo data in views or templates; it belongs in the seed command.
6. Follow the design system in Section 6. Do not invent a different look.
7. If a requirement is unclear or something seems to conflict, ask instead of guessing.
8. Do not add out-of-scope features (Section 2).

**End-of-phase report format (keep it short):**
```
Phase N complete.
Built: (3-5 bullets)
Tests: X passed / Y total
How to check it: (exact commands + what to click)
Decisions I made: (anything not specified here)
Open questions / risks:
```

---

## 9. Report Mapping (so code and dissertation grow together)

| Chapter | Source material |
|---|---|
| 1 Introduction | Section 1 (problem, aim, objectives, scope, significance) |
| 2 Literature Review | Timetabling/room-allocation problem, greedy vs. constraint-based vs. genetic approaches, existing systems |
| 3 Methodology and Design | Sections 3-6: stack, ERD, use-case diagrams, engine flowchart, UI design |
| 4 Implementation and Results | Phases 0-7 screenshots, test results, Smart vs First-Fit metrics |
| 5 Summary, Conclusion, Recommendation | Impact metrics, limitations, Future Work (Section 2 "out of scope") |

**Objectives to state in Chapter 1:**
1. Analyse the current manual venue allocation process and its problems.
2. Design a rule-based allocation model with hard constraints and a scoring function.
3. Implement a web-based system with timetable, booking, and analytics modules.
4. Evaluate the system against a first-fit baseline using clash count and utilisation metrics.
