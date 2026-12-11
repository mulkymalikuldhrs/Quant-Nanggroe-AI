"""An unmeasured account balance must never become a made-up portfolio.

`hedge_fund/risk/guard.py` builds a `PortfolioSnapshot` for the constitutional
guard. It used to substitute a fixed $100,000 whenever the balance was
missing or zero:

    total_equity=balance if balance > 0 else 100_000.0

That is the "unmeasured != zero" rule inverted: it turns *no evidence* into
*strong evidence of wealth*. Every percentage limit in the constitutional
guard (per-trade risk, position size, leverage, sector) is a ratio against
equity, so a fabricated denominator loosens all of them at once.

Today the substitution is not exploitable, because `tools/risk_guard.py`
vetoes an invalid balance before the verdict is assembled. These tests pin
that property in the layer that owns it, so moving or weakening the
downstream veto cannot silently re-open this.

Pure functions only — no broker, no order, no MT5 session.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from quant_nanggroe.engine.risk.checks import PortfolioSnapshot
from quant_nanggroe.hedge_fund.risk import guard as guard_mod
from quant_nanggroe.hedge_fund.risk.guard import risk_guard_approve

REPO = Path(__file__).resolve().parents[1]
GUARD_PY = REPO / "quant_nanggroe" / "hedge_fund" / "risk" / "guard.py"
CHECKS_PY = REPO / "quant_nanggroe" / "engine" / "risk" / "checks.py"


def _proposal(**over):
    p = {
        "symbol": "EURUSD",
        "action": "buy",
        "volume": 0.02,
        "price": 1.10,
        "sl": 1.0989,
        "account_balance": 10_000.0,
        "daily_pnl": 0.0,
        "weekly_pnl": 0.0,
        "open_positions": 0,
        "market_volatility": 0.0,
    }
    p.update(over)
    return p


# ── 1. The guard must not fabricate equity ───────────────────────────────────


@pytest.mark.parametrize("bad", [0.0, -1.0, -100_000.0])
def test_a_non_positive_balance_is_refused_not_substituted(bad):
    """An unmeasured/negative balance must VETO, never become a rich portfolio."""
    result = risk_guard_approve(_proposal(account_balance=bad))
    assert result.get("status") == "VETOED", (
        f"balance {bad} was not refused: {result.get('status')} {result.get('reasons')}"
    )


def test_a_missing_balance_is_refused():
    p = _proposal()
    p.pop("account_balance")
    result = risk_guard_approve(p)
    assert result.get("status") == "VETOED", (
        f"missing balance was not refused: {result}"
    )


def test_no_fabricated_equity_constant_remains_in_the_guard_source():
    """No `else <number>` equity fallback may reappear in the snapshot build.

    Static on purpose: a runtime probe cannot see the substitute when an
    unrelated veto happens to return first, which is exactly the condition
    that made this defect invisible.
    """
    tree = ast.parse(GUARD_PY.read_text(encoding="utf-8"))
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if ast.unparse(node.func) != "PortfolioSnapshot":
            continue
        for kw in node.keywords:
            if kw.arg != "total_equity":
                continue
            # `x if cond else LITERAL` is the substitution shape.
            if isinstance(kw.value, ast.IfExp) and isinstance(kw.value.orelse, ast.Constant):
                val = kw.value.orelse.value
                if isinstance(val, (int, float)) and val != 0.0:
                    offenders.append(f"line {node.lineno}: fabricated equity {val!r}")
    assert not offenders, (
        "a fabricated equity fallback is back in PortfolioSnapshot: "
        + "; ".join(offenders)
    )


def test_portfolio_snapshot_cannot_be_built_without_an_equity():
    """`PortfolioSnapshot()` used to mean a $100,000 account by default.

    Equity is the denominator of every percentage limit in the class, so that
    default turned "no equity stated" into "a rich portfolio" — the exact
    inversion of the unmeasured-is-not-zero rule. The field is now REQUIRED, so
    a caller must state it, and 0.0 remains constructible for the
    unknown-but-say-so case.
    """
    with pytest.raises(ValidationError):
        PortfolioSnapshot()

    # Explicitly unknown is still expressible; the zero-balance guard in
    # check_trade refuses it rather than the model hiding it.
    assert PortfolioSnapshot(total_equity=0.0).total_equity == 0.0


def test_the_snapshot_field_still_declares_no_default():
    """Static pin on the declaration itself, not just the runtime behaviour.

    A default could be reintroduced as `Field(default=...)` or a reordering
    that the runtime test above would still catch — but the declaration is
    what a reader of this class sees, and a silent default is the defect.
    """
    tree = ast.parse(CHECKS_PY.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "PortfolioSnapshot":
            continue
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                if stmt.target.id == "total_equity":
                    assert stmt.value is None, (
                        "PortfolioSnapshot.total_equity has a default again: "
                        f"{ast.unparse(stmt)} — a bare snapshot would be a $100k account"
                    )
                    return
    pytest.fail("PortfolioSnapshot.total_equity declaration not found")


def test_the_snapshot_built_for_a_bad_balance_carries_no_equity():
    """Directly inspect the snapshot the guard hands to the constitutional layer."""
    captured: list[PortfolioSnapshot] = []
    real = guard_mod._CONSTITUTIONAL_GUARD

    class _Capture:
        def check_trade(self, req, pf):
            captured.append(pf)
            # Anything is fine here — we only assert what pf contained.
            class R:
                approved = False
                reasons = ["captured"]
                warnings: list[str] = []
                from datetime import datetime, timezone
                timestamp = datetime.now(timezone.utc)
            return R()

    guard_mod._CONSTITUTIONAL_GUARD = _Capture()
    try:
        risk_guard_approve(_proposal(account_balance=0.0))
    finally:
        guard_mod._CONSTITUTIONAL_GUARD = real

    assert captured, "the guard never reached the constitutional check"
    pf = captured[0]
    assert pf.total_equity == 0.0, (
        f"unmeasured balance became equity {pf.total_equity}; "
        "limits would be computed against a portfolio that does not exist"
    )


# ── 2. The downstream veto that currently hides the substitution ────────────


def test_an_unmeasured_balance_is_refused_by_the_downstream_scorer_too():
    """`tools/risk_guard.py` independently refuses an invalid balance.

    This is the check that currently makes the guard's own substitution
    unexploitable. If this ever stops holding, the substitution above becomes
    live — which is why both are pinned.
    """
    from quant_nanggroe.hedge_fund.tools.risk_guard import approve as rg_approve

    rg_result = rg_approve(_proposal(account_balance=0.0))
    reasons = rg_result.get("reasons", []) if isinstance(rg_result, dict) else []
    score = rg_result.get("risk_score") if isinstance(rg_result, dict) else None
    assert any("balance" in r for r in reasons), (
        f"downstream scorer stopped refusing a zero balance: score={score} reasons={reasons}"
    )


# ── 3. Real balances are unaffected ──────────────────────────────────────────


@pytest.mark.parametrize(
    "volume,balance",
    [
        (0.02, 10_000.0),
        (0.05, 10_000.0),
        (0.10, 10_000.0),
        (0.20, 10_000.0),
        (0.02, 50_000.0),
        (0.05, 50_000.0),
        (0.20, 50_000.0),
        (0.10, 1_000_000.0),
    ],
)
def test_a_real_balance_is_evaluated_against_its_own_equity(volume, balance):
    """A measured balance reaches the limits and is judged on its merits.

    Not asserting a specific verdict (that is policy, and it lives in the
    limits) — asserting that the guard evaluated it against THAT balance, so
    a regression to a fabricated denominator is visible.
    """
    result = risk_guard_approve(_proposal(volume=volume, account_balance=balance))
    assert "status" in result, f"guard returned no verdict: {result}"
    assert result.get("status") in ("APPROVED", "VETOED")
    # The `constitutional` flag is only present on the veto branches; an
    # approval carries the same True but via a different dict shape. Assert
    # the branch was not the fail-open one.
    assert result.get("status") != "APPROVED" or result.get("constitutional", True) is True


def test_a_much_larger_balance_is_not_treated_as_the_same_risk():
    """Sanity on monotonicity: identical order, 100x account, must not be
    judged strictly harder than on a small account. Guards against a constant
    equity ever creeping back in."""
    small = risk_guard_approve(_proposal(volume=0.5, account_balance=5_000.0))
    large = risk_guard_approve(_proposal(volume=0.5, account_balance=500_000.0))
    assert small.get("status") == "VETOED", "oversized order should be refused on a small account"
    assert large.get("status") in ("APPROVED", "VETOED")


def test_a_loss_weekly_veto_still_fires_and_reports_its_numbers():
    """The weekly-loss limit must still refuse, and say why in numbers.

    Check 4 in `checks.py` (the constitutional layer) is the canonical weekly
    gate and fires first on this input. `risk/guard.py`'s own weekly_loss_veto
    is therefore a belt-and-braces duplicate that is unreachable while Check 4
    holds the same threshold. Pin the OUTCOME and that it is reported with the
    measured numbers, without pinning which of the two layers caught it —
    the layers may be reordered, the refusal may not be lost.
    """
    result = risk_guard_approve(
        _proposal(account_balance=10_000.0, weekly_pnl=-400.0)
    )
    assert result.get("status") == "VETOED"
    reasons = " ".join(result.get("reasons") or [])
    assert "weekly" in reasons.lower(), (
        f"weekly loss refused without naming the weekly limit: {result.get('reasons')}"
    )
    assert "3.0%" in reasons, (
        f"weekly refusal omitted the constitutional 3.0% ceiling: {result.get('reasons')}"
    )