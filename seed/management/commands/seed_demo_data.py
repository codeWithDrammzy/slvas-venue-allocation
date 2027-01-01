"""Deterministic, idempotent demo data for SLVAS."""

import random

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from courses.models import Course, SessionRequest
from venues.models import Building, Facility, Venue, VenueType

RANDOM_SEED = 20261125
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
DAYS_PER_WEEK = 5
HOURS_PER_DAY = 10
LECTURER_PASSWORD = "Lecturer123!"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin123!"

# Deliberately hard cases, kept visible for the Phase 3 evaluation.
HARD_A_CODE = "GST101"
HARD_B_CODE = "CSC499"
HARD_CASE_CODES = {HARD_A_CODE, HARD_B_CODE}

FACILITY_NAMES = [
    "Projector",
    "Air Conditioning",
    "PA System",
    "Computers",
    "Wheelchair Access",
    "Smart Board",
]

BUILDING_NAMES = [
    "Science Block",
    "Engineering Block",
    "Humanities Block",
    "Main Auditorium Complex",
    "ICT Centre",
    "Library Annex",
]

VENUE_SPECS = [
    # Auditorium-style hall: the only venue that fits hard case (a).
    {
        "name": "Main Auditorium",
        "building": "Main Auditorium Complex",
        "capacity": 500,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "Air Conditioning", "PA System"],
        "is_active": True,
    },
    # Two large halls.
    {
        "name": "LT201",
        "building": "Science Block",
        "capacity": 350,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "Air Conditioning", "PA System"],
        "is_active": True,
    },
    {
        "name": "LT202",
        "building": "Engineering Block",
        "capacity": 280,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "PA System"],
        "is_active": True,
    },
    # Four medium halls; LT103 is under maintenance.
    {
        "name": "LT101",
        "building": "Main Auditorium Complex",
        "capacity": 180,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "Air Conditioning"],
        "is_active": True,
    },
    {
        "name": "LT102",
        "building": "Humanities Block",
        "capacity": 160,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "Wheelchair Access"],
        "is_active": True,
    },
    {
        "name": "LT103",
        "building": "Science Block",
        "capacity": 140,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector", "PA System"],
        "is_active": False,
    },
    {
        "name": "LT104",
        "building": "Library Annex",
        "capacity": 110,
        "venue_type": VenueType.LECTURE_HALL,
        "facilities": ["Projector"],
        "is_active": True,
    },
    # Two seminar rooms.
    {
        "name": "SR101",
        "building": "Humanities Block",
        "capacity": 60,
        "venue_type": VenueType.SEMINAR_ROOM,
        "facilities": ["Projector"],
        "is_active": True,
    },
    {
        "name": "SR102",
        "building": "Library Annex",
        "capacity": 40,
        "venue_type": VenueType.SEMINAR_ROOM,
        "facilities": [],
        "is_active": True,
    },
    # Three computer labs (none larger than 80 seats).
    {
        "name": "CLAB1",
        "building": "ICT Centre",
        "capacity": 80,
        "venue_type": VenueType.LAB,
        "facilities": ["Computers", "Projector", "Air Conditioning"],
        "is_active": True,
    },
    {
        "name": "CLAB2",
        "building": "ICT Centre",
        "capacity": 60,
        "venue_type": VenueType.LAB,
        "facilities": ["Computers", "Projector"],
        "is_active": True,
    },
    {
        "name": "CLAB3",
        "building": "ICT Centre",
        "capacity": 45,
        "venue_type": VenueType.LAB,
        "facilities": ["Computers", "Smart Board"],
        "is_active": True,
    },
    # One science lab.
    {
        "name": "SLAB1",
        "building": "Science Block",
        "capacity": 50,
        "venue_type": VenueType.LAB,
        "facilities": ["Air Conditioning"],
        "is_active": True,
    },
]

LECTURERS = [
    ("lecturer1", "Adebayo", "Okonkwo"),
    ("lecturer2", "Chinelo", "Eze"),
    ("lecturer3", "Ibrahim", "Bello"),
    ("lecturer4", "Fatima", "Sani"),
    ("lecturer5", "Emeka", "Obi"),
    ("lecturer6", "Tunde", "Adeyemi"),
    ("lecturer7", "Aisha", "Muhammad"),
    ("lecturer8", "Chidi", "Nwosu"),
    ("lecturer9", "Bola", "Akinwale"),
    ("lecturer10", "Musa", "Danjuma"),
    ("lecturer11", "Ngozi", "Okafor"),
    ("lecturer12", "Segun", "Olawale"),
    ("lecturer13", "Halima", "Abubakar"),
    ("lecturer14", "Oluwaseun", "Adebayo"),
]

