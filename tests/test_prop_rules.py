"""The five prop evaluation rules are enforced as vetoes, not warnings.

## What was missing

`docs/OPERATING_MODE_FUNDED_ELITE.md` §4 recorded that QNA modelled none of the
prop firm's evaluation rules. Measured over non-test references before this
module existed:

| Rule | Non-test references |
|---|---|
| weekend block | **0** — `is_market_open` had one repo-wide reference, its own `def` |
| minimum holding time | **0** |
| hedge detection | **0** |
| scalp cap | 3, all prose |
| per-symbol daily risk | **0** |

`utils/time.is_market_open` was the instructive case: implemented, correct, and
unreachable at its own default, because `MarketType.CRYPTO` sets
`weekends=True` and the guard reads `not schedule["weekends"]`.

## The two properties that matter most

1. **Fail closed.** A rule that cannot be measured BLOCKS. An unmeasured
   holding time is not a compliant holding time. These tests assert refusal, and
   assert that the refusal names the rule — a silent refusal reads as a pass.
2. **Stage separation.** Min-hold and scalp-cap govern an *exit*. Evaluating
   them at entry under fail-closed semantics refuses every order, because the
   holding time of an unopened position is unknown. That is a deadlock wearing a
   safety badge. So each rule declares its lifecycle stage, and a test pins that
   the two stages evaluate disjoint, non-empty sets.

## Why `envelope_status` matters

An operator must be able to see whether rules are enforced without inferring it
from silence. With no envelope it reports `configured: false` and says in words
that this is **not** a claim the rules pass.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.risk.prop_rules import (
    EVALUATION_RULES,
    RULE_STAGE,
    LifecycleStage,
    PropEnvelope,
    PropRule,
    envelope_status,
    evaluate_setup,
    load_envelope,
)

FRIDAY = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)
SATURDAY = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)

ENV_VARS = [
    "QNA_PROP_ENVELOPE",
    "QNA_PROP_ACCOUNT_LABEL",
    "QNA_PROP_STATIC_DRAWDOWN_USD",
    "QNA_PROP_DAILY_LOSS_USD",
    "QNA_PROP_MIN_HOLD_SECONDS",
    "QNA_PROP_SCALP_CAP_USD",
    "QNA_PROP_SCALP_WINDOW_SECONDS",
    "QNA_PROP_PER_SYMBOL_DAILY_USD",
    "QNA_PROP_TIMEZONE",
]


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    """Every test starts from an explicitly unconfigured envelope.

    Using monkeypatch rather than writing `os.environ` directly: a test that
    mutates the environment without restoring it silently reconfigures every
    later test. That already happened once in this repo — a new test file wrote
    `os.environ` directly, every subsequent KillSwitch read a missing file, and
    the failure surfaced far away as seven unrelated vetoes.
    """
    for v in ENV_VARS:
        monkeypatch.delenv(v, raising=False)


@pytest.fixture
def envelope() -> PropEnvelope:
    """The funded account's rules, as `Rules Funded Elite.txt` states them."""
    return PropEnvelope(
        account_label="Funded Elite (demo)",
        static_drawdown_usd=600.0,
        daily_loss_usd=300.0,
        min_hold_seconds=180.0,
        scalp_cap_usd=150.0,
        scalp_window_seconds=1800.0,
        per_symbol_daily_usd=200.0,
    )


ENTRY_OK = dict(
    stage=LifecycleStage.ENTRY,
    now=FRIDAY,
    same_symbol_net_direction="long",
    risk_usd_today=0.0,
    this_trade_risk_usd=5.50,
    balance=10_000.0,
    peak_balance=10_000.0,
    realized_today=0.0,
    starting_equity_today=10_000.0,
)

EXIT_OK = dict(
    stage=LifecycleStage.EXIT,
    hold_seconds=200.0,
    intended_profit_usd=10.0,
    intended_age_seconds=3600.0,
)


# ── The five §4 rules each fire on their own ────────────────────────────────


