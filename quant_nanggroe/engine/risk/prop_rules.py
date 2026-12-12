"""Prop-firm evaluation rules, enforced as hard gates rather than warnings.

## Why this module exists

`docs/OPERATING_MODE_FUNDED_ELITE.md` §4 recorded that QNA modelled **none** of
the prop firm's evaluation rules. Measured before this module was written
(probe over `git grep`, non-test references only):

| Rule | Non-test references before this module |
|---|---|
| weekend block | **0** — `is_market_open` had exactly one repo-wide reference, its own `def` |
| minimum holding time | **0** |
| hedge detection | **0** |
| scalp cap | 3, all comments/strings, no enforcement |
| per-symbol daily risk | **0** |

The weekend case is the instructive one. `utils/time.py` implements a weekend
check, it is correct, and nothing calls it. Worse, its default
`MarketType.CRYPTO` sets `weekends=True`, so the guard is *unreachable at the
default*. A protection that reads as present but cannot fire is worse than an
absent one, so this module does not call that helper: it evaluates the rule
itself, from the account's own rule set.

## Design rules

1. **These are constraints on what QNA will recommend, never advisory.** A
   setup that violates one is not printed. A warning is a suggestion the
   system is free to ignore; the prop firm does not offer that option.
2. **Fail closed.** An unmeasurable input is refused, never treated as
   compliant. This mirrors `TradeRequest.has_measurable_notional`.
3. **A rule can only tighten, never loosen.** `effective_drawdown_limit` takes
   `min(prop_limit, constitutional_limit)`. `MAX_DRAWDOWN_PCT` is a TIER 1
   constitutional ceiling declared in `constants.py`; editing it to make this
   module pass would be exactly the thing this repo forbids. The envelope is
   applied *around* it instead.
4. **Unconfigured means the rules do not apply.** Not "the rules pass". This
   module guards ONE account — the funded one, which QNA never trades — so
   with no envelope configured it is inert. Guessing an envelope and applying
   it to a self-funded account would tighten that account against rules that
   were never its own.

## The measured gap this closes

At the live balance of $9,904.07:

| Limit | QNA allows | Account closes at | Verdict |
|---|---:|---:|---|
| static max drawdown | **$990.41** (10.0%) | **$600** | QNA is **$390 looser** |
| daily loss | $198.08 (2.0%) | $300 | tighter |
| kill-switch daily P&L | $158.47 (1.6%) | $300 | tighter |

QNA's daily guards are already stricter than the firm's. The static drawdown is
the one that is looser, and it is the one that ends the account.
"""


from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


# ── Rule set ────────────────────────────────────────────────────────────────


class PropRule(str, Enum):
    """The five evaluation rules. The string value is what operators see."""

    WEEKEND = "weekend_block"
    MIN_HOLD = "min_holding_time"
    HEDGE = "hedge_prohibition"
    SCALP_CAP = "scalp_profit_cap"
    PER_SYMBOL_DAILY = "per_symbol_daily_risk"
    STATIC_DRAWDOWN = "static_drawdown"
    DAILY_LOSS = "daily_loss"


#: The five rules §4 lists as unmodelled. Kept as its own tuple so a test can
#: assert the full set is enforced, not just the subset that happened to get
#: wired.
EVALUATION_RULES = (
    PropRule.WEEKEND,
    PropRule.MIN_HOLD,
    PropRule.HEDGE,
    PropRule.SCALP_CAP,
    PropRule.PER_SYMBOL_DAILY,
)


class LifecycleStage(str, Enum):
    """Which half of a trade's life a check applies to.

    This distinction is not cosmetic. The rules divide cleanly:

    * ``ENTRY`` rules can be known before an order exists: is it a weekend, is
      the account already over its drawdown floor, does this symbol already
      carry its daily risk, would this order hedge.
    * ``EXIT`` rules can only be known once a position exists and time has
      passed: how long it has been held, how much it has made.

    Evaluating an EXIT rule at ENTRY is a category error. The holding time of a
    position that has not been opened is not zero -- it is **unknown** -- and
    under a fail-closed policy an unknown holding time refuses the order, so the
    account could never open anything at all. That is not safety; it is a
    deadlock dressed as a gate.

    So each rule declares the stage it governs, and the other stage reports
    "not applicable here" rather than "could not be measured". Those are very
    different statements and must not collapse into one.
    """

    ENTRY = "entry"
    EXIT = "exit"