CS_TOPICS = [
    "Introduction to Computing",
    "Programming Fundamentals",
    "Data Structures",
    "Database Systems",
    "Computer Networks",
    "Operating Systems",
    "Software Engineering",
    "Web Development",
    "Discrete Mathematics",
    "Computer Architecture",
    "Algorithms",
    "Human-Computer Interaction",
    "Information Systems",
    "Cybersecurity",
    "Artificial Intelligence",
    "Mobile Application Development",
    "Cloud Computing",
    "Data Analytics",
]

LAB_TOPICS = {
    "Programming Fundamentals",
    "Data Structures",
    "Database Systems",
    "Operating Systems",
    "Web Development",
    "Algorithms",
    "Mobile Application Development",
    "Cloud Computing",
    "Data Analytics",
}

MTH_TOPICS = [
    "Calculus I",
    "Calculus II",
    "Linear Algebra",
    "Probability",
    "Differential Equations",
    "Numerical Methods",
    "Set Theory",
    "Mathematical Logic",
]
PHY_TOPICS = [
    "General Physics I",
    "General Physics II",
    "Mechanics",
    "Optics",
    "Electricity and Magnetism",
    "Modern Physics",
]
STA_TOPICS = [
    "Introduction to Statistics",
    "Statistical Inference",
    "Regression Analysis",
    "Probability Distributions",
    "Sampling Techniques",
    "Time Series",
]
GST_TOPICS = [
    "Nigerian Peoples and Culture",
    "Logic and Philosophy",
    "History of Science",
    "Entrepreneurship Studies",
    "Communication Skills",
    "Environmental Education",
]

HOURS_TO_PAIRS = {
    2: [(1, 2), (2, 1)],
    3: [(1, 3), (3, 1)],
    4: [(2, 2)],
}

# Five courses per lecturer. Lecturer 1 carries hard case (a), lecturer 2 hard case (b);
# every lecturer stays at or below 18 requested hours per week.
NORMAL_HOURS = [2] * 4 + [3, 3, 4, 4] + [3, 3, 4, 4, 4] * 12
LECTURER_NUMBERS = [1] * 4 + [2] * 4 + [n for n in range(3, 15) for _ in range(5)]


def _enrollment(rng):
    """Many 50-150, some 151-300, a few 301-450, and a small low tail."""
    roll = rng.random()
    if roll < 0.05:
        return rng.randint(25, 49)
    if roll < 0.60:
        return rng.randint(50, 150)
    if roll < 0.85:
        return rng.randint(151, 300)
    return rng.randint(301, 450)


def _requirements(prefix, topic, enrollment, index):
    """Pick a venue type and facilities that are satisfiable by the seed venues."""
    if enrollment <= 80 and topic in LAB_TOPICS:
        facilities = ["Computers", "Projector"] if enrollment > 45 else ["Computers", "Smart Board"]
        return VenueType.LAB, facilities
    if prefix == "PHY" and enrollment <= 50 and index % 2 == 0:
        return VenueType.LAB, ["Air Conditioning"]
    if enrollment <= 60 and index % 4 == 0:
        return VenueType.SEMINAR_ROOM, ["Projector"] if enrollment > 40 else []
    if enrollment >= 300:
        return VenueType.LECTURE_HALL, ["Projector", "PA System"]
    facilities = ["Projector"]
    if index % 5 == 0:
        facilities.append("Air Conditioning")
    return VenueType.LECTURE_HALL, facilities


