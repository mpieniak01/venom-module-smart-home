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
    monkeypatch.setenv("FEATURE_GOOGLE_HOME_BRIDGE", "true")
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

