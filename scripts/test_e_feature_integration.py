"""Integration test for E-repo feature surface integration — read-only.

Loaded by file path to avoid the pre-existing circular import in
quant_nanggroe.api.routes.__init__.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

route_path = REPO / "quant_nanggroe" / "api" / "routes" / "e_feature_surface.py"
adapter_path = REPO / "quant_nanggroe" / "engine" / "strategies" / "e_feature_adapter.py"

for p in (route_path, adapter_path):
    assert p.exists(), p


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


route_mod = load_module("e_feature_surface", route_path)
adapter_mod = load_module("e_feature_adapter", adapter_path)

assert route_mod.router is not None
# Router paths are relative; app.py mounts this router under /api, so the
# public path is /api/e-feature-surface (covered by tests/test_e_feature_surface.py).
routes = [getattr(r, "path", "") for r in route_mod.router.routes]
assert "/e-feature-surface" in routes, routes

candidates = adapter_mod.e_feature_candidates()
assert len(candidates) == 13
assert all(c["admitted"] is False for c in candidates)
assert adapter_mod.is_admitted("Vibe-Trading") is False

print("E_FEATURE_INTEGRATION_TEST_PASS")
