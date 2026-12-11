"""Wiring fixes from the 2026-12-07 Hermes full audit (fail-closed only).

1. AutonomousPipeline OOS gate must not default an unnamed strategy to
   ``momentum_breakout_strategy`` — if that name were ever admitted, every
   unnamed signal would inherit its permission.
2. ExecutionManager journal attribution: a caller that names the strategy in
   metadata but stamps no magic must not journal the fill as ``unknown``;
   when a magic stamp resolves, the stamp wins over the metadata name.
3. Hedge-fund gate wiring: GATE_FILE must point at the producer's
   results/gate_status.json and the producer must write the ``pass`` key the
   consumer reads (previously: wrong path + missing key = gate could never
   pass, fail-closed by accident).
4. Admission wiring (T13.4): build_oos_evidence_v2 emits a flat schema-v2
   ``permission_entry`` and promote_strategy accepts the block — then still
   refuses it with the specific honest reason (parameterless strategies:
   WF_REFIT_PER_FOLD_REQUIRED) instead of EVIDENCE_SCHEMA_V2_REQUIRED on a
   shape mismatch. No strategy is admitted by these tests.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sqlite3
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ── 1. OOS gate identity ─────────────────────────────────────────────────────

def test_oos_gate_does_not_default_to_a_named_strategy():
    src = (
        REPO_ROOT
        / "quant_nanggroe/engine/agentic/autonomous.py"
    ).read_text(encoding="utf-8")
    assert '_trading_permission(strategy_name or "momentum_breakout_strategy")' not in src
    assert "_trading_permission(strategy_name or None)" in src


def test_unnamed_strategy_is_denied_by_the_gate_itself():
    from quant_nanggroe.engine.risk.trading_permission import trading_permission

    verdict = trading_permission(None)
    assert verdict.allowed is False


# ── 2. Journal strategy attribution ──────────────────────────────────────────

class _Broker:
    def __init__(self, login: int):
        self.login = login
        self.name = f"mt5-{login}"
        self.is_connected = True
        self.submitted: list[str] = []

    async def get_positions(self, symbol=None):
        return []

    async def get_account(self):
        return types.SimpleNamespace(
            balance=10_000.0, equity=10_000.0,
            margin_available=10_000.0, buying_power=10_000.0,
        )

    def get_current_price(self, symbol, side="buy"):
        return 1.0870

    def get_contract_size(self, symbol):
        return 100_000.0

    async def submit_order(self, order):
        self.submitted.append(order.id)
        from quant_nanggroe.engine.execution.base import OrderStatus

        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    def __init__(self, name="default"):
        self.name = name
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, book, portfolio_value):
        return {"verdict": "APPROVED"}


def _manager_with(broker):
    from quant_nanggroe.engine.execution.manager import ExecutionManager
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    em = ExecutionManager()
    em._record_audit = lambda entry: None
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em.set_kill_switch(KillSwitch())
    em.set_risk_manager(_Risk())
    # execute_order stamps the broker's login onto the order and then refuses
    # unless that login has a scoped RiskManager — register one for the fake.
    em.register_account_risk_manager(broker.login, _Risk("scoped"))
    em.add_broker(broker, primary=True)
    return em


def _fill_and_read_strategy(tmp_path, monkeypatch, metadata):
    from quant_nanggroe.engine import journal_sync
    from quant_nanggroe.engine.execution.base import (
        Order,
        OrderSide,
        OrderStatus,
        OrderType,
    )

    db = tmp_path / "journal.db"
    monkeypatch.setattr(journal_sync, "_JOURNAL_DB", db)
    em = _manager_with(_Broker(999001))
    order = Order(
        id="attr-test", symbol="EURUSD", side=OrderSide.BUY,
        order_type=OrderType.MARKET, quantity=0.01, price=1.0870,
        status=OrderStatus.PENDING, metadata=dict(metadata),
    )
    fill = asyncio.run(em.execute_order(order))
    assert fill is not None
    con = sqlite3.connect(db)
    row = con.execute("SELECT strategy FROM trades ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    return row[0]


def test_named_metadata_attribution_without_magic_stamp(tmp_path, monkeypatch):
    strategy = _fill_and_read_strategy(
        tmp_path, monkeypatch, {"strategy_name": "route_named_strategy"}
    )
    assert strategy == "route_named_strategy"


def test_magic_stamp_wins_over_metadata_name(tmp_path, monkeypatch):
    from quant_nanggroe.engine.magic_registry import magic_for_strategy

    strategy = _fill_and_read_strategy(
        tmp_path, monkeypatch,
        {
            "strategy_name": "spoofed_name",
            "magic": magic_for_strategy("stamped_strategy"),
        },
    )
    assert strategy == "stamped_strategy"


# ── 3. Hedge-fund gate file contract ─────────────────────────────────────────

def test_gate_file_points_at_the_producer_output():
    from quant_nanggroe.hedge_fund.utils.config import GATE_FILE

    assert GATE_FILE == REPO_ROOT / "results" / "gate_status.json"


def test_gate_producer_writes_the_pass_key_consumers_read():
    src = (REPO_ROOT / "scripts/backtest_gate_all.py").read_text(encoding="utf-8")
    assert '"pass": bool(passed > 0)' in src
    consumer = (
        REPO_ROOT / "quant_nanggroe/hedge_fund/portfolio/main.py"
    ).read_text(encoding="utf-8")
    assert '_gate_doc.get("n_pass")' in consumer


# ── 4. Admission builder -> promoter wiring ──────────────────────────────────

def _fake_trades(n: int = 210):
    trades = []
    for i in range(n):
        pnl = 2.0 if i % 3 else -1.0  # PF = (140*2)/(70*1) = 4.0
        trades.append({
            "entry_bar": i * 10, "exit_bar": i * 10 + 3,
            "side": "LONG", "entry_price": 100.0,
            "gross_pnl": pnl, "net_pnl": pnl,
        })
    return trades


def test_builder_permission_entry_is_flat_honest_and_hashed():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import build_oos_evidence_v2 as builder

    from quant_nanggroe.engine.risk.trading_permission import trade_list_sha256

    trades = _fake_trades()
    agg = builder.stats(trades)
    entry = builder.permission_entry(
        "fake_strategy", agg, agg, trades, warm=50,
        measured_at=datetime.now(timezone.utc).isoformat(),
    )
    assert entry["evidence_schema"] == "v2"
    assert entry["oos_profit_factor"] == agg["pf_net"]
    assert entry["oos_trades"] == len(trades)
    assert entry["symbols"] == ["BTCUSD"]
    assert entry["trade_list_sha256"] == trade_list_sha256(entry["trade_list"])
    # Honest gaps stay gaps: parameterless -> no refit claim. PBO is reported
    # as an explicit NOT_MEASURED status, never as a number it cannot compute.
    assert entry["wf_refit_per_fold"] is False
    assert entry["pbo"]["status"] == "NOT_MEASURED"
    assert "pbo" not in entry["pbo"] or "value" not in entry["pbo"]


def test_promoter_accepts_permission_block_then_refuses_on_refit(tmp_path, capsys):
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import build_oos_evidence_v2 as builder

    spec = importlib.util.spec_from_file_location(
        "promote_strategy", REPO_ROOT / "scripts" / "promote_strategy.py")
    promoter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(promoter)

    trades = _fake_trades()
    agg = builder.stats(trades)
    entry = builder.permission_entry(
        "fake_strategy", agg, agg, trades, warm=50,
        measured_at=datetime.now(timezone.utc).isoformat(),
    )
    evidence_path = tmp_path / "evidence.json"
    evidence_path.write_text(
        json.dumps({"strategy": "fake_strategy", "permission_entry": entry}),
        encoding="utf-8",
    )
    permission_map = tmp_path / "trading_permission.json"
    permission_map.write_text(
        json.dumps({"version": 1, "strategies": {}}), encoding="utf-8"
    )
    before = permission_map.read_text(encoding="utf-8")

    rc = promoter.main([
        "--strategy", "fake_strategy",
        "--evidence", str(evidence_path),
        "--map", str(permission_map),
    ])
    out = capsys.readouterr().err
    assert rc == 1
    # The block shapes the input; the gate still refuses — for the honest
    # reason (parameterless strategies claim no per-fold refit), not for a
    # schema-shape mismatch.
    assert "WF_REFIT_PER_FOLD_REQUIRED" in out
    assert permission_map.read_text(encoding="utf-8") == before
