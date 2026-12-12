"""Negative controls for audit P1-08, P1-12, P1-15 and P1-16."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import credentials as cred_routes
from quant_nanggroe.api.routes import strategies as strategy_routes
from quant_nanggroe.engine.execution import order_gateway
from quant_nanggroe.engine.strategies import registry as reg
from quant_nanggroe.security.auth import UserRole
from quant_nanggroe.types.engine import StrategyStatus


class _FakeRiskManager:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        return {"verdict": "APPROVED"}


class _FakeExecutionManager:
    def __init__(self, risk_manager):
        self._risk_manager = risk_manager

    def get_risk_manager_for(self, account_login: int):
        return self._risk_manager if int(account_login) == 12345 else None


def _opening_request():
    return {
        "action": 1,
        "symbol": "EURUSD",
        "volume": 0.1,
        "type": 0,
    }


def _size_kwargs():
    return {
        "strategy": "momentum",
        "direction": "BUY",
        "entry": 1.10,
        "stop_loss": 1.09,
        "take_profit": 1.12,
        "account_balance": 100_000.0,
        "contract_size": 100_000.0,
    }


def test_gate_size_uses_sanctioned_risk_manager(monkeypatch):
    rm = _FakeRiskManager()
    fake_em = _FakeExecutionManager(rm)
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.get_execution_manager_if_built",
        lambda: fake_em,
    )

    order_gateway.enforce_size_gate(
        _opening_request(), account_login=12345, **_size_kwargs()
    )

    assert len(rm.calls) == 1, "gate must call the ExecutionManager's RiskManager"


def test_gate_size_refuses_when_no_risk_authority(monkeypatch):
    fake_em = _FakeExecutionManager(None)
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.get_execution_manager_if_built",
        lambda: fake_em,
    )

    with pytest.raises(
        order_gateway.OrderGatewayRefused, match="RISK_AUTHORITY_MISSING"
    ):
        order_gateway.enforce_size_gate(
            _opening_request(), account_login=99999, **_size_kwargs()
        )


def test_update_params_appends_audit_ledger(tmp_path, monkeypatch):
    defaults = tmp_path / "evolved_defaults.json"
    monkeypatch.setattr(reg, "_EVOLVED_DEFAULTS_PATH", defaults)

    reg.StrategyRegistry.update_params(
        "momentum", {"lookback": 20}, actor="evolver-test"
    )
    reg.StrategyRegistry.update_params(
        "momentum", {"lookback": 30}, actor="evolver-test"
    )

    rows = [
        json.loads(line)
        for line in defaults.with_name("strategy_param_ledger.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [r["params"] for r in rows] == [{"lookback": 20}, {"lookback": 30}]
    assert rows[1]["prior_params"] == {"lookback": 20}
    assert rows[0]["actor"] == "evolver-test"
    assert rows[0]["timestamp"]


def test_update_params_fails_when_audit_ledger_unwritable(tmp_path, monkeypatch):
    defaults = tmp_path / "evolved_defaults.json"
    monkeypatch.setattr(reg, "_EVOLVED_DEFAULTS_PATH", defaults)
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")

    def _unwritable():
        return blocker / "ledger.jsonl"

    monkeypatch.setattr(reg, "_param_ledger_path", _unwritable)

    with pytest.raises(RuntimeError, match="could not be written"):
        reg.StrategyRegistry.update_params("momentum", {"lookback": 20})


def test_bootstrap_env_does_not_promote_third_party_key(
    monkeypatch,
):
    monkeypatch.delenv("QNAI_API_KEY", raising=False)
    written = cred_routes.bootstrap_env(
        {"apiKeys": [{"key": "sk-vendor-SECRET", "id": "ui"}]}
    )
    import os

    assert "QNAI_API_KEY" not in os.environ
    assert written == 0


class _Request:
    def __init__(self, role: UserRole | None):
        self.state = SimpleNamespace(user_role=role)


def test_init_all_services_survives_missing_execution_backend(monkeypatch):
    from fastapi import FastAPI

    from quant_nanggroe import services

    app = FastAPI()
    monkeypatch.setattr(services, "get_kill_switch", lambda a: None)
    monkeypatch.setattr(services, "get_market_engine", lambda a: None)
    monkeypatch.setattr(services, "get_decision_engine", lambda a: None)
    monkeypatch.setattr(services, "get_strategy_lifecycle", lambda a: None)
    monkeypatch.setattr(services, "get_autoswitch_engine", lambda a: None)
    monkeypatch.setattr(services, "get_audit_logger", lambda a: None)
    monkeypatch.setattr(services, "get_exchange_manager", lambda a: None)
    monkeypatch.setattr(
        services,
        "get_execution_manager",
        lambda a: (_ for _ in ()).throw(RuntimeError("REAL-ONLY: no MT5")),
    )
    monkeypatch.setattr(services, "get_risk_manager", lambda a: None)
    monkeypatch.setattr("quant_nanggroe.database.initialize_database", lambda: True)
    monkeypatch.setattr(
        "quant_nanggroe.agents.hedge_fund_bridge.resolve_providers",
        lambda: [],
    )

    services.init_all_services(app)  # must not raise or abort later services

    assert services.get_market_engine(app) is None  # reached after risk manager


def _isolate_strategy_config(tmp_path, monkeypatch):
    path = tmp_path / "strategy_config.json"
    monkeypatch.setattr(strategy_routes, "_STRATEGY_CONFIG_PATH", path)
    monkeypatch.setattr(strategy_routes, "_strategy_config", {})
    return path


@pytest.mark.asyncio
async def test_toggle_requires_admin_and_persists(tmp_path, monkeypatch):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    monkeypatch.setattr(strategy_routes, "list_strategies", lambda: ["momentum"])
    toggle = strategy_routes.StrategyToggle(name="momentum", enabled=False)

    class _Lifecycle:
        def __init__(self):
            self.strategies = {
                "momentum": SimpleNamespace(state=StrategyStatus.ACTIVE)
            }

    class _Disabler:
        def __init__(self):
            self._lifecycle = _Lifecycle()

        def disable(self, name, reason=""):
            self._lifecycle.strategies[name].state = StrategyStatus.KILLED
            return True

    monkeypatch.setattr(strategy_routes, "_get_strategy_disabler", lambda: _Disabler())

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.toggle_strategy("momentum", toggle, _Request(UserRole.VIEWER))
    assert exc.value.status_code == 403
    assert not path.exists()

    result = await strategy_routes.toggle_strategy(
        "momentum", toggle, _Request(UserRole.ADMIN)
    )
    assert result["enabled"] is False
    assert json.loads(path.read_text(encoding="utf-8"))["momentum"]["enabled"] is False


@pytest.mark.asyncio
async def test_params_requires_admin_and_persists(tmp_path, monkeypatch):
    path = _isolate_strategy_config(tmp_path, monkeypatch)
    monkeypatch.setattr(strategy_routes, "_resolve_strategy", lambda name: "momentum")
    monkeypatch.setattr(
        strategy_routes, "create_strategy", lambda name: SimpleNamespace(params={})
    )

    with pytest.raises(HTTPException) as exc:
        await strategy_routes.update_strategy_params(
            "momentum", {"lookback": 30}, _Request(UserRole.TRADER)
        )
    assert exc.value.status_code == 403
    assert not path.exists()

    await strategy_routes.update_strategy_params(
        "momentum", {"lookback": 30}, _Request(UserRole.ADMIN)
    )
    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["momentum"]["params"] == {"lookback": 30}
