# Limitations and future work

These are honest boundaries of the current MVP. They are deliberately out of the
Phase 7 scope and should be stated in Chapter 5 of the report.

| Limitation | Why it matters | Possible future work |
|---|---|---|
| Greedy algorithm, not a global optimum | Most-constrained-first scoring is fast and explainable, but it cannot guarantee the best complete timetable. A different session order could produce a better global fit. | Compare with constraint programming or local search on the same dataset. |
| One synthetic dataset | The demo data is deterministic and believable, but it is not a real university semester. Results should not be presented as production evidence. | Run the same metrics on anonymised real enrollment and room data. |
| No automatic rebooking after regeneration | Generating a new run replaces the weekly timetable but does not move approved extra classes to new free slots. Clashes are flagged, not repaired. | Add a revalidation/replanning job for approved bookings. |
| One semester / one active run at a time | Past runs are archived for comparison; the system is not designed to keep several concurrent semester calendars. | Add a semester model and per-semester active run. |
| No notifications | There is no email or SMS when a booking is approved or rejected. | Add notifications only if the project scope is extended; they are currently out of scope. |
| No portal integration | Courses, lecturers and enrolments are entered manually or by the seed command. | Import from the university portal via a controlled data feed. |
| No multi-campus support | All venues are treated as one campus; building proximity is used, but campus is not modelled. | Add a campus entity and constrain the engine to one campus per run. |
| No student accounts | Students use an anonymous read-only page; there are no personalised timetables. | Add student accounts only if authentication and privacy requirements are approved. |
| Offline demo assets | Tailwind's play CDN script is vendored for a zero-build demo; it compiles styles in the browser. | Use the Tailwind CLI to produce a small production CSS file. |
| Deployment security | HTTPS-only flags (HSTS, SSL redirect, secure cookies) are intentionally not enabled for the local HTTP demo. | Enable them in the deployment environment; see `docs/security_notes.md`. |

## What is intentionally *not* claimed

- SLVAS does not use machine learning and does not "learn" from past timetables.
- The dashboard measures allocation quality on the current data; it does not prove
  a reduction in manual hours unless an institution records that baseline.
- A zero clash count applies to the generated weekly timetable; approved extra
  classes that later conflict are flagged as clashes at view time, not silently
  accepted.
