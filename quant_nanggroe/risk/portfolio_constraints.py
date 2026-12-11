"""Portfolio-level constraint checks — pure functions, breaches reported.

Why this exists
---------------
Blueprint §8: many strategies do not imply diversification. Five momentum
strategies on correlated FX pairs are one concentrated dollar bet. These
functions evaluate a proposed book against explicit limits and *report* every
breach. They never clamp, trim, or silently reweight: a caller that wants to
proceed with a trimmed book must do so explicitly and record why, so the audit
trail shows both the original intent and the accepted deviation.

Fail-closed
-----------
A missing, non-finite, or non-positive equity value makes the book
unevaluable; the report then carries ``MISSING_EQUITY`` (or
``INVALID_*``) instead of returning "no violations". No constraints configured
is also a violation (``NO_CONSTRAINTS``): an unlimited book is not a safe one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence

GROSS_EXPOSURE = "GROSS_EXPOSURE"
NET_EXPOSURE = "NET_EXPOSURE"
SYMBOL_CONCENTRATION = "SYMBOL_CONCENTRATION"
STRATEGY_CONCENTRATION = "STRATEGY_CONCENTRATION"
LIQUIDITY = "LIQUIDITY"
MISSING_EQUITY = "MISSING_EQUITY"
INVALID_EQUITY = "INVALID_EQUITY"
INVALID_POSITION = "INVALID_POSITION"
NO_CONSTRAINTS = "NO_CONSTRAINTS"


@dataclass(frozen=True)
class Position:
    """One strategy's proposed or held exposure in one symbol.

    ``notional`` is signed: long positive, short negative. ``liquidity`` is the
    symbol's tradable notional over the strategy's horizon, used only when the
    caller wants a participation check; ``None`` means "not measured", which is
    reported rather than assumed sufficient.
    """

    symbol: str
    strategy_id: str
    notional: float
    liquidity: Optional[float] = None


@dataclass(frozen=True)
class PortfolioConstraints:
    """Explicit limits, all expressed as fractions of equity unless noted."""

    gross_max: float
    net_max_abs: float
    per_symbol_max: float
    per_strategy_max: float
    liquidity_fraction_max: float = 0.10

    def configured(self) -> bool:
        return all(
            math.isfinite(v) and v > 0
            for v in (self.gross_max, self.net_max_abs, self.per_symbol_max, self.per_strategy_max, self.liquidity_fraction_max)
        )


@dataclass(frozen=True)
class Violation:
    code: str
    detail: str
    measured: Optional[float] = None
    limit: Optional[float] = None

    def as_dict(self) -> dict[str, object]:
        return {"code": self.code, "detail": self.detail, "measured": self.measured, "limit": self.limit}


@dataclass(frozen=True)
class ConstraintReport:
    violations: tuple[Violation, ...] = ()
    gross_fraction: Optional[float] = None
    net_fraction: Optional[float] = None
    symbol_fractions: Mapping[str, float] = field(default_factory=dict)
    strategy_fractions: Mapping[str, float] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.violations

    def codes(self) -> tuple[str, ...]:
        return tuple(v.code for v in self.violations)


class PortfolioConstraintBreach(RuntimeError):
    def __init__(self, report: ConstraintReport) -> None:
        self.report = report
        super().__init__("portfolio constraints breached: " + ", ".join(report.codes()))


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def check_book(
    positions: Iterable[Position],
    *,
    equity: float,
    constraints: Optional[PortfolioConstraints],
) -> ConstraintReport:
    """Evaluate a book. Pure: never mutates, never clamps, never raises."""
    violations: list[Violation] = []
    if constraints is None or not constraints.configured():
        violations.append(Violation(NO_CONSTRAINTS, "no positive finite constraint set supplied"))
    if not _finite(equity) or float(equity) <= 0:
        violations.append(Violation(INVALID_EQUITY if _finite(equity) else MISSING_EQUITY, repr(equity)))
        return ConstraintReport(violations=tuple(violations))

    book = list(positions)
    equity_f = float(equity)
    gross = 0.0
    net = 0.0
    by_symbol: dict[str, float] = {}
    by_strategy: dict[str, float] = {}
    for pos in book:
        if not _finite(pos.notional) or not pos.symbol or not pos.strategy_id:
            violations.append(Violation(INVALID_POSITION, f"{pos!r}"))
            continue
        gross += abs(float(pos.notional))
        net += float(pos.notional)
        by_symbol[pos.symbol] = by_symbol.get(pos.symbol, 0.0) + float(pos.notional)
        by_strategy[pos.strategy_id] = by_strategy.get(pos.strategy_id, 0.0) + float(pos.notional)

    gross_fraction = gross / equity_f
    net_fraction = net / equity_f
    symbol_fractions = {k: abs(v) / equity_f for k, v in by_symbol.items()}
    strategy_fractions = {k: abs(v) / equity_f for k, v in by_strategy.items()}

    if constraints is not None and constraints.configured():
        if gross_fraction > constraints.gross_max:
            violations.append(Violation(GROSS_EXPOSURE, "gross exposure above limit", gross_fraction, constraints.gross_max))
        if abs(net_fraction) > constraints.net_max_abs:
            violations.append(Violation(NET_EXPOSURE, "net exposure above limit", net_fraction, constraints.net_max_abs))
        for symbol, fraction in sorted(symbol_fractions.items()):
            if fraction > constraints.per_symbol_max:
                violations.append(Violation(SYMBOL_CONCENTRATION, f"{symbol} concentration above limit", fraction, constraints.per_symbol_max))
        for strategy, fraction in sorted(strategy_fractions.items()):
            if fraction > constraints.per_strategy_max:
                violations.append(Violation(STRATEGY_CONCENTRATION, f"{strategy} concentration above limit", fraction, constraints.per_strategy_max))
        for pos in book:
            if pos.liquidity is None:
                continue
            if not _finite(pos.liquidity) or float(pos.liquidity) <= 0:
                violations.append(Violation(LIQUIDITY, f"{pos.symbol}: liquidity not measurable", None, constraints.liquidity_fraction_max))
                continue
            participation = abs(float(pos.notional)) / float(pos.liquidity)
            if participation > constraints.liquidity_fraction_max:
                violations.append(Violation(LIQUIDITY, f"{pos.symbol} participation above limit", participation, constraints.liquidity_fraction_max))

    return ConstraintReport(
        violations=tuple(violations),
        gross_fraction=gross_fraction,
        net_fraction=net_fraction,
        symbol_fractions=symbol_fractions,
        strategy_fractions=strategy_fractions,
    )


def assert_book(positions: Iterable[Position], *, equity: float, constraints: Optional[PortfolioConstraints]) -> ConstraintReport:
    """Return the report, raising when any violation exists."""
    report = check_book(positions, equity=equity, constraints=constraints)
    if report.violations:
        raise PortfolioConstraintBreach(report)
    return report
