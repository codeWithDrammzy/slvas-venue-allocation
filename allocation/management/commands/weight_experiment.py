"""Read-only weight sensitivity experiment with committed result files."""

import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from allocation.engine import (
    WEIGHTS,
    distinct_day_course_percent,
    first_fit_allocate,
    preferred_day_usage_percent,
    same_building_back_to_back_percent,
    smart_allocate,
)
from allocation.services import current_engine_inputs

PRESETS = (
    ("default", dict(WEIGHTS)),
    ("fit-heavy", {"fit": 0.7, "day_pref": 0.1, "proximity": 0.1, "spread": 0.1}),
    (
        "proximity-heavy",
        {"fit": 0.2, "day_pref": 0.2, "proximity": 0.5, "spread": 0.1},
    ),
    (
        "day-pref-heavy",
        {"fit": 0.2, "day_pref": 0.5, "proximity": 0.2, "spread": 0.1},
    ),
    ("spread-heavy", {"fit": 0.2, "day_pref": 0.2, "proximity": 0.1, "spread": 0.5}),
    ("equal", {"fit": 0.25, "day_pref": 0.25, "proximity": 0.25, "spread": 0.25}),
)

COLUMNS = (
    ("preset", "Preset"),
    ("allocated", "Allocated"),
    ("unallocated", "Unallocated"),
    ("clashes", "Clashes"),
    ("seat_utilisation", "Seat utilisation %"),
    ("wasted_seats", "Wasted seats"),
    ("preferred_day", "Preferred-day %"),
    ("same_building", "Same-building back-to-back %"),
    ("distinct_days", "Courses on different days %"),
)


def build_rows():
    """Run every preset in memory and return measured rows (no DB writes)."""
    venues, sessions, _ = current_engine_inputs()
    rows = []
    for name, weights in PRESETS:
        output = smart_allocate(venues, sessions, weights=weights)
        rows.append(_row(name, output, venues))
    baseline = first_fit_allocate(venues, sessions)
    rows.append(_row("first_fit", baseline, venues))
    return rows


def _row(name, output, venues):
    metrics = output.metrics
    return {
        "preset": name,
        "allocated": metrics["allocated_count"],
        "unallocated": metrics["unallocated_count"],
        "clashes": metrics["clash_count"],
        "seat_utilisation": metrics["seat_utilisation"],
        "wasted_seats": metrics["wasted_seats"],
        "preferred_day": preferred_day_usage_percent(output.allocations),
        "same_building": same_building_back_to_back_percent(output.allocations, venues),
        "distinct_days": distinct_day_course_percent(output.allocations),
    }


def _names_at(rows, key, value):
    names = [row["preset"] for row in rows if row[key] == value]
    return " and ".join(names)


def build_summary(rows):
    """Three factual sentences generated from the measured rows."""
    highest_seat = max(row["seat_utilisation"] for row in rows)
    lowest_waste = min(row["wasted_seats"] for row in rows)
    highest_pref = max(row["preferred_day"] for row in rows)
    highest_building = max(row["same_building"] for row in rows)
    highest_spread = max(row["distinct_days"] for row in rows)

    return [
        (
            f"Across the {len(rows)} rows, allocated sessions ranged from "
            f"{min(row['allocated'] for row in rows)} to "
            f"{max(row['allocated'] for row in rows)}, unallocated sessions from "
            f"{min(row['unallocated'] for row in rows)} to "
            f"{max(row['unallocated'] for row in rows)}, and clashes from "
            f"{min(row['clashes'] for row in rows)} to "
            f"{max(row['clashes'] for row in rows)}."
        ),
        (
            f"Highest seat utilisation was {_names_at(rows, 'seat_utilisation', highest_seat)} "
            f"at {highest_seat:.2f}%, while the lowest wasted-seat count was "
            f"{_names_at(rows, 'wasted_seats', lowest_waste)} at {lowest_waste}."
        ),
        (
            f"Highest preferred-day adherence was "
            f"{_names_at(rows, 'preferred_day', highest_pref)} at {highest_pref:.2f}%, "
            f"highest same-building back-to-back share was "
            f"{_names_at(rows, 'same_building', highest_building)} at "
            f"{highest_building:.2f}%, and highest course-day spread was "
            f"{_names_at(rows, 'distinct_days', highest_spread)} at {highest_spread:.2f}%."
        ),
    ]


def write_results(rows, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "weight_sensitivity.csv"
    md_path = output_dir / "weight_sensitivity.md"

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([label for _key, label in COLUMNS])
        for row in rows:
            writer.writerow([row[key] for key, _label in COLUMNS])

    lines = [
        "# Weight sensitivity results",
        "",
        "All rows were produced in memory from the current venues and session requests.",
        "The active timetable and the database were not changed.",
        "Weight order is fit / day preference / proximity / spread.",
        "",
        "| " + " | ".join(label for _key, label in COLUMNS) + " |",
        "| " + " | ".join("---" for _key in COLUMNS) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row[key]) for key, _label in COLUMNS) + " |")
    lines.extend(["", "## Summary", ""])
    lines.extend(f"{index}. {sentence}" for index, sentence in enumerate(build_summary(rows), 1))
    lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return csv_path, md_path


class Command(BaseCommand):
    help = "Run the weight sensitivity experiment and write docs/results files."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            type=Path,
            default=Path(settings.BASE_DIR) / "docs" / "results",
            help="Directory for weight_sensitivity.csv and weight_sensitivity.md.",
        )

    def handle(self, *args, **options):
        rows = build_rows()

        headers = [label for _key, label in COLUMNS]
        widths = [
            max(len(headers[index]), *(len(str(row[key])) for row in rows))
            for index, (key, _label) in enumerate(COLUMNS)
        ]
        self.stdout.write("")
        self.stdout.write("  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
        self.stdout.write("  ".join("-" * width for width in widths))
        for row in rows:
            self.stdout.write(
                "  ".join(
                    str(row[key]).ljust(widths[index])
                    for index, (key, _label) in enumerate(COLUMNS)
                )
            )

        csv_path, md_path = write_results(rows, options["output_dir"])
        self.stdout.write("")
        for sentence in build_summary(rows):
            self.stdout.write(sentence)
        self.stdout.write("")
        self.stdout.write(f"Wrote {csv_path}")
        self.stdout.write(f"Wrote {md_path}")
