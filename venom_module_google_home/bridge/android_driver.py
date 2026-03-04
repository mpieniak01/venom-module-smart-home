from __future__ import annotations

import os


class AndroidDriver:
    """Experimental adapter shell for future ADB/UI automation wiring."""

    def __init__(self) -> None:
        self._device_id = (os.getenv("GOOGLE_HOME_BRIDGE_DEVICE_ID") or "").strip()

    def send_to_gemini(self, text: str) -> tuple[bool, str]:
        if not self._device_id:
            return False, "GOOGLE_HOME_BRIDGE_DEVICE_ID is not configured"
        if not text.strip():
            return False, "command text is empty"
        return False, "experimental adapter placeholder"

