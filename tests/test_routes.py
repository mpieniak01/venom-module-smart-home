from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from venom_module_google_home.api.routes import router
from venom_module_google_home.services import command_service as service_module

AUTH = {"X-Authenticated-User": "tester"}


@pytest.fixture(autouse=True)
def isolated_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(service_module.SETTINGS, "FEATURE_GOOGLE_HOME_BRIDGE", True, raising=False)
    monkeypatch.setattr(service_module.SETTINGS, "GOOGLE_HOME_BRIDGE_MODE", "mock", raising=False)
    monkeypatch.setattr(
        service_module.SETTINGS, "GOOGLE_HOME_BRIDGE_DATA_ROOT", str(tmp_path), raising=False
    )
    monkeypatch.setattr(
        service_module.SETTINGS,
        "GOOGLE_HOME_BRIDGE_REQUIRE_CONFIRM_FOR_HIGH_RISK",
        True,
        raising=False,
    )
    monkeypatch.setenv("GOOGLE_HOME_BRIDGE_MODE", "mock")
    monkeypatch.setenv("GOOGLE_HOME_BRIDGE_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GOOGLE_HOME_BRIDGE_REQUIRE_CONFIRM_FOR_HIGH_RISK", "true")
    service_module._service = service_module.CommandService()


def build_client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_create_command_acknowledged() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/google-home/commands",
        json={"text": "turn off living room light"},
        headers=AUTH,
    )
    assert response.status_code == 200
    payload = response.json()["command"]
    assert payload["status"] == "acknowledged"


def test_high_risk_requires_confirmation() -> None:
    client = build_client()
    create = client.post(
        "/api/v1/google-home/commands",
        json={"text": "open garage door"},
        headers=AUTH,
    )
    assert create.status_code == 200
    command = create.json()["command"]
    assert command["status"] == "awaiting_confirmation"

    confirm = client.post(
        f"/api/v1/google-home/commands/{command['command_id']}/confirm",
        json={"confirm": True},
        headers=AUTH,
    )
    assert confirm.status_code == 200
    assert confirm.json()["command"]["status"] == "acknowledged"


def test_audit_and_list_endpoints() -> None:
    client = build_client()
    client.post(
        "/api/v1/google-home/commands",
        json={"text": "turn off bedroom lamp"},
        headers=AUTH,
    )

    listed = client.get("/api/v1/google-home/commands", headers=AUTH)
    assert listed.status_code == 200
    assert listed.json()["count"] >= 1

    audit = client.get("/api/v1/google-home/audit", headers=AUTH)
    assert audit.status_code == 200
    assert audit.json()["count"] >= 1

    health = client.post("/api/v1/google-home/bridge/healthcheck", headers=AUTH)
    assert health.status_code == 200
    assert health.json()["status"] in {"ok", "degraded", "down"}


def test_ui_snapshot_contains_seed_tiles() -> None:
    client = build_client()
    response = client.get("/api/v1/google-home/ui/snapshot", headers=AUTH)
    assert response.status_code == 200
    payload = response.json()
    assert payload["view_id"] == "home_components"
    assert payload["room_id"] == "pokoj"
    first_section = payload["sections"][0]
    titles = {tile["title"] for tile in first_section["tiles"]}
    assert "Monitoring" in titles
    assert "Odkurzacz automatyczny Xiaomi H40" in titles


def test_ui_action_triggers_command_and_state_update() -> None:
    client = build_client()
    action = client.post(
        "/api/v1/google-home/ui/actions/device.air_purifier_xiaomi_4_compact",
        json={"action": "toggle", "confirm": False},
        headers=AUTH,
    )
    assert action.status_code == 200
    payload = action.json()
    assert payload["status"] == "accepted"
    assert payload["command"]["status"] in {
        "acknowledged",
        "awaiting_confirmation",
        "rejected_policy",
    }

    snapshot = client.get("/api/v1/google-home/ui/snapshot", headers=AUTH)
    assert snapshot.status_code == 200
    tiles = snapshot.json()["sections"][0]["tiles"]
    states = {tile["entity_id"]: tile["state"] for tile in tiles}
    assert states["device.air_purifier_xiaomi_4_compact"] in {"on", "off"}


def test_ui_layout_get_put_roundtrip() -> None:
    client = build_client()
    current = client.get("/api/v1/google-home/ui/layout", headers=AUTH)
    assert current.status_code == 200
    layout = current.json()["layout"]
    layout["room_title"] = "Room QA"

    saved = client.put("/api/v1/google-home/ui/layout", json=layout, headers=AUTH)
    assert saved.status_code == 200
    assert saved.json()["layout"]["room_title"] == "Room QA"


def test_ui_action_details_is_ignored() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/google-home/ui/actions/device.pokoj_nest",
        json={"action": "details", "confirm": False},
        headers=AUTH,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ignored"
    assert payload["command"] is None


def test_ui_action_entity_not_found() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/google-home/ui/actions/device.unknown",
        json={"action": "toggle", "confirm": False},
        headers=AUTH,
    )
    assert response.status_code == 404


def test_ui_action_not_allowed_for_tile() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/google-home/ui/actions/device.pokoj_nest",
        json={"action": "toggle", "confirm": False},
        headers=AUTH,
    )
    assert response.status_code == 403


def test_requires_authenticated_user_header() -> None:
    client = build_client()
    response = client.get("/api/v1/google-home/ui/snapshot")
    assert response.status_code == 401
