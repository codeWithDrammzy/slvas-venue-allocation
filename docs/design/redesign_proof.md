# Phase 6.5 redesign verification record

This file records the evidence for the main UI redesign. It is a verification
record only; it adds no features.

## Commands and results

Run from the repository root in PowerShell, using the project virtualenv:

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q` | `138 passed in 48.38s` |
| `.\.venv\Scripts\python.exe manage.py check` | `System check identified no issues (0 silenced).` |
| `.\.venv\Scripts\python.exe manage.py makemigrations --check` | `No changes detected` |
| `git grep -n -E "https?://" -- templates/ static/css/` | No matches |
| `git grep -n -E "@layer components\|@apply" -- templates/ static/css/` | No matches |
| PNG header check on `docs/screenshots/*.png` | All nine files are exactly `1440x850` |

## Headless browser checks

Chrome was launched with a fresh profile and a 1440×850 device-metrics override.
The computed values reported by the page were:

- `font-family`: `"Public Sans", ui-sans-serif, system-ui, sans-serif`
- body/page background: `rgb(244, 246, 250)`
- sidebar and public-header background: `rgb(14, 26, 51)`
- KPI cells on the dashboard: 4
- timetable `grid-auto-rows`: `56px`; day header and time column: `sticky`
- timetable block accent bar: `3px`
- timetable GST101 blocks in the 500-seat venue: 3
- booking table header: `sticky`; footer: `Showing 1-2 of 2`
- external resource requests on `/public/`: none
- document width fits the 1440px viewport on the checked staff and public screens

The manual-edit capture waited for a live `.form-alert` with at least one
conflict item before saving; the comparison capture waited for the result table
before scrolling the panel into view.

## Screenshots

All files are in `docs/screenshots/` and were recaptured after the final CSS and
copy changes:

1. `01-login.png` — split-panel sign-in
2. `02-dashboard.png` — connected KPI strip, charts and completed comparison run
3. `03-timetable-by-venue.png` — 500-seat hall with GST101 blocks
4. `04-timetable-by-lecturer.png` — lecturer view
5. `05-manual-edit-clash.png` — live clash message and alternatives
6. `06-booking-queue.png` — admin review queue
7. `07-venues-list.png` — search, filters and sticky table
8. `08-course-form.png` — sectioned form with sticky actions
9. `09-public-timetable.png` — read-only student page

## Test assertion and selector changes

No assertion was removed or weakened to hide a failure. The following test
checks were updated to follow the shipped markup:

- `tests/test_ui_polish.py::test_small_text_uses_accessible_contrast_colours`
  now checks `tokens.css`, `components.css` and the design-system contrast rows,
  and forbids the old `text-teal-700`, `text-green-700`, `#0D9488` and `#16A34A`
  values instead of requiring them.
- `tests/test_ui_polish.py::test_error_pages_use_public_sans` now checks
  `css/tokens.css`, `css/components.css`, `.public-header` and `.error-code`,
  and forbids `bg-primary-dark`.
- `tests/test_ui_polish.py::test_password_change_page_uses_new_design` now
  checks `.form-section`, `.form-stack`, `.form-actions` and
  `Choose a new password`, and forbids `bg-primary-dark`.
- `tests/test_ui_polish.py::test_tailwind_config_and_component_layer_are_valid`
  now checks quoted Tailwind palette keys, the two shared CSS links, eight
  shared component selectors, the absence of `@layer components` / `@apply`,
  and `.print-full .timetable-grid` in the print stylesheet.
- `tests/test_ui_polish.py::test_shared_copy_uses_sentence_case_and_no_arrow_glyphs`
  is new; it checks sentence case, no arrow glyphs, no stale colour classes and
  no title-case “Generate Timetable”.
- `tests/test_ui_polish.py::test_redesign_components_are_wired_into_templates`
  is new; it checks the KPI strip, 56px grid, block CSS variables, detail
  trigger and legend in the staff, lecturer and public templates.
- `tests/test_ui_polish.py::test_every_grid_palette_pair_meets_aa_and_is_recorded`
  is new; it recomputes WCAG ratios for all eight `COURSE_PALETTE` pairs and
  requires each pair to be recorded in `docs/design/design_system.md`.
- `tests/test_dashboard_ui.py` and `tests/test_timetable.py` changed the
  expected button text from `Generate Timetable` to `Generate timetable` to
  match the sentence-case copy pass.

Preserved selectors used by other suites and the screenshot capture:
`[data-detail-open]`, `[data-open-edit]`, `data-field="*"`, `edit-venue`,
`edit-day`, `edit-start`, `edit-check`, `edit-save`, `id="generate-modal"`,
`dashboard-chart-data`, `waste-chart-data`, canvas ids `venue-chart`,
`peak-chart`, `fit-chart`, `waste-chart`, `id="booking-form"`,
`data-fill-suggestion`, `data-students`, `data-type` and `data-facilities`.

## Commits

`8944787` baseline → `b6e25ab` tokens → `51f16be` icon sprite → `de4dbff`
shell → `b81c95f` login → `a91f258` dashboard → `4abbf1a` timetable →
`c404c20` tables → `144d5b4` forms → `99fe77f` clash feedback → `e33774e`
copy/surfaces → `9b3b093` dead CSS → `a4fb3db` test alignment → `bf21970`
conformance/contrast → `faca2ca` sentence-case label/contrast proof →
`27f31bc` README/audit → `156a421` screenshots.

## Open risks

- The Tailwind play CDN script is vendored and offline-safe but is a
  development build; a production CSS build would remove the in-browser
  compiler. This is an existing, documented demo trade-off.
- Screenshots are 1440×850 viewport captures; the responsive breakpoints were
  verified by source rules and computed style checks, not by separate images
  at 1024/768/390 widths.
