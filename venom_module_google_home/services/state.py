from __future__ import annotations

import json
from pathlib import Path

from venom_module_google_home.api.schemas import AuditRecord, CommandRecord


class ModuleStateStore:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._commands_path = root / "commands-state.json"
        self._audit_path = root / "audit-state.json"
        self._devices_path = root / "devices-cache.json"

    def ensure(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def load_commands(self) -> list[CommandRecord]:
        if not self._commands_path.exists():
            return []
        data = json.loads(self._commands_path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        return [CommandRecord.model_validate(item) for item in data]

    def save_commands(self, commands: list[CommandRecord]) -> None:
        payload = [item.model_dump(mode="json") for item in commands]
        self._commands_path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")

    def load_audit(self) -> list[AuditRecord]:
        if not self._audit_path.exists():
            return []
        data = json.loads(self._audit_path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        return [AuditRecord.model_validate(item) for item in data]

    def save_audit(self, records: list[AuditRecord]) -> None:
        payload = [item.model_dump(mode="json") for item in records]
        self._audit_path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")

    def load_devices(self) -> list[str]:
        if not self._devices_path.exists():
            return ["living-room-light", "bedroom-lamp", "vacuum-main", "scene-night"]
        data = json.loads(self._devices_path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        return [str(item) for item in data]

