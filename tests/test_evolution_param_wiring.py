"""Wiring tests for the self-improvement / evolution / close-drain path.

Each test pins one seam that was previously inert: a TUNE with an empty
baseline, a mutation that changed nothing, a journal-drain cursor that could
replay history, and market data admitted without an authenticity verdict.
"""

from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from quant_nanggroe.engine.agentic import autonomous as auto_mod
from quant_nanggroe.engine.agentic.self_improvement import (
    build_orchestrator_from_pipeline,
    effective_strategy_params,
)
from quant_nanggroe.engine.strategies import registry as registry_mod
from quant_nanggroe.engine.strategies.base import Strategy, StrategySignal
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.strategy_evolver import StrategyEvolver


# ── Fixture strategy with instance-level numeric defaults ──────────────
class _DefaultsStrategy(Strategy):
    name = "test_defaults_strategy"
    description = "test-only strategy with numeric constructor defaults"

    def __init__(self, params=None):
        super().__init__(params or {})
        self.period = 14
        self.threshold = 0.25

    @property
    def required_indicators(self):
        return []

    def generate_signal(self, data):
        return StrategySignal(strategy_name=self.name, symbol="X", side="hold")


@pytest.fixture(autouse=True)
def _isolate_registry(tmp_path, monkeypatch):
    monkeypatch.setitem(registry_mod._registry, _DefaultsStrategy.name, _DefaultsStrategy)
    monkeypatch.setattr(registry_mod, "_EVOLVED_DEFAULTS_PATH", tmp_path / "evolved.json")
    monkeypatch.setattr(registry_mod, "_param_ledger_path", lambda: tmp_path / "ledger.jsonl")
    yield


# ── propose_mutation ───────────────────────────────────────────────────
def test_propose_mutation_changes_exactly_one_numeric(monkeypatch):
    monkeypatch.setenv("QNA_EVOLVE_SEED", "7")
    evolver = StrategyEvolver()
    baseline = {"period": 14, "threshold": 0.25, "enabled": True, "label": "x"}
    mutated = evolver.propose_mutation("demo", baseline)

    changed = [k for k in baseline if mutated[k] != baseline[k]]
    assert len(changed) == 1
    key = changed[0]
    assert key in {"period", "threshold"}
    assert mutated["enabled"] is True and mutated["label"] == "x"
    if key == "period":
        assert isinstance(mutated[key], int) and mutated[key] >= 1
    else:
        assert isinstance(mutated[key], float)


def test_propose_mutation_is_seed_deterministic(monkeypatch):
    monkeypatch.setenv("QNA_EVOLVE_SEED", "123")
    baseline = {"period": 20, "threshold": 0.5}
    first = StrategyEvolver().propose_mutation("demo", baseline)
    second = StrategyEvolver().propose_mutation("demo", baseline)
    assert first == second


def test_propose_mutation_refuses_without_numeric_parameter():
    with pytest.raises(ValueError, match="no numeric parameter"):
        StrategyEvolver().propose_mutation("demo", {"mode": "fast", "on": True})


# ── effective baseline + orchestrator wiring ───────────────────────────
def test_effective_params_reads_instance_defaults():
    params = effective_strategy_params(_DefaultsStrategy.name)
    assert params["period"] == 14
    assert params["threshold"] == 0.25


def test_orchestrator_param_getter_is_not_empty():
    pipeline = SimpleNamespace(_lifecycle=object(), _evolver=None)
    orch = build_orchestrator_from_pipeline(pipeline)
    assert orch is not None
    assert orch._param_getter(_DefaultsStrategy.name)["period"] == 14
    assert orch._param_applier is not None


# ── journal close cursor ───────────────────────────────────────────────
def test_cursor_roundtrip_and_corrupt_refusal(tmp_path):
    path = tmp_path / "cursor.json"
    assert auto_mod._load_journal_close_cursor(path) == 0
    auto_mod._save_journal_close_cursor(42, path)
    assert json.loads(path.read_text())["last_trade_id"] == 42
    assert auto_mod._load_journal_close_cursor(path) == 42

    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="cursor unreadable"):
        auto_mod._load_journal_close_cursor(path)


# ── journal close drain ────────────────────────────────────────────────
class _RecordingLifecycle:
    def __init__(self):
        self.calls = []

    def process_closed_trade(self, trade, context):
        self.calls.append((trade, context))
        return {"ok": True}


