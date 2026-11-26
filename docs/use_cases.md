# Use cases

```mermaid
flowchart LR
    subgraph Actors
        A[Admin / timetable officer]
        L[Lecturer]
        S[Student - public]
    end

    subgraph System[SLVAS]
        UC1[Manage venues, buildings, facilities]
        UC2[Manage courses and session requests]
        UC3[Generate smart timetable]
        UC4[View weekly grid and explanations]
        UC5[Edit allocation with live clash check]
        UC6[Request extra class and see suggestions]
        UC7[Approve or reject booking requests]
        UC8[View dashboard and algorithm comparison]
        UC9[Export CSV timetable]
        UC10[View published student timetable]
        UC11[Change password]
    end

    A --> UC1
    A --> UC2
    A --> UC3
    A --> UC4
    A --> UC5
    A --> UC7
    A --> UC8
    A --> UC9
    A --> UC11
    L --> UC4
    L --> UC6
    L --> UC9
    L --> UC11
    S --> UC10
```

| ID | Actor | Use case | Outcome |
|---|---|---|---|
| UC1 | Admin | Add, edit and deactivate venues; manage buildings and facilities | Accurate room inventory with capacity, type, facilities and maintenance status. |
| UC2 | Admin | Add and edit courses, lecturers, expected enrolment, required type/facilities and session requests | Demand data ready for allocation. Lecturers see only their own courses. |
| UC3 | Admin | Click **Generate Timetable** for the semester | One active smart run with allocations, explanations, unallocated reasons and metrics; manual edits are discarded with a warning. |
| UC4 | Admin, Lecturer | Browse the weekly grid by venue, lecturer or course; select a week; open **Why this venue?** | Understand the published schedule and every decision; clashes are outlined in red. |
| UC5 | Admin | Edit an allocation with live clash check and suggested alternatives | A clashing placement is blocked; valid moves are saved with `is_manual` and audit fields. |
| UC6 | Lecturer | Request a make-up class; see free suitable venues; cancel own pending request | A structured request that an admin can decide quickly. |
| UC7 | Admin | Approve/reject requests in the queue | Approved classes appear as **Extra class** blocks in the correct week; rejections include a note. |
| UC8 | Admin | View KPIs, charts and the Smart vs First-Fit comparison | Measurable evidence of clash count, utilisation and allocation time. |
| UC9 | Admin, Lecturer | Export CSV | Spreadsheet-friendly active timetable, scoped to the user's permissions. |
| UC10 | Student (anonymous) | Open `/public/`, search/select by course or venue, navigate weeks, print | Read-only weekly schedule with only code, title, venue, building, day and time. |
| UC11 | Any signed-in user | Change password | Built-in validated password change without email notifications. |

## Permission summary

| Screen | Admin | Lecturer | Anonymous |
|---|---|---|---|
| Dashboard, venues, generation, manual edit, approval queue | Yes | No | Redirect to sign in |
| Timetable, own courses, booking request, CSV export | All data | Own data only | No |
| `/public/` | Yes (read-only) | Yes (read-only) | Yes |
| Staff-only fields on public page | Never exposed | Never exposed | Never exposed |
