from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from venom_core.api import transport_access

from venom_module_smart_home.api import activity, smart_home

PREFIX = "/api/v1/smart-home/activity"
LOCAL_URL = "http://localhost:3300"


@pytest.fixture
def client():
    app = FastAPI()
    app.add_middleware(transport_access.TransportAccessMiddleware)
    app.include_router(smart_home.router)
    return TestClient(app, base_url=LOCAL_URL, client=("127.0.0.1", 1))


def test_activity_is_opt_in(client, monkeypatch):
    monkeypatch.delenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", raising=False)
    response = client.get(f"{PREFIX}/capabilities")
    assert response.json() == {"enabled": False}
    assert response.headers["Cache-Control"] == "no-store"
    denied = client.get(f"{PREFIX}/series")
    assert denied.status_code == 403
    assert denied.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("zone", ["", "  ", "Europe/Athens"])
def test_activity_reads_local_empty_store(client, monkeypatch, tmp_path, zone):
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "true")
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_TIMEZONE", zone)
    path = tmp_path / "activity.sqlite3"
    monkeypatch.setattr(activity, "resolve_module_state_path", lambda **_: path)

    assert client.get(f"{PREFIX}/capabilities").json() == {"enabled": True}
    response = client.get(f"{PREFIX}/series", params={"period": "30d"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    payload = response.json()
    assert payload["period"] == "30d"
    assert payload["timezone"] == (zone.strip() or "Europe/Warsaw")
    assert payload["series"] == []
    assert payload["last_measurement_at"] is None
    assert not path.exists()
    assert client.get(f"{PREFIX}/series", params={"period": "unknown"}).status_code == 422


@pytest.mark.parametrize("headers", [
    {"Origin": "http://other.example"},
    {"Origin": "http://localhost:9999"},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_cross_origin_browser_cannot_read_activity(client, monkeypatch, headers):
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "true")
    assert client.get(f"{PREFIX}/capabilities", headers=headers).json() == {"enabled": False}
    assert client.get(f"{PREFIX}/series", headers=headers).status_code == 403


@pytest.mark.parametrize("headers", [
    {"Host": "other.example"},
    {"Host": "localhost:invalid"},
    {"Host": "[::1"},
    [("Host", "localhost"), ("Host", "localhost")],
])
def test_activity_router_does_not_accept_untrusted_host(monkeypatch, headers):
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "true")
    app = FastAPI()
    app.include_router(activity.router, prefix="/api/v1/smart-home")
    with TestClient(app, base_url=LOCAL_URL, client=("127.0.0.1", 1)) as local_client:
        capabilities = local_client.get(f"{PREFIX}/capabilities", headers=headers)
        assert capabilities.json() == {"enabled": False}
        denied = local_client.get(f"{PREFIX}/series", headers=headers)
        assert denied.status_code == 403
        assert denied.json() == {"detail": "activity_local_access_required"}


@pytest.mark.parametrize("base_url", [LOCAL_URL, "http://192.168.1.10:3300"])
def test_activity_uses_smart_home_operator_policy(client, monkeypatch, tmp_path, base_url):
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "true")
    monkeypatch.setattr(transport_access, "SETTINGS", SimpleNamespace(
        VENOM_OPERATOR_ACCESS="trusted_lan",
        VENOM_LAN_ORIGINS=f"{LOCAL_URL},http://192.168.1.10:3300",
    ))
    monkeypatch.setattr(activity, "resolve_module_state_path", lambda **_: tmp_path / "activity.db")
    proxy_headers = {
        "X-Venom-Proxy": "1",
        "X-Venom-Client-Address": "127.0.0.1",
        "X-Venom-Shared-Entry": "1",
    }
    capabilities = f"{base_url}{PREFIX}/capabilities"
    series = f"{base_url}{PREFIX}/series"
    assert client.get(capabilities, headers=proxy_headers).json() == {"enabled": True}
    assert client.get(series, headers=proxy_headers).status_code == 200
    cross_site = proxy_headers | {"Sec-Fetch-Site": "cross-site"}
    assert client.get(series, headers=cross_site).status_code == 403
    unlisted = proxy_headers | {"Host": "other.example"}
    assert client.get(series, headers=unlisted).status_code == 403


def test_read_errors_do_not_expose_storage_details(client, monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_ENABLED", "1")
    monkeypatch.setenv("VENOM_SMART_HOME_ACTIVITY_TIMEZONE", "Europe/Warsaw")
    monkeypatch.setattr(activity, "resolve_module_state_path", lambda **_: tmp_path / "private.db")

    def fail(*_args):
        raise sqlite3.DatabaseError("private storage detail")

    monkeypatch.setattr(activity, "activity_data", fail)
    response = client.get(f"{PREFIX}/series")
    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"detail": "activity_data_unavailable"}
    assert "Activity data unavailable" in caplog.text
    assert "private storage detail" in caplog.text
