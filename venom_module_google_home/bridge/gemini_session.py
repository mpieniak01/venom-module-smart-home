from __future__ import annotations

import os
import time
from dataclasses import dataclass

from venom_core.config import SETTINGS

from venom_module_google_home.bridge.android_driver import AndroidDriver


@dataclass(frozen=True)
class BridgeResult:
    ok: bool
    status: str
    detail: str


class GeminiBridge:
    def execute(self, text: str) -> BridgeResult:  # pragma: no cover - interface
        raise NotImplementedError

    def healthcheck(self) -> BridgeResult:  # pragma: no cover - interface
        raise NotImplementedError


class MockGeminiBridge(GeminiBridge):
    def execute(self, text: str) -> BridgeResult:
        normalized = text.strip().lower()
        if "timeout" in normalized:
            return BridgeResult(ok=False, status="timeout", detail="mock timeout")
        if "fail" in normalized:
            return BridgeResult(ok=False, status="failed_bridge", detail="mock failure")
        return BridgeResult(ok=True, status="acknowledged", detail="mock acknowledged")

    def healthcheck(self) -> BridgeResult:
        return BridgeResult(ok=True, status="ok", detail="mock bridge healthy")


class AndroidGeminiBridge(GeminiBridge):
    def __init__(self) -> None:
        self._driver = AndroidDriver()

    def execute(self, text: str) -> BridgeResult:
        ok, detail = self._driver.send_to_gemini(text)
        if not ok:
            return BridgeResult(ok=False, status="failed_bridge", detail=detail)
        time.sleep(0.1)
        return BridgeResult(ok=True, status="acknowledged", detail="android bridge acknowledged")

    def healthcheck(self) -> BridgeResult:
        raw_device_id = str(
            getattr(SETTINGS, "GOOGLE_HOME_BRIDGE_DEVICE_ID", "")
            or os.getenv("GOOGLE_HOME_BRIDGE_DEVICE_ID")
            or ""
        ).strip()
        if not raw_device_id:
            return BridgeResult(ok=False, status="degraded", detail="missing bridge device id")
        return BridgeResult(ok=True, status="ok", detail="android bridge configured")


def get_bridge() -> tuple[str, GeminiBridge]:
    mode = str(
        getattr(SETTINGS, "GOOGLE_HOME_BRIDGE_MODE", "")
        or os.getenv("GOOGLE_HOME_BRIDGE_MODE")
        or "mock"
    ).strip().lower()
    if mode == "unofficial_gemini_mobile":
        return mode, AndroidGeminiBridge()
    return "mock", MockGeminiBridge()
