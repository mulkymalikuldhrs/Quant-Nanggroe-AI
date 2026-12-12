"""Symbol-scope gate: an admitted strategy may only trade its evidence symbols."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.risk import trading_permission as tp


def _entry():
    return {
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
    }


def _evaluate(symbols, requested_symbol, use_symbol=True):
    entry = _entry()
    if symbols is not ...:
        entry["symbols"] = symbols
    payload = tp.TradingPermission(
        True, "EVIDENCE_LOADED", evidence={"version": 1, "strategies": {"ensemble": entry}}
    )
    return tp.evaluate_permission(
        payload,
        "ensemble",
        symbol=requested_symbol if use_symbol else None,
    )


def test_symbol_scope_matches_across_formats():
    got = _evaluate(["EUR/USD"], "EURUSD")
    assert got.allowed is True
    assert got.reason == "OOS_VALIDATED"


def test_symbol_scope_rejects_other_symbol():
    got = _evaluate(["EUR/USD"], "GBPUSD")
    assert (got.allowed, got.reason) == (False, "SYMBOL_NOT_PERMITTED")


def test_missing_symbols_is_refused_when_order_passes_symbol():
    got = _evaluate(None, "EURUSD")
    assert (got.allowed, got.reason) == (False, "SYMBOL_SCOPE_REQUIRED")


def test_symbols_not_a_list_is_symbol_scope_required():
    got = _evaluate("EURUSD", "EURUSD")
    assert (got.allowed, got.reason) == (False, "SYMBOL_SCOPE_REQUIRED")


@pytest.mark.parametrize("bad", [[], [123], [None], ["", "EURUSD"]])
def test_malformed_symbols_are_denied(bad):
    got = _evaluate(bad, "EURUSD")
    assert (got.allowed, got.reason) == (False, "SYMBOL_SCOPE_REQUIRED")


def test_invalid_requested_symbol_is_denied():
    got = _evaluate(["EURUSD"], "###")
    assert (got.allowed, got.reason) == (False, "SYMBOL_INVALID")


def test_no_symbol_argument_stays_strategy_only_for_health_paths():
    got = _evaluate(["EUR/USD"], "GBPUSD", use_symbol=False)
    assert got.allowed is True


def test_risk_reducing_close_is_never_blocked_by_symbol_scope(monkeypatch):
    entry = _entry()
    entry["symbols"] = ["EUR/USD"]
    payload = tp.TradingPermission(True, "EVIDENCE_LOADED", evidence={"version": 1, "strategies": {"ensemble": entry}})
    monkeypatch.setattr(tp, "load_permission", lambda: payload)
    got = tp.enforce_trading_permission(
        "ensemble", risk_reducing=True, account_type=tp.AccountType.UNKNOWN, symbol="GBPUSD"
    )
    assert got.allowed is True
    assert got.reason == "RISK_REDUCING_PERMITTED"