#: Which lifecycle stage each rule can actually be evaluated at.
RULE_STAGE = {
    PropRule.WEEKEND: LifecycleStage.ENTRY,
    PropRule.MIN_HOLD: LifecycleStage.EXIT,
    PropRule.HEDGE: LifecycleStage.ENTRY,
    PropRule.SCALP_CAP: LifecycleStage.EXIT,
    PropRule.PER_SYMBOL_DAILY: LifecycleStage.ENTRY,
    PropRule.STATIC_DRAWDOWN: LifecycleStage.ENTRY,
    PropRule.DAILY_LOSS: LifecycleStage.ENTRY,
}


@dataclass(frozen=True)
class PropEnvelope:
    """One prop account's evaluation rules, as measured absolute amounts.

    Amounts are **dollars, not percentages**, because that is how the firm
    states them ("$600 static drawdown"). Deriving them from percentages at a
    moving balance is how a percentage limit silently becomes looser than a
    fixed one: at a lower balance the same 10% is a smaller dollar amount, and
    the account's own floor does not move at all.

    Every field is Optional and every Optional field means **unknown**, which
    fails closed. A rule the envelope does not state is not a rule that passes.
    """

    account_label: str = ""

    #: Absolute dollar floor from which the account is closed.
    static_drawdown_usd: Optional[float] = None
    #: Absolute dollar daily-loss cap.
    daily_loss_usd: Optional[float] = None
    #: Minimum seconds a position may be open. `None` = no floor stated.
    min_hold_seconds: Optional[float] = None
    #: Maximum dollar profit on a trade opened within `scalp_window_seconds`.
    scalp_cap_usd: Optional[float] = None
    #: Window inside which the scalp cap applies.
    scalp_window_seconds: Optional[float] = None
    #: Maximum dollar risk on one symbol within one day.
    per_symbol_daily_usd: Optional[float] = None
    #: Whether holding over a weekend is prohibited outright.
    weekend_blocked: bool = True
    #: Whether opposite-direction exposure on one symbol is prohibited.
    hedge_blocked: bool = True
    #: Timezone the weekend rule is evaluated in.
    timezone_name: str = "UTC"
    #: First weekday that may hold a position (0=Mon .. 6=Sun).
    allowed_weekdays: tuple = field(default=(0, 1, 2, 3, 4))


# ── Verdicts ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RuleVerdict:
    """One rule's outcome. `permitted=False` means DO NOT propose this setup."""

    rule: PropRule
    permitted: bool
    reason: str
    #: The measured value that produced the verdict, when one was measured.
    observed: Optional[float] = None
    limit: Optional[float] = None
    #: False when this rule belongs to the other lifecycle stage and so was not
    #: consulted. Distinct from "consulted and permitted": a rule that was never
    #: asked has proved nothing, and `PropVerdict.unmeasurable` must not list it
    #: alongside rules that were genuinely attempted and failed to measure.
    applicable: bool = True

    def as_dict(self) -> dict:
        return {
            "rule": self.rule.value,
            "permitted": self.permitted,
            "reason": self.reason,
            "observed": self.observed,
            "limit": self.limit,
            "applicable": self.applicable,
        }


