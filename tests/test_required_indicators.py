"""Required-indicator enforcement (W18 / T18.4) and SMC param hygiene (T18.6).

``Strategy.required_indicators`` was a declaration nothing read: 72 strategy
classes computed signals from OHLCV columns they never declared, and the base
class guarded nothing. The contract enforced here:

* a strategy that declares its inputs is *blocked* (fail-closed HOLD signal)
  when the frame lacks any of them — including every strategy that was
  previously silent about its inputs, which now declares them;
* complete data does not trigger the guard;
* every default parameter a strategy sets is actually read.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pandas as pd
import pytest

import quant_nanggroe.engine.strategies as strategies_pkg
from quant_nanggroe.engine.strategies.base import SignalDirection, Strategy, StrategySignal

STRATEGY_ROOT = Path(strategies_pkg.__path__[0])
OHLCV = {"open", "high", "low", "close", "volume", "tick_volume"}


def _frame(columns=("open", "high", "low", "close", "volume"), n=120):
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1000.0,
        }
    )[[c for c in columns]]


@pytest.fixture()
def adx_strategy():
    from quant_nanggroe.engine.strategies.adx_strategy import ADXStrategy

    return ADXStrategy()


def test_missing_indicator_rejected(adx_strategy):
    """Negative control for gate G18."""
    assert set(adx_strategy.declared_inputs()) >= {"close", "high", "low"}
    sig = adx_strategy.generate_signal(_frame(("close", "open")))

    assert isinstance(sig, StrategySignal)
    assert sig.direction is SignalDirection.HOLD
    assert sig.confidence == 0.0
    assert sig.indicators.get("rejected") is True
    assert set(sig.indicators.get("missing", [])) >= {"high", "low"}


def test_complete_data_passes_guard(adx_strategy):
    sig = adx_strategy.generate_signal(_frame())
    assert not sig.indicators.get("rejected"), "complete OHLCV data must not be blocked"


def test_none_data_rejected(adx_strategy):
    sig = adx_strategy.generate_signal(None)
    assert sig.direction is SignalDirection.HOLD
    assert sig.indicators.get("rejected") is True


def test_guard_is_automatic_for_new_strategies():
    """A new subclass cannot opt out of the guard by forgetting to call it."""

    calls = {"n": 0}

    class _Probe(Strategy):
        name = "probe"
        required_indicators = ["close", "high"]

        def generate_signal(self, data, **kwargs):
            calls["n"] += 1
            return StrategySignal(strategy_name=self.name, direction=SignalDirection.BUY)

    probe = _Probe()
    blocked = probe.generate_signal(pd.DataFrame({"close": [1.0, 2.0]}))
    assert blocked.indicators.get("rejected") is True
    assert calls["n"] == 0, "strategy body ran despite missing required inputs"

    allowed = probe.generate_signal(pd.DataFrame({"close": [1.0, 2.0], "high": [2.0, 3.0]}))
    assert allowed.indicators.get("rejected") is None
    assert calls["n"] == 1


def _declared_by_ast() -> list[tuple[str, str, list[str]]]:
    """(file, class, reads) for Strategy subclasses that read OHLCV columns."""
    found = []
    for path in sorted(STRATEGY_ROOT.rglob("*.py")):
        if "archive" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            if not any(isinstance(b, ast.Name) and b.id == "Strategy" for b in node.bases):
                continue
            reads: set[str] = set()
            declared = False
            has_required_columns = any(
                isinstance(st, ast.FunctionDef) and st.name == "required_columns"
                for st in node.body
            )
            for st in node.body:
                if isinstance(st, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "required_indicators" for t in st.targets
                ):
                    declared = bool(ast.literal_eval(st.value))
                if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for n in ast.walk(st):
                        if (
                            isinstance(n, ast.Subscript)
                            and isinstance(n.value, ast.Name)
                            and isinstance(n.slice, ast.Constant)
                            and n.slice.value in OHLCV
                        ):
                            reads.add(n.slice.value)
            if reads and not declared and not has_required_columns:
                found.append((str(path.relative_to(STRATEGY_ROOT)), node.name, sorted(reads)))
    return found


def test_every_strategy_declares_its_inputs():
    gaps = _declared_by_ast()
    assert not gaps, f"strategy classes read undeclared OHLCV columns: {gaps}"


def test_required_indicators_match_actual_reads():
    """Spot-check: ADX reads close/high/low and declares exactly that."""
    from quant_nanggroe.engine.strategies.adx_strategy import ADXStrategy

    assert set(ADXStrategy.required_indicators) == {"close", "high", "low"}


def test_smc_params_used():
    """Every default parameter set by SMCStrategy is read after __init__."""
    from quant_nanggroe.engine.strategies.smc_strategy import SMCStrategy

    source = inspect.getsource(SMCStrategy)
    tree = ast.parse(source.strip())
    cls = tree.body[0]
    init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
    set_keys = {
        n.args[0].value
        for n in ast.walk(init)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "set"
        and n.args
        and isinstance(n.args[0], ast.Constant)
    }
    read_keys = {
        n.args[0].value
        for st in cls.body
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)) and st.name != "__init__"
        for n in ast.walk(st)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "get"
        and n.args
        and isinstance(n.args[0], ast.Constant)
    }
    dead = set_keys - read_keys
    assert not dead, f"SMCStrategy sets parameters nothing reads: {sorted(dead)}"


def test_smc_ob_lookback_changes_detection():
    """ob_lookback must actually widen the order-block scan."""
    from quant_nanggroe.engine.strategies.smc_strategy import SMCStrategy

    strat = SMCStrategy()
    close = [10.0, 11.0, 10.0, 9.5, 9.0, 12.0]
    high = [c + 0.5 for c in close]
    low = [c - 0.5 for c in close]
    # bars -2 and -3 are bullish (close > open) so they are not order blocks;
    # the only bearish candidate is bar -4.
    openp = [10.5, 10.5, 11.0, 9.0, 8.5, 9.2]

    short = strat._detect_order_block(close, high, low, openp, lookback=3)
    wide = strat._detect_order_block(close, high, low, openp, lookback=6)
    assert short is None, "a 3-candle scan cannot reach the order block on bar -4"
    assert wide is not None and wide["type"] == "bullish_ob"
    assert wide["level"] == high[2]
