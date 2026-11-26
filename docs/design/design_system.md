# SLVAS design system (Phase 6.5)

This document is the source of truth for the refreshed UI. It expands the font
and token guidance in `AGENTS.md` Section 6: **Public Sans** replaces the old
vendored Inter files. The colour family, calm institutional feel, whitespace
and no-gradient rule remain.

## Type

| Role | Family | Size / weight | Usage |
|---|---|---|---|
| Page title | Public Sans | 24px / 600 | Every staff screen and the public timetable title. |
| Section title | Public Sans | 18px / 600 | Card and panel headings. |
| Body | Public Sans | 14–16px / 400 | Tables, forms and explanatory copy. |
| Label / eyebrow | Public Sans | 11–12px / 600, uppercase, tracking-wide | Brand labels, KPI captions, error code. |

Four self-hosted woff2 files live in `static/vendor/fonts/`:
`public-sans-400.woff2`, `public-sans-500.woff2`, `public-sans-600.woff2`,
`public-sans-700.woff2`. They are referenced only through
`static/vendor/fonts/public-sans.css` and Tailwind's `fontFamily.sans` config.
No font request leaves the machine.

## Tokens

| Token | Value | Use |
|---|---|---|
| `primary` | `#1E3A8A` | Sidebar, brand mark, primary buttons, links. |
| `primary-dark` | `#172E6B` | Brand header band and hover states. |
| `accent` | `#0D9488` | Decorative accent, focus outline, teal fills. |
| `accent-text` | `#0F766E` | Small teal text (AA contrast on white). |
| `success` | `#16A34A` | Confirmation icons/fills. |
| `success-text` | `#15803D` | Small green text (AA contrast on white). |
| `warning-text` | `#92400E` | Warning badges on amber-50. |
| `danger` | `#DC2626` | Destructive fills, clash outlines. |
| `danger-text` | `#B91C1C` | Small red text and badges on white/red-50. |
| `canvas` | `#F5F7FA` | Page background. |
| `surface` | `#FFFFFF` | Cards and tables. |
| `line` | `#E2E8F0` | Card and table borders (Tailwind `slate-200`). |
| `ink` | `#0F172A` | Headings. |
| `muted` | `#475569` | Secondary text. |

Spacing follows an 8px scale. Cards use a 12px radius and a single
`0 1px 2px rgb(15 23 42 / 0.05)` shadow. Controls use an 8px radius. No
gradients, no emoji, no decorative imagery.

## Component rules

### Shared shell

- Staff pages: deep-blue sidebar, sticky white top bar, max-width 1200px content.
- Public pages: **no sidebar**; a slim `primary-dark` brand band with the SL mark,
  product name and **Staff sign in** link. The content is a centred, generous
  white card on `canvas`.
- Error pages: the same brand band, a single centred card with a large muted
  numeric code, a clear heading, one-sentence explanation and up to two actions.

### Public timetable

- Eyebrow label `PUBLIC TIMETABLE`, then the 24px title and a short subtitle.
- Week navigation and view tabs sit in a compact card; the timetable grid keeps
  the same component as staff but with taller rows and four-line blocks.
- Only course code, course title, venue, building, day and time are rendered.
  Staff `data-*` attributes, popovers and the unallocated panel are absent.
- Print: A4 landscape, 10mm margins, hide `nav`, `button`, `select`, `input`,
  `aside`, `.no-print` and HTMX indicators; expand the grid to full width.

### Password change

- Settings-style card: a `primary-dark` header strip with the title, a short
  guidance panel, then the three built-in form fields with labels, help text and
  inline errors. Primary action **Change password**, secondary **Cancel**.
- Success page repeats the brand strip and offers **Back to dashboard** and
  **View student timetable**.

### Badges and feedback

Badges use 800-level text on 50-level backgrounds. Toast messages keep their
border/background/status colour pairing and `role="status"` / `role="alert"`.

## Contrast table

Ratios are WCAG 2.1 contrast against the stated background; all pass AA for
normal text (≥ 4.5:1) unless marked as large-text/decorative only.

| Foreground | Background | Ratio | Use |
|---|---|---:|---|
| `#0F172A` ink | `#FFFFFF` surface | 17.85:1 | Headings, body |
| `#475569` muted | `#FFFFFF` surface | 7.58:1 | Secondary text |
| `#475569` muted | `#F5F7FA` canvas | 7.06:1 | Subtitles |
| `#FFFFFF` | `#1E3A8A` primary | 10.36:1 | Brand mark, buttons, sidebar |
| `#0F766E` accent-text | `#FFFFFF` surface | 5.47:1 | Small teal labels |
| `#15803D` success-text | `#FFFFFF` surface | 5.02:1 | Positive KPI/delta text |
| `#B91C1C` danger-text | `#FFFFFF` surface | 6.47:1 | Errors, clash labels |
| `#92400E` warning-text | `#FFFBEB` amber-50 | 6.84:1 | Warning badges |
| `#1E40AF` info-text | `#EFF6FF` blue-50 | 8.01:1 | Info badges |

The previous `#0D9488` (3.74:1) and `#16A34A` (3.30:1) small-text colours were
replaced by the darker tokens above in Phase 7 and are retained here.

## Verification

- `git grep -n -E "https?://" -- templates/ static/css/` returns no matches.
- Headless Chrome loads `/public/` with external DNS blocked and its network log
  shows only page-origin `/static/...` requests; no external font or script host
  is contacted. The four woff2 files are served from `/static/vendor/fonts/` and
  return HTTP 200.
- Tailwind compiles those pages locally: the JS config must quote `'primary-dark'`
  and custom `@apply` rules must sit inside `@layer components`; both are covered
  by `tests/test_ui_polish.py`.
- Computed styles after compile: header `rgb(23, 46, 107)` and body
  `"Public Sans", ui-sans-serif, system-ui, sans-serif`.
- `tests/test_ui_polish.py` and `tests/test_public_timetable.py` check unique ids,
  labels, local assets, print markup and the public field whitelist.
