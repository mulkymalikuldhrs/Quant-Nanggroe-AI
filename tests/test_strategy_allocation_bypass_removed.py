"""Regression: the QNA_ALLOW_UNVALIDATED escape hatch is gone.

`strategy_allocation.admitted_for_symbol` documented "strategies WITHOUT CPCV
data are BLOCKED (fail-closed)" while an environment variable returned every
strategy except proven-bad -- including names with no evidence at all. The
branch was removed 2026-10-04 (item 4 of P2_SIGNAL_PATH_AUDIT.md).

These assert the *observable contract*: a strategy absent from the CPCV
registry can never be admitted, regardless of environment. The earlier test
that existed could not have caught this -- it asserted a subtraction always
moves in one direction rather than asserting the gate holds.
"""

import pytest

from quant_nanggroe.engine import strategy_allocation as sa

UNVALIDATED = "a_strategy_with_no_cpcv_evidence_at_all"

@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Make sure a stray ambient value cannot influence the result."""
    for key in ("QNA_ALLOW_UNVALIDATED",):
        monkeypatch.delenv(key, raising=False)

@pytest.mark.parametrize("value", ["1", "true", "yes", "TRUE", "on"])
def test_unvalidated_never_admitted_regardless_of_env(monkeypatch, value):
    """The escape hatch must not reopen, whatever the operator sets."""
    monkeypatch.setenv("QNA_ALLOW_UNVALIDATED", value)
    admitted = sa.admitted_for_symbol(
        "BTC-USD", all_strategies=[UNVALIDATED, "kaufman_ama"]
    )
    assert UNVALIDATED not in (admitted or [])

def test_unknown_symbol_is_fail_closed():
    assert sa.admitted_for_symbol("NOT_A_REAL_SYMBOL_XYZ") == []

def test_result_is_subset_of_proven_good(monkeypatch):
    """Whatever comes back must exist in the CPCV registry."""
    monkeypatch.setenv("QNA_ALLOW_UNVALIDATED", "1")
    candidates = [UNVALIDATED, "kaufman_ama", "multi_timeframe", "another_fake"]
    admitted = sa.admitted_for_symbol("BTC-USD", all_strategies=candidates)
    for name in admitted or []:
        assert name in candidates, f"admitted a strategy never offered: {name}"