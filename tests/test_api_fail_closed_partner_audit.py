"""A failed read must never render as a measured zero.

These defects were found by an independent audit of the API layer, then
verified line-by-line against the source before anything was changed. Each one
shares a single shape: an ``except`` block that swallowed the failure and
returned a plausible payload, so a caller could not distinguish "I measured
this and it is zero/absent" from "I could not measure it".

Ranked by consequence, not by count:

* ``qna_status`` reported ``kill_switch.active: False`` when the kill switch
  could not be imported or read. That renders a live ``level_3`` halt as "not
  halted" — and this account currently *is* halted. A false all-clear on a
  trading halt is the single most dangerous response shape in this codebase.
* ``portfolio`` stress test substituted ``{"EQUITY": portfolio_value}`` when
  the broker read failed, inventing a holding that never existed and then
  computing stress losses against it. A total broker outage produced a
  confident, plausible risk report describing an account nobody has.
* ``trading.get_account`` returned ``balance=0.0`` on failure, rendering
  ``$0.00`` — a measurement, and one a risk check reads to decide whether
  trading is safe.
* ``trading.get_positions`` returned ``total_count=0``, making a live
  exposure look flat during an outage.

The honest distinction throughout: a genuinely empty result stays a 200 with
its real empty value. Only the *failure* paths change.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import portfolio as portfolio_routes
from quant_nanggroe.api.routes import qna_status as qna_status_routes
from quant_nanggroe.api.routes import trading as trading_routes

# ── qna_status: an unreadable kill switch is NOT "not halted" ─────────


async def test_kill_switch_read_failure_is_not_reported_as_not_halted(monkeypatch):
    """The headline defect: a false all-clear on a live trading halt."""
    import builtins

    real_import = builtins.__import__

    def _boom(name, *args, **kwargs):
        if name.startswith("quant_nanggroe.engine.risk.kill_switch"):
            raise RuntimeError("kill_switch module unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _boom)

    result = await qna_status_routes.qna_status()

    assert result["kill_switch"]["active"] is None, (
        f"active was {result['kill_switch']['active']!r}. False means 'not "
        "halted', which is a claim about a live account that was never read."
    )
    assert result["kill_switch"]["status"] == "unknown"


async def test_kill_switch_failure_carries_a_warning_detail(monkeypatch):
    """A null alone would let a dashboard render 'not halted' from it."""
    import builtins

    real_import = builtins.__import__

    def _boom(name, *args, **kwargs):
        if name.startswith("quant_nanggroe.engine.risk.kill_switch"):
            raise RuntimeError("kill_switch module unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _boom)

    result = await qna_status_routes.qna_status()

    assert "detail" in result["kill_switch"]
    assert "UNKNOWN" in result["kill_switch"]["detail"]


async def test_kill_switch_reads_a_real_halt_when_it_can():
    """The honest path must still work — this must not just always return None."""
    result = await qna_status_routes.qna_status()

    # This account is genuinely halted at level_3. Whatever the read path
    # returns, `active` must not be the None that means "we could not look".
    assert result["kill_switch"]["active"] is not None, (
        "the kill switch was readable and must report its real state, not None"
    )


# ── portfolio: a failed broker read does not mean a cash-only book ────


async def test_stress_test_refuses_rather_than_inventing_an_equity_position(monkeypatch):
    """Substituting {"EQUITY": value} fabricated a holding, then stressed it."""
    import quant_nanggroe.services as services

    class _RM:
        def status(self):
            return {"current_equity": 100_000.0}

    monkeypatch.setattr(services, "get_risk_manager", lambda _app: _RM())

    class _BrokenEM:
        async def get_aggregated_portfolio(self):
            raise RuntimeError("MT5 disconnected")

    monkeypatch.setattr(portfolio_routes, "_get_exchange_manager", lambda _req: _BrokenEM())

    class _Req:
        app = object()

    with pytest.raises(HTTPException) as excinfo:
        await portfolio_routes.run_stress_test(http_request=_Req())

    assert excinfo.value.status_code == 503
    assert "fabricate" in str(excinfo.value.detail).lower() or "cash-only" in str(
        excinfo.value.detail
    ).lower(), "the refusal must say why assuming cash would be a lie"


# ── trading: 0.00 is a measurement ───────────────────────────────────


class _BrokenPortfolio:
    async def get_aggregated_portfolio(self):
        raise RuntimeError("MT5 terminal unavailable")


def _em_returning(broken):
    class _EM:
        pass

    em = _EM()
    em.get_aggregated_portfolio = broken.get_aggregated_portfolio
    return em


async def test_account_failure_never_returns_a_zero_balance(monkeypatch):
    """A broker we cannot read is not an account with no money.

    The old code returned ``AccountInfo(balance=0.0, equity=0.0,
    buying_power=0.0)``, which renders as "$0.00" — a measurement, and one a
    risk check reads to decide whether trading is safe.
    """

    class _BrokenEM:
        async def get_aggregated_portfolio(self):
            raise RuntimeError("MT5 terminal unavailable")

    class _Req:
        app = object()
    adapter = trading_routes.ExchangeBrokerAdapter(_BrokenEM())

    with pytest.raises(Exception):
        await adapter.get_account()


async def test_positions_failure_raises_instead_of_reporting_a_flat_book(monkeypatch):
    """"0 open positions" during a broker outage is how exposure looks absent."""

    class _BrokenEM:
        async def get_aggregated_portfolio(self):
            raise RuntimeError("MT5 terminal unavailable")

    monkeypatch.setattr(trading_routes, "_get_exchange_manager", lambda _req: _BrokenEM())

    class _Req:
        app = object()

    with pytest.raises(HTTPException) as excinfo:
        await trading_routes.get_positions(http_request=_Req())

    assert excinfo.value.status_code == 503


async def test_trade_history_failure_does_not_erase_the_audit_trail(monkeypatch):
    """An empty history is meaningful; a *failed* history read is not."""

    class _BrokenEM:
        def __init__(self):
            self._audit_log = None

    monkeypatch.setattr(trading_routes, "_get_execution_manager", lambda _req: _BrokenEM())

    with pytest.raises(HTTPException) as excinfo:
        await trading_routes.get_trade_history(limit=50, http_request=object())

    assert excinfo.value.status_code == 503