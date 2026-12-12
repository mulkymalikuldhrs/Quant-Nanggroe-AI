"""The auto-kill must not fire on evidence that is not about the strategy.

`autonomous.py:2708` transitions a strategy to KILLED when the scorecard
reports NEGATIVE_EDGE with n >= 20. On the real journal both NEGATIVE_EDGE
buckets -- `smc` (n=22) and `unknown` (n=65) -- clear that bar while being
100% and 74% historical default magic respectively. The kill is durable; the
evidence is not, because the strategy name was never stored.

This drives the guard through the scorecard contract rather than executing the
autonomous cycle, which would attach to a live MT5 terminal.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "quant_nanggroe" / "engine" / "agentic" / "autonomous.py"


def _lifecycle_block() -> str:
    """The scorecard-driven lifecycle block, read as source.

    Parsed rather than executed on purpose: importing the module wires real
    services, and calling the cycle attaches to MT5. Both are forbidden here.
    """
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        body = ast.get_source_segment(SRC.read_text(encoding="utf-8"), node) or ""
        if "compute_all_strategies" in body and "_transition" in body:
            return body
    raise AssertionError("scorecard lifecycle block not found")


def test_the_auto_kill_block_checks_attribution_before_killing():
    block = _lifecycle_block()
    assert "attributable" in block, (
        "the scorecard auto-kill reads no attribution field, so a KILL verdict "
        "from an unattributable bucket still fires"
    )


def test_attribution_is_checked_before_the_kill_transition():
    """Order matters. Checking after the kill is not a check."""
    block = _lifecycle_block()
    guard = block.find("attributable")
    kill = block.find("StrategyStatus.KILLED")
    assert guard != -1 and kill != -1
    assert guard < kill, (
        "attribution is checked after the KILL transition -- the guard runs "
        "too late to prevent anything"
    )


def test_attribution_is_checked_before_the_activate_transition():
    """A bucket that is not attributable must not promote a strategy either.
    Promoting on unattributable evidence is the mirror error: it reactivates
    a strategy on trades that may not be its own."""
    block = _lifecycle_block()
    guard = block.find("attributable")
    activate = block.find("StrategyStatus.ACTIVE")
    assert guard != -1 and activate != -1
    assert guard < activate


def test_not_recorded_attribution_is_treated_as_unattributable():
    """`None` means NOT RECORDED. `if not card.get("attributable", False)`
    treats it as unattributable, which is the fail-closed reading: an unread
    origin is not an established one. Guard against a future change to a
    truthiness test that would let `None` through as if it were a pass."""
    block = _lifecycle_block()
    assert "card.get(\"attributable\", False)" in block or (
        "card.get('attributable', False)" in block
    ), "the guard must default an ABSENT field to unattributable, not to True"
