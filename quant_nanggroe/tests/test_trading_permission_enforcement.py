"""Risk-reducing actions must never be blocked by the permission gate.

Refusing to close a position, or refusing to attach a stop, would trap the
system in open losing positions and could make a bad day strictly worse. The
edge gate governs OPENING new risk and nothing else.
"""
import json
from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermission,
    TradingPermissionDenied,
    enforce_trading_permission,
    load_permission,
    trading_permission,
)


def test_opening_is_blocked_when_no_strategy_validated():
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission("ensemble")


def test_closing_is_permitted_when_no_strategy_validated():
    got = enforce_trading_permission("ensemble", risk_reducing=True)
    assert got.allowed is True
    assert got.reason == "RISK_REDUCING_PERMITTED"


def test_closing_is_permitted_even_with_a_bogus_strategy():
    got = enforce_trading_permission("never_seen", risk_reducing=True)
    assert got.allowed is True
    assert got.reason == "RISK_REDUCING_PERMITTED"


def test_closing_permitted_when_evidence_file_is_absent(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission._default_path",
        lambda: tmp_path / "nope.json",
    )
    got = enforce_trading_permission("ensemble", risk_reducing=True)
    assert got.allowed is True
    assert got.reason == "RISK_REDUCING_PERMITTED"


def test_opening_raises_the_file_level_reason_when_evidence_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission._default_path",
        lambda: tmp_path / "nope.json",
    )
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble")
    assert exc.value.reason == "EVIDENCE_FILE_MISSING"
    assert exc.value.strategy == "ensemble"


def test_gate_reads_the_real_evidence_file_and_admits_only_validated():
    """CORRECTION 2026-11-24 — G-101 withdrew momentum/momentum_breakout_strategy; see docs/GAPS.md.

    The evidence file now has an empty `strategies` map and a `withdrawn` block
    naming both strategies with reason `G-101: evidence file absent on C:; ids share
    one evidence blob; 'momentum' not registered; fresh WF produced 0 trades`.
    `load_permission()` returns `NO_STRATEGY_VALIDATED` with `allowed=False`,
    and every strategy is denied with `NO_STRATEGY_VALIDATED` (file-level reason
    preserved for empty map).

    The 2026-10-26 state this test asserted (admitting `momentum` with
    `OOS_VALIDATED`, PF 1.530 over 453 trades, v2 schema) is struck; it was
    correct then and is not correct now. The gate itself is unchanged: an
    unvalidated name is still denied, and the file-level reason is still never
    rewritten into a per-strategy one.
    """
    perm = load_permission()
    assert perm.reason == "NO_STRATEGY_VALIDATED"
    assert perm.allowed is False
    denied = trading_permission("momentum")
    assert denied.allowed is False
    assert denied.reason == "NO_STRATEGY_VALIDATED"
    denied = trading_permission("momentum_breakout_strategy")
    assert denied.allowed is False
    assert denied.reason == "NO_STRATEGY_VALIDATED"
    for other in ("ensemble", "smc", "aroon", "cci", "QuantmuseMomentumStrategy"):
        got = trading_permission(other)
        assert got.allowed is False
        assert got.reason == "NO_STRATEGY_VALIDATED"


def test_opening_refuses_symbol_outside_evidence_scope(monkeypatch):
    """The terminal gate must pass the order symbol to the scope check.

    A strategy validated on EURUSD may not open GBPUSD. Before the fix,
    `enforce_trading_permission` dropped the symbol and returned OOS_VALIDATED.
    """
    entry = {
        "oos_profit_factor": 1.42,
        "oos_trades": 260,
        "oos_profit_factor_basis": "net",
        "oos_profit_factor_gross": 1.61,
        "evidence_schema": "v2",
        "wf_refit_per_fold": True,
        "wf_warmup_bars": 50,
        "wf_purge_bars": 50,
        "wf_embargo_bars": 50,
        "deflated_sharpe_ratio": 0.83,
        "pbo": 0.22,
        "trade_list_sha256": "a" * 64,
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "symbols": ["EURUSD"],
    }
    payload = TradingPermission(
        True,
        "EVIDENCE_LOADED",
        evidence={"version": 1, "strategies": {"ensemble": entry}},
    )
    open_session = TradingPermission(True, "SESSION_OPEN")
    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission.load_permission",
        lambda: payload,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission.enforce_session_gate",
        lambda **kwargs: open_session,
    )
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble", symbol="GBPUSD")
    assert exc.value.reason == "SYMBOL_NOT_PERMITTED"
    assert exc.value.strategy == "ensemble"

