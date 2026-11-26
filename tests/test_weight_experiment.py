"""Phase 6: read-only weight sensitivity command and committed result files."""

import csv
from io import StringIO

import pytest
from django.core.management import call_command

from allocation.management.commands.weight_experiment import PRESETS
from allocation.models import Allocation, TimetableRun


@pytest.fixture
def shared(generated_runs, db):
    return generated_runs


def _run_snapshot():
    return {
        run.pk: (run.algorithm, run.is_active, dict(run.metrics))
        for run in TimetableRun.objects.all()
    }


def _allocation_snapshot():
    return list(
        Allocation.objects.order_by("pk").values_list(
            "pk", "run_id", "venue_id", "day", "start_time"
        )
    )


@pytest.mark.django_db
def test_weight_experiment_is_read_only_and_writes_both_files(shared, tmp_path):
    before_runs = _run_snapshot()
    before_allocations = _allocation_snapshot()
    output = StringIO()

    call_command("weight_experiment", output_dir=tmp_path, stdout=output)

    assert _run_snapshot() == before_runs
    assert _allocation_snapshot() == before_allocations
    assert TimetableRun.objects.filter(is_active=True).count() == 1

    csv_path = tmp_path / "weight_sensitivity.csv"
    md_path = tmp_path / "weight_sensitivity.md"
    assert csv_path.exists()
    assert md_path.exists()

    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 8
    assert [row[0] for row in rows[1:]] == [name for name, _weights in PRESETS] + [
        "first_fit"
    ]

    markdown = md_path.read_text(encoding="utf-8")
    assert "Weight order is fit / day preference / proximity / spread." in markdown
    summary = [
        line for line in markdown.splitlines() if line.startswith(("1. ", "2. ", "3. "))
    ]
    assert len(summary) == 3


@pytest.mark.django_db
def test_default_preset_matches_a_normal_smart_run(shared, tmp_path):
    call_command("weight_experiment", output_dir=tmp_path, stdout=StringIO())
    with (tmp_path / "weight_sensitivity.csv").open(newline="", encoding="utf-8") as handle:
        rows = {row[0]: row for row in csv.reader(handle)}
    default = rows["default"]
    run = TimetableRun.objects.get(pk=shared.smart_id)

    assert int(default[1]) == run.metrics["allocated_count"]
    assert int(default[2]) == run.metrics["unallocated_count"]
    assert int(default[3]) == run.metrics["clash_count"]
    assert float(default[4]) == run.metrics["seat_utilisation"]
    assert int(default[5]) == run.metrics["wasted_seats"]
