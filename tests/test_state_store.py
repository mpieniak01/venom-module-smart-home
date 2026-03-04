from __future__ import annotations

import json
from pathlib import Path

from venom_module_google_home.services.state import ModuleStateStore


def test_runtime_state_roundtrip(tmp_path: Path) -> None:
    store = ModuleStateStore(tmp_path)
    store.ensure()

    assert store.load_runtime_state() == {}
    payload = {"device.test": "on", "group.pokoj": "collapsed"}
    store.save_runtime_state(payload)
    assert store.load_runtime_state() == payload


def test_layout_override_roundtrip(tmp_path: Path) -> None:
    store = ModuleStateStore(tmp_path)
    store.ensure()

    assert store.load_layout_override() is None
    layout = {"schema_version": 1, "room_id": "pokoj", "sections": []}
    store.save_layout_override(layout)
    assert store.load_layout_override() == layout


def test_invalid_serialized_shapes_return_safe_defaults(tmp_path: Path) -> None:
    store = ModuleStateStore(tmp_path)
    store.ensure()

    (tmp_path / "commands-state.json").write_text(json.dumps({"wrong": "shape"}), encoding="utf-8")
    (tmp_path / "audit-state.json").write_text(json.dumps({"wrong": "shape"}), encoding="utf-8")
    (tmp_path / "devices-cache.json").write_text(json.dumps({"wrong": "shape"}), encoding="utf-8")
    (tmp_path / "runtime-state.json").write_text(json.dumps(["wrong"]), encoding="utf-8")
    (tmp_path / "layout-state.json").write_text(json.dumps(["wrong"]), encoding="utf-8")

    assert store.load_commands() == []
    assert store.load_audit() == []
    assert store.load_devices() == []
    assert store.load_runtime_state() == {}
    assert store.load_layout_override() is None
