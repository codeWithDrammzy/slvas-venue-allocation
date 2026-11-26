# Entity–relationship diagram

All models use the default `BigAutoField` primary key. The custom user model is
`accounts.User` (`AUTH_USER_MODEL`). Only project-defined fields are shown;
`AbstractUser` fields (`username`, `email`, `password`, `first_name`, etc.) are
represented by `username` and `role` for clarity.

```mermaid
erDiagram
    USER ||--o{ COURSE : "lecturer (PROTECT)"
    USER ||--o{ BOOKING_REQUEST : "requests (PROTECT)"
    USER ||--o{ ALLOCATION : "manual editor (SET_NULL)"
    USER ||--o{ BOOKING_REQUEST : "decides (SET_NULL)"
    BUILDING ||--o{ VENUE : "houses (PROTECT)"
    FACILITY }o--o{ VENUE : "equipped in"
    FACILITY }o--o{ COURSE : "required by"
    FACILITY }o--o{ BOOKING_REQUEST : "required by"
    COURSE ||--o| SESSION_REQUEST : "has one"
    COURSE ||--o{ BOOKING_REQUEST : "extra classes"
    SESSION_REQUEST ||--o{ ALLOCATION : "placed occurrences"
    SESSION_REQUEST ||--o{ UNALLOCATED_SESSION : "failed occurrences"
    TIMETABLE_RUN ||--o{ ALLOCATION : "contains"
    TIMETABLE_RUN ||--o{ UNALLOCATED_SESSION : "records"
    VENUE ||--o{ ALLOCATION : "hosts (PROTECT)"
    VENUE ||--o{ BOOKING_REQUEST : "suggested/approved (SET_NULL)"

    USER {
        bigint id PK
        string username
        string role "admin|lecturer"
    }
    BUILDING {
        bigint id PK
        string name UK
    }
    FACILITY {
        bigint id PK
        string name UK
    }
    VENUE {
        bigint id PK
        string name UK
        bigint building_id FK
        int capacity ">= 1, CHECK"
        string venue_type "lecture_hall|lab|seminar_room"
        boolean is_active
    }
    COURSE {
        bigint id PK
        string code UK
        string title
        bigint lecturer_id FK
        int expected_students ">= 1, CHECK"
        string required_type
    }
    SESSION_REQUEST {
        bigint id PK
        bigint course_id FK "ONE-TO-ONE"
        int duration_hours "1..4, CHECK"
        int sessions_per_week "1..3, CHECK"
        string preferred_days "mon,tue,wed,thu,fri"
    }
    TIMETABLE_RUN {
        bigint id PK
        string algorithm "smart|first_fit"
        datetime created_at
        float runtime_ms
        json metrics
        boolean is_active
    }
    ALLOCATION {
        bigint id PK
        bigint run_id FK
        bigint session_request_id FK
        int occurrence_index
        bigint venue_id FK
        string day "mon..fri"
        int start_time
        int end_time
        float score
        text explanation
        boolean is_manual
        bigint edited_by_id FK "nullable"
        datetime edited_at "nullable"
    }
    UNALLOCATED_SESSION {
        bigint id PK
        bigint run_id FK
        bigint session_request_id FK
        int occurrence_index
        text reason
    }
    BOOKING_REQUEST {
        bigint id PK
        bigint lecturer_id FK
        bigint course_id FK
        date date
        int start_hour
        int duration_hours "1..4, CHECK"
        int expected_students ">= 1, CHECK"
        string required_type
        string status "pending|approved|rejected|cancelled"
        text reason
        bigint venue_id FK "nullable"
        text decision_note
        bigint decided_by_id FK "nullable"
        datetime decided_at "nullable"
        datetime created_at
    }
```

## Integrity rules

| Rule | Enforcement |
|---|---|
| Venue capacity ≥ 1 | `MinValueValidator` + `venue_capacity_positive` check constraint |
| Course expected students ≥ 1 | `MinValueValidator` + `course_expected_students_positive` check |
| Session duration 1–4 hours | Validators + `session_duration_in_range` check |
| Sessions per week 1–3 | Validators + `session_count_in_range` check |
| Unique venue slot per run | `allocation_unique_venue_slot` on `(run, venue, day, start_time)` |
| Unique session occurrence per run | `allocation_unique_session_occurrence` on `(run, session_request, occurrence_index)` in both `Allocation` and `UnallocatedSession` |
| Booking time rules | Validators + three check constraints; weekday/date/ownership in `BookingRequest.clean()` |
| One active timetable | Enforced by `allocation.services.generate_timetable()` inside a transaction |
| Lecturer/course overlaps | Engine hard constraints and `check_placement()` for manual edits |
