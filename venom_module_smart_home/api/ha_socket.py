from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

HA_SOCKET = "ws://127.0.0.1:8123/api/websocket"


class HomeAssistantSocketError(Exception):
    """The Home Assistant WebSocket request could not be completed."""


async def receive(socket: ClientConnection, timeout: float = 6) -> dict:
    response = json.loads(await asyncio.wait_for(socket.recv(), timeout))
    if not isinstance(response, dict):
        raise HomeAssistantSocketError
    return response


@asynccontextmanager
async def home_assistant_socket(token: str) -> AsyncIterator[ClientConnection]:
    try:
        async with connect(HA_SOCKET, open_timeout=5, close_timeout=2, proxy=None) as socket:
            if (await receive(socket)).get("type") != "auth_required":
                raise HomeAssistantSocketError
            await socket.send(json.dumps({"type": "auth", "access_token": token}))
            if (await receive(socket)).get("type") != "auth_ok":
                raise HomeAssistantSocketError
            yield socket
    except (OSError, ValueError, TimeoutError, WebSocketException) as exc:
        raise HomeAssistantSocketError from exc


async def daily_energy(
    token: str, entity_id: str, start: datetime, end: datetime,
) -> list[dict[str, Any]]:
    async with home_assistant_socket(token) as socket:
        await socket.send(json.dumps({
            "id": 1,
            "type": "recorder/statistics_during_period",
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "statistic_ids": [entity_id],
            "period": "day",
            "types": ["change"],
        }))
        response = await receive(socket)
    if response.get("id") != 1 or not response.get("success"):
        raise HomeAssistantSocketError
    result = response.get("result")
    if not isinstance(result, dict):
        raise HomeAssistantSocketError
    samples = result.get(entity_id, [])
    if not isinstance(samples, list):
        raise HomeAssistantSocketError
    return samples


async def state_changes(token: str, entity_ids: list[str]) -> AsyncIterator[str]:
    yield "retry: 5000\n\n"
    try:
        async with home_assistant_socket(token) as socket:
            await socket.send(json.dumps({
                "id": 1, "type": "subscribe_entities", "entity_ids": entity_ids,
            }))
            response = await receive(socket)
            if response.get("id") != 1 or not response.get("success"):
                return
            yield "event: ready\ndata: {}\n\n"
            while True:
                try:
                    message = await receive(socket, timeout=15)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if message.get("type") == "event" and message.get("id") == 1:
                    # Only signal a change. Clients fetch the usual allowlisted views.
                    yield "event: change\ndata: {}\n\n"
    except HomeAssistantSocketError:
        # The browser reconnects and keeps polling on the REST API meanwhile.
        return
