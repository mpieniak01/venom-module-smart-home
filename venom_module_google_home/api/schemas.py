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


UiTileKind = Literal["device", "group", "summary"]
UiLayoutMode = Literal["grid", "stack"]
UiTileTone = Literal["success", "warn", "error", "muted"]
UiActionKind = Literal[
    "toggle",
    "open_children",
    "details",
    "run_command",
    "start",
    "stop",
    "return_to_base",
    "toggle_group",
]


class UiStateMapping(BaseModel):
    label: str
    tone: UiTileTone = "muted"


class UiThemeStateToneTokens(BaseModel):
    success: str
    warn: str
    error: str
    muted: str


class UiThemeTokens(BaseModel):
    surface_token: str
    active_surface_token: str
    muted_surface_token: str
    text_primary_token: str
    text_secondary_token: str
    state_tone_tokens: UiThemeStateToneTokens


class UiSectionColumns(BaseModel):
    mobile: int = Field(ge=1, le=4)
    tablet: int = Field(ge=1, le=6)
    desktop: int = Field(ge=1, le=8)


class UiTileLayout(BaseModel):
    id: str
    entity_id: str
    kind: UiTileKind
    title: str
    subtitle_template: str = "{{state_label}}"
    icon: str
    state_map: dict[str, UiStateMapping]
    actions: list[UiActionKind] = Field(default_factory=list)
    children: list["UiTileLayout"] = Field(default_factory=list)


class UiSectionLayout(BaseModel):
    id: str
    title: str
    layout: UiLayoutMode = "grid"
    columns: UiSectionColumns
    tiles: list[UiTileLayout]


class UiLayoutConfig(BaseModel):
    schema_version: int = 1
    view_id: Literal["home_components"] = "home_components"
    room_id: str
    room_title: str
    theme: UiThemeTokens
    sections: list[UiSectionLayout]


class UiActionRequest(BaseModel):
    action: UiActionKind
    confirm: bool = False


class UiTileSnapshot(BaseModel):
    id: str
    entity_id: str
    kind: UiTileKind
    title: str
    subtitle: str
    icon: str
    state: str
    tone: UiTileTone
    actions: list[UiActionKind] = Field(default_factory=list)
    children: list["UiTileSnapshot"] = Field(default_factory=list)


class UiSectionSnapshot(BaseModel):
    id: str
    title: str
    layout: UiLayoutMode
    columns: UiSectionColumns
    tiles: list[UiTileSnapshot]


class UiSnapshotResponse(BaseModel):
    schema_version: int
    view_id: Literal["home_components"]
    room_id: str
    room_title: str
    theme: UiThemeTokens
    sections: list[UiSectionSnapshot]
    generated_at: datetime


class UiLayoutResponse(BaseModel):
    layout: UiLayoutConfig


class UiActionResponse(BaseModel):
    entity_id: str
    action: UiActionKind
    command: CommandRecord | None = None
    status: Literal["accepted", "ignored"]
    detail: str


UiTileLayout.model_rebuild()
UiTileSnapshot.model_rebuild()
