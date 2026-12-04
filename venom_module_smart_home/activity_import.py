"""Import local Mi Fitness archives and Health Connect pilot exports."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import Path
from typing import Any

from venom_core.core.module_data_policy import (
    ensure_module_mutation_allowed,
    resolve_module_state_path,
)

from venom_module_smart_home.activity_store import ActivityRecord, open_store, upsert_records

_ARCHIVE_DAY = "hlth_center_aggregated_fitness_data.csv"
_ARCHIVE_RAW = "hlth_center_fitness_data.csv"
_ARCHIVE_WORKOUT = "hlth_center_sport_record.csv"
_JSON_MAX_BYTES = 16 * 1024 * 1024
_BATCH_SIZE = 1_000

_ARCHIVE_POINT_FIELDS = {
    "heart_rate": "bpm",
    "resting_heart_rate": "bpm",
    "spo2": "spo2",
}
# Keep overlapping interval/sample data apart from the panel's canonical series.
_ARCHIVE_RESEARCH_FIELDS = {
    "steps": {
        "steps_sample": "steps",
        "distance_sample": "distance",
        "step_calories_sample": "calories",
    },
    "calories": {"active_calories_sample": "calories"},
    "stress": {"stress_sample": "stress"},
    "single_heart_rate": {"manual_heart_rate": "bpm"},
    "single_spo2": {"manual_spo2": "spo2"},
    "single_stress": {"manual_stress": "stress"},
    "single_temperature": {"skin_temperature": "body_temperature"},
    "training_load": {"training_load": "current_day_train_load"},
    "weight": {"weight": "weight"},
}
_ARCHIVE_RESEARCH_DETAILS = {
    "training_load": ("current_train_load_level", "wtl_sum"),
    "weight": (
        "basal_metabolism", "bmi", "body_fat_rate", "bone_mass", "bone_rate", "fat_mass",
        "moisture_rate", "muscle_mass", "protein_mass", "protein_rate",
    ),
}
_SLEEP_DETAILS = (
    "avg_hr", "min_hr", "max_hr", "avg_spo2", "min_spo2", "max_spo2", "breath_quality",
    "awake_count", "sleep_awake_duration", "sleep_deep_duration", "sleep_light_duration",
    "sleep_rem_duration",
)
_WORKOUT_DETAILS = (
    "avg_cadence", "max_cadence", "avg_pace", "min_pace", "max_pace", "avg_speed", "max_speed",
    "avg_stride", "avg_height", "min_height", "max_height", "rise_height", "fall_height",
    "avg_hrm", "min_hrm", "max_hrm", "avg_spo2", "min_spo2", "max_spo2", "steps",
    "train_effect", "anaerobic_train_effect", "train_load", "recover_time", "vo2_max",
    "running_ability_index", "valid_duration", "hrm_warm_up_duration", "hrm_fat_burning_duration",
    "hrm_aerobic_duration", "hrm_anaerobic_duration", "hrm_extreme_duration",
)
_HEALTH_FIELDS = {
    "steps": ("steps", "count"),
    "heart_rate": ("heart_rate", "bpm"),
    "oxygen_saturation": ("spo2", "percent"),
    "sleep": ("sleep", ""),
}
_XIAOMI_STAGES = {2: "deep", 3: "light", 4: "rem", 5: "awake"}
# Android Health Connect SleepSessionRecord.StageType.
_ANDROID_STAGES = {
    1: "awake",
    2: "sleeping",
    3: "awake",
    4: "light",
    5: "deep",
    6: "rem",
    7: "awake",
}
_ASLEEP_STAGES = {"deep", "light", "rem", "sleeping"}
_DAILY_FIELDS = {
    "steps": (("steps", "steps"), ("distance", "distance")),
    "calories": (("active_calories", "calories"),),
    "heart_rate": (("heart_rate", "avg_hr"), ("resting_heart_rate", "avg_rhr")),
    "spo2": (("spo2", "avg_spo2"),),
    "sleep": (("sleep", "total_duration"),),
    "stress": (("stress", "avg_stress"),),
    "intensity": (("activity_duration", "duration"),),
    "valid_stand": (("standing_hours", "count"),),
}
_DAILY_BOUNDS = {
    "heart_rate": ("min_hr", "max_hr"),
    "spo2": ("min_spo2", "max_spo2"),
    "stress": ("min_stress", "max_stress"),
}


class ImportInputError(ValueError):
    """The selected file is not a supported local export."""


@dataclass
class ImportStats:
    input_rows: int = 0
    normalized_records: int = 0
    skipped_rows: int = 0
    invalid_rows: int = 0
    changed_records: int = 0
    file_count: int = 0


def _mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Expected an object.")
    return value


def _list(value: Any) -> list:
    if not isinstance(value, list):
        raise ValueError("Expected a list.")
    return value


def _numeric(value: Any, *, minimum: float = 0, maximum: float = math.inf) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not minimum <= value <= maximum
        or not math.isfinite(value)
    ):
        raise ValueError("Invalid numeric value.")
    return float(value)


def _metric_value(metric: str, value: Any) -> float:
    if metric in {"heart_rate", "resting_heart_rate"}:
        return _numeric(value, minimum=1, maximum=300)
    if metric in {"spo2", "stress"}:
        return _numeric(value, minimum=1 if metric == "spo2" else 0, maximum=100)
    return _numeric(value)


def _epoch(value: Any) -> datetime:
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    return datetime.fromtimestamp(_numeric(value), tz=timezone.utc)


def _iso(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Expected a timestamp.")
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("Expected a timestamp with an offset.")
    return instant.astimezone(timezone.utc)


def _interval(start: datetime, end: datetime) -> None:
    if end <= start:
        raise ValueError("Invalid interval.")


def _hashed_id(*parts: Any) -> str:
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _archive_details(row: dict[str, str]) -> dict[str, Any]:
    value = row.get("UpdateTime", "") or ""
    if value.isascii() and value.isdecimal() and len(value) <= 16:
        return {"source_updated": int(value)}
    return {}


def _daily_details(metric: str, data: dict[str, Any]) -> dict[str, Any]:
    bounds = _DAILY_BOUNDS.get(metric)
    if bounds is not None and all(data.get(key) is not None for key in bounds):
        low, high = (data[key] for key in bounds)
        if all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            for value in (low, high)
        ):
            minimum = 0 if metric == "stress" else 1
            maximum = 300 if metric == "heart_rate" else 100
            if minimum <= low <= high <= maximum:
                return {"low": float(low), "high": float(high)}
    if metric == "sleep" and (score := data.get("sleep_score")) is not None:
        return {"score": _numeric(score, maximum=100)}
    return {}


def _archive_daily(row: dict[str, str]) -> Iterator[ActivityRecord]:
    fields = _DAILY_FIELDS.get(row["Key"])
    if row["Tag"] != "daily_report" or fields is None:
        return
    stamp = _epoch(row["Time"])
    # Mi Fitness emits UTC midnight for the calendar label of its daily reports.
    day = stamp.date().isoformat()
    value = _mapping(json.loads(row["Value"]))
    for metric, field in fields:
        if value.get(field) is not None:
            yield ActivityRecord(
                metric=metric,
                source="archive",
                external_id=f"daily:{metric}:{day}",
                start=stamp,
                end=None,
                value=_metric_value(metric, value[field]),
                day=day,
                details=_archive_details(row) | _daily_details(metric, value),
            )


def _sleep_stages(
    data: dict[str, Any],
    start: datetime,
    end: datetime,
    *,
    archive: bool,
) -> tuple[list[dict[str, str]], float | None]:
    fields = ("items", "start_time", "end_time", "state") if archive else (
        "stages",
        "start",
        "end",
        "type",
    )
    items, start_key, end_key, stage_key = fields
    parse_time = _epoch if archive else _iso
    stage_names = _XIAOMI_STAGES if archive else _ANDROID_STAGES
    parsed = []
    for item in _list(data.get(items, [])):
        raw = _mapping(item)
        left = parse_time(raw.get(start_key))
        right = parse_time(raw.get(end_key))
        code = raw.get(stage_key)
        if type(code) is not int:
            raise ValueError("Invalid stage identifier.")
        name = stage_names.get(code, "unknown")
        if archive:
            # Some exported phases extend past the recorded session boundary.
            left, right = max(left, start), min(right, end)
            if right <= left:
                continue
        if not start <= left < right <= end:
            raise ValueError("Invalid sleep stage interval.")
        parsed.append((left, right, name))

    stages = []
    sleep_seconds = 0.0
    previous_end = start
    for left, right, name in sorted(parsed):
        if left < previous_end:
            raise ValueError("Overlapping sleep stages.")
        previous_end = right
        stages.append({"start": left.isoformat(), "end": right.isoformat(), "stage": name})
        if name in _ASLEEP_STAGES:
            sleep_seconds += (right - left).total_seconds()
    return stages, sleep_seconds / 60 if sleep_seconds else None


def _archive_numbers(data: dict[str, Any], fields: tuple[str, ...]) -> dict[str, float]:
    return {
        field: float(value)
        for field in fields
        if type(value := data.get(field)) in (int, float) and math.isfinite(value)
    }


def _archive_raw(row: dict[str, str]) -> Iterator[ActivityRecord]:
    metric = row["Key"]
    fields = _ARCHIVE_RESEARCH_FIELDS.get(metric)
    if fields is None and metric not in _ARCHIVE_POINT_FIELDS and metric != "sleep":
        return
    payload = _mapping(json.loads(row["Value"]))
    at = _epoch(row["Time"])
    identifier = _hashed_id("archive-raw", metric, row.get("Sid"), at.isoformat())
    details = _archive_details(row)
    if fields is not None:
        details.update(_archive_numbers(payload, _ARCHIVE_RESEARCH_DETAILS.get(metric, ())))
        if row.get("Sid"):
            details["source_ref"] = _hashed_id("archive-source", row["Sid"])
        for name, field in fields.items():
            if payload.get(field) is not None:
                value = _metric_value(name, payload[field])
                yield ActivityRecord(name, "archive", identifier, at, None, value, details=details)
    elif metric == "sleep":
        start = _epoch(payload.get("bedtime"))
        end = _epoch(payload.get("wake_up_time"))
        _interval(start, end)
        stages, _ = _sleep_stages(payload, start, end, archive=True)
        if stages:
            # Xiaomi reports minutes asleep, excluding waking phases, when these phases exist.
            duration = _numeric(payload.get("duration"))
        else:
            duration = None
        details.update(_archive_numbers(payload, _SLEEP_DETAILS), stages=stages)
        if payload.get("is_uncomplete") is True:
            details["partial"] = True
        yield ActivityRecord(metric, "archive", identifier, start, end, duration, details=details)
    else:
        value = _metric_value(metric, payload.get(_ARCHIVE_POINT_FIELDS[metric]))
        yield ActivityRecord(metric, "archive", identifier, at, None, value, details=details)


def _archive_workout(row: dict[str, str]) -> Iterator[ActivityRecord]:
    data = _mapping(json.loads(row["Value"]))
    start, end = _epoch(data.get("start_time")), _epoch(data.get("end_time"))
    _interval(start, end)
    category = row["Key"]
    label = category if category in {"outdoor_walking", "free_training"} else "other"
    identifier = _hashed_id("archive-workout", category, row.get("Sid"), row["Time"])
    summary = _archive_numbers(data, _WORKOUT_DETAILS)
    summary.update(_archive_numbers(data, ("distance", "calories")))
    if "distance" in summary:
        summary["meters"] = summary.pop("distance")
    if "calories" in summary:
        summary["kcal"] = summary.pop("calories")
    yield ActivityRecord(
        "workout",
        "archive",
        identifier,
        start,
        end,
        (end - start).total_seconds() / 60,
        details=_archive_details(row) | summary | {"label": label},
    )


def _archive_inputs(path: Path) -> dict[str, Path]:
    if not path.is_dir():
        raise ImportInputError("Select the directory containing the Mi Fitness CSV export.")
    verified = {}
    kinds = (_ARCHIVE_DAY, _ARCHIVE_RAW, _ARCHIVE_WORKOUT)
    for candidate in path.iterdir():
        for name in kinds:
            if candidate.name == name or candidate.name.endswith("_" + name):
                if name in verified:
                    raise ImportInputError("The directory contains several copies of a CSV table.")
                if not candidate.is_file():
                    raise ImportInputError("A Mi Fitness export table is not a file.")
                verified[name] = candidate
    if not verified:
        raise ImportInputError("No supported Mi Fitness CSV tables were found.")
    return verified


def _archive_records(path: Path, stats: ImportStats) -> Iterator[ActivityRecord]:
    readers = {
        _ARCHIVE_DAY: (_archive_daily, {"Tag", "Key", "Time", "Value"}),
        _ARCHIVE_RAW: (_archive_raw, {"Sid", "Key", "Time", "Value"}),
        _ARCHIVE_WORKOUT: (_archive_workout, {"Sid", "Key", "Time", "Value"}),
    }
    inputs = _archive_inputs(path)
    for name, (parse, required) in readers.items():
        file = inputs.get(name)
        if file is None:
            continue
        stats.file_count += 1
        with file.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None:
                continue
            if not required.issubset(reader.fieldnames):
                raise ImportInputError("A Mi Fitness CSV table is missing required columns.")
            for row in reader:
                stats.input_rows += 1
                try:
                    records = list(parse(row))
                except (ValueError, KeyError, TypeError, ArithmeticError, OSError):
                    stats.invalid_rows += 1
                    continue
                if not records:
                    stats.skipped_rows += 1
                    continue
                stats.normalized_records += len(records)
                yield from records


def _health_source(package: Any) -> str | None:
    if package == "com.xiaomi.wearable":
        return "mi_fitness"
    if isinstance(package, str) and (
        package in {"android", "com.android.healthconnect.controller"}
        or package.startswith("com.android.healthconnect.phone.")
    ):
        return "android"
    return None


def _health_record(
    group: str,
    data: dict[str, Any],
    lower: datetime,
    upper: datetime,
) -> ActivityRecord | None:
    source = _health_source(data.get("source"))
    if source is None:
        return None

    metric, field = _HEALTH_FIELDS[group]
    details: dict[str, Any] = {"partial": True}
    if metric in {"steps", "sleep"}:
        start, end = _iso(data.get("start")), _iso(data.get("end"))
        _interval(start, end)
        if not lower <= start < end <= upper:
            raise ValueError("Record is outside the export window.")
    else:
        start, end = _iso(data.get("time")), None
        if not lower <= start < upper:
            raise ValueError("Record is outside the export window.")
    if metric == "sleep":
        if end is None:
            raise ValueError("A sleep record requires an end time.")
        stages, value = _sleep_stages(data, start, end, archive=False)
        details["stages"] = stages
    else:
        value = _metric_value(metric, data.get(field))

    record_id = data.get("id")
    if record_id is None:
        identifier = _hashed_id(
            "pilot", source, metric, start.isoformat(), end.isoformat() if end else None, value,
            details,
        )
    else:
        if not isinstance(record_id, str) or not record_id or len(record_id) > 256:
            raise ValueError("Invalid Health Connect record identifier.")
        identifier = _hashed_id("health-connect", source, metric, record_id)
    return ActivityRecord(metric, source, identifier, start, end, value, details=details)


def _health_records(path: Path, stats: ImportStats) -> Iterator[ActivityRecord]:
    with path.open("rb") as stream:
        raw = stream.read(_JSON_MAX_BYTES + 1)
    if len(raw) > _JSON_MAX_BYTES:
        raise ImportInputError("The JSON export exceeds the supported file size.")
    try:
        payload = _mapping(json.loads(raw))
        lower, upper = _iso(payload.get("from")), _iso(payload.get("to"))
        _interval(lower, upper)
        if upper - lower > timedelta(hours=24):
            raise ValueError("Expected the pilot export's maximum 24-hour window.")
        groups = {
            group: _list(payload[group]) for group in _HEALTH_FIELDS if group in payload
        }
        if not groups:
            raise ValueError("The export does not contain supported record groups.")
    except (ValueError, TypeError, OverflowError) as exc:
        raise ImportInputError(
            "Expected a Health Connect pilot JSON export from at most 24 hours."
        ) from exc

    stats.file_count = 1
    for group, items in groups.items():
        for item in items:
            stats.input_rows += 1
            try:
                record = _health_record(group, _mapping(item), lower, upper)
            except (ValueError, TypeError, ArithmeticError):
                stats.invalid_rows += 1
                continue
            if record is None:
                stats.skipped_rows += 1
                continue
            stats.normalized_records += 1
            yield record


def import_activity(
    kind: str,
    input_path: Path,
    *,
    dry_run: bool = False,
) -> ImportStats:
    stats = ImportStats()
    readers = {"archive": _archive_records, "health-connect": _health_records}
    if kind not in readers:
        raise ImportInputError("Unsupported import format.")
    records = readers[kind](input_path, stats)
    if dry_run:
        for _ in records:
            pass
        return stats

    try:
        ensure_module_mutation_allowed(module_id="smart_home", operation_name="activity_import")
    except PermissionError as exc:
        raise ImportInputError("The current profile does not permit the import.") from exc
    path = resolve_module_state_path(module_id="smart_home", file_name="activity.sqlite3")
    initial_batch = list(islice(records, _BATCH_SIZE))
    if not initial_batch:
        return stats
    with open_store(path) as connection:
        stats.changed_records = upsert_records(connection, initial_batch)
        while batch := list(islice(records, _BATCH_SIZE)):
            stats.changed_records += upsert_records(connection, batch)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=("archive", "health-connect"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Validate without changing data.")
    args = parser.parse_args(argv)
    try:
        stats = import_activity(args.format, args.path, dry_run=args.dry_run)
    except ImportInputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, csv.Error, UnicodeError):
        print("Could not read the export or save the local data.", file=sys.stderr)
        return 2
    print(json.dumps(asdict(stats) | {"dry_run": args.dry_run}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