@pytest.mark.parametrize(
    "rule,override",
    [
        (PropRule.WEEKEND, {"now": SATURDAY}),
        (PropRule.MIN_HOLD, {"hold_seconds": 120.0}),
        (PropRule.HEDGE, {"same_symbol_net_direction": "hedge"}),
        (
            PropRule.SCALP_CAP,
            {"intended_profit_usd": 200.0, "intended_age_seconds": 60.0},
        ),
        (PropRule.PER_SYMBOL_DAILY, {"risk_usd_today": 180.0, "this_trade_risk_usd": 50.0}),
        (PropRule.STATIC_DRAWDOWN, {"balance": 9_300.0, "peak_balance": 10_000.0}),
        (PropRule.DAILY_LOSS, {"realized_today": -400.0}),
    ],
)
def test_each_rule_blocks_on_its_own_violation(envelope, rule, override):
    """One input changed, one rule must be the cause.

    Asserting `not permitted` alone would let a DIFFERENT rule block and still
    pass, so the rule identity is asserted too.
    """
    stage = RULE_STAGE[rule]
    base = ENTRY_OK if stage is LifecycleStage.ENTRY else EXIT_OK
    verdict = evaluate_setup(envelope, **{**base, **override})
    assert not verdict.permitted, f"{rule.value} did not block"
    assert rule in {v.rule for v in verdict.blocking}, (
        f"{rule.value} blocked, but the reported cause was "
        f"{[v.rule.value for v in verdict.blocking]}"
    )


def test_all_five_documented_rules_are_enforced(envelope):
    """§4's list, asserted as a set so a dropped rule fails here."""
    covered = {v.rule for v in evaluate_setup(envelope, **ENTRY_OK).verdicts}
    covered |= {v.rule for v in evaluate_setup(envelope, **EXIT_OK).verdicts}
    for rule in EVALUATION_RULES:
        assert rule in covered, f"{rule.value} is never evaluated at any stage"


# ── Fail closed ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "field,rule",
    [
        ("hold_seconds", PropRule.MIN_HOLD),
        ("intended_profit_usd", PropRule.SCALP_CAP),
        ("risk_usd_today", PropRule.PER_SYMBOL_DAILY),
        ("balance", PropRule.STATIC_DRAWDOWN),
        ("realized_today", PropRule.DAILY_LOSS),
        ("same_symbol_net_direction", PropRule.HEDGE),
    ],
)
def test_an_unmeasurable_input_blocks_and_names_itself(envelope, field, rule):
    """A rule that could not be checked is not a rule that passed.

    Also asserts the refusal NAMES the rule. A silent refusal is
    indistinguishable from a pass to anyone reading a log line.
    """
    stage = RULE_STAGE[rule]
    base = dict(ENTRY_OK if stage is LifecycleStage.ENTRY else EXIT_OK)
    base.pop(field, None)
    verdict = evaluate_setup(envelope, **base)
    assert not verdict.permitted, f"omitting {field} did NOT block"
    assert rule in {v.rule for v in verdict.unmeasurable}, (
        f"{rule.value} blocked but was not reported as unmeasurable; "
        "an unmeasured rule and a violated rule are different facts"
    )
    assert "UNMEASURED" in verdict.reason()


def test_measured_zero_is_not_unmeasured(envelope):
    """A measured 0.0 must not be conflated with an absent input.

    The holding time of a just-opened position really is 0.0 seconds, and that
    violates the 180s floor for the ordinary reason. It is not an unknown.
    """
    verdict = evaluate_setup(envelope, **{**EXIT_OK, "hold_seconds": 0.0})
    mh = next(v for v in verdict.verdicts if v.rule is PropRule.MIN_HOLD)
    assert mh.observed == 0.0, "a measured zero must be reported as measured"
    assert mh not in verdict.unmeasurable, (
        "a measured 0.0 was reported as unmeasurable — that collapses "
        "'measured and non-compliant' into 'unknown', which the repo forbids"
    )
    assert "UNMEASURED" not in mh.reason


