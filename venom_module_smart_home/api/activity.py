from __future__ import annotations

import os
import sqlite3
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request, Response
from venom_core.api.transport_access import is_localhost_request
from venom_core.core.module_data_policy import resolve_module_state_path

from ..activity_store import activity_data

router = APIRouter(prefix="/activity")
Period = Literal["24h", "7d", "30d", "90d", "all"]
NO_STORE = {"Cache-Control": "no-store"}


def _activity_allowed(request: Request) -> bool:
    enabled = os.getenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "").strip().lower()
    if enabled not in {"1", "true", "yes", "on"} or not is_localhost_request(request):
        return False

    origin = request.headers.get("origin")
    return (
        request.headers.get("sec-fetch-site") not in {"cross-site", "same-site"}
        and (origin is None or origin == f"{request.url.scheme}://{request.url.netloc}")
    )


@router.get("/capabilities")
def capabilities(request: Request, response: Response) -> dict[str, bool]:
    response.headers.update(NO_STORE)
    return {"enabled": _activity_allowed(request)}


@router.get("/series")
def series(request: Request, response: Response, period: Period = "7d") -> dict:
    if not _activity_allowed(request):
        raise HTTPException(403, detail="activity_local_access_required", headers=NO_STORE)

    zone = os.getenv("VENOM_SMART_HOME_ACTIVITY_TIMEZONE", "Europe/Warsaw").strip()
    path = resolve_module_state_path(module_id="smart_home", file_name="activity.sqlite3")
    try:
        ZoneInfo(zone)
        result = activity_data(path, period, zone)
    except (OSError, sqlite3.Error, ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(503, detail="activity_data_unavailable", headers=NO_STORE) from exc
    response.headers.update(NO_STORE)
    return result
