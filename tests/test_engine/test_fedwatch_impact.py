"""Tests for FedWatch symbol impact + FOMC events endpoints (fail-closed, no mock)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_fomc_events_shape():
    from quant_nanggroe.engine.macro.fedwatch import get_fomc_events

    events = get_fomc_events()
    assert len(events) >= 9  # 8×2026 + 1×2027
    assert all("date" in e and "is_future" in e for e in events)
    assert any(e["is_future"] for e in events)  # Oct 28, Dec 9 2026, Jan 27 2027


def test_asset_class_mapping():
    from quant_nanggroe.engine.macro.fedwatch import _asset_class

    assert _asset_class("EURUSD") == "fx_major"
    assert _asset_class("XAUUSD") == "gold"
    assert _asset_class("BTCUSDT") == "crypto"
    assert _asset_class("USDJPY") == "fx_safe_haven"
    assert _asset_class("SPX500") == "equity_index"


def test_symbol_impact_fail_closed_no_snapshot(monkeypatch):
    import quant_nanggroe.engine.macro.fedwatch as fw

    monkeypatch.setattr(fw, "get_snapshot", lambda force=False: None)
    assert fw.get_symbol_impact("EURUSD") is None
    assert fw.get_fedwatch_summary("XAUUSD") is None
