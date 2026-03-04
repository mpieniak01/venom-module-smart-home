from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

from venom_core.config import SETTINGS
from venom_core.core.module_data_policy import resolve_module_data_root

from venom_module_google_home.api.schemas import (
    AuditRecord,
    BridgeHealthResponse,
    CommandRecord,
    UiActionKind,
    UiActionResponse,
    UiLayoutConfig,
    UiSectionSnapshot,
    UiSnapshotResponse,
    UiStateMapping,
    UiTileLayout,
    UiTileSnapshot,
)
from venom_module_google_home.bridge.gemini_session import get_bridge
from venom_module_google_home.services.policy import PolicyEngine
from venom_module_google_home.services.state import ModuleStateStore

MODULE_ID = "google_home_bridge"
DEFAULT_LAYOUT_PATH = Path(__file__).resolve().parents[1] / "config" / "layout.default.json"
NON_MUTATING_ACTIONS: set[UiActionKind] = {"details", "open_children"}

DEFAULT_ENTITY_STATES: dict[str, str] = {
    "device.air_purifier_xiaomi_4_compact": "on",
    "device.monitoring": "off",
    "device.air_purifier_generic": "on",
    "device.xiaomi_h40_vacuum": "paused",
    "group.pokoj_lights": "collapsed",
    "device.lampa": "off",
    "device.sufit": "off",
    "device.pokoj_nest": "offline",
}