def _row(row_id: int, *, pnl: float = 5.0):
    return {
        "id": row_id, "ticket": 1000 + row_id, "strategy": "s1",
        "symbol": "EURUSD", "side": "buy", "entry": 1.1, "exit_price": 1.11,
        "pnl": pnl, "open_time": 1_700_000_000, "close_time": 1_700_003_600,
        "quantity": 0.1, "sl": 1.09, "tp": 1.12, "confidence": 0.7,
    }


def test_drain_initialises_without_replaying(tmp_path, monkeypatch):
    cursor = tmp_path / "cursor.json"
    monkeypatch.setattr(auto_mod, "_JOURNAL_CLOSE_CURSOR_PATH", cursor)
    monkeypatch.setattr(
        "quant_nanggroe.engine.journal_sync.read_trades",
        lambda **_: [_row(1), _row(2)],
    )
    lifecycle = _RecordingLifecycle()
    pipeline = SimpleNamespace(_trade_lifecycle=lifecycle)

    out = auto_mod.AutonomousPipeline._drain_journal_closes(pipeline)
    assert out["initialised"] is True
    assert out["processed"] == 0
    assert lifecycle.calls == []
    assert auto_mod._load_journal_close_cursor(cursor) == 2


def test_drain_processes_only_new_rows_then_idempotent(tmp_path, monkeypatch):
    cursor = tmp_path / "cursor.json"
    auto_mod._save_journal_close_cursor(2, cursor)
    monkeypatch.setattr(auto_mod, "_JOURNAL_CLOSE_CURSOR_PATH", cursor)
    rows = [_row(1), _row(2), _row(3)]
    monkeypatch.setattr(
        "quant_nanggroe.engine.journal_sync.read_trades", lambda **_: rows
    )
    lifecycle = _RecordingLifecycle()
    pipeline = SimpleNamespace(_trade_lifecycle=lifecycle)

    out = auto_mod.AutonomousPipeline._drain_journal_closes(pipeline)
    assert out["processed"] == 1
    assert len(lifecycle.calls) == 1
    assert lifecycle.calls[0][0].trade_id == "mt5-1003"
    assert auto_mod._load_journal_close_cursor(cursor) == 3

    again = auto_mod.AutonomousPipeline._drain_journal_closes(pipeline)
    assert again["processed"] == 0
    assert len(lifecycle.calls) == 1


def test_drain_refuses_on_corrupt_cursor(tmp_path, monkeypatch):
    cursor = tmp_path / "cursor.json"
    cursor.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(auto_mod, "_JOURNAL_CLOSE_CURSOR_PATH", cursor)
    monkeypatch.setattr(
        "quant_nanggroe.engine.journal_sync.read_trades", lambda **_: [_row(9)]
    )
    lifecycle = _RecordingLifecycle()
    pipeline = SimpleNamespace(_trade_lifecycle=lifecycle)

    out = auto_mod.AutonomousPipeline._drain_journal_closes(pipeline)
    assert out["error"]
    assert out["processed"] == 0
    assert lifecycle.calls == []


# ── authenticity gate ─────────────────────────────────────────────────
def _frame(rows: int = 120, *, corrupt: bool = False):
    idx = pd.date_range(datetime(2024, 1, 1), periods=rows, freq="h")
    values = [1.10 + i * 0.0001 for i in range(rows)]
    df = pd.DataFrame(
        {
            "open": values,
            "high": [v + 0.0002 for v in values],
            "low": [v - 0.0002 for v in values],
            "close": values,
            "volume": [100.0 + i for i in range(rows)],
        },
        index=idx,
    )
    if corrupt:
        df.loc[df.index[5], "close"] = float("nan")
    return df


def test_audit_refuses_corrupt_frame():
    pipeline = SimpleNamespace(_em=None)
    assert auto_mod.AutonomousPipeline._audit_market_data(
        pipeline, _frame(corrupt=True), "EURUSD"
    ) is None


def test_audit_passes_clean_frame_and_records_verdict():
    pipeline = SimpleNamespace(_em=None)
    out = auto_mod.AutonomousPipeline._audit_market_data(
        pipeline, _frame(), "EURUSD"
    )
    assert out is not None
    assert out.attrs["authenticity"] in {"CLEAN", "SUSPECT"}