# ── Lifecycle stage separation ──────────────────────────────────────────────


def test_entry_and_exit_evaluate_disjoint_rule_sets(envelope):
    """The stage split is what stops fail-closed becoming a deadlock.

    Without it, min-hold and scalp-cap are evaluated when opening an order, and
    an unopened position has an UNKNOWN holding time, so every order is
    refused. The account could never trade at all.
    """
    entry = evaluate_setup(envelope, **ENTRY_OK)
    exit_ = evaluate_setup(envelope, **EXIT_OK)

    entry_rules = {v.rule for v in entry.verdicts if v.applicable}
    exit_rules = {v.rule for v in exit_.verdicts if v.applicable}

    assert entry_rules and exit_rules, "a stage evaluated nothing"
    assert not (entry_rules & exit_rules), (
        f"rules evaluated at both stages: "
        f"{sorted(r.value for r in entry_rules & exit_rules)}"
    )
    assert entry_rules | exit_rules == set(RULE_STAGE), "some rule is at no stage"


def test_a_non_applicable_rule_is_not_listed_as_unmeasured(envelope):
    """Skipped is not the same as attempted-and-failed-to-measure.

    Both have `observed is None`, so a property-based read of the data would
    merge them. That would tell an operator a rule "could not be evaluated" when
    it was never even asked.
    """
    entry = evaluate_setup(envelope, **ENTRY_OK)
    skipped = {v.rule for v in entry.not_applicable}
    assert skipped, "entry stage skipped nothing"
    for v in entry.unmeasurable:
        assert v.rule not in skipped, (
            f"{v.rule.value} is reported both as not-applicable and as "
            "unmeasurable; those are different statements"
        )
    for v in entry.verdicts:
        if not v.applicable:
            assert v in entry.not_applicable


def test_compliant_setup_is_permitted_at_both_stages(envelope):
    """The gate must be passable, or it is not a gate — it is an outage."""
    assert evaluate_setup(envelope, **ENTRY_OK).permitted
    assert evaluate_setup(envelope, **EXIT_OK).permitted


# ── The envelope only ever tightens ─────────────────────────────────────────


def test_the_envelope_overrides_qna_looser_drawdown_ceiling(envelope):
    """The measured gap: QNA allows $990, the account closes at $600.

    `MAX_DRAWDOWN_PCT` is 10% — $1,000 at this balance — so QNA's own ceiling
    would permit a $700 drawdown. The envelope must refuse it, and the reason
    must say which bound applied so nobody assumes a constitutional limit was
    edited.
    """
    verdict = evaluate_setup(
        envelope, **{**ENTRY_OK, "balance": 9_300.0, "peak_balance": 10_000.0}
    )
    sd = next(v for v in verdict.verdicts if v.rule is PropRule.STATIC_DRAWDOWN)
    assert not sd.permitted
    assert "envelope governs" in sd.reason, (
        "the refusal must state that the envelope bound, not a constitutional limit"
    )


def test_a_drawdown_inside_the_envelope_is_permitted(envelope):
    """The tighter bound must not refuse a drawdown the account would survive."""
    verdict = evaluate_setup(
        envelope, **{**ENTRY_OK, "balance": 9_500.0, "peak_balance": 10_000.0}
    )
    sd = next(v for v in verdict.verdicts if v.rule is PropRule.STATIC_DRAWDOWN)
    assert sd.permitted, f"$500 is inside the $600 floor but was refused: {sd.reason}"


def test_constitutional_max_drawdown_is_not_modified():
    """The envelope must not have been implemented by editing the constant.

    Editing `MAX_DRAWDOWN_PCT` to 6% would make a test pass while destroying a
    declared constitutional limit that applies to every account. This asserts
    the constant still reads 10%.
    """
    from quant_nanggroe.engine.risk.constants import MAX_DRAWDOWN_PCT

    assert MAX_DRAWDOWN_PCT == 0.1, (
        f"MAX_DRAWDOWN_PCT is {MAX_DRAWDOWN_PCT}, not 0.1 — the prop envelope "
        "must be applied AROUND the constitutional limit, never by editing it"
    )


