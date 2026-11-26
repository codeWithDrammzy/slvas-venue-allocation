# UI and accessibility audit (Phase 7 + Phase 6.5 redesign)

Audit scope: every rendered list, form, timetable, public and error screen.
`E` = empty state, `Err` = error state (field errors and/or global toast),
`Load` = loading state.

## Screen audit

| Screen (template) | E | Err | Load | Notes |
|---|---|---|---|---|
| Sign in (`registration/login.html`) | n/a | Yes | Yes | Split ink-900 brand panel and form card; field/form errors in an alert; submit shows “Working…”. |
| Admin dashboard (`dashboard/home.html`) | Yes | Yes | Yes | Empty run card; connected KPI strip, chart cards and comparison panel with its own spinner. |
| Lecturer dashboard (`dashboard/lecturer.html`) | Yes | Yes | Yes | Empty published message; connected KPI strip and global indicator. |
| Timetable (`timetable/timetable.html`) | Yes | Yes | Yes | Week stepper, segmented views, sticky grid, legend, sectioned detail dialog, generate confirmation and clash badges. |
| Venues list (`venues/venue_list.html`) | Yes | Yes | Yes | Filter-specific empty message; toolbar, sticky table header and "Showing X-Y of N" footer. |
| Venue form (`venues/venue_form.html`) | n/a | Yes | Yes | Sectioned fields with helper/error text and sticky action bar. |
| Buildings & facilities (`venues/setup_list.html`) | Yes | Yes | Yes | Empty list card; submit state. |
| Courses list (`courses/course_list.html`) | Yes | Yes | Yes | Role-aware empty message; toolbar and showing footer. |
| Course form (`courses/course_form.html`) | n/a | Yes | Yes | Two-column course section, session request fields, sticky actions. |
| Course detail / delete (`courses/course_detail.html`, `course_confirm_delete.html`) | Yes | Yes | Yes | Missing session-request empty state; destructive confirmation; submit state. |
| Booking list (`bookings/booking_list.html`) | Yes | Yes | Yes | Empty list card; shared table component. |
| Booking form (`bookings/booking_form.html`) | n/a | Yes | Yes | Sectioned fields, live free-venue suggestions, "no suitable venue" message and submit state. |
| Booking queue (`bookings/booking_queue.html`) | Yes | Yes | Yes | Empty review card; filter toolbar and approve/reject submit state. |
| Public timetable (`public/timetable.html`) | Yes | Yes | Yes | Slim ink-900 header, shared `tt-*` blocks and legend; GET-only, unchanged field whitelist, print stylesheet. |
| Change password (`registration/password_change_form.html`, `password_change_done.html`) | n/a | Yes | Yes | Shared `.form-section` / `.form-stack` / `.form-actions` layout with built-in validation errors. |
| 403 / 404 / 500 (`errors/`) | n/a | Yes | n/a | Shared public header, muted numeric code and two recovery actions. |

## Fixes made in Phase 7

| Finding | Fix |
|---|---|
| No favicon | Added `static/favicon.svg`, linked in every layout. |
| No page-specific titles / viewport | All layouts set `<title>Page · SLVAS</title>` and a viewport meta tag. |
| External CDN URLs in templates | Replaced with `{% static %}` references to vendored assets; grep for `http(s)://` in templates and CSS is clean. |
| No visible keyboard focus ring | Added `:focus-visible` in `static/css/slv.css` and control focus rings in `components.css`. |
| Small accent/success text below 4.5:1 | Replaced the old low-contrast teal/green text with cobalt-hover, success, warning and danger text on matching soft fills. The smallest recorded pair is 4.72:1; full table in `docs/design/design_system.md`. |
| Missing loading state on ordinary forms | A submit listener disables the submit button and shows "Working…"; HTMX forms keep their indicators. |
| Duplicate `id="generate-modal"` on the empty timetable | Generate controls render only once; tests assert unique ids on rendered pages. |
| No print layout for the public timetable | Added a landscape print stylesheet and "Print / Save as PDF" button. |
| Icon-only buttons without names | Dismiss button, grid blocks and charts have `aria-label`; tests check labels and unique ids. |

## Phase 6.5 main redesign

| Area | Change |
|---|---|
| Architecture | Raw values live in `static/css/tokens.css`; all shared component rules live in `static/css/components.css`. The three layouts link both files and no longer duplicate rules in `<style type="text/tailwindcss">` blocks; there is no `@layer components` or `@apply`. |
| Palette | Replaced the earlier `#172E6B` / `#F5F7FA` draft with the required tokens: ink `#0E1A33` / `#1B2B4D`, muted `#55627A`, cobalt `#2B4FD8` / `#2342B8` / `#EAEFFD`, page `#F4F6FA`, line `#E2E7EF`, text `#0F1A2E`, success `#17784A`, warning `#A15C07`, danger `#B42318`, teal `#0E8A8A` for chart fills only. |
| Shell | Fixed 248px ink sidebar with brand, two nav groups, sprite icons, active indicator, pending badge and initials avatar; page header inside the content area; off-canvas drawer below 1024px. |
| Components | Shared buttons, inputs, badges with dot, 44px sticky-header tables, dialogs, toasts, empty states, connected KPI strip, sectioned forms with sticky actions, and timetable grid rules. |
| Timetable | Sticky day header and time column, 56px rows, hairlines, tinted blocks with a 3px accent bar and ellipsis truncation, manual pencil marker, dashed extra classes, legend and sectioned detail dialog. |
| Font and type | Self-hosted Public Sans woff2 only; 24/32 page title, 16/24 section title, 14/20 body, 12/16 small, 32/36 tabular KPI numerals. Copy is sentence case with icon-only chevrons. |
| Motion | Dialog and toast transitions are 150ms, hovers 120ms; nothing animates on page load and `prefers-reduced-motion` disables motion. |
| Documentation | `README.md`, `docs/design/design_system.md`, `docs/design/conformance.md` and this audit describe the shipped palette and components. Screenshots were recaptured at 1440px width. |

## Verification

- `python -m pytest -q` covers the full suite, including
  `tests/test_ui_polish.py` (shared CSS links, token values, sentence-case copy,
  reduced motion, palette contrast and the absence of old font/CSS references).
- `git grep -n -E "https?://" -- templates/ static/css/` returns no matches.
- A headless Chrome load at 1440px confirmed the computed sidebar/header
  background is `rgb(14, 26, 51)`, the page surface is `rgb(244, 246, 250)`
  and the computed body font is `"Public Sans", ui-sans-serif, system-ui,
  sans-serif`. Offline request logs showed only page-origin `/static/...` loads.
- Every text pair in `docs/design/design_system.md` and all eight timetable
  block palette pairs are ≥ 4.5:1; the smallest is warning text on warning-soft
  at 4.72:1. `tests/test_ui_polish.py` recomputes the block pairs.
- `docs/design/conformance.md` records all 14 redesign items as `Done` with
  file and line references.