def build_course_specs(rng=None):
    """Return the 70 course specifications (68 normal + 2 deliberate hard cases)."""
    rng = rng or random.Random(RANDOM_SEED)
    base = []
    for number, topic in enumerate(CS_TOPICS, start=1):
        base.append((f"CSC1{number:02d}", topic, "CSC", topic))
    for number, topic in enumerate(CS_TOPICS, start=1):
        base.append((f"CSC2{number:02d}", topic, "CSC", topic))
    for number, topic in enumerate(CS_TOPICS[:6], start=1):
        base.append((f"CSC3{number:02d}", f"{topic} (Advanced)", "CSC", topic))

    for prefix, topics, first_code in (
        ("MTH", MTH_TOPICS, 201),
        ("PHY", PHY_TOPICS, 201),
        ("STA", STA_TOPICS, 201),
        ("GST", GST_TOPICS, 111),
    ):
        for offset, topic in enumerate(topics):
            base.append((f"{prefix}{first_code + offset}", topic, prefix, topic))

    assert len(base) == len(NORMAL_HOURS) == len(LECTURER_NUMBERS) == 68

    specs = []
    for index, (code, title, prefix, topic) in enumerate(base):
        hours = NORMAL_HOURS[index]
        candidates = HOURS_TO_PAIRS[hours]
        sessions, duration = candidates[index % len(candidates)]
        enrollment = _enrollment(rng)
        required_type, facilities = _requirements(prefix, topic, enrollment, index)
        preferred_days = ""
        if index % 3 == 0:
            preferred_days = ",".join(rng.sample(WEEKDAYS, rng.choice((1, 2))))
        specs.append(
            {
                "code": code,
                "title": title,
                "lecturer": LECTURER_NUMBERS[index],
                "enrollment": enrollment,
                "required_type": required_type,
                "facilities": facilities,
                "sessions_per_week": sessions,
                "duration_hours": duration,
                "preferred_days": preferred_days,
            }
        )

    # HARD CASE (a): 480 students needing Projector + PA, 3 sessions of 3 hours.
    # Only the 500-seat Main Auditorium can satisfy it.
    specs.append(
        {
            "code": HARD_A_CODE,
            "title": "General Studies: Nigerian Peoples and Culture",
            "lecturer": 1,
            "enrollment": 480,
            "required_type": VenueType.LECTURE_HALL,
            "facilities": ["Projector", "PA System"],
            "sessions_per_week": 3,
            "duration_hours": 3,
            "preferred_days": "mon,wed,fri",
        }
    )
    # HARD CASE (b): a computer lab for 150 students. No lab that large exists,
    # so Phase 3 must report this course as UNALLOCATED with a clear reason.
    specs.append(
        {
            "code": HARD_B_CODE,
            "title": "Advanced Database Systems",
            "lecturer": 2,
            "enrollment": 150,
            "required_type": VenueType.LAB,
            "facilities": ["Computers", "Projector"],
            "sessions_per_week": 2,
            "duration_hours": 2,
            "preferred_days": "tue,thu",
        }
    )
    return specs


def demand_summary():
    """Return (requested hours, available hours, ratio) for the current database."""
    requested = sum(
        session.sessions_per_week * session.duration_hours
        for session in SessionRequest.objects.all()
    )
    available = (
        Venue.objects.filter(is_active=True).count() * DAYS_PER_WEEK * HOURS_PER_DAY
    )
    return requested, available, (requested / available if available else 0.0)


