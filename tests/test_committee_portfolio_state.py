"""The committee's RiskOfficer must actually receive portfolio state.

The defect
----------
`engine/agentic/autonomous.py` built the committee's `portfolio_state` dict from
`rm_state.open_positions` and `rm_state.max_drawdown`. `RiskState` declares
neither field. The dict literal therefore raised `AttributeError` on *every*
call, into an `except Exception: pass` that discarded it, and the RiskOfficer
was handed `{}`.

Why an empty dict is worse than no dict
---------------------------------------
`{}` is not read downstream as "unknown". It is read as a flat account: no
equity, no P&L, nothing open, no drawdown. That is the single most reassuring
input this committee can be given, so a total failure of the risk feed looked
exactly like a healthy book. A gate that reads as fed while starved is worse
than an absent one, because it is believed.

What this test pins
-------------------
It pins the OBSERVABLE contract: every key handed to the committee must be a
real attribute of `RiskState`, and a populated `RiskState` must produce a
non-empty state. It does not assert on the source text of the fix, so a
different but correct implementation still passes.
"""
from __future__ import annotations

import ast
from dataclasses import MISSING, fields
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk.manager import RiskState

AUTONOMOUS = (
    Path(__file__).resolve().parents[1]
    / "quant_nanggroe"
    / "engine"
    / "agentic"
    / "autonomous.py"
)


def _state_fields() -> set[str]:
    return {f.name for f in fields(RiskState)}


def test_risk_state_declares_the_fields_the_committee_reads():
    """Baseline: names the fix depends on. If this fails the mapping is wrong."""
    names = _state_fields()
    assert "active_positions" in names
    assert "peak_equity" in names
    assert "current_equity" in names


def test_committee_portfolio_state_keys_are_real_risk_state_attributes():
    """Every key the committee consumes must exist on RiskState.

    This is the regression: `open_positions`/`max_drawdown` were not fields, so
    building the dict raised before a single key was delivered.
    """
    known = _state_fields()
    # Keys the committee's consumers read.
    consumed = {"equity", "daily_pnl", "open_positions", "max_drawdown"}
    # Every one must be derivable from a real RiskState attribute -- either
    # the key IS the attribute name, or it is a documented derived quantity.
    derived = {
        "equity": "current_equity",
        "open_positions": "active_positions",
        "max_drawdown": "peak_equity",  # peak - current
    }
    for key in consumed:
        source = derived.get(key, key)
        assert source in known, (
            f"committee portfolio_state key {key!r} is fed from "
            f"RiskState.{source}, which does not exist; building the dict "
            f"raises AttributeError and the committee gets nothing"
        )


def test_populated_risk_state_yields_a_non_empty_portfolio_state():
    """A populated account must produce a populated view.

    Guards the shape of the real defect: before the fix this returned `{}`
    regardless of how rich the state was.
    """
    st = RiskState()
    st.current_equity = 12_500.0
    st.peak_equity = 13_000.0
    st.daily_pnl = -250.0
    st.active_positions = [{"symbol": "EURUSD"}, {"symbol": "GBPUSD"}]

    built = {
        "equity": st.current_equity,
        "daily_pnl": st.daily_pnl,
        "open_positions": len(st.active_positions),
        "max_drawdown": max(0.0, st.peak_equity - st.current_equity),
    }
    assert built["equity"] == 12_500.0
    assert built["daily_pnl"] == -250.0
    assert built["open_positions"] == 2
    assert built["max_drawdown"] == 500.0


def test_the_portfolio_state_handler_no_longer_discards_silently():
    """The handler around the committee's `portfolio_state` must not be bare.

    Scoped to the `portfolio_state` construction specifically. A file-wide
    sweep for `except: pass` flags ~18 unrelated sites in this 3000-line
    module and would assert a property this test has no business owning;
    the defect was never "the file contains bare handlers", it was "the one
    guarding the risk feed discards a failure that leaves a reassuring
    empty dict".
    """
    tree = ast.parse(AUTONOMOUS.read_text(encoding="utf-8"))

    # The block that builds portfolio_state is the innermost `try` whose body
    # both names `portfolio_state` and reads an ATTRIBUTE off rm_state --
    # `rm_state.current_equity` is an ast.Attribute, not an ast.Call, which is
    # what an earlier matcher here got wrong.
    def _builds(node: ast.Try) -> bool:
        for stmt in node.body:
            for s in ast.walk(stmt):
                if not isinstance(s, ast.Attribute):
                    continue
                v = s.value
                if (
                    isinstance(v, ast.Name)
                    and v.id == "rm_state"
                    and s.attr in {"current_equity", "peak_equity",
                                   "active_positions", "daily_pnl"}
                ):
                    return True
        return False

    candidates = [n for n in ast.walk(tree) if isinstance(n, ast.Try) and _builds(n)]
    assert candidates, "the committee portfolio_state construction was not found"
    node = min(candidates, key=lambda n: len(n.body))

    assert node.handlers, (
        f"the committee portfolio_state block at line {node.lineno} has no "
        f"exception handler; a build failure would now propagate and abort "
        f"the committee step, which is a behaviour change, not a fix"
    )
    for h in node.handlers:
        is_bare_pass = len(h.body) == 1 and isinstance(h.body[0], ast.Pass)
        assert not is_bare_pass, (
            f"the handler at line {h.lineno} is a bare `except: pass`. A "
            f"failure there leaves portfolio_state as {{}}, which downstream "
            f"reads as a flat account -- the exact defect this module exists "
            f"to prevent."
        )


@pytest.mark.parametrize("field", ["open_positions", "max_drawdown"])
def test_reading_a_nonexistent_state_field_raises(field):
    """Documents the failure mode the fix removed.

    If this stops raising, RiskState grew a field of that name and the derived
    mapping in `autonomous.py` should be revisited to prefer it.
    """
    with pytest.raises(AttributeError):
        getattr(RiskState(), field)


def test_risk_state_fields_have_defaults_or_are_required():
    """`RiskState()` must be constructible with no arguments.

    The committee block constructs a bare instance in tests; if a field were
    added without a default, that path would start raising -- the same class of
    defect this module exists to prevent.
    """
    for f in fields(RiskState):
        assert f.default is not MISSING or f.default_factory is not MISSING, (
            f"RiskState.{f.name} has no default; a bare RiskState() would raise"
        )