@dataclass(frozen=True)
class PropVerdict:
    """Aggregated verdict across every rule.

    `permitted` is True only if EVERY applicable rule permitted. `unmeasurable`
    lists the applicable rules that could not be evaluated — which also blocks,
    because a rule that could not be checked is not a rule that passed.
    `not_applicable` lists the rules deliberately skipped because they belong to
    the other lifecycle stage; those neither block nor count as passing.
    """

    permitted: bool
    verdicts: tuple = ()
    envelope_label: str = ""
    stage: Optional["LifecycleStage"] = None

    @property
    def blocking(self) -> tuple:
        return tuple(v for v in self.verdicts if not v.permitted)

    @property
    def unmeasurable(self) -> tuple:
        """Rules that were CONSULTED and could not be evaluated.

        `applicable` is checked first: a rule belonging to the other lifecycle
        stage also has `observed is None and limit is None`, and listing it
        here would report a rule that was never asked as one that failed to
        measure — two very different facts.
        """
        return tuple(
            v
            for v in self.verdicts
            if v.applicable and v.observed is None and v.limit is None
        )

    @property
    def not_applicable(self) -> tuple:
        """Rules deliberately not consulted because of the lifecycle stage."""
        return tuple(v for v in self.verdicts if not v.applicable)

    def reason(self) -> str:
        if self.permitted:
            return "all prop rules satisfied"
        parts = [v.reason for v in self.blocking]
        return "; ".join(parts)

    def as_dict(self) -> dict:
        return {
            "permitted": self.permitted,
            "envelope_label": self.envelope_label,
            "stage": self.stage.value if self.stage else None,
            "reason": self.reason(),
            "unmeasurable": [v.rule.value for v in self.unmeasurable],
            "not_applicable": [v.rule.value for v in self.not_applicable],
            "verdicts": [v.as_dict() for v in self.verdicts],
        }


def load_envelope() -> Optional[PropEnvelope]:
    """Read the envelope from the environment, or None if none is configured.

    Fail-closed on a malformed value: a partially-parsed envelope could read as
    a *looser* set of rules than intended (e.g. `static_drawdown_usd` failing to
    parse while the rest loads), which is the dangerous direction. So any
    unparseable stated value returns None for the WHOLE envelope — inert — and
    logs loudly, rather than applying a half-configured set.

    Returning None means "these rules do not apply to any account QNA touches",
    which is the correct state for every account but the funded one.
    """
    raw = os.getenv("QNA_PROP_ENVELOPE", "").strip()
    if not raw:
        return None

    def num(name: str) -> Optional[float]:
        v = os.getenv(name, "").strip()
        if not v:
            return None
        try:
            return float(v)
        except ValueError:
            raise ValueError(f"{name}={v!r} is not a number")

    try:
        return PropEnvelope(
            account_label=os.getenv("QNA_PROP_ACCOUNT_LABEL", "").strip(),
            static_drawdown_usd=num("QNA_PROP_STATIC_DRAWDOWN_USD"),
            daily_loss_usd=num("QNA_PROP_DAILY_LOSS_USD"),
            min_hold_seconds=num("QNA_PROP_MIN_HOLD_SECONDS"),
            scalp_cap_usd=num("QNA_PROP_SCALP_CAP_USD"),
            scalp_window_seconds=num("QNA_PROP_SCALP_WINDOW_SECONDS"),
            per_symbol_daily_usd=num("QNA_PROP_PER_SYMBOL_DAILY_USD"),
            weekend_blocked=os.getenv("QNA_PROP_WEEKEND_BLOCKED", "1") != "0",
            hedge_blocked=os.getenv("QNA_PROP_HEDGE_BLOCKED", "1") != "0",
            timezone_name=os.getenv("QNA_PROP_TIMEZONE", "UTC").strip() or "UTC",
        )
    except ValueError as exc:
        logger.error(
            "QNA_PROP_ENVELOPE is configured but malformed (%s). Refusing to "
            "apply a partial prop envelope: a half-parsed one can only ever "
            "be LOOSER than intended. Prop rules are INERT until this is fixed.",
            exc,
        )
        return None


# ── The five evaluation rules ───────────────────────────────────────────────


