"""Private HTTPS receiver for Life Dashboard's daily Health Connect totals."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import AwareDatetime, BaseModel, Field
from starlette.concurrency import run_in_threadpool
from venom_core.core.module_data_policy import (
    ensure_module_mutation_allowed,
    resolve_module_state_path,
)

from ..activity_store import ActivityRecord, open_store, upsert_records

SYNC_PATH = "/api/v1/smart-home/activity/sync"
_MAX_BYTES = 10 * 1024 * 1024
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NO_STORE = {"Cache-Control": "no-store"}


class _DailyTotal(BaseModel):
    day: date = Field(alias="date")
    steps: Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)] | None = None
    distance_meters: Annotated[float, Field(strict=True, ge=0, le=2**53 - 1)] | None = None


class _Payload(BaseModel):
    source: Literal["health_connect"]
    timestamp: AwareDatetime
    timezone: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    sequence: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
    daily_totals: Annotated[list[_DailyTotal], Field(max_length=400)]


def _error(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail=code, headers=_NO_STORE)


async def _body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isascii() or not declared.isdecimal()):
        raise _error(400, "invalid_body_length")
    if declared is not None and (len(declared) > 8 or int(declared) > _MAX_BYTES):
        raise _error(413, "activity_payload_too_large")

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > _MAX_BYTES:
            raise _error(413, "activity_payload_too_large")
        body.extend(chunk)
    return bytes(body)


def _records(body: bytes, zone: ZoneInfo) -> list[ActivityRecord]:
    data = json.loads(body)
    if not isinstance(data, dict) or data.get("source") != "health_connect":
        raise ValueError("Unsupported source")
    if data.get("test") is True or "daily_totals" not in data:
        return []

    payload = _Payload.model_validate(data)
    try:
        if payload.timezone is not None:
            zone = ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Invalid snapshot time zone") from exc
    timestamp = payload.timestamp.astimezone(UTC)
    # Reject future clock errors while accepting queued snapshots and older backfill days.
    if timestamp < _EPOCH or timestamp > datetime.now(UTC) + timedelta(minutes=10):
        raise ValueError("Invalid snapshot time")
    sender_day = timestamp.astimezone(zone).date()
    revision = (timestamp - _EPOCH) // timedelta(microseconds=1)
    records = []
    seen = set()
    for total in payload.daily_totals:
        if total.day < _EPOCH.date() or total.day > sender_day or total.day in seen:
            raise ValueError("Invalid snapshot day")
        seen.add(total.day)
        day = total.day.isoformat()
        start = datetime.combine(total.day, time.min, tzinfo=zone).astimezone(UTC)
        details = {
            "source_updated": revision,
            "sequence": payload.sequence,
            "partial": total.day == sender_day,
        }
        for metric, value in (("steps", total.steps), ("distance", total.distance_meters)):
            if value is not None:
                records.append(
                    ActivityRecord(
                        metric=metric,
                        source="health_connect",
                        external_id=day,
                        start=start,
                        end=None,
                        value=value,
                        day=day,
                        details=details,
                    )
                )
    return records


def _store(records: list[ActivityRecord]) -> None:
    ensure_module_mutation_allowed(module_id="smart_home", operation_name="activity_sync")
    path = resolve_module_state_path(module_id="smart_home", file_name="activity.sqlite3")
    with open_store(path) as connection:
        upsert_records(connection, records)


def _signing_secret() -> bytes:
    location = os.getenv("VENOM_SMART_HOME_ACTIVITY_SYNC_SECRET_FILE", "").strip()
    if not location:
        raise RuntimeError("Set VENOM_SMART_HOME_ACTIVITY_SYNC_SECRET_FILE")
    with Path(location).expanduser().open("rb") as stream:
        secret = stream.read(4097).decode("utf-8").strip().encode("utf-8")
    if not 32 <= len(secret) <= 4096:
        raise RuntimeError("Activity signing secret must contain between 32 and 4096 UTF-8 bytes")
    return secret


def create_app() -> FastAPI:
    """Serve the signed receiver independently of the Smart Home read API."""
    secret = _signing_secret()
    try:
        zone = ZoneInfo(os.getenv("VENOM_SMART_HOME_ACTIVITY_TIMEZONE", "Europe/Warsaw").strip())
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError("Invalid VENOM_SMART_HOME_ACTIVITY_TIMEZONE") from exc

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post(SYNC_PATH, status_code=204)
    async def receive(request: Request) -> Response:
        if request.url.scheme != "https":
            raise _error(403, "activity_sync_requires_https")
        signatures = request.headers.getlist("x-signature")
        if len(signatures) != 1 or len(signatures[0]) != 71:
            raise _error(401, "invalid_activity_signature")
        body = await _body(request)
        expected = b"sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest().encode("ascii")
        if not hmac.compare_digest(expected, signatures[0].encode("latin-1")):
            raise _error(401, "invalid_activity_signature")

        try:
            records = _records(body, zone)
        except (ValueError, OverflowError) as exc:
            raise _error(422, "invalid_activity_snapshot") from exc
        if records:
            try:
                await run_in_threadpool(_store, records)
            except PermissionError as exc:
                raise _error(403, "activity_mutation_disabled") from exc
            except (OSError, sqlite3.Error, ValueError) as exc:
                raise _error(503, "activity_storage_unavailable") from exc
        return Response(status_code=204, headers=_NO_STORE)

    return app