# ── Unconfigured means inert, and says so ──────────────────────────────────


def test_no_envelope_means_the_rules_do_not_apply():
    verdict = evaluate_setup(None, **ENTRY_OK)
    assert verdict.permitted
    assert verdict.envelope_label == ""


def test_envelope_status_states_inertness_rather_than_pass(monkeypatch):
    """An operator must not read silence as compliance."""
    monkeypatch.delenv("QNA_PROP_ENVELOPE", raising=False)
    status = envelope_status()
    assert status["configured"] is False
    assert status["enforced_rules"] == []
    assert "NOT a claim that the rules pass" in status["reason"]


def test_envelope_status_reports_both_stages(monkeypatch):
    monkeypatch.setenv("QNA_PROP_ENVELOPE", "1")
    monkeypatch.setenv("QNA_PROP_STATIC_DRAWDOWN_USD", "600")
    status = envelope_status()
    assert status["configured"] is True
    assert status["entry_stage_rules"], "no entry-stage rule reported"
    assert status["exit_stage_rules"], "no exit-stage rule reported"
    assert not set(status["entry_stage_rules"]) & set(status["exit_stage_rules"])


# ── Malformed configuration fails closed ────────────────────────────────────


def test_a_malformed_value_disables_the_whole_envelope(monkeypatch):
    """A half-parsed envelope can only ever be LOOSER than intended.

    If `static_drawdown_usd` failed to parse while the rest loaded, the result
    would be an envelope missing its tightest rule. Returning None — inert —
    is the safe direction, and it logs rather than failing silently.
    """
    monkeypatch.setenv("QNA_PROP_ENVELOPE", "1")
    monkeypatch.setenv("QNA_PROP_STATIC_DRAWDOWN_USD", "600")
    monkeypatch.setenv("QNA_PROP_DAILY_LOSS_USD", "not-a-number")
    assert load_envelope() is None, (
        "a malformed value must disable the WHOLE envelope, never part of it"
    )


# ── Order-path integration ──────────────────────────────────────────────────


def _guard():
    from quant_nanggroe.engine.risk.checks import ConstitutionalRiskGuard

    return ConstitutionalRiskGuard()


def _request(**kw):
    from quant_nanggroe.engine.risk.checks import TradeAction, TradeRequest

    base = dict(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.01,
        price=1.10,
        contract_size=100_000.0,
        stop_loss_pct=0.5,
        take_profit_pct=1.0,
    )
    base.update(kw)
    return TradeRequest(**base)


def _portfolio(**kw):
    from quant_nanggroe.engine.risk.checks import PortfolioSnapshot

    base = dict(total_equity=10_000.0)
    base.update(kw)
    return PortfolioSnapshot(**base)


def test_order_path_is_unaffected_with_no_envelope_configured():
    """Zero behaviour change when the rules do not apply."""
    result = _guard().check_trade(request=_request(), portfolio=_portfolio())
    assert result.approved, result.reasons
    assert not any("Prop rule" in r for r in result.reasons), (
        f"prop rules fired with no envelope: {result.reasons}"
    )


def _configure(monkeypatch):
    for k, v in (
        ("QNA_PROP_ENVELOPE", "1"),
        ("QNA_PROP_ACCOUNT_LABEL", "Funded Elite (demo)"),
        ("QNA_PROP_STATIC_DRAWDOWN_USD", "600"),
        ("QNA_PROP_DAILY_LOSS_USD", "300"),
        ("QNA_PROP_MIN_HOLD_SECONDS", "180"),
        ("QNA_PROP_SCALP_CAP_USD", "150"),
        ("QNA_PROP_SCALP_WINDOW_SECONDS", "1800"),
        ("QNA_PROP_PER_SYMBOL_DAILY_USD", "200"),
    ):
        monkeypatch.setenv(k, v)


