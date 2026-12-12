"""Regression: real strategy signals were silently discarded.

`_generate_real_signals` compared the strategy's signal direction against
lowercase literals:

    if signal_type in ("buy", "sell") and confidence > 0.1:

But `SignalDirection` is an UPPERCASE str-enum ("BUY"/"SELL"/"HOLD"/"EXIT"),
so that membership test was permanently False. Every one of the ~85 wired
strategies was polled, every real BUY/SELL was thrown away, and the endpoint
answered a clean `{"items": [], "count": 0}`. The surrounding bare
`except Exception: continue` made every other failure mode indistinguishable
from "no signal", so the defect looked like healthy behaviour.

These tests pin the normalisation and pin the diagnosis: a strategy that
raises is now counted and reported rather than silently skipped.
"""

from __future__ import annotations

import sys
import types

import pandas as pd
import pytest

from quant_nanggroe.api.routes.signal_generator import (
    _extract_action,
    _generate_real_signals,
)
from quant_nanggroe.engine.strategies.base import SignalDirection


class _FakeStrategy:
    def __init__(self, direction: SignalDirection, confidence: float) -> None:
        self.direction = direction
        self.confidence = confidence

    def generate_signal(self, data):
        return types.SimpleNamespace(direction=self.direction, confidence=self.confidence)


class _ThrowingStrategy:
    def generate_signal(self, data):
        raise RuntimeError("deliberate failure for the diagnostic path")


def _install_fake_stack(monkeypatch, strategies: dict) -> None:
    """Patch the registry and yfinance so the helper runs fully offline."""
    import quant_nanggroe.engine.strategies.registry as reg

    class _FakeRegistry:
        @staticmethod
        def list_strategies():
            return list(strategies)

        @staticmethod
        def create(name):
            return strategies.get(name)

    monkeypatch.setattr(reg, "StrategyRegistry", _FakeRegistry)

    # 60 rows >= the helper's own 50-row minimum, single-level columns.
    frame = pd.DataFrame(
        {
            "open":   [1.0, 2.0] * 30,
            "high":   [1.5, 2.5] * 30,
            "low":    [0.5, 1.5] * 30,
            "close":  [1.2, 2.2] * 30,
            "volume": [100.0] * 60,
        }
    )

    class _FakeTicker:
        def __init__(self, sym: str) -> None:
            self.sym = sym

        def history(self, period=None):
            return frame.copy()

    fake_yf = types.ModuleType("yfinance")
    fake_yf.Ticker = _FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)


@pytest.mark.parametrize(
    "direction,expected",
    [(SignalDirection.BUY, "BUY"), (SignalDirection.SELL, "SELL")],
)
def test_actionable_signal_survives_the_enum_case(monkeypatch, direction, expected):
    """The core regression. Uppercase enum members must reach the caller."""
    _install_fake_stack(
        monkeypatch, {"probe": _FakeStrategy(direction, confidence=0.6)}
    )
    out = _generate_real_signals("BTC-USD", max_signals=5)
    assert len(out) == 1, f"{direction} was discarded — case normalisation regressed"
    assert out[0]["signal"] == expected
    assert out[0]["strategy"] == "probe"
    assert out[0]["confidence"] == 0.6


def test_lowercase_shaped_signal_is_still_accepted(monkeypatch):
    """Legacy plain-string strategies must not break on normalisation."""
    _install_fake_stack(
        monkeypatch,
        {"legacy": types.SimpleNamespace(
            generate_signal=lambda df: types.SimpleNamespace(
                direction="buy", confidence=0.9
            )
        )},
    )
    out = _generate_real_signals("BTC-USD", max_signals=5)
    assert [s["signal"] for s in out] == ["BUY"]


@pytest.mark.parametrize(
    "direction", [SignalDirection.HOLD, SignalDirection.EXIT]
)
def test_non_actionable_directions_stay_excluded(monkeypatch, direction):
    """The fix must not turn HOLD/EXIT into trades."""
    _install_fake_stack(
        monkeypatch, {"quiet": _FakeStrategy(direction, confidence=0.99)}
    )
    assert _generate_real_signals("BTC-USD", max_signals=5) == []


