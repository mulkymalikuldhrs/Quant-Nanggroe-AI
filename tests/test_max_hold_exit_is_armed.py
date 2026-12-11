"""A configured time exit that was wired, and never armed.

Commit a745acaf ("feat(risk): wire the time-stop exit that was already
configured") added the time-stop to `AutonomousPipeline._init_services` at
`quant_nanggroe/engine/agentic/autonomous.py:595`:

    self._max_hold_enabled = max_hold_hours_for(timeframe or "H1")

`timeframe` is a parameter of `AutonomousPipeline.run` (:750). It is NOT in
scope inside `_init_services` (:547), which takes no arguments and is called
from `__init__` (:372) before any cycle has a timeframe. The expression
therefore raised `NameError: name 'timeframe' is not defined` on EVERY pipeline
construction.

The bare `except Exception` caught it, logged "Time-stop disabled, profile
unreadable", and left `_max_hold_enabled = 0.0`. The log blamed the profile;
the real fault was a name that was never bound.

Two things then made the defect total rather than partial:

1. Every consumer gates on `if self._max_hold_enabled:` (:831), so a 0.0
   armed-value disables the exit at its only call site.
2. The self-repair inside `_positions_past_max_hold` (:2450) is guarded by
   `if budget and budget > 0:` -- False for 0.0 -- so the per-call
   `max_hold_hours_for(timeframe)` re-resolution is unreachable exactly when it
   is needed. A 120h swing budget sat in the profile table, reachable from
   nowhere.

Net effect: the time-stop exit could never fire. `max_hold_hours` is a
configured risk control (PROFILES 4/24/120 in engine/risk/trading_profile.py)
that was inert.

Why the existing suite missed it: `tests/test_time_stop_exit.py` exercises the
CONSUMER `_positions_past_max_hold`, and its `_agent()` helper (:79) *injects*
`agent._max_hold_enabled = budget`. The producer is never executed, so a
producer that always writes 0.0 is indistinguishable from a working one.

`_max_hold_enabled` is only the "this control is armed" gate; the real budget is
re-resolved per call at :2450 from the actual cycle timeframe. The arming value
is therefore the most conservative budget in the table (4h, scalp), so that if
it were ever used as the actual budget the blast radius is the smallest one
available rather than the 120h swing budget.
"""

from __future__ import annotations

import inspect
import types

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.risk.trading_profile import max_hold_hours_for

_ALL_TIMEFRAMES = ("M15", "M5", "H1", "H4", "D1", "W1")


def _raise_import_error(*_args, **_kwargs):
    raise ImportError("stubbed: this test pins time-stop arming, not the subsystem")


@pytest.fixture
def producer(monkeypatch):
    """`_init_services` bound to a bare object, heavyweight deps stubbed.

    Runs the REAL method body -- not a reimplementation -- so the NameError this
    pins cannot be reintroduced without turning these tests red.

    IMPORTANT: every monkeypatch here is undone by pytest when the test ends.
    An earlier draft of this file installed module-level stubs; two unrelated
    kill-switch tests then failed only in full-suite runs. Keep the patching
    inside the fixture.

    `build_execution_manager()` raises RuntimeError in REAL-ONLY mode when no
    MT5 account is connected, and `_init_services` catches only ImportError for
    it, so without this stub the method raises before reaching the time-stop
    block on any broker-less machine. That is a separate defect (docs/GAPS.md
    G-88 "Still open"), deliberately not fixed here. It is also an argument for
    this test: a risk control that only arms when a broker is connected is not a
    control.
    """
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        _raise_import_error,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.strategy_lifecycle.StrategyLifecycleManager",
        _raise_import_error,
    )
    monkeypatch.setattr(
        "quant_nanggroe.data.monitor.DataFreshnessMonitor", _raise_import_error
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trailing_stop.TrailingStopManager",
        _raise_import_error,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.llm_router.get_llm_router", _raise_import_error
    )

    agent = types.SimpleNamespace()
    AutonomousPipeline._init_services.__get__(agent)()
    return agent


def test_the_time_stop_is_armed(producer):
    """The gate must be truthy, or every consumer at :831 skips the exit."""
    assert producer._max_hold_enabled, (
        "the time-stop was never armed: _max_hold_enabled is "
        f"{producer._max_hold_enabled!r}. max_hold_hours "
        "(engine/risk/trading_profile.py PROFILES) is a configured risk "
        "control, and it stays inert until this is truthy because both "
        "consumers are gated on it."
    )


def test_armed_value_is_a_real_profile_budget(producer):
    """Not merely truthy -- it must be a budget the profile table actually has.

    Guards against a future 'fix' that arms with a hardcoded 1.0 to satisfy the
    truthiness assertion above.
    """
    valid = {max_hold_hours_for(tf) for tf in _ALL_TIMEFRAMES}
    assert producer._max_hold_enabled in valid, (
        f"armed with {producer._max_hold_enabled!r}, which is not any profile's "
        f"max_hold_hours ({sorted(valid)})"
    )


def test_armed_value_is_the_most_conservative_budget(producer):
    """A wrong default should cost the least, not the most.

    Because the real budget is re-resolved per call at :2450, the arming value is
    deliberately the smallest in the table -- were it ever used as the actual
    budget, the consequence is a 4h time stop, not a 120h one.
    """
    assert producer._max_hold_enabled == min(
        max_hold_hours_for(tf) for tf in _ALL_TIMEFRAMES
    )


def test_producer_needs_no_timeframe_argument(producer):
    """Direct pin on the defect's shape.

    `timeframe` is a parameter of run() (:750), not of _init_services (:547).
    If someone fixes the NameError by threading a timeframe parameter in, every
    construction site -- notably __init__ :372 -- must pass it, or the control
    is disabled by default all over again.
    """
    sig = inspect.signature(AutonomousPipeline._init_services)
    assert "timeframe" not in sig.parameters, (
        "_init_services now takes a timeframe parameter; every construction "
        "site (notably __init__ :372) must pass it, or the control is again "
        "disabled by default."
    )
    assert producer._max_hold_enabled > 0
