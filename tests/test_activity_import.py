"""Behavioral coverage for the local activity import command."""

import csv
import json
from datetime import datetime, timezone

import pytest

from venom_module_smart_home import activity_import as importer
from venom_module_smart_home.activity_store import activity_data


def _csv(path, rows):
    fields = rows[0].keys()
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _archive_row(metric, value, *, tag=None, revision=100):
    row = {
        "Uid": "synthetic-account",
        "Sid": "synthetic-device",
        "Key": metric,
        "Time": "1774742400",
        "Value": json.dumps(value),
        "UpdateTime": str(revision),
    }
    if tag is not None:
        row["Tag"] = tag
    return row


def test_archive_maps_daily_reports_raw_samples_and_workouts(tmp_path):
    daily = tmp_path / "synthetic_hlth_center_aggregated_fitness_data.csv"
    raw = tmp_path / "hlth_center_fitness_data.csv"
    workouts = tmp_path / "hlth_center_sport_record.csv"
    start = 1774738800
    boundary = 1774742400
    end = 1774746000
    _csv(
        daily,
        [
            _archive_row("steps", {"steps": 500, "distance": 300}, tag="daily_report"),
            _archive_row("steps", {"steps": 999}, tag="daily_mark"),
            _archive_row("calories", {"calories": 100}, tag="daily_report"),
            _archive_row(
                "heart_rate", {"avg_hr": 60, "min_hr": 51, "max_hr": 71, "avg_rhr": 55},
                tag="daily_report",
            ),
            _archive_row("spo2", {"avg_spo2": 98, "min_spo2": 97}, tag="daily_report"),
            _archive_row("sleep", {"total_duration": 112, "sleep_score": 79}, tag="daily_report"),
            _archive_row("stress", {"avg_stress": 31, "min_stress": 15, "max_stress": 48},
                         tag="daily_report"),
        ],
    )
    _csv(
        raw,
        [
            _archive_row("steps", {"steps": 140}),
            _archive_row("heart_rate", {"bpm": 62}),
            _archive_row("heart_rate", {"bpm": "bad"}),
            _archive_row("resting_heart_rate", {"bpm": 52}),
            _archive_row("spo2", {"spo2": 98}),
            _archive_row(
                "sleep",
                {
                    "bedtime": start,
                    "wake_up_time": end,
                    "duration": 120,
                    "breath_quality": 96,
                    "items": [
                        {"start_time": start - 60, "end_time": boundary, "state": 2},
                        {"start_time": boundary, "end_time": end, "state": 3},
                    ],
                },
            ),
            _archive_row("sleep", {"bedtime": start, "wake_up_time": end, "duration": 120}),
        ],
    )
    _csv(workouts, [_archive_row("outdoor_walking", {
        "start_time": start, "end_time": end, "distance": 1300, "calories": 100, "avg_cadence": 80,
    })])
    stats = importer.ImportStats()
    records = list(importer._archive_records(tmp_path, stats))
    reports = {item.metric: item for item in records if item.day}
    assert set(reports) == {
        "steps", "distance", "active_calories", "heart_rate", "resting_heart_rate", "spo2",
        "sleep", "stress",
    }
    assert reports["steps"].day == "2026-03-29"
    assert reports["steps"].value == 500
    assert reports["distance"].value == 300
    assert reports["heart_rate"].details == {"source_updated": 100, "low": 51.0, "high": 71.0}
    assert reports["sleep"].details["score"] == 79
    sessions = [item for item in records if item.metric == "sleep" and item.day is None]
    assert [item.value for item in sessions] == [120, None]
    assert [phase["stage"] for phase in sessions[0].details["stages"]] == ["deep", "light"]
    workout, = [item for item in records if item.metric == "workout"]
    assert workout.value == 120
    assert workout.details["label"] == "outdoor_walking"
    assert workout.details["avg_cadence"] == 80
    assert workout.details["meters"] == 1300
    assert workout.details["kcal"] == 100
    assert sessions[0].details["breath_quality"] == 96
    step_sample, = [item for item in records if item.metric == "steps_sample"]
    assert step_sample.value == 140
    assert step_sample.details["source_ref"] != "synthetic-device"
    assert stats.input_rows == 15
    assert stats.normalized_records == 15
    assert stats.skipped_rows == 1
    assert stats.invalid_rows == 1
    assert stats.file_count == 3


def _write_health(path, groups):
    path.write_text(
        json.dumps(
            {"from": "2026-03-28T07:00:00Z", "to": "2026-03-29T07:00:00Z", **groups}
        ),
        encoding="utf-8",
    )