class Command(BaseCommand):
    help = "Seed a deterministic SLVAS demo dataset (idempotent; supports --reset)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete previously seeded data before recreating it.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            self._reset()
            self.stdout.write("Removed previously seeded data.")

        rng = random.Random(RANDOM_SEED)
        facilities = self._seed_facilities()
        buildings = self._seed_buildings()
        self._seed_venues(buildings, facilities)
        lecturers = self._seed_lecturers()
        self._ensure_admin()
        for spec in build_course_specs(rng):
            self._seed_course(spec, facilities, lecturers)
        self._print_summary()

    def _reset(self):
        codes = [spec["code"] for spec in build_course_specs()]
        venue_names = [spec["name"] for spec in VENUE_SPECS]
        lecturer_usernames = [entry[0] for entry in LECTURERS]

        seeded_course_ids = list(
            Course.objects.filter(code__in=codes).values_list("pk", flat=True)
        )
        seeded_venue_ids = list(
            Venue.objects.filter(name__in=venue_names).values_list("pk", flat=True)
        )
        seeded_lecturer_ids = list(
            User.objects.filter(
                username__in=lecturer_usernames,
                role=User.Role.LECTURER,
            ).values_list("pk", flat=True)
        )

        # Dependent rows first: PROTECT FKs would block course/venue/user deletion.
        from django.db.models import Q

        from allocation.models import Allocation, BookingRequest, TimetableRun, UnallocatedSession

        BookingRequest.objects.filter(
            Q(course_id__in=seeded_course_ids) | Q(lecturer_id__in=seeded_lecturer_ids)
        ).delete()

        Allocation.objects.filter(
            Q(session_request__course_id__in=seeded_course_ids) | Q(venue_id__in=seeded_venue_ids)
        ).delete()
        UnallocatedSession.objects.filter(
            session_request__course_id__in=seeded_course_ids
        ).delete()
        TimetableRun.objects.filter(
            allocations__isnull=True, unallocated_sessions__isnull=True
        ).delete()

        SessionRequest.objects.filter(course_id__in=seeded_course_ids).delete()
        Course.objects.filter(pk__in=seeded_course_ids).delete()
        Venue.objects.filter(pk__in=seeded_venue_ids).delete()
        Building.objects.filter(name__in=BUILDING_NAMES).delete()
        Facility.objects.filter(name__in=FACILITY_NAMES).delete()
        # Admin accounts are never touched: role must be lecturer as well as username.
        User.objects.filter(pk__in=seeded_lecturer_ids).delete()

    def _seed_facilities(self):
        return {
            name: Facility.objects.get_or_create(name=name)[0]
            for name in FACILITY_NAMES
        }

    def _seed_buildings(self):
        return {
            name: Building.objects.get_or_create(name=name)[0]
            for name in BUILDING_NAMES
        }

    def _seed_venues(self, buildings, facilities):
        for spec in VENUE_SPECS:
            venue, _ = Venue.objects.update_or_create(
                name=spec["name"],
                defaults={
                    "building": buildings[spec["building"]],
                    "capacity": spec["capacity"],
                    "venue_type": spec["venue_type"],
                    "is_active": spec["is_active"],
                },
            )
            venue.facilities.set([facilities[name] for name in spec["facilities"]])

    def _seed_lecturers(self):
        lecturers = {}
        for number, (username, first_name, last_name) in enumerate(LECTURERS, start=1):
            email = f"{username}@slvas.example.edu"
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": User.Role.LECTURER,
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                },
            )
            if created or user.role == User.Role.LECTURER:
                user.role = User.Role.LECTURER
                user.first_name = first_name
                user.last_name = last_name
                user.email = email
                user.set_password(LECTURER_PASSWORD)
                user.save()
            else:
                self.stdout.write(
                    f"Warning: {username} is not a lecturer; left unchanged."
                )
            lecturers[number] = user
        return lecturers

    def _ensure_admin(self):
        user, _created = User.objects.get_or_create(
            username=ADMIN_USERNAME,
            defaults={
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "email": "admin@slvas.example.edu",
            },
        )
        user.role = User.Role.ADMIN
        user.is_staff = True
        user.is_superuser = True
        if not user.email:
            user.email = "admin@slvas.example.edu"
        user.set_password(ADMIN_PASSWORD)
        user.save()
        return user

    def _seed_course(self, spec, facilities, lecturers):
        course, _ = Course.objects.update_or_create(
            code=spec["code"],
            defaults={
                "title": spec["title"],
                "lecturer": lecturers[spec["lecturer"]],
                "expected_students": spec["enrollment"],
                "required_type": spec["required_type"],
            },
        )
        course.required_facilities.set(
            [facilities[name] for name in spec["facilities"]]
        )
        SessionRequest.objects.update_or_create(
            course=course,
            defaults={
                "duration_hours": spec["duration_hours"],
                "sessions_per_week": spec["sessions_per_week"],
                "preferred_days": spec["preferred_days"],
            },
        )

    def _print_summary(self):
        requested, available, ratio = demand_summary()
        total_venues = Venue.objects.count()
        active_venues = Venue.objects.filter(is_active=True).count()
        rows = [
            ("Buildings", Building.objects.count()),
            ("Venues", f"{total_venues} ({active_venues} active, {total_venues - active_venues} inactive)"),
            ("Lecturers", User.objects.filter(role=User.Role.LECTURER).count()),
            ("Courses", Course.objects.count()),
            ("Total requested hours", requested),
            ("Total available hours", available),
            ("Demand ratio", f"{ratio:.1%}"),
        ]
        self.stdout.write("")
        self.stdout.write(f"{'Metric':<26}Value")
        self.stdout.write("-" * 48)
        for label, value in rows:
            self.stdout.write(f"{label:<26}{value}")
        self.stdout.write("")
        self.stdout.write(f"Admin login: {ADMIN_USERNAME} / {ADMIN_PASSWORD}")
        self.stdout.write(f"Lecturer password: {LECTURER_PASSWORD}")
        self.stdout.write("Deliberate hard cases:")
        self.stdout.write(
            f"  {HARD_A_CODE}: 480 students, Projector + PA, 3 x 3h "
            "(only the 500-seat hall fits)"
        )
        self.stdout.write(
            f"  {HARD_B_CODE}: computer lab for 150 students "
            "(no lab that large exists -> UNALLOCATED in Phase 3)"
        )
