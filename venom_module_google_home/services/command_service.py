from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

from venom_core.core.module_data_policy import resolve_module_data_root

from venom_module_google_home.api.schemas import (
    AuditRecord,
    BridgeHealthResponse,
    CommandRecord,
)
from venom_module_google_home.bridge.gemini_session import get_bridge
from venom_module_google_home.services.policy import PolicyEngine
from venom_module_google_home.services.state import ModuleStateStore

MODULE_ID = "google_home_bridge"


class CommandService:
    def __init__(self) -> None:
        self._lock = RLock()
        self._mode, self._bridge = get_bridge()
        require_confirm = self._is_true(
            os.getenv("GOOGLE_HOME_BRIDGE_REQUIRE_CONFIRM_FOR_HIGH_RISK"),
            default=True,
        )
        self._policy = PolicyEngine(require_confirm_for_high_risk=require_confirm)

        root = self._resolve_data_root()
        self._store = ModuleStateStore(root)
        self._store.ensure()

        self._commands = self._store.load_commands()
        self._audit = self._store.load_audit()
        self._devices = self._store.load_devices()

    @staticmethod
    def _is_true(value: str | None, *, default: bool) -> bool:
        if value is None:
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _resolve_data_root() -> Path:
        raw = (os.getenv("GOOGLE_HOME_BRIDGE_DATA_ROOT") or "").strip()
        if raw:
            return Path(raw).resolve()
        return resolve_module_data_root(module_id=MODULE_ID)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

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
            return list(self._devices)

    def bridge_healthcheck(self) -> BridgeHealthResponse:
        result = self._bridge.healthcheck()
        return BridgeHealthResponse(status=result.status, mode=self._mode, detail=result.detail)


_service: CommandService | None = None


def get_command_service() -> CommandService:
    global _service
    if _service is None:
        _service = CommandService()
    return _service
