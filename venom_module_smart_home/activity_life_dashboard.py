"""Normalize signed Life Dashboard Health Connect payloads for the activity store."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, Field

from .activity_store import ActivityRecord

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
Quantity = Annotated[float, Field(strict=True, ge=0, le=2**53 - 1)]
Identifier = Annotated[str, Field(min_length=1, max_length=256)]
Seconds = Annotated[int, Field(strict=True, ge=0, le=31 * 86400)]
_SLEEPING = {"sleeping", "light", "deep", "rem"}
_STAGES = _SLEEPING | {"awake", "awake_in_bed", "out_of_bed"}
_RAW_METRICS = {
    "sleep": "sleep",
    "heart_rate": "heart_rate",
    "oxygen_saturation": "spo2",
    "exercise": "workout",
}


class _DailyTotal(BaseModel):
    day: date = Field(alias="date")
    steps: Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)] | None = None
    distance_meters: Quantity | None = None
    active_calories: Quantity | None = None
    total_calories: Quantity | None = None

    def metrics(self) -> dict[str, int | float | None]:
        return {
            "steps": self.steps,
            "distance": self.distance_meters,
            "active_calories": self.active_calories,
            "total_calories": self.total_calories,
        }


class _RawRecord(BaseModel):
    uuid: Identifier
    source: Identifier | None = None


class _HeartRate(_RawRecord):
    time: AwareDatetime
    bpm: Annotated[int, Field(strict=True, ge=1, le=1000)]


class _OxygenSaturation(_RawRecord):
    time: AwareDatetime
    percentage: Annotated[float, Field(strict=True, ge=0, le=100)]


class _SleepStage(BaseModel):
    start_time: AwareDatetime
    end_time: AwareDatetime
    stage: Annotated[str, Field(max_length=32)]


class _Sleep(_RawRecord):
    session_end_time: AwareDatetime
    duration_seconds: Seconds
    stages: Annotated[list[_SleepStage], Field(max_length=4096)] = Field(default_factory=list)


class _Exercise(_RawRecord):
    start_time: AwareDatetime
    end_time: AwareDatetime
    duration_seconds: Seconds
    type: Annotated[str, Field(min_length=1, max_length=80)]
    name: Annotated[str, Field(max_length=100)] | None = None
    title: Annotated[str, Field(max_length=512)] | None = None
    meters: Quantity | None = None
    kcal: Quantity | None = None


class _Deletion(BaseModel):
    type: Identifier
    uuid: Identifier


class _Payload(BaseModel):
    source: Literal["health_connect"]
    timestamp: AwareDatetime
    timezone: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    sequence: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
    daily_totals: Annotated[list[_DailyTotal], Field(max_length=400)] = Field(default_factory=list)
    sleep: list[_Sleep] = Field(default_factory=list)
    heart_rate: list[_HeartRate] = Field(default_factory=list)
    oxygen_saturation: list[_OxygenSaturation] = Field(default_factory=list)
    exercise: list[_Exercise] = Field(default_factory=list)
    deleted_records: list[_Deletion] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class SyncBatch:
    generation: int
    sequence: int
    revision: int
    records: list[ActivityRecord]
    deleted: list[tuple[str, str]]


def _sleep_details(item: _Sleep) -> tuple[datetime, float | None, list[dict[str, str]]]:
    end = item.session_end_time.astimezone(UTC)
    start = end - timedelta(seconds=item.duration_seconds)
    if not item.stages:
        return start, item.duration_seconds / 60, []

    stages = []
    asleep_seconds = 0.0
    has_known_stage = False
    cursor = start
    for stage in sorted(item.stages, key=lambda value: value.start_time):
        left = max(cursor, stage.start_time.astimezone(UTC))
        right = min(end, stage.end_time.astimezone(UTC))
        if left >= right:
            continue
        name = stage.stage if stage.stage in _STAGES else "unknown"
        cursor = right
        stages.append({"start": left.isoformat(), "end": right.isoformat(), "stage": name})
        has_known_stage |= name != "unknown"
        if name in _SLEEPING:
            asleep_seconds += (right - left).total_seconds()
    return start, asleep_seconds / 60 if has_known_stage else None, stages


def parse_sync(body: bytes, zone: ZoneInfo, generation: int) -> SyncBatch | None:
    data = json.loads(body)
    if not isinstance(data, dict) or data.get("source") != "health_connect":
        raise ValueError("Unsupported source")
    if data.get("test") is True or not (
        data.keys() & (_RAW_METRICS.keys() | {"daily_totals", "deleted_records"})
    ):
        return None

    payload = _Payload.model_validate(data)
    if payload.timezone is not None:
        try:
            zone = ZoneInfo(payload.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Invalid snapshot time zone") from exc
    timestamp = payload.timestamp.astimezone(UTC)
    if not EPOCH <= timestamp <= datetime.now(UTC) + timedelta(minutes=10):
        raise ValueError("Invalid snapshot time")

    revision = (timestamp - EPOCH) // timedelta(microseconds=1)
    version = {"source_updated": revision, "sequence": payload.sequence, "generation": generation}
    sender_day = timestamp.astimezone(zone).date()
    records = []
    seen = set()
    for total in payload.daily_totals:
        if not EPOCH.date() <= total.day <= sender_day or total.day in seen:
            raise ValueError("Invalid snapshot day")
        seen.add(total.day)
        day = total.day.isoformat()
        start = datetime.combine(total.day, time.min, tzinfo=zone).astimezone(UTC)
        details = version | {"partial": total.day == sender_day}
        for metric, value in total.metrics().items():
            if value is not None:
                records.append(
                    ActivityRecord(metric, "health_connect", day, start, None, value, day, details)
                )

    def add(
        metric: str,
        item: _RawRecord,
        start: datetime,
        end: datetime | None,
        value: float | None,
        **details: object,
    ) -> None:
        if not EPOCH <= start <= (end or start) <= timestamp + timedelta(minutes=10):
            raise ValueError("Invalid Health Connect measurement interval")
        if item.source:
            details["origin"] = item.source
        records.append(
            ActivityRecord(
                metric,
                "health_connect",
                item.uuid,
                start,
                end,
                value,
                details=version | details | {"partial": False},
            )
        )

    for item in payload.heart_rate:
        add("heart_rate", item, item.time, None, item.bpm)
    for item in payload.oxygen_saturation:
        add("spo2", item, item.time, None, item.percentage)
    for item in payload.sleep:
        start, minutes, stages = _sleep_details(item)
        add("sleep", item, start, item.session_end_time, minutes, stages=stages)
    for item in payload.exercise:
        add(
            "workout",
            item,
            item.start_time,
            item.end_time,
            item.duration_seconds / 60,
            label=item.name or item.type,
            title=item.title,
            meters=item.meters,
            kcal=item.kcal,
        )

    deleted = [
        (_RAW_METRICS[item.type], item.uuid)
        for item in payload.deleted_records
        if item.type in _RAW_METRICS
    ]
    return SyncBatch(generation, payload.sequence, revision, records, deleted)