def test_order_path_refuses_a_weekend_setup(monkeypatch):
    """The rule that was written, correct, and had zero callers."""
    _configure(monkeypatch)
    saturday = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
    import quant_nanggroe.engine.risk.prop_rules as pr

    original = pr.evaluate_setup_from_env
    try:
        pr.evaluate_setup_from_env = lambda **kw: original(now=saturday, **kw)
        import quant_nanggroe.engine.risk.checks as checks

        checks.evaluate_setup_from_env = pr.evaluate_setup_from_env
        result = _guard().check_trade(request=_request(), portfolio=_portfolio())
    finally:
        pr.evaluate_setup_from_env = original
    assert not result.approved
    assert any("Prop rule" in r for r in result.reasons)


def test_order_path_refuses_the_drawdown_qna_would_allow(monkeypatch):
    """$700 of drawdown: inside QNA's 10%/$1,000, over the account's $600."""
    _configure(monkeypatch)
    result = _guard().check_trade(
        request=_request(),
        portfolio=_portfolio(total_equity=9_300.0, max_drawdown_pct=7.0),
    )
    assert not result.approved, "a $700 drawdown must be refused under a $600 envelope"
    assert any("Prop rule" in r for r in result.reasons), (
        f"must be refused BY A PROP RULE, not incidentally: {result.reasons}"
    )


def test_the_same_drawdown_is_permitted_without_the_envelope():
    """Isolates the gate: the only variable is the envelope.

    Without this, a refusal in the previous test could be attributed to any
    other check in `check_trade` rather than to the prop rules.
    """
    result = _guard().check_trade(
        request=_request(),
        portfolio=_portfolio(total_equity=9_300.0, max_drawdown_pct=7.0),
    )
    assert result.approved, (
        f"without an envelope a $700 drawdown is inside QNA's own 10% ceiling "
        f"and must pass; got {result.reasons}"
    )


def test_order_path_refuses_a_hedged_order(monkeypatch):
    """End to end: an opposing leg on a held symbol is refused by the rule."""
    _configure(monkeypatch)
    from quant_nanggroe.engine.risk.checks import TradeAction

    portfolio = _portfolio(
        positions={"EURUSD": {"quantity": 0.02, "current_price": 1.10}}
    )
    sell = _request(action=TradeAction.SELL, quantity=0.01)
    result = _guard().check_trade(request=sell, portfolio=portfolio)
    assert not result.approved
    assert any("Prop rule" in r and "hedge" in r.lower() for r in result.reasons), (
        f"the hedge rule must be the stated cause: {result.reasons}"
    )


@pytest.mark.parametrize(
    "existing_qty,order_qty,side,expected",
    [
        (0.01, 0.01, "SELL", "flat"),    # opposing, equal size -> closes out
        (0.01, 0.02, "SELL", "short"),   # opposing, order larger -> reverses
        (0.01, 0.01, "BUY", "long"),     # agreeing
        (0.0, 0.01, "SELL", "short"),    # no existing exposure
    ],
)
def test_non_hedge_shapes_are_classified_correctly(
    existing_qty, order_qty, side, expected
):
    """A rule that refuses everything is not a rule; it is an outage.

    The hedge check must permit these four ordinary shapes. An earlier version
    returned the SIGN of a product, so it classified opposing orders as plain
    shorts and never as hedges -- and the permissive cases below would have
    failed had the rule been tested only for refusal.
    """
    from quant_nanggroe.engine.risk.checks import (
        PortfolioSnapshot,
        TradeAction,
        TradeRequest,
        _net_direction_for,
    )

    request = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY if side == "BUY" else TradeAction.SELL,
        quantity=order_qty,
        price=1.10,
    )
    portfolio = PortfolioSnapshot(
        total_equity=10_000.0,
        positions={"EURUSD": {"quantity": existing_qty, "current_price": 1.10}},
    )
    assert _net_direction_for(request, portfolio) == expected


