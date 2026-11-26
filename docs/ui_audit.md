# UI and accessibility audit (Phase 7)

Audit scope: every rendered list, form and timetable screen. `E` = empty state,
`Err` = error state (field errors and/or global toast), `Load` = loading state.

## Screen audit

| Screen (template) | E | Err | Load | Notes |
|---|---|---|---|---|
| Sign in (`registration/login.html`) | n/a | Yes | Yes | Field/form errors in an alert; submit button shows “Working…”. |
| Admin dashboard (`dashboard/home.html`) | Yes | Yes | Yes | Empty run card; comparison has its own spinner plus global HTMX indicator. |
| Lecturer dashboard (`dashboard/lecturer.html`) | Yes | Yes | Yes | Empty published message; global indicator and form submit state. |
| Timetable (`timetable/timetable.html`) | Yes | Yes | Yes | Empty/active states, generate confirmation modal, HTMX spinner, conflict badges. |
| Venues list (`venues/venue_list.html`) | Yes | Yes | Yes | Filter-specific empty message; submit state on POST forms. |
| Venue form (`venues/venue_form.html`) | n/a | Yes | Yes | Field-level errors; submit state. |
| Buildings & facilities (`venues/setup_list.html`) | Yes | Yes | Yes | Empty list card; submit state. |
| Courses list (`courses/course_list.html`) | Yes | Yes | Yes | Role-aware empty message; submit state. |
| Course form (`courses/course_form.html`) | n/a | Yes | Yes | Field-level errors; submit state. |
| Course detail / delete (`courses/course_detail.html`, `course_confirm_delete.html`) | Yes | Yes | Yes | Missing session-request empty state; destructive confirmation; submit state. |
| Booking list (`bookings/booking_list.html`) | Yes | Yes | Yes | Empty list card; submit state. |
| Booking form (`bookings/booking_form.html`) | n/a | Yes | Yes | Field errors, live suggestions and “no suitable venue” message; submit state. |
| Booking queue (`bookings/booking_queue.html`) | Yes | Yes | Yes | Empty review card; approve/reject submit state. |
| Public timetable (`public/timetable.html`) | Yes | Yes | Yes | “Not published yet” / “no sessions” messages; submit state; print-friendly. |
| Change password (`registration/password_change_form.html`, `password_change_done.html`) | n/a | Yes | Yes | Built-in validation errors; submit state. |
| 403 / 404 / 500 (`errors/`) | n/a | Yes | n/a | Branded cards with a way back to dashboard/sign in/public timetable. |

## Fixes made in Phase 7

| Finding | Fix |
|---|---|
| No favicon | Added `static/favicon.svg`, linked in every layout. |
| No page-specific titles / viewport | All layouts set `<title>Page · SLVAS</title>` and a viewport meta tag. |
| External CDN URLs in templates | Replaced with `{% static %}` references to vendored assets; grep for `http(s)://` in templates is clean. |
| No visible keyboard focus ring | Added a global `:focus-visible` outline in `static/css/slv.css`; existing control focus rings retained. |
| Small accent/success text below 4.5:1 | Replaced `text-accent` (`#0D9488`, 3.74:1) with `text-teal-700` (`#0F766E`, 5.47:1) and `text-success` (`#16A34A`, 3.30:1) with `text-green-700` (`#15803D`, 5.02:1). Badge colours already use 800-level text on 50-level backgrounds (≥ 7:1). |
| Missing loading state on ordinary forms | A submit listener in `templates/base.html` disables the submit button and shows “Working…”; HTMX forms keep their own indicators and are skipped. |
| Duplicate `id="generate-modal"` on the empty timetable | Generate controls now render only once: in the top bar when a run exists, otherwise in the empty state. Tests assert unique ids on rendered pages. |
| No print layout for the public timetable | Added a landscape print stylesheet and “Print / Save as PDF” button. |
| Icon-only buttons without names | Dismiss-message button, grid blocks and canvas charts have `aria-label`; tests check every labelled control and unique ids. |

## Verification

`python -m pytest -q tests/test_ui_polish.py tests/test_public_timetable.py
tests/test_error_pages.py` covers unique ids, labels, no external asset URLs,
accessible contrast colour usage, the single generate control, and print-ready
markup.

A headless Chrome load of `/public/` was also run with
`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"`.
The page rendered, Tailwind CSS compiled locally, and the Django server log showed
only requests to `/static/...` (Tailwind, HTMX-ready CSS, all three Inter woff2
weights, favicon). The only `http` string in the resulting DOM was a license
comment inside the locally generated Tailwind CSS, not a network request.
