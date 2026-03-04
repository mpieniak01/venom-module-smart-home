from __future__ import annotations

import json
from pathlib import Path


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "module.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert payload["module_id"] == "google_home_bridge"
    assert payload["backend"]["router_import"] == "venom_module_google_home.api.routes:router"

    policy = payload["backend"]["data_policy"]
    assert policy["storage_mode"] == "core_prefixed"
    assert policy["mutation_guard"] == "core_environment_policy"
    assert isinstance(policy["state_files"], list)
    assert "runtime-state.json" in policy["state_files"]
    assert "layout-state.json" in policy["state_files"]