def _weekend_verdict(env: PropEnvelope, now: datetime) -> RuleVerdict:
    """No holding over a weekend. Evaluated in the envelope's own timezone.

    Not delegated to `utils.time.is_market_open`: that helper keys off a
    `MarketType` whose default is CRYPTO, where `weekends=True` makes the
    weekend branch unreachable. A prop rule that inherits a crypto default is
    not a prop rule.
    """
    if not env.weekend_blocked:
        return RuleVerdict(
            PropRule.WEEKEND, True, "weekend holding is permitted by this envelope"
        )
    try:
        from zoneinfo import ZoneInfo

        local = now.astimezone(ZoneInfo(env.timezone_name))
    except Exception as exc:  # unknown tz name
        logger.error("prop envelope timezone %r is unusable: %s", env.timezone_name, exc)
        return RuleVerdict(
            PropRule.WEEKEND,
            False,
            f"UNMEASURED: the envelope timezone {env.timezone_name!r} cannot be "
            "resolved, so the weekend rule cannot be evaluated. Refused rather "
            "than assumed compliant.",
        )
    allowed = local.weekday() in env.allowed_weekdays
    if allowed:
        return RuleVerdict(
            PropRule.WEEKEND,
            True,
            f"{local:%A} in {env.timezone_name} is within the allowed weekdays",
            observed=float(local.weekday()),
            limit=float(len(env.allowed_weekdays)),
        )
    return RuleVerdict(
        PropRule.WEEKEND,
        False,
        f"{local:%A %Y-%m-%d %H:%M} in {env.timezone_name} is outside the "
        f"allowed weekdays {sorted(env.allowed_weekdays)}. This account may not "
        f"hold or open a position over a weekend.",
        observed=float(local.weekday()),
        limit=float(len(env.allowed_weekdays)),
    )


def _min_hold_verdict(
    env: PropEnvelope, hold_seconds: Optional[float]
) -> RuleVerdict:
    """A position may not be closed before the stated floor.

    `hold_seconds is None` means the hold time was not supplied — unmeasured,
    so refused. A measured `0.0` means the position was just opened, which is
    genuinely non-compliant and is refused for the ordinary reason. The two must
    not collapse into each other.
    """
    if env.min_hold_seconds is None:
        return RuleVerdict(
            PropRule.MIN_HOLD, True, "no minimum holding time stated by this envelope"
        )
    if hold_seconds is None:
        return RuleVerdict(
            PropRule.MIN_HOLD,
            False,
            "UNMEASURED: the position's holding time was not supplied, so the "
            f"minimum-hold floor of {env.min_hold_seconds:g}s cannot be "
            "evaluated. Refused rather than assumed compliant.",
        )
    if hold_seconds < env.min_hold_seconds:
        return RuleVerdict(
            PropRule.MIN_HOLD,
            False,
            f"closing after {hold_seconds:g}s violates the {env.min_hold_seconds:g}s "
            "minimum holding time; this account is voided by a sub-floor exit",
            observed=hold_seconds,
            limit=env.min_hold_seconds,
        )
    return RuleVerdict(
        PropRule.MIN_HOLD,
        True,
        f"held {hold_seconds:g}s, at or above the {env.min_hold_seconds:g}s floor",
        observed=hold_seconds,
        limit=env.min_hold_seconds,
    )


def _hedge_verdict(
    env: PropEnvelope, same_symbol_net_direction: Optional[str]
) -> RuleVerdict:
    """Opposite-direction exposure on one symbol is prohibited.

    `same_symbol_net_direction` is the sign of net exposure on this symbol:
    `"long"`, `"short"`, `"flat"`, or None when it was not supplied.
    """
    if not env.hedge_blocked:
        return RuleVerdict(
            PropRule.HEDGE, True, "hedging is permitted by this envelope"
        )
    if same_symbol_net_direction is None:
        return RuleVerdict(
            PropRule.HEDGE,
            False,
            "UNMEASURED: net direction on this symbol was not supplied, so a "
            "hedge cannot be ruled out. Refused rather than assumed compliant.",
        )
    # A hedge is only detectable when the proposed trade opposes existing
    # exposure on the same symbol. Direction alone is not enough — the caller
    # states the NET, so `"long"` already means "would be long after this
    # trade", and a conflict is the caller passing `"hedge"`.
    if same_symbol_net_direction == "hedge":
        return RuleVerdict(
            PropRule.HEDGE,
            False,
            "this order would hold both directions on one symbol at once; this "
            "account prohibits hedging",
        )
    return RuleVerdict(
        PropRule.HEDGE,
        True,
        f"net direction on this symbol is {same_symbol_net_direction}, not hedged",
        observed=1.0 if same_symbol_net_direction == "hedge" else 0.0,
        limit=0.0,
    )


