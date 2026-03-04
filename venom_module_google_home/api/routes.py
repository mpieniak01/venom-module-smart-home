from __future__ import annotations

import os
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from venom_core.config import SETTINGS
from venom_core.core.module_data_policy import ensure_module_mutation_allowed

from venom_module_google_home.api.schemas import (
    AuditListResponse,
    BridgeHealthResponse,
    CommandAcceptedResponse,
    CommandConfirmRequest,
    CommandCreateRequest,
    CommandListResponse,
    DevicesResponse,
    UiActionRequest,
    UiActionResponse,
    UiLayoutConfig,
    UiLayoutResponse,
    UiSnapshotResponse,
)
from venom_module_google_home.services.command_service import (
    MODULE_ID,
    CommandService,
    get_command_service,
)


def _module_data_guard(request: Request) -> None:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        try:
            ensure_module_mutation_allowed(
                module_id=MODULE_ID,
                operation_name=f"{request.method.lower()}:{request.url.path}",
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


router = APIRouter(
    prefix="/api/v1/google-home",
    tags=["google-home"],
    dependencies=[Depends(_module_data_guard)],
)


def _is_true(raw: str | None) -> bool:
    return bool(raw and raw.strip().lower() in {"1", "true", "yes", "on"})


def _feature_guard() -> None:
    feature_enabled = bool(getattr(SETTINGS, "FEATURE_GOOGLE_HOME_BRIDGE", False))
    if not feature_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Google Home module disabled",
        )


def _allowed_users_guard(actor: str) -> None:
    raw = str(getattr(SETTINGS, "GOOGLE_HOME_BRIDGE_ALLOWED_USERS", "") or "").strip()
    if not raw:
        raw = (os.getenv("GOOGLE_HOME_BRIDGE_ALLOWED_USERS") or "").strip()
    if not raw:
        return
    allowed = {item.strip() for item in raw.split(",") if item.strip()}
    if actor not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for this user",
        )


def _extract_actor(
    x_authenticated_user: Annotated[str | None, Header()] = None,
    x_user: Annotated[str | None, Header()] = None,
    x_admin_user: Annotated[str | None, Header()] = None,
) -> str:
    for candidate in (x_authenticated_user, x_user, x_admin_user):
        if candidate:
            return candidate
    return "unknown"


def _actor_required(actor: Annotated[str, Depends(_extract_actor)]) -> str:
    if actor == "unknown":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authenticated user header",
        )
    _allowed_users_guard(actor)
    return actor


FeatureDep = Annotated[None, Depends(_feature_guard)]
ActorDep = Annotated[str, Depends(_actor_required)]
ServiceDep = Annotated[CommandService, Depends(get_command_service)]


@router.post("/commands", response_model=CommandAcceptedResponse)
async def create_command(
    payload: CommandCreateRequest,
    _feature: FeatureDep,
    actor: ActorDep,
    service: ServiceDep,
) -> CommandAcceptedResponse:
    command = service.create_command(
        actor=actor,
        text=payload.text,
        confirm=payload.confirm,
        target_room=payload.target_room,
        target_device=payload.target_device,
    )
    return CommandAcceptedResponse(command=command)


@router.get("/commands/{command_id}", response_model=CommandAcceptedResponse)
async def get_command(
    command_id: str,
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
) -> CommandAcceptedResponse:
    command = service.get_command(command_id)
    if command is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Command not found")
    return CommandAcceptedResponse(command=command)


@router.get("/commands", response_model=CommandListResponse)
async def list_commands(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> CommandListResponse:
    items = service.list_commands(limit=limit)
    return CommandListResponse(items=items, count=len(items))


@router.post("/commands/{command_id}/confirm", response_model=CommandAcceptedResponse)
async def confirm_command(
    command_id: str,
    payload: CommandConfirmRequest,
    _feature: FeatureDep,
    actor: ActorDep,
    service: ServiceDep,
) -> CommandAcceptedResponse:
    try:
        command = service.confirm_command(
            command_id=command_id,
            actor=actor,
            confirm=payload.confirm,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if command is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Command not found")
    return CommandAcceptedResponse(command=command)


@router.get("/devices", response_model=DevicesResponse)
async def list_devices(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
) -> DevicesResponse:
    items = service.list_devices()
    return DevicesResponse(items=items, count=len(items))


@router.get("/audit", response_model=AuditListResponse)
async def list_audit(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> AuditListResponse:
    items = service.list_audit(limit=limit)
    return AuditListResponse(items=items, count=len(items))


@router.post("/bridge/healthcheck", response_model=BridgeHealthResponse)
async def bridge_healthcheck(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
) -> BridgeHealthResponse:
    return service.bridge_healthcheck()


@router.get("/ui/layout", response_model=UiLayoutResponse)
async def get_ui_layout(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
) -> UiLayoutResponse:
    return UiLayoutResponse(layout=service.get_ui_layout())


@router.put("/ui/layout", response_model=UiLayoutResponse)
async def put_ui_layout(
    payload: UiLayoutConfig,
    _feature: FeatureDep,
    actor: ActorDep,
    service: ServiceDep,
) -> UiLayoutResponse:
    if actor == "unknown":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authenticated user header",
        )
    return UiLayoutResponse(layout=service.save_ui_layout(payload))


@router.get("/ui/snapshot", response_model=UiSnapshotResponse)
async def get_ui_snapshot(
    _feature: FeatureDep,
    _actor: ActorDep,
    service: ServiceDep,
) -> UiSnapshotResponse:
    return service.get_ui_snapshot()


@router.post("/ui/actions/{entity_id}", response_model=UiActionResponse)
async def run_ui_action(
    entity_id: str,
    payload: UiActionRequest,
    _feature: FeatureDep,
    actor: ActorDep,
    service: ServiceDep,
) -> UiActionResponse:
    try:
        return service.execute_ui_action(
            entity_id=entity_id,
            action=payload.action,
            actor=actor,
            confirm=payload.confirm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
