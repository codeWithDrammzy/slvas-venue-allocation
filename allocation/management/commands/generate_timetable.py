"""Generate a timetable run and print its measured metrics."""

from django.core.management.base import BaseCommand

from allocation.models import Algorithm
from allocation.services import generate_timetable


class Command(BaseCommand):
    help = "Generate a timetable with the smart or first-fit algorithm."

    def add_arguments(self, parser):
        parser.add_argument(
            "--algorithm",
            choices=Algorithm.values,
            default=Algorithm.SMART,
            help="Algorithm to run (default: smart).",
        )
        parser.add_argument(
            "--no-activate",
            action="store_true",
            help="Keep the generated run archived instead of activating it.",
        )

    def handle(self, *args, **options):
        activate = not options["no_activate"]
        run = generate_timetable(algorithm=options["algorithm"], activate=activate)
        metrics = run.metrics

        self.stdout.write("")
        self.stdout.write(f"{run.get_algorithm_display()} timetable (run #{run.pk})")
        self.stdout.write(f"{'Metric':<28}Value")
        self.stdout.write("-" * 52)
        rows = [
            ("Allocated sessions", metrics.get("allocated_count", 0)),
            ("Unallocated sessions", metrics.get("unallocated_count", 0)),
            ("Clashes", metrics.get("clash_count", 0)),
            ("Seat utilisation", f"{metrics.get('seat_utilisation', 0):.2f}%"),
            ("Wasted seats", metrics.get("wasted_seats", 0)),
            ("Room-hour utilisation", f"{metrics.get('room_hour_utilisation', 0):.2f}%"),
            ("Runtime", f"{metrics.get('runtime_ms', 0):.2f} ms"),
        ]
        for label, value in rows:
            self.stdout.write(f"{label:<28}{value}")
        self.stdout.write(
            f"Status: {'active' if run.is_active else 'archived (--no-activate)'}"
        )

        failures = list(
            run.unallocated_sessions.select_related("session_request__course").order_by(
                "session_request__course__code", "occurrence_index"
            )
        )
        self.stdout.write("")
        if failures:
            self.stdout.write(f"Unallocated sessions ({len(failures)}):")
            for failure in failures:
                code = failure.session_request.course.code
                self.stdout.write(f"  {code} #{failure.occurrence_index}: {failure.reason}")
        else:
            self.stdout.write("Unallocated sessions: none.")

        self.stdout.write("")
        self.stdout.write(
            "Explanations are stored on each allocation and shown in the timetable UI "
            "(Phase 4)."
        )
