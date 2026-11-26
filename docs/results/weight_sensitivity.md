# Weight sensitivity results

All rows were produced in memory from the current venues and session requests.
The active timetable and the database were not changed.
Weight order is fit / day preference / proximity / spread.

| Preset | Allocated | Unallocated | Clashes | Seat utilisation % | Wasted seats | Preferred-day % | Same-building back-to-back % | Courses on different days % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| default | 137 | 2 | 0 | 77.31 | 6635 | 91.67 | 94.67 | 36.23 |
| fit-heavy | 137 | 2 | 0 | 77.35 | 6655 | 83.33 | 79.55 | 82.61 |
| proximity-heavy | 137 | 2 | 0 | 71.6 | 10085 | 70.83 | 100.0 | 42.03 |
| day-pref-heavy | 137 | 2 | 0 | 74.05 | 8605 | 93.75 | 97.62 | 43.48 |
| spread-heavy | 137 | 2 | 0 | 75.18 | 7755 | 66.67 | 83.72 | 100.0 |
| equal | 137 | 2 | 0 | 72.79 | 9095 | 89.58 | 91.8 | 84.06 |
| first_fit | 137 | 2 | 0 | 68.32 | 11245 | 18.75 | 56.18 | 42.03 |

## Summary

1. Across the 7 rows, allocated sessions ranged from 137 to 137, unallocated sessions from 2 to 2, and clashes from 0 to 0.
2. Highest seat utilisation was fit-heavy at 77.35%, while the lowest wasted-seat count was default at 6635.
3. Highest preferred-day adherence was day-pref-heavy at 93.75%, highest same-building back-to-back share was proximity-heavy at 100.00%, and highest course-day spread was spread-heavy at 100.00%.
