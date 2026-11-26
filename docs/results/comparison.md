# Smart vs First-Fit comparison results

Produced from the current seeded venues and session requests with the
read-only `compare_algorithms()` service. No timetable run or database row
was created or changed by this measurement.

| Algorithm | Allocated | Unallocated | Clashes | Seat utilisation % | Wasted seats | Room-hour utilisation % | Runtime (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| smart | 137 | 2 | 0 | 77.31 | 6635 | 41.17 | 2395.39 |
| first_fit | 137 | 2 | 0 | 68.32 | 11245 | 41.17 | 311.71 |

Smart seat-utilisation gain: 8.99 percentage points.
Smart wasted-seat reduction: 4610 seats.
Smart runtime overhead: 2083.68 ms.