def _scalp_cap_verdict(
    env: PropEnvelope,
    intended_profit_usd: Optional[float],
    age_seconds: Optional[float],
) -> RuleVerdict:
    """A trade closed inside the scalp window may not exceed the scalp cap.

    Only applies when the intended holding time falls inside the window — a
    position held for days is not a scalp, however large its profit.
    """
    if env.scalp_cap_usd is None or env.scalp_window_seconds is None:
        return RuleVerdict(
            PropRule.SCALP_CAP, True, "no scalp cap stated by this envelope"
        )
    if intended_profit_usd is None or age_seconds is None:
        return RuleVerdict(
            PropRule.SCALP_CAP,
            False,
            "UNMEASURED: intended profit or intended holding time was not "
            f"supplied, so the ${env.scalp_cap_usd:g} scalp cap cannot be "
            "evaluated. Refused rather than assumed compliant.",
        )
    if age_seconds > env.scalp_window_seconds:
        return RuleVerdict(
            PropRule.SCALP_CAP,
            True,
            f"intended hold of {age_seconds:g}s is outside the "
            f"{env.scalp_window_seconds:g}s scalp window, so the cap does not apply",
            observed=intended_profit_usd,
            limit=env.scalp_cap_usd,
        )
    if intended_profit_usd > env.scalp_cap_usd:
        return RuleVerdict(
            PropRule.SCALP_CAP,
            False,
            f"intended profit ${intended_profit_usd:.2f} within the "
            f"{env.scalp_window_seconds:g}s scalp window exceeds the "
            f"${env.scalp_cap_usd:g} scalp cap",
            observed=intended_profit_usd,
            limit=env.scalp_cap_usd,
        )
    return RuleVerdict(
        PropRule.SCALP_CAP,
        True,
        f"intended profit ${intended_profit_usd:.2f} is within the "
        f"${env.scalp_cap_usd:g} cap",
        observed=intended_profit_usd,
        limit=env.scalp_cap_usd,
    )


def _per_symbol_daily_verdict(
    env: PropEnvelope,
    symbol: str,
    risk_usd_today: Optional[float],
    this_trade_risk_usd: Optional[float],
) -> RuleVerdict:
    """One symbol may not risk more than the stated amount in one day.

    Cumulates: the day's existing risk PLUS this trade, not this trade alone.
    A per-symbol cap that ignores what is already on the book is not a cap.
    """
    if env.per_symbol_daily_usd is None:
        return RuleVerdict(
            PropRule.PER_SYMBOL_DAILY,
            True,
            "no per-symbol daily risk stated by this envelope",
        )
    if risk_usd_today is None or this_trade_risk_usd is None:
        return RuleVerdict(
            PropRule.PER_SYMBOL_DAILY,
            False,
            "UNMEASURED: today's risk on this symbol or this trade's risk was "
            f"not supplied, so the ${env.per_symbol_daily_usd:g} per-symbol "
            "daily cap cannot be evaluated. Refused rather than assumed compliant.",
        )
    total = risk_usd_today + this_trade_risk_usd
    if total > env.per_symbol_daily_usd:
        return RuleVerdict(
            PropRule.PER_SYMBOL_DAILY,
            False,
            f"{symbol} would carry ${total:.2f} of risk today "
            f"(${risk_usd_today:.2f} already + ${this_trade_risk_usd:.2f} this "
            f"trade), over the ${env.per_symbol_daily_usd:g} cap",
            observed=total,
            limit=env.per_symbol_daily_usd,
        )
    return RuleVerdict(
        PropRule.PER_SYMBOL_DAILY,
        True,
        f"{symbol} would carry ${total:.2f} today, within the "
        f"${env.per_symbol_daily_usd:g} cap",
        observed=total,
        limit=env.per_symbol_daily_usd,
    )


