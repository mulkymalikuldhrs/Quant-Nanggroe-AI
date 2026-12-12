"""The attribution caveat must reach the text an operator actually reads.

`assistant.py::_handle_scorecard` renders the per-strategy table as a chat
reply -- a confident ✅/🟡/🔴 verdict with a real PF and win rate per strategy,
and no statement that 95% of the rows behind it carry the historical default
magic. The `/api/export/scorecard` JSON now carries the field, but a reader of
the assistant never sees it.

`scripts/bootstrap_lifecycle.py` had the same unguarded auto-kill as
`autonomous.py`, plus it would REGISTER a strategy from an unattributable
bucket and HIBERNATE it otherwise.

Both are checked here by executing the module's own code with a synthetic
scorecard -- never by calling the route function, which wires real services.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _card(name, verdict="NEGATIVE_EDGE", n=25, attributable=False,
          reason="ALL rows carry the historical default magic 888888"):
    return {
        "strategy": name, "n_trades": n, "not_measured": False,
        "total_pnl": -12.5, "win_rate": 0.2, "avg_win": 5.0, "avg_loss": -8.0,
        "avg_rr": 0.6, "expectancy": -1.4, "profit_factor": 0.62,
        "sharpe": -0.4, "max_drawdown": -30.0, "t_statistic": -1.2,
        "kelly_fraction": 0.0, "statistically_significant": False,
        "verdict": verdict,
        "attributable": attributable, "attribution_reason": reason,
        "default_magic_rows": n if not attributable else 0,
        "distinct_magics": 1,
    }


def _load_assistant(monkeypatch, result):
    """Import the route module with `compute_all_strategies` replaced.

    The handler itself is a pure function over the scorecard dict, so calling
    it touches no service -- only the import is stubbed.
    """
    mod_name = "quant_nanggroe.api.routes.assistant"
    spec = importlib.util.find_spec(mod_name)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, mod_name, mod)

    import quant_nanggroe.engine.analytics.strategy_scorecard as sc
    monkeypatch.setattr(sc, "compute_all_strategies", lambda: result)
    spec.loader.exec_module(mod)
    return mod


def _scorecard(attributable, share, cards):
    # compute_all_strategies() returns `strategies` as a dict keyed by name.
    # A bare card (or a list of them) is accepted and keyed here, so a test can
    # pass a single card without restating the shape.
    if isinstance(cards, dict):
        strategies = cards
    else:
        strategies = {c["strategy"]: c for c in cards}
    return {
        "strategies": strategies,
        "attribution": {
            "attributable": attributable,
            "attribution_reason": "measured",
            "default_magic_rows": 341,
            "measured_rows": 358,
            "share_default_magic": share,
            "legacy_default_magic": 888888,
        },
        "portfolio": {"total_trades": 358, "total_pnl": 197.69,
                      "proven_good": [], "negative_edge": ["smc"],
                      "n_proven": 0, "n_negative": 1,
                      "n_unknown_attr_measured_rows": 65},
    }


def test_assistant_reply_leads_with_the_attribution_banner(monkeypatch):
    mod = _load_assistant(monkeypatch, _scorecard(False, 0.9525, [_card("smc")]))
    reply = mod._handle_scorecard()["reply"]
    i_banner = reply.find("ATTRIBUTION")
    i_table = reply.find("Strategy Scorecards")
    assert i_banner != -1, "the operator reply carries no attribution warning"
    assert i_table != -1
    assert i_banner < i_table, (
        "the banner must come BEFORE the table -- a caveat under a table of "
        "confident figures is a footnote nobody reads"
    )
    assert "95.2%" in reply or "95.3%" in reply


def test_assistant_marks_each_unattributable_row(monkeypatch):
    mod = _load_assistant(monkeypatch, _scorecard(False, 0.9525, [_card("smc")]))
    reply = mod._handle_scorecard()["reply"]
    assert "unattributed" in reply
    assert "smc" in reply


def test_assistant_says_not_recorded_when_magic_is_absent(monkeypatch):
    """A journal with no magic column is UNREAD, not measured-and-unattributable.
    Conflating the two would assert a provenance failure that was never
    established."""
    mod = _load_assistant(monkeypatch, _scorecard(None, None, [_card("smc")]))
    reply = mod._handle_scorecard()["reply"]
    assert "NOT RECORDED" in reply


def test_assistant_shows_no_banner_when_every_row_is_attributable(monkeypatch):
    mod = _load_assistant(
        monkeypatch, _scorecard(True, 0.0, [_card("smc", attributable=True)]))
    reply = mod._handle_scorecard()["reply"]
    assert "ATTRIBUTION" not in reply
    assert "unattributed" not in reply


# ── bootstrap_lifecycle.py ──────────────────────────────────────────────

def _bootstrap_source():
    return (ROOT / "scripts" / "bootstrap_lifecycle.py").read_text(encoding="utf-8")


def _bootstrap_loop() -> str:
    src = _bootstrap_source()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.For):
            seg = ast.get_source_segment(src, node) or ""
            if "_transition" in seg and "verdict" in seg:
                return seg
    raise AssertionError("scorecard loop not found")


def test_bootstrap_checks_attribution_before_any_lifecycle_change():
    """Removing the guard, defaulting an absent field to True, and moving the
    guard below the transitions ALL survived the first version of this file --
    because `assert pos != -1 or True` is always true, so the ordering loop
    asserted nothing at all.

    The three lifecycle effects bootstrap can have are: KILL, ACTIVATE,
    HIBERNATE, and REGISTER. Registering is included because making a
    strategy real in the lifecycle on unproven evidence is the same error as
    killing it on that evidence.
    """
    body = _bootstrap_loop()
    guard = body.find("attributable")
    assert guard != -1, "bootstrap_lifecycle.py has no attribution check at all"

    for marker in ("StrategyStatus.KILLED", "StrategyStatus.ACTIVE",
                   "StrategyStatus.HIBERNATING", "register_strategy"):
        pos = body.find(marker)
        assert pos != -1, f"expected {marker} in the scorecard loop"
        assert guard < pos, (
            f"attribution is checked AFTER {marker} -- the guard runs too "
            f"late to prevent it"
        )


def test_bootstrap_uses_a_fail_closed_default():
    """`None` is NOT RECORDED and must be treated as unattributable, so the
    lookup must default an absent field to False, not True."""
    body = _bootstrap_loop()
    assert 'card.get("attributable", False)' in body or (
        "card.get('attributable', False)" in body
    ), "the guard must default an ABSENT field to unattributable"
