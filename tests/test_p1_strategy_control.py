"""P1-16: strategy toggles must change runtime state, not just a config file.

The UI writes ``data/strategy_config.json``. Runtime disabling happens in
``StrategyLifecycleManager``. These controls pin the binding between the two:
disable must reach the lifecycle, enable must never resurrect, and params must
not claim runtime application.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import strategies as strategy_routes
from quant_nanggroe.engine.evolution.strategy_disabler import StrategyDisabler
from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
from quant_nanggroe.security.auth import UserRole
from quant_nanggroe.types.engine import StrategyStatus


class _Request:
    def __init__(self, role: UserRole | None):
        self.state = SimpleNamespace(user_role=role)


def _isolate_strategy_config(tmp_path, monkeypatch):
    path = tmp_path / "strategy_config.json"
    monkeypatch.setattr(strategy_routes, "_STRATEGY_CONFIG_PATH", path)
    monkeypatch.setattr(strategy_routes, "_strategy_config", {})
    monkeypatch.setattr(strategy_routes, "list_strategies", lambda: ["momentum"])
    monkeypatch.setattr(strategy_routes, "_resolve_strategy", lambda name: "momentum")
    monkeypatch.setattr(
        strategy_routes, "create_strategy", lambda name: SimpleNamespace(params={})
    )
    return path


@pytest.fixture
def lifecycle(monkeypatch):
    # Never touch paper_state/strategy_lifecycle.json from a test.
    monkeypatch.setattr(StrategyLifecycleManager, "_load", lambda self: None)
    monkeypatch.setattr(StrategyLifecycleManager, "_persist", lambda self: None)
    manager = StrategyLifecycleManager()
    manager.register_strategy("momentum")
    return manager


def _wire_runtime(monkeypatch, lifecycle):
    monkeypatch.setattr(
        strategy_routes,
        "_get_strategy_disabler",
        lambda: StrategyDisabler(lifecycle=lifecycle),
    )


@pytest.mark.asyncio
async def test_toggle_requires_admin_and_leaves_runtime_untouched(
    tmp_path, monkeypatch, lifecycle
):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    _wire_runtime(monkeypatch, lifecycle)
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=False)

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.toggle_strategy(
            "momentum", toggle, _Request(UserRole.VIEWER)
        )

    assert exc.value.status_code == 403
    assert lifecycle.strategies["momentum"].state == StrategyStatus.ACTIVE
    assert not path.exists()


@pytest.mark.asyncio
async def test_disable_calls_runtime_disabler_then_persists(
    tmp_path, monkeypatch, lifecycle
):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    _wire_runtime(monkeypatch, lifecycle)
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=False)

    result = await strategy_routes.toggle_strategy(
        "momentum", toggle, _Request(UserRole.ADMIN)
    )

    assert lifecycle.strategies["momentum"].state == StrategyStatus.KILLED
    assert result["enabled"] is False
    assert result["runtime_state"] == "KILLED"
    assert result["applied"] is True
    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["momentum"]["enabled"] is False


@pytest.mark.asyncio
async def test_disable_refused_by_runtime_does_not_persist(
    tmp_path, monkeypatch, lifecycle
):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    _wire_runtime(monkeypatch, lifecycle)
    # Listed in the registry but absent from the lifecycle: the disabler
    # refuses (no auditable transition), so the route must refuse too.
    del lifecycle.strategies["momentum"]
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=False)

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.toggle_strategy(
            "momentum", toggle, _Request(UserRole.ADMIN)
        )

    assert exc.value.status_code == 409
    assert not path.exists()


@pytest.mark.asyncio
async def test_enable_killed_is_409_and_never_resurrects(
    tmp_path, monkeypatch, lifecycle
):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    _wire_runtime(monkeypatch, lifecycle)
    lifecycle.mark_killed("momentum", "P1-16 negative control", attributable=True)
    mark_active_calls: list[tuple] = []
    monkeypatch.setattr(
        lifecycle,
        "mark_active",
        lambda *args, **kwargs: mark_active_calls.append((args, kwargs)),
    )
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=True)

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.toggle_strategy(
            "momentum", toggle, _Request(UserRole.ADMIN)
        )

    assert exc.value.status_code == 409
    assert "re-fit" in exc.value.detail
    assert mark_active_calls == []
    assert lifecycle.strategies["momentum"].state == StrategyStatus.KILLED
    assert not path.exists()


@pytest.mark.asyncio
async def test_enable_active_is_a_persisted_noop(tmp_path, monkeypatch, lifecycle):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    _wire_runtime(monkeypatch, lifecycle)
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=True)

    result = await strategy_routes.toggle_strategy(
        "momentum", toggle, _Request(UserRole.ADMIN)
    )

    assert result["enabled"] is True
    assert result["runtime_state"] == "ACTIVE"
    assert lifecycle.strategies["momentum"].state == StrategyStatus.ACTIVE
    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["momentum"]["enabled"] is True


@pytest.mark.asyncio
async def test_params_requires_admin(tmp_path, monkeypatch):
    path = _isolate_strategy_config(tmp_path, monkeypatch)

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.update_strategy_params(
            "momentum", {"lookback": 30}, _Request(UserRole.TRADER)
        )

    assert exc.value.status_code == 403
    assert not path.exists()


@pytest.mark.asyncio
async def test_params_response_declares_display_only(tmp_path, monkeypatch):
    path = _isolate_strategy_config(tmp_path, monkeypatch)

    result = await strategy_routes.update_strategy_params(
        "momentum", {"lookback": 30}, _Request(UserRole.ADMIN)
    )

    assert result["runtime_applied"] is False
    assert "evolver" in result["note"]
    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["momentum"]["params"] == {"lookback": 30}
