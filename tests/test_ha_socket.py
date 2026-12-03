from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from venom_module_smart_home.api import ha_socket


class Socket:
    def __init__(self, messages):
        self.messages = iter(messages)
        self.sent = []

    async def send(self, payload):
        self.sent.append(json.loads(payload))

    async def recv(self):
        message = next(self.messages, None)
        if message is None:
            raise OSError("closed")
        return json.dumps(message)


def test_subscription_recovers_through_sse_when_ha_disconnects(monkeypatch):
    socket = Socket([
        {"type": "auth_required"},
        {"type": "auth_ok"},
        {"id": 1, "type": "result", "success": True},
        {"type": "event", "id": 2},
        {"type": "event", "id": 1, "event": {"c": {"light.lampka": {"brightness": 1}}}},
    ])

    @asynccontextmanager
    async def connect(url, **kwargs):
        assert url == ha_socket.HA_SOCKET
        yield socket

    async def collect():
        return [message async for message in ha_socket.state_changes("token", ["light.lampka"])]

    monkeypatch.setattr(ha_socket, "connect", connect)
    assert asyncio.run(collect()) == [
        "retry: 5000\n\n", "event: ready\ndata: {}\n\n", "event: change\ndata: {}\n\n",
    ]
    assert socket.sent == [
        {"type": "auth", "access_token": "token"},
        {"id": 1, "type": "subscribe_entities", "entity_ids": ["light.lampka"]},
    ]


def test_daily_energy_requests_only_changes_for_the_selected_sensor(monkeypatch):
    sensor = "sensor.energy"
    records = [{"start": 1764806400000, "change": 0.25}]
    socket = Socket([{"id": 1, "success": True, "result": {sensor: records}}])

    @asynccontextmanager
    async def connect(token):
        assert token == "token"
        yield socket

    monkeypatch.setattr(ha_socket, "home_assistant_socket", connect)
    now = datetime.now(timezone.utc)
    assert asyncio.run(ha_socket.daily_energy("token", sensor, now, now)) == records
    assert socket.sent[0]["statistic_ids"] == [sensor]
    assert socket.sent[0]["types"] == ["change"]
    assert socket.sent[0]["period"] == "day"
