from venom_module_google_home.bridge import gemini_session


def test_get_bridge_mock(monkeypatch) -> None:
    monkeypatch.setattr(gemini_session.SETTINGS, "GOOGLE_HOME_BRIDGE_MODE", "mock", raising=False)
    mode, bridge = gemini_session.get_bridge()
    result = bridge.healthcheck()
    assert mode == "mock"
    assert result.status == "ok"


def test_get_bridge_android_without_device_is_degraded(monkeypatch) -> None:
    monkeypatch.setattr(
        gemini_session.SETTINGS,
        "GOOGLE_HOME_BRIDGE_MODE",
        "unofficial_gemini_mobile",
        raising=False,
    )
    monkeypatch.setattr(gemini_session.SETTINGS, "GOOGLE_HOME_BRIDGE_DEVICE_ID", "", raising=False)

    mode, bridge = gemini_session.get_bridge()
    result = bridge.healthcheck()
    assert mode == "unofficial_gemini_mobile"
    assert result.status == "degraded"