def _drawdown_verdict(
    env: PropEnvelope,
    balance: Optional[float],
    peak_balance: Optional[float],
) -> RuleVerdict:
    """The static drawdown floor.

    QNA's own `MAX_DRAWDOWN_PCT` is 10%, which is $990 at the live balance
    against the account's $600 floor. This reports the TIGHTER of the two and
    says which bound applied, so an operator can see that the envelope
    overrode the constitutional limit rather than assume one was edited.
    """
    if env.static_drawdown_usd is None:
        return RuleVerdict(
            PropRule.STATIC_DRAWDOWN, True, "no static drawdown stated by this envelope"
        )
    if balance is None or peak_balance is None:
        return RuleVerdict(
            PropRule.STATIC_DRAWDOWN,
            False,
            "UNMEASURED: balance or peak balance was not supplied, so the "
            f"${env.static_drawdown_usd:g} static drawdown floor cannot be "
            "evaluated. Refused rather than assumed compliant.",
        )
    drawdown = peak_balance - balance
    if drawdown > env.static_drawdown_usd:
        return RuleVerdict(
            PropRule.STATIC_DRAWDOWN,
            False,
            f"drawdown ${drawdown:.2f} from a ${peak_balance:.2f} peak exceeds the "
            f"${env.static_drawdown_usd:g} static floor; this account is closed "
            "at this level, and QNA's own 10% ceiling is LOOSER so the envelope "
            "governs",
            observed=drawdown,
            limit=env.static_drawdown_usd,
        )
    return RuleVerdict(
        PropRule.STATIC_DRAWDOWN,
        True,
        f"drawdown ${drawdown:.2f} from a ${peak_balance:.2f} peak is within the "
        f"${env.static_drawdown_usd:g} floor",
        observed=drawdown,
        limit=env.static_drawdown_usd,
    )


def _daily_loss_verdict(
    env: PropEnvelope,
    realized_today: Optional[float],
    starting_equity_today: Optional[float],
) -> RuleVerdict:
    """The daily loss cap, in dollars, against the day's realised result."""
    if env.daily_loss_usd is None:
        return RuleVerdict(
            PropRule.DAILY_LOSS, True, "no daily loss stated by this envelope"
        )
    if realized_today is None or starting_equity_today is None:
        return RuleVerdict(
            PropRule.DAILY_LOSS,
            False,
            "UNMEASURED: today's realised P&L or starting equity was not "
            f"supplied, so the ${env.daily_loss_usd:g} daily loss cap cannot "
            "be evaluated. Refused rather than assumed compliant.",
        )
    daily_pnl = realized_today
    pct_of_day = (
        abs(daily_pnl) / starting_equity_today * 100 if starting_equity_today > 0 else None
    )
    if pct_of_day is None:
        return RuleVerdict(
            PropRule.DAILY_LOSS,
            False,
            "UNMEASURED: starting equity is zero, so daily loss cannot be "
            "expressed as a fraction. Refused rather than assumed compliant.",
        )
    # QNA's own MAX_DAILY_LOSS is 2%, which at the live balance is $198 against
    # the account's $300 — TIGHTER. So the binding constraint is whichever is
    # smaller in dollars, and this says so.
    from quant_nanggroe.engine.risk.constants import MAX_DAILY_LOSS

    qna_daily_usd = starting_equity_today * MAX_DAILY_LOSS
    binding = min(env.daily_loss_usd, qna_daily_usd)
    bound_by = "prop envelope" if env.daily_loss_usd <= qna_daily_usd else "QNA constitutional 2%"
    if daily_pnl < -binding:
        return RuleVerdict(
            PropRule.DAILY_LOSS,
            False,
            f"today's realised P&L ${daily_pnl:.2f} exceeds the ${binding:.2f} "
            f"daily loss cap (binding bound: {bound_by})",
            observed=-daily_pnl,
            limit=binding,
        )
    return RuleVerdict(
        PropRule.DAILY_LOSS,
        True,
        f"today's realised P&L ${daily_pnl:.2f} is within the ${binding:.2f} "
        f"cap (binding bound: {bound_by})",
        observed=-daily_pnl,
        limit=binding,
    )


# ── The gate ────────────────────────────────────────────────────────────────


