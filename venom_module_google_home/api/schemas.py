from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CommandStatus = Literal[
    "queued",
    "awaiting_confirmation",
    "sent_to_gemini",
    "acknowledged",
    "rejected_policy",
    "failed_bridge",
    "timeout",
]


class CommandCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    confirm: bool = False
    target_room: str | None = Field(default=None, max_length=120)
    target_device: str | None = Field(default=None, max_length=120)


class CommandConfirmRequest(BaseModel):
    confirm: bool = True
    pin: str | None = Field(default=None, max_length=32)


class CommandRecord(BaseModel):
    command_id: str
    actor: str
    original_text: str
    normalized_intent: str
    target_room: str | None = None
    target_device: str | None = None
    status: CommandStatus
    requires_confirmation: bool = False
    policy_reason: str | None = None
    bridge_channel: str = "gemini_mobile_bridge"
    bridge_detail: str | None = None
    created_at: datetime
    updated_at: datetime


class CommandListResponse(BaseModel):
    items: list[CommandRecord]
    count: int


class AuditRecord(BaseModel):
    audit_id: str
    actor: str
    normalized_intent: str
    original_text: str
    target_room: str | None = None
    target_device: str | None = None
    execution_channel: str
    result: str
    timestamp: datetime


class AuditListResponse(BaseModel):
    items: list[AuditRecord]
    count: int


class DevicesResponse(BaseModel):
    items: list[str]
    count: int


class BridgeHealthResponse(BaseModel):
    status: Literal["ok", "degraded", "down"]
    mode: str
    detail: str


class CommandAcceptedResponse(BaseModel):
    command: CommandRecord