class CommandService:
    def __init__(self) -> None:
        self._lock = RLock()
        self._mode, self._bridge = get_bridge()
        require_confirm = self._is_true(
            self._setting("GOOGLE_HOME_BRIDGE_REQUIRE_CONFIRM_FOR_HIGH_RISK"),
            default=True,
        )
        self._policy = PolicyEngine(require_confirm_for_high_risk=require_confirm)

        root = self._resolve_data_root()
        self._store = ModuleStateStore(root)
        self._store.ensure()

        self._commands = self._store.load_commands()
        self._audit = self._store.load_audit()
        self._devices = self._store.load_devices()
        self._entity_states = self._store.load_runtime_state()
        self._layout = self._load_layout()
        self._ensure_default_entity_states()

    @staticmethod
    def _is_true(value: str | None, *, default: bool) -> bool:
        if value is None:
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _setting(name: str) -> str | None:
        value = getattr(SETTINGS, name, None)
        if value is not None:
            return str(value)
        raw = os.getenv(name)
        return str(raw) if raw is not None else None

    @classmethod
    def _resolve_data_root(cls) -> Path:
        raw = (cls._setting("GOOGLE_HOME_BRIDGE_DATA_ROOT") or "").strip()
        if raw:
            return Path(raw).resolve()
        return resolve_module_data_root(module_id=MODULE_ID)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    @staticmethod
    def _load_layout_file(path: Path) -> UiLayoutConfig:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return UiLayoutConfig.model_validate(payload)

    def _load_layout(self) -> UiLayoutConfig:
        runtime_override = (self._setting("GOOGLE_HOME_BRIDGE_LAYOUT_PATH") or "").strip()
        if runtime_override:
            override_path = Path(runtime_override).expanduser()
            if override_path.exists():
                return self._load_layout_file(override_path)

        stored_override = self._store.load_layout_override()
        if stored_override:
            return UiLayoutConfig.model_validate(stored_override)
        return self._load_layout_file(DEFAULT_LAYOUT_PATH)

    def _ensure_default_entity_states(self) -> None:
        changed = False
        for entity_id in self._collect_entity_ids(self._layout.sections):
            if entity_id in self._entity_states:
                continue
            self._entity_states[entity_id] = DEFAULT_ENTITY_STATES.get(entity_id, "off")
            changed = True
        if changed:
            self._store.save_runtime_state(self._entity_states)

    @staticmethod
    def _collect_entity_ids(sections: list) -> list[str]:
        entity_ids: list[str] = []

        def walk(tile: UiTileLayout) -> None:
            entity_ids.append(tile.entity_id)
            for child in tile.children:
                walk(child)

        for section in sections:
            for tile in section.tiles:
                walk(tile)
        return entity_ids

    def _emit_audit(self, command: CommandRecord, result: str) -> None:
        self._audit.append(
            AuditRecord(
                audit_id=f"audit-{uuid4().hex[:12]}",
                actor=command.actor,
                normalized_intent=command.normalized_intent,
                original_text=command.original_text,
                target_room=command.target_room,
                target_device=command.target_device,
                execution_channel=command.bridge_channel,
                result=result,
                timestamp=self._now(),
            )
        )
        self._store.save_audit(self._audit)

    def list_commands(self, *, limit: int = 100) -> list[CommandRecord]:
        with self._lock:
            return list(reversed(self._commands[-limit:]))

    def get_command(self, command_id: str) -> CommandRecord | None:
        with self._lock:
            for item in self._commands:
                if item.command_id == command_id:
                    return item
            return None

    def _update_command(self, updated: CommandRecord) -> None:
        for idx, item in enumerate(self._commands):
            if item.command_id == updated.command_id:
                self._commands[idx] = updated
                break
        self._store.save_commands(self._commands)

    def _execute_bridge(self, command: CommandRecord) -> CommandRecord:
        sent = command.model_copy(
            update={
                "status": "sent_to_gemini",
                "updated_at": self._now(),
            }
        )
        self._update_command(sent)

        result = self._bridge.execute(sent.original_text)
        final = sent.model_copy(
            update={
                "status": result.status,
                "bridge_detail": result.detail,
                "updated_at": self._now(),
            }
        )
        self._update_command(final)
        self._emit_audit(final, final.status)
        return final

    def create_command(
        self,
        *,
        actor: str,
        text: str,
        confirm: bool,
        target_room: str | None,
        target_device: str | None,
    ) -> CommandRecord:
        with self._lock:
            decision = self._policy.evaluate(text=text, confirm=confirm)
            now = self._now()
            status = "queued"
            policy_reason = decision.reason
            if not decision.allowed:
                status = "rejected_policy"
            elif decision.requires_confirmation:
                status = "awaiting_confirmation"

            command = CommandRecord(
                command_id=f"cmd-{uuid4().hex[:12]}",
                actor=actor,
                original_text=text,
                normalized_intent=decision.normalized_intent,
                target_room=target_room,
                target_device=target_device,
                status=status,
                requires_confirmation=decision.requires_confirmation,
                policy_reason=policy_reason,
                created_at=now,
                updated_at=now,
            )
            self._commands.append(command)
            self._store.save_commands(self._commands)

            if status == "rejected_policy":
                self._emit_audit(command, status)
                return command
            if status == "awaiting_confirmation":
                self._emit_audit(command, status)
                return command
            return self._execute_bridge(command)

    def confirm_command(
        self,
        *,
        command_id: str,
        actor: str,
        confirm: bool,
    ) -> CommandRecord | None:
        with self._lock:
            command = self.get_command(command_id)
            if command is None:
                return None
            if actor != command.actor:
                raise PermissionError("only command owner can confirm")
            if not confirm:
                rejected = command.model_copy(
                    update={
                        "status": "rejected_policy",
                        "policy_reason": "user rejected confirmation",
                        "updated_at": self._now(),
                    }
                )
                self._update_command(rejected)
                self._emit_audit(rejected, rejected.status)
                return rejected

            resumed = command.model_copy(
                update={
                    "status": "queued",
                    "requires_confirmation": False,
                    "policy_reason": None,
                    "updated_at": self._now(),
                }
            )
            self._update_command(resumed)
            return self._execute_bridge(resumed)

    def list_audit(self, *, limit: int = 100) -> list[AuditRecord]:
        with self._lock:
            return list(reversed(self._audit[-limit:]))

    def list_devices(self) -> list[str]:
        with self._lock:
            known = set(self._devices)
            known.update(self._collect_entity_ids(self._layout.sections))
            return sorted(known)

    def bridge_healthcheck(self) -> BridgeHealthResponse:
        result = self._bridge.healthcheck()
        return BridgeHealthResponse(status=result.status, mode=self._mode, detail=result.detail)

    def get_ui_layout(self) -> UiLayoutConfig:
        with self._lock:
            return self._layout.model_copy(deep=True)

    def save_ui_layout(self, layout: UiLayoutConfig) -> UiLayoutConfig:
        with self._lock:
            self._layout = layout
            self._store.save_layout_override(layout.model_dump(mode="json"))
            self._ensure_default_entity_states()
            return self._layout.model_copy(deep=True)

    def _tile_state(self, tile: UiTileLayout) -> str:
        fallback = DEFAULT_ENTITY_STATES.get(tile.entity_id, "off")
        return self._entity_states.get(tile.entity_id, fallback)

    @staticmethod
    def _render_subtitle(
        *,
        tile: UiTileLayout,
        state_label: str,
        state: str,
        off_count: int,
    ) -> str:
        value = tile.subtitle_template
        value = value.replace("{{state_label}}", state_label)
        value = value.replace("{{state}}", state)
        value = value.replace("{{off_count}}", str(off_count))
        return value

    @staticmethod
    def _fallback_state_mapping(state: str) -> UiStateMapping:
        return UiStateMapping(label=state.replace("_", " "), tone="muted")

    def _to_tile_snapshot(self, tile: UiTileLayout) -> UiTileSnapshot:
        children = [self._to_tile_snapshot(child) for child in tile.children]
        state = self._tile_state(tile)
        mapping = tile.state_map.get(state) or self._fallback_state_mapping(state)
        off_count = sum(
            1 for child in children if child.state in {"off", "offline", "paused", "docked"}
        )
        subtitle = self._render_subtitle(
            tile=tile,
            state_label=mapping.label,
            state=state,
            off_count=off_count,
        )
        return UiTileSnapshot(
            id=tile.id,
            entity_id=tile.entity_id,
            kind=tile.kind,
            title=tile.title,
            subtitle=subtitle,
            icon=tile.icon,
            state=state,
            tone=mapping.tone,
            actions=tile.actions,
            children=children,
        )

    def get_ui_snapshot(self) -> UiSnapshotResponse:
        with self._lock:
            sections = [
                UiSectionSnapshot(
                    id=section.id,
                    title=section.title,
                    layout=section.layout,
                    columns=section.columns,
                    tiles=[self._to_tile_snapshot(tile) for tile in section.tiles],
                )
                for section in self._layout.sections
            ]
            return UiSnapshotResponse(
                schema_version=self._layout.schema_version,
                view_id=self._layout.view_id,
                room_id=self._layout.room_id,
                room_title=self._layout.room_title,
                theme=self._layout.theme,
                sections=sections,
                generated_at=self._now(),
            )

    def _find_tile(self, entity_id: str) -> UiTileLayout | None:
        def walk(tiles: list[UiTileLayout]) -> UiTileLayout | None:
            for tile in tiles:
                if tile.entity_id == entity_id:
                    return tile
                nested = walk(tile.children)
                if nested is not None:
                    return nested
            return None

        for section in self._layout.sections:
            found = walk(section.tiles)
            if found is not None:
                return found
        return None

    @staticmethod
    def _command_text_for_action(*, action: UiActionKind, tile: UiTileLayout) -> str:
        title_norm = tile.title.lower()
        device_hint = "device"
        if tile.icon in {"air-purifier", "purifier"}:
            device_hint = "purifier"
        elif tile.icon in {"vacuum"}:
            device_hint = "vacuum"
        elif tile.icon in {"lights", "lightbulb"}:
            device_hint = "light"
        elif tile.icon in {"camera"}:
            device_hint = "camera"
        if action == "toggle":
            return f"toggle {device_hint} {title_norm}"
        if action == "start":
            return f"start {device_hint} {title_norm}"
        if action == "stop":
            return f"stop {device_hint} {title_norm}"
        if action == "return_to_base":
            return f"return {device_hint} {title_norm} to base"
        if action == "toggle_group":
            return f"toggle lights {title_norm}"
        return f"control {device_hint} {title_norm}"

    def _apply_entity_state(self, *, entity_id: str, action: UiActionKind) -> None:
        current = self._entity_states.get(entity_id, "off")
        if action == "toggle":
            self._entity_states[entity_id] = "off" if current == "on" else "on"
        elif action == "start":
            self._entity_states[entity_id] = "running"
        elif action == "stop":
            self._entity_states[entity_id] = "paused"
        elif action == "return_to_base":
            self._entity_states[entity_id] = "docked"
        elif action == "toggle_group":
            self._entity_states[entity_id] = "expanded" if current == "collapsed" else "collapsed"
        self._store.save_runtime_state(self._entity_states)

    def execute_ui_action(
        self,
        *,
        entity_id: str,
        action: UiActionKind,
        actor: str,
        confirm: bool,
    ) -> UiActionResponse:
        with self._lock:
            tile = self._find_tile(entity_id)
            if tile is None:
                raise ValueError("Unknown entity_id")
            if action not in tile.actions:
                raise PermissionError("Action not allowed for this tile")
            if action in NON_MUTATING_ACTIONS:
                return UiActionResponse(
                    entity_id=entity_id,
                    action=action,
                    command=None,
                    status="ignored",
                    detail="Non-mutating action",
                )
            text = self._command_text_for_action(action=action, tile=tile)

        command = self.create_command(
            actor=actor,
            text=text,
            confirm=confirm,
            target_room=self._layout.room_title,
            target_device=tile.title,
        )
        if command.status == "acknowledged":
            with self._lock:
                self._apply_entity_state(entity_id=entity_id, action=action)
        return UiActionResponse(
            entity_id=entity_id,
            action=action,
            command=command,
            status="accepted",
            detail=command.status,
        )


_service: CommandService | None = None


def get_command_service() -> CommandService:
    global _service
    if _service is None:
        _service = CommandService()
    return _service