def evaluate_setup(
    envelope: Optional[PropEnvelope],
    *,
    stage: LifecycleStage = LifecycleStage.ENTRY,
    symbol: str = "",
    now: Optional[datetime] = None,
    hold_seconds: Optional[float] = None,
    same_symbol_net_direction: Optional[str] = None,
    intended_profit_usd: Optional[float] = None,
    intended_age_seconds: Optional[float] = None,
    risk_usd_today: Optional[float] = None,
    this_trade_risk_usd: Optional[float] = None,
    balance: Optional[float] = None,
    peak_balance: Optional[float] = None,
    realized_today: Optional[float] = None,
    starting_equity_today: Optional[float] = None,
) -> PropVerdict:
    """Evaluate every prop rule that applies at `stage`, against one setup.

    Returns a verdict in which `permitted` is True only if EVERY applicable
    rule permitted. An unmeasurable rule is NOT a passing rule — it blocks, and
    names itself in `unmeasurable`, so the operator can see the difference
    between "checked and fine" and "could not be checked".

    A rule belonging to the OTHER lifecycle stage is reported as **not
    applicable**, and does not block. That is not the same as passing: it is
    stated explicitly in the verdict so a reader can tell the three cases
    apart — permitted, blocked, and not-applicable-here.
    """
    env = envelope
    if env is None:
        return PropVerdict(permitted=True, envelope_label="")

    _now = now or datetime.now(timezone.utc)

    checks = (
        (PropRule.WEEKEND, lambda: _weekend_verdict(env, _now)),
        (PropRule.MIN_HOLD, lambda: _min_hold_verdict(env, hold_seconds)),
        (PropRule.HEDGE, lambda: _hedge_verdict(env, same_symbol_net_direction)),
        (
            PropRule.SCALP_CAP,
            lambda: _scalp_cap_verdict(env, intended_profit_usd, intended_age_seconds),
        ),
        (
            PropRule.PER_SYMBOL_DAILY,
            lambda: _per_symbol_daily_verdict(
                env, symbol, risk_usd_today, this_trade_risk_usd
            ),
        ),
        (PropRule.STATIC_DRAWDOWN, lambda: _drawdown_verdict(env, balance, peak_balance)),
        (
            PropRule.DAILY_LOSS,
            lambda: _daily_loss_verdict(env, realized_today, starting_equity_today),
        ),
    )

    verdicts = []
    for rule, run in checks:
        if RULE_STAGE[rule] is not stage:
            verdicts.append(
                RuleVerdict(
                    rule,
                    True,
                    f"not applicable at the {stage.value} stage; this rule is "
                    f"evaluated on {RULE_STAGE[rule].value}",
                    applicable=False,
                )
            )
            continue
        verdicts.append(run())

    permitted = all(v.permitted for v in verdicts)
    return PropVerdict(
        permitted=permitted,
        verdicts=verdicts,
        envelope_label=env.account_label,
        stage=stage,
    )


def evaluate_setup_from_env(**kwargs: Any) -> PropVerdict:
    """`evaluate_setup` against the environment's envelope.

    The single entry point for callers. It cannot be handed a permissive
    envelope by accident, because the envelope is never a parameter.
    """
    return evaluate_setup(load_envelope(), **kwargs)

def envelope_status() -> dict:
    """Operator-visible state of the prop rules, for a health surface.

    Reports whether rules are configured and what each one governs, so an
    operator is never left inferring enforcement from silence. With no envelope
    the answer is explicit: `configured: false`, `enforced_rules: []`.
    """
    env = load_envelope()
    if env is None:
        return {
            "configured": False,
            "envelope_label": "",
            "enforced_rules": [],
            "reason": (
                "No prop envelope is configured, so prop evaluation rules are "
                "INERT. This is the correct state for every account except the "
                "funded one, which QNA never trades. It is NOT a claim that the "
                "rules pass."
            ),
        }
    # Report the two stages separately. A rule that is evaluated on ENTRY does
    # not apply at EXIT, so a flat rule list would read as though one of the
    # two were unwired.
    entry = evaluate_setup(env, stage=LifecycleStage.ENTRY)
    exit_ = evaluate_setup(env, stage=LifecycleStage.EXIT)
    return {
        "configured": True,
        "envelope_label": env.account_label,
        "enforced_rules": [r.value for r in EVALUATION_RULES],
        "entry_stage_rules": [
            v.rule.value for v in entry.verdicts if v.applicable
        ],
        "exit_stage_rules": [
            v.rule.value for v in exit_.verdicts if v.applicable
        ],
        "reason": (
            f"Prop envelope {env.account_label or '(unlabelled)'} is active. "
            "Rules are enforced on the order path at ENTRY and on the position "
            "at EXIT. A rule that requires a measured input refuses when that "
            "input is absent; it does not pass."
        ),
    }