@pytest.mark.parametrize(
    "existing_qty,order_qty",
    # A hedge needs BOTH legs alive: opposing signs AND the order smaller than
    # what is held. An order of exactly the held size closes the position out,
    # leaving one direction, which is a close -- not a hedge.
    [(0.02, 0.01), (0.03, 0.01), (0.02, 0.005)],
)
def test_a_true_hedge_is_detectable(existing_qty, order_qty):
    """The state that FIRES the rule must be producible at all.

    An earlier version computed `existing * side` and returned its sign, which
    is only ever positive or negative -- so the literal "hedge" the rule tests
    for was unreachable by construction. The rule read as enforced and could
    never fire: the exact "protection that reads as present" failure this
    module exists to avoid, committed by the code that added the rule.
    """
    from quant_nanggroe.engine.risk.checks import (
        PortfolioSnapshot,
        TradeAction,
        TradeRequest,
        _net_direction_for,
    )

    request = TradeRequest(
        symbol="EURUSD", action=TradeAction.SELL, quantity=order_qty, price=1.10
    )
    portfolio = PortfolioSnapshot(
        total_equity=10_000.0,
        positions={"EURUSD": {"quantity": existing_qty, "current_price": 1.10}},
    )
    assert _net_direction_for(request, portfolio) == "hedge"


# ── Operator visibility ─────────────────────────────────────────────────────


def _health_payload():
    """Call the /health endpoint directly.

    Deliberately not a TestClient round-trip: the app wires execution backends
    at startup, so a request would construct brokers. This repo forbids
    executing an order path to prove a point, and broker construction is close
    enough to that line to stay away from.
    """
    import asyncio
    import json

    from fastapi.responses import JSONResponse

    from quant_nanggroe.api.app import create_app

    app = create_app()
    for route in app.routes:
        if (
            getattr(route, "path", None) == "/health"
            and "GET" in (getattr(route, "methods", None) or ())
        ):
            raw = asyncio.run(route.endpoint())
            # Fail-closed at the HTTP layer: a non-healthy book answers 503 as
            # a JSONResponse, not as a bare dict. Unwrap it so the payload the
            # operator would actually see is what these tests assert on.
            if isinstance(raw, JSONResponse):
                return json.loads(raw.body)
            return raw
    raise AssertionError("/health route not found")


def test_health_reports_prop_rule_state_when_unconfigured():
    """An operator must be able to see that the rules are inert.

    Without this, a silently absent gate is indistinguishable from an
    unconfigured one, which is how the weekend check survived with zero
    callers for as long as it did.
    """
    payload = _health_payload()
    assert "prop_rules" in payload, "/health does not report prop-rule state"
    prop = payload["prop_rules"]
    assert prop["configured"] is False
    assert prop["enforced_rules"] == []
    assert "NOT a claim that the rules pass" in prop["reason"], (
        f"inertness must not read as compliance: {prop['reason']!r}"
    )


def test_health_reports_the_configured_rule_set(monkeypatch):
    _configure(monkeypatch)
    payload = _health_payload()
    prop = payload["prop_rules"]
    assert prop["configured"] is True
    assert set(prop["enforced_rules"]) == {r.value for r in EVALUATION_RULES}, (
        f"/health reports a different rule set than the module enforces: "
        f"{prop['enforced_rules']}"
    )
    assert prop["entry_stage_rules"], "no entry-stage rule reported to the operator"
    assert prop["exit_stage_rules"], "no exit-stage rule reported to the operator"


def test_health_does_not_break_when_prop_state_is_unreadable(monkeypatch):
    """A health endpoint that 500s on an import error is not a health endpoint.

    The surrounding code uses try/except around each probe for this reason.
    """
    import quant_nanggroe.engine.risk.prop_rules as pr

    monkeypatch.setattr(pr, "envelope_status", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    payload = _health_payload()
    assert "prop_rules" in payload
    assert "UNREADABLE" in payload["prop_rules"]["reason"]

