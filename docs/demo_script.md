# Seven-minute project defence walkthrough

Start from a seeded, generated demo (`scripts/setup_demo.ps1`, then
`python manage.py runserver`). Open <http://127.0.0.1:8000/>. Use the admin
account `admin` / `Admin123!`; switch to `lecturer1` / `Lecturer123!` at step 5.

## 0:00–0:45 — Problem and dashboard

**Click:** sign in as admin. The dashboard opens.

**Say:** “Manual allocation causes double-bookings, poor seat fit and facilities
in the wrong rooms. SLVAS replaces that with seven hard constraints and a
weighted, explainable score. The first screen shows clash count, seat
utilisation, room-hour utilisation and unallocated sessions.”

**Point at:** the four KPI cards, then the utilisation-by-venue and peak-hours
charts. The numbers come from the active run, recomputed from the Allocation rows.

## 0:45–1:45 — Hard case GST101 (placeable)

**Click:** **Timetable** → **By Course** → search `GST101` → select it.

**Say:** “GST101 has 480 students, needs a projector and PA, and meets three
times for three hours. Only the 500-seat Main Auditorium is large enough, so the
engine must place all three occurrences there without overlapping.”

**Point at:** the three blocks and their times; click one and read **Why this
venue?** — it names capacity, fit percentage, facilities and any preferred-day or
building benefit.

## 1:45–2:30 — Hard case CSC499 (unallocatable)

**Click:** search `CSC499` in the same course selector.

**Say:** “CSC499 needs a computer lab for 150 students. No active lab in the
inventory is that large, so the engine refuses to guess. It records two
unallocated occurrences with a specific reason instead of creating a clash.”

**Point at:** the **Unallocated sessions** panel below the grid and the reason text.

## 2:30–3:30 — Manual override with live clash check

**Click:** open any timetable block → **Edit** → change the venue to one that
already has a class at that day and time (use the **By Venue** tab first to find
an occupied slot).

**Say:** “The live HTMX check calls the same `check_placement()` function as the
engine. It lists every violated hard constraint in plain English, shows scored
alternatives, and **Save** stays disabled. The server re-checks inside a
transaction before writing, so a stale browser check cannot create a clash.”

**Point at:** the red violation list, disabled **Save**, then click a suggested
alternative and show the green **No conflicts — this placement can be saved**.

## 3:30–4:45 — Booking request and approval

**Click:** sign out, sign in as `lecturer1` / `Lecturer123!` → **Bookings** →
**New request**. Choose one of your own courses, pick a future Monday–Friday
date, set a free start time and submit. The suggestions panel shows free suitable
venues. Sign out and sign in as admin → **Bookings → approval queue** →
**Approve** the new request.

**Click:** **Timetable** → use **Next week** until the requested Monday is shown,
then **By Venue** and select the approved venue.

**Say:** “The approved extra class appears as a dashed-block **Extra class** with
its date, only in that week. It carries no student numbers or score on the staff
grid, and the public page will later show only course, venue and time.”

## 4:45–5:30 — Public student timetable

**Click:** open <http://127.0.0.1:8000/public/> in a new browser tab. Search by
course title, switch to **By Venue**, then click **Print / Save as PDF**.

**Say:** “Students do not sign in. This uses the same grid component, but the view
whitelists only course code, title, venue, building, day and time. Lecturer names,
scores, explanations, manual flags and the unallocated panel never reach the
HTML. The print stylesheet hides controls and prints landscape.”

## 5:30–6:20 — Dashboard comparison

**Click:** return to the admin tab → **Dashboard** → **Run comparison** in the
**Compare algorithms** panel.

**Say:** “Both algorithms run in memory on the current data; nothing is written.
Smart places the same 137 sessions with 0 clashes but raises seat utilisation
from 68.32% to 77.31% and cuts wasted seats from 11,245 to 6,635. The trade-off is
runtime: see the table.”

| Metric | Smart | First-Fit |
|---|---:|---:|
| Allocated / unallocated | 137 / 2 | 137 / 2 |
| Clashes | 0 | 0 |
| Seat utilisation | 77.31% | 68.32% |
| Wasted seats | 6,635 | 11,245 |
| Room-hour utilisation | 41.17% | 41.17% |
| Runtime (ms) | 2,395.39 | 311.71 |

## 6:20–7:00 — Weight experiment and conclusion

**Say:** “The weights are in one dict, so the sensitivity experiment changes only
what each objective is rewarded for. Allocation count, unallocated count and
clashes stay fixed; the choice is which soft goal to favour.”

```powershell
python manage.py weight_experiment
```

**Point at:** `docs/results/weight_sensitivity.md` (excerpt):

| Preset | Allocated | Clashes | Seat utilisation % | Wasted seats | Preferred-day % | Same-building % | Different-days % |
|---|---:|---:|---:|---:|---:|---:|---:|
| default | 137 | 0 | 77.31 | 6,635 | 91.67 | 94.67 | 36.23 |
| fit-heavy | 137 | 0 | 77.35 | 6,655 | 83.33 | 79.55 | 82.61 |
| proximity-heavy | 137 | 0 | 71.60 | 10,085 | 70.83 | 100.00 | 42.03 |
| day-pref-heavy | 137 | 0 | 74.05 | 8,605 | 93.75 | 97.62 | 43.48 |
| spread-heavy | 137 | 0 | 75.18 | 7,755 | 66.67 | 83.72 | 100.00 |
| equal | 137 | 0 | 72.79 | 9,095 | 89.58 | 91.80 | 84.06 |
| first_fit | 137 | 0 | 68.32 | 11,245 | 18.75 | 56.18 | 42.03 |

**Close with:** “The default weights give the lowest wasted-seat count while
keeping strong day preference and building proximity. The system is explainable,
testable and measurable; `docs/limitations.md` states the greedy and dataset
limits honestly.”