def test_health_connect_stores_four_metrics_and_separates_sources(tmp_path, monkeypatch):
    path = tmp_path / "health.json"
    db = tmp_path / "activity.sqlite3"
    _write_health(
        path,
        {
            "steps": [
                {"source": package, "start": "2026-03-29T06:00:00Z",
                 "end": "2026-03-29T06:30:00Z", "count": 10}
                for package in (
                    "com.xiaomi.wearable", "com.android.healthconnect.phone.synthetic",
                    "external.third_party",
                )
            ],
            "heart_rate": [
                {"source": "com.xiaomi.wearable", "time": "2026-03-29T06:00:00Z", "bpm": 60},
                {"source": "com.xiaomi.wearable", "time": "2026-03-29T07:00:00Z", "bpm": 71},
            ],
            "sleep": [{
                "source": "com.xiaomi.wearable",
                "start": "2026-03-29T04:30:00Z",
                "end": "2026-03-29T06:00:00Z",
                "stages": [
                    {"start": "2026-03-29T04:30:00Z", "end": "2026-03-29T05:30:00Z", "type": 4},
                    {"start": "2026-03-29T05:30:00Z", "end": "2026-03-29T06:00:00Z", "type": 1},
                ],
            }],
            "oxygen_saturation": [
                {"source": "com.xiaomi.wearable", "time": "2026-03-29T06:00:00Z", "percent": 97},
            ],
        },
    )
    monkeypatch.setattr(importer, "resolve_module_state_path", lambda **_: db)
    monkeypatch.setattr(importer, "ensure_module_mutation_allowed", lambda **_: None)
    stats = importer.import_activity("health-connect", path, dry_run=True)
    assert stats.normalized_records == 5
    assert (stats.skipped_rows, stats.invalid_rows, stats.changed_records) == (1, 1, 0)
    assert not db.exists()

    first = importer.import_activity("health-connect", path)
    second = importer.import_activity("health-connect", path)
    assert first.changed_records == 5
    assert second.changed_records == 0
    result = activity_data(db, "24h", "Europe/Warsaw", now=datetime(
        2026, 3, 29, 7, tzinfo=timezone.utc
    ))
    assert {(series["metric"], series["source"]) for series in result["series"]} == {
        ("steps", "mi_fitness"), ("steps", "android"), ("heart_rate", "mi_fitness"),
        ("spo2", "mi_fitness"), ("sleep", "mi_fitness"),
    }
    assert result["sleep_sessions"][0]["value"] == 60
    assert [phase["stage"] for phase in result["sleep_sessions"][0]["stages"]] == ["light", "awake"]


def test_archive_corrected_report_supersedes_an_older_export(tmp_path, monkeypatch):
    file = tmp_path / "hlth_center_aggregated_fitness_data.csv"
    db = tmp_path / "activity.sqlite3"
    monkeypatch.setattr(importer, "resolve_module_state_path", lambda **_: db)
    monkeypatch.setattr(importer, "ensure_module_mutation_allowed", lambda **_: None)
    for step_count, revision, expected_changes in ((100, 1, 1), (200, 2, 1), (100, 1, 0)):
        _csv(file, [
            _archive_row("steps", {"steps": step_count}, tag="daily_report", revision=revision),
        ])
        result = importer.import_activity("archive", tmp_path)
        assert result.changed_records == expected_changes
    view = activity_data(db, "7d", "Europe/Warsaw", now=datetime(
        2026, 3, 30, 7, tzinfo=timezone.utc
    ))
    points = view["series"][0]["points"]
    assert [point["value"] for point in points if point["value"] is not None] == [200]


def test_archive_rolls_back_after_a_late_schema_error(tmp_path, monkeypatch):
    file = tmp_path / "hlth_center_aggregated_fitness_data.csv"
    malformed = tmp_path / "hlth_center_fitness_data.csv"
    db = tmp_path / "activity.sqlite3"
    _csv(file, [_archive_row("steps", {"steps": 100}, tag="daily_report")])
    _csv(malformed, [{"missing": "columns"}])
    monkeypatch.setattr(importer, "_BATCH_SIZE", 1)
    monkeypatch.setattr(importer, "resolve_module_state_path", lambda **_: db)
    monkeypatch.setattr(importer, "ensure_module_mutation_allowed", lambda **_: None)
    with pytest.raises(importer.ImportInputError, match="required columns"):
        importer.import_activity("archive", tmp_path)
    assert not activity_data(db, "all", "UTC")["series"]


@pytest.mark.parametrize(
    "payload",
    [
        '{"from":1}',
        '{"from":"2026-03-27T00:00:00Z","to":"2026-03-29T00:00:00Z","steps":[]}',
        '{"from":"2026-03-28T00:00:00Z","to":"2026-03-29T00:00:00Z","steps":1}',
    ],
)
def test_invalid_health_export_fails_at_cli_without_printing_payload(tmp_path, capsys, payload):
    path = tmp_path / "private.json"
    path.write_text(payload, encoding="utf-8")
    assert importer.main(["health-connect", str(path), "--dry-run"]) == 2
    capture = capsys.readouterr()
    assert not capture.out
    assert "24 hours" in capture.err
    assert payload not in capture.err
    assert str(path) not in capture.err


def test_health_connect_dry_run_cli_reports_only_counts(tmp_path, capsys):
    path = tmp_path / "private.json"
    _write_health(path, {
        "steps": [{
            "source": "com.xiaomi.wearable", "start": "2026-03-29T06:00:00Z",
            "end": "2026-03-29T06:30:00Z", "count": 763,
        }],
    })
    assert importer.main(["health-connect", str(path), "--dry-run"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats == {
        "changed_records": 0, "dry_run": True, "file_count": 1, "input_rows": 1,
        "invalid_rows": 0, "normalized_records": 1, "skipped_rows": 0,
    }


def test_cli_respects_environment_write_guard(tmp_path, monkeypatch, capsys):
    def deny_mutations(**_):
        raise PermissionError("test guard")

    monkeypatch.setattr(importer, "ensure_module_mutation_allowed", deny_mutations)
    assert importer.main(["archive", str(tmp_path)]) == 2
    assert "does not permit" in capsys.readouterr().err
