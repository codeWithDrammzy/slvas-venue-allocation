# SLVAS design system (Phase 6.5 redesign)

This is the source of truth for the redesigned UI. It implements the palette and
layout requirements in `AGENTS.md` Section 6 and supersedes the earlier
Phase 6.5 token draft.

## Type

Public Sans is self-hosted; no font request leaves the machine.

| Role | Size / line height | Weight | Usage |
|---|---|---|---|
| Page title | 24 / 32px | 600 | Staff page headers and public heading. |
| Section title | 16 / 24px | 600 | Card, panel and dialog headings. |
| Body | 14 / 20px | 400 | Tables, forms and explanatory copy. |
| Small | 12 / 16px | 400 / 600 | Labels, hints, badges and grid metadata. |
| KPI numeral | 32 / 36px | 600 | Dashboard KPI values; tabular numerals. |

Copy is sentence case. Labels are not uppercased. Buttons describe the action
without arrow characters; navigation chevrons are icons only.

## Palette and tokens

| Token | Value | Use |
|---|---|---|
| `ink-900` | `#0E1A33` | Sidebar background, global indicator. |
| `ink-700` | `#1B2B4D` | Sidebar secondary text, neutral badge text. |
| `muted` | `#55627A` | Secondary text, table headers, hints. |
| `cobalt` | `#2B4FD8` | Primary buttons, links, focus ring, active indicators. |
| `cobalt-hover` | `#2342B8` | Hover state, info badge text. |
| `cobalt-soft` | `#EAEFFD` | Soft fills, today column, info badges. |
| `page` | `#F4F6FA` | Page surface. |
| `card` | `#FFFFFF` | Cards, tables, dialogs and form surfaces. |
| `line` | `#E2E7EF` | Borders, grid hairlines, dividers. |
| `text` | `#0F1A2E` | Headings and body copy. |
| `success` | `#17784A` | Success text and badge fill. |
| `warning` | `#A15C07` | Warning text and badge fill. |
| `danger` | `#B42318` | Error text, clash outlines, destructive buttons. |
| `teal` | `#0E8A8A` | Chart fills only; never body text. |
| `success-soft` | `#E7F4EC` | Success badge background. |
| `warning-soft` | `#FDF3E3` | Warning badge background. |
| `danger-soft` | `#FCECEA` | Error badge background. |
| `neutral-soft` | `#F1F3F7` | Neutral badge background. |

No gradients, emoji or decorative shadows. Shadows are restricted to popovers,
dialogs and toasts. Radii: cards/dialogs 12px, inputs/buttons 8px, grid blocks
6px, badges fully rounded. Spacing follows a 4px scale.

## Contrast ratios

Ratios are WCAG 2.1 contrast for the stated text/background pair. Every pair
below passes AA for normal text (≥ 4.5:1). The teal token is a chart fill and is
not used for text.

| Foreground | Background | Ratio | Use |
|---|---|---:|---|
| `#0F1A2E` text | `#FFFFFF` card | 17.39:1 | Headings and body |
| `#55627A` muted | `#FFFFFF` card | 6.15:1 | Secondary text |
| `#55627A` muted | `#F4F6FA` page | 5.68:1 | Subtitles on canvas |
| `#FFFFFF` | `#2B4FD8` cobalt | 6.54:1 | Primary buttons, links on fill |
| `#FFFFFF` | `#2342B8` cobalt hover | 8.26:1 | Hovered primary buttons |
| `#FFFFFF` | `#0E1A33` ink-900 | 17.29:1 | Sidebar text |
| `#FFFFFF` | `#1B2B4D` ink-700 | 14.01:1 | Header band text |
| `#17784A` success | `#FFFFFF` card | 5.49:1 | Success text |
| `#A15C07` warning | `#FFFFFF` card | 5.19:1 | Warning text |
| `#B42318` danger | `#FFFFFF` card | 6.57:1 | Errors and clash text |
| `#17784A` success | `#E7F4EC` soft | 4.85:1 | Success badge |
| `#A15C07` warning | `#FDF3E3` soft | 4.72:1 | Warning badge |
| `#B42318` danger | `#FCECEA` soft | 5.74:1 | Danger badge |
| `#2342B8` info | `#EAEFFD` soft | 7.18:1 | Info badge |
| `#1B2B4D` neutral | `#F1F3F7` soft | 12.61:1 | Neutral badge |
| `#0F1A2E` text | `#EAEFFD` soft | 15.12:1 | Text on soft fill |
| `#FFFFFF` | `#17784A` success | 5.49:1 | Success-filled button |
| `#FFFFFF` | `#A15C07` warning | 5.19:1 | Warning-filled button |
| `#FFFFFF` | `#B42318` danger | 6.57:1 | Destructive button |
| `#FFFFFF` | `#8E1C13` danger hover | 9.03:1 | Hovered destructive button |
| `#2B4FD8` cobalt | `#FFFFFF` card | 6.54:1 | Links on white |
| `#2342B8` cobalt hover | `#FFFFFF` card | 8.26:1 | Hovered links and secondary controls |
| `#2342B8` cobalt hover | `#F4F6FA` page | 7.63:1 | Hover text on page surface |
| `#1B2B4D` ink-700 | `#FFFFFF` card | 14.01:1 | Secondary buttons and table cells |
| `#A9B6D0` sidebar secondary | `#0E1A33` ink-900 | 8.47:1 | Sidebar, public header and sign-in secondary text |
| `#D8E0F0` nav text | `#0E1A33` ink-900 | 13.05:1 | Sidebar navigation links |
| `#C9D4EA` brand copy | `#0E1A33` ink-900 | 11.60:1 | Sign-in brand copy |
| `#E4EAF6` brand list | `#0E1A33` ink-900 | 14.33:1 | Sign-in feature list |
| `#8FA4CB` brand icon | `#0E1A33` ink-900 | 6.87:1 | Sign-in feature icons |
| `#1B2B4D` ink-700 | `#EAEFFD` soft | 12.18:1 | Grid block text on cobalt-soft tint |
| `#0E1A33` ink-900 | `#F1F3F7` neutral soft | 15.57:1 | Grid block text on neutral tint |
| `#0F1A2E` text | `#E7F4EC` success soft | 15.36:1 | Grid block text on success tint |
| `#0F1A2E` text | `#FDF3E3` warning soft | 15.82:1 | Grid block text on warning tint |

The eight grid-block pairs come from `COURSE_PALETTE` in
`allocation/views.py:43-52`; the stable hash in `_course_colour()` selects one
triple per course code. Every foreground/background pair above is ≥ 4.5:1, so
block text remains readable without relying on opacity.

## Components

Shared rules live in `static/css/components.css`; raw values live in
`static/css/tokens.css`. Staff, public and error layouts link both files and no
longer duplicate component rules in `<style type="text/tailwindcss">` blocks.
The shared set covers buttons, inputs, badges with a status dot, 44px table rows
with sticky headers, dialogs, toasts, empty states, the KPI strip and the
timetable grid.

Motion is limited to dialog fade/scale (150ms), toast in/out (150ms) and hover
colour changes (120ms). Nothing animates on page load, and
`prefers-reduced-motion` disables all animation and transition durations.

## Verification

- `git grep -n -E "https?://" -- templates/ static/css/` returns no matches.
- `tests/test_ui_polish.py` checks local fonts, shared CSS links, token values
  and the absence of the old font/CSS references.
- Headless Chrome checks confirm the computed header background is
  `rgb(14, 26, 51)`, the page surface is `rgb(244, 246, 250)`, and the computed
  body font is `"Public Sans", ui-sans-serif, system-ui, sans-serif`.