def test_low_confidence_is_excluded(monkeypatch):
    _install_fake_stack(
        monkeypatch, {"timid": _FakeStrategy(SignalDirection.BUY, confidence=0.05)}
    )
    assert _generate_real_signals("BTC-USD", max_signals=5) == []


def test_a_throwing_strategy_does_not_hide_the_healthy_ones(
    monkeypatch, caplog
):
    """A raised exception used to `continue` in silence. Healthy strategies
    either side of the failure must still report, and the error must surface."""
    _install_fake_stack(
        monkeypatch,
        {
            "before": _FakeStrategy(SignalDirection.BUY, 0.7),
            "broken": _ThrowingStrategy(),
            "after": _FakeStrategy(SignalDirection.SELL, 0.8),
        },
    )
    with caplog.at_level("INFO"):
        out = _generate_real_signals("BTC-USD", max_signals=5)

    assert [s["strategy"] for s in out] == ["before", "after"], (
        "one broken strategy must not suppress the rest of the registry"
    )
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "1 threw" in logged, "the throw count was not reported"
    assert "deliberate failure" in logged, (
        "the underlying exception was swallowed instead of surfaced"
    )


def test_empty_result_is_reported_with_reasons(monkeypatch, caplog):
    """'0 signals' must now come with a breakdown, not bare emptiness."""
    _install_fake_stack(
        monkeypatch, {"a": _FakeStrategy(SignalDirection.HOLD, 0.5)}
    )
    with caplog.at_level("INFO"):
        assert _generate_real_signals("BTC-USD", max_signals=5) == []
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "0 emitted" in logged
    assert "1 hold/low-conf" in logged


# ── _extract_action: the shared normaliser ──────────────────────────


@pytest.mark.parametrize(
    "direction,action",
    [
        (SignalDirection.BUY, "BUY"),
        (SignalDirection.SELL, "SELL"),
        (SignalDirection.HOLD, "HOLD"),
        (SignalDirection.EXIT, "EXIT"),
        ("buy", "BUY"),
        ("Sell", "SELL"),
    ],
)
def test_extract_action_normalises_case(direction, action):
    got, _ = _extract_action(types.SimpleNamespace(direction=direction, confidence=0.5))
    assert got == action


def test_missing_confidence_is_zero_not_a_manufactured_half():
    """A strategy that expresses no confidence must not be promoted into a
    mid-conviction signal by a hardcoded default."""
    _, confidence = _extract_action(types.SimpleNamespace(direction="BUY"))
    assert confidence == 0.0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "abc", None])
def test_extract_action_rejects_unusable_confidence(bad):
    _, confidence = _extract_action(
        types.SimpleNamespace(direction="BUY", confidence=bad)
    )
    assert confidence == 0.0


def test_batch_summary_counts_are_not_permanently_zero(monkeypatch):
    """buy_count/sell_count compared lowercase against an UPPERCASE enum value,
    so the batch endpoint always reported 0/0 no matter what it found."""
    import asyncio

    from quant_nanggroe.api.routes import signal_generator as sg

    _install_fake_stack(
        monkeypatch,
        {
            "a": _FakeStrategy(SignalDirection.BUY, 0.7),
            "b": _FakeStrategy(SignalDirection.SELL, 0.8),
            "c": _FakeStrategy(SignalDirection.HOLD, 0.9),
        },
    )
    # max_strategies is a FastAPI Query default; calling the coroutine directly
    # hands over the Query object, so pass a real int.
    result = asyncio.run(sg.batch_generate_signals(symbols=["BTC-USD"], max_strategies=20))

    assert result["total"] == 2, result
    assert result["buy_count"] == 1, result
    assert result["sell_count"] == 1, result


def test_active_endpoint_excludes_hold(monkeypatch):
    """/active filtered on `!= "hold"`; with UPPERCASE actions that predicate is
    vacuous. It must select on the action vocabulary instead."""
    import asyncio

    from quant_nanggroe.api.routes import signal_generator as sg

    _install_fake_stack(
        monkeypatch,
        {
            "a": _FakeStrategy(SignalDirection.BUY, 0.7),
            "b": _FakeStrategy(SignalDirection.HOLD, 0.9),
        },
    )
    result = asyncio.run(sg.active_signals(symbol="BTC-USD"))
    assert [s["signal"] for s in result["items"]] == ["BUY"], result
    assert result["count"] == 1
