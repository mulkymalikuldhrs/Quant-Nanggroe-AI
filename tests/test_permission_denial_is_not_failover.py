"""A policy denial must stop an order. It must never become a failover.

Proven defect, 2026-10-02. `ExchangeManager.place_order` caught a bare
`Exception`, so `TradingPermissionDenied` from a broker's permission gate was
recorded as a BROKER ERROR: `_record_error` marked the broker unhealthy and
promoted the failover, and the next broker placed the order. Measured with
`_max_errors = 1` — one denial and the order executed on the second broker,
while `trading_permission.json` said `NO_STRATEGY_VALIDATED` (OOS PF 0.999
against a required 1.30).

These tests are hermetic. Nothing here opens an MT5 session, contacts a venue,
or calls a broker's real `place_order`; the exchanges are local stand-ins whose
only job is to raise or accept, exactly as the real ones do. That is what makes
the test safe to run in CI — and it is the point: the bug was reachable only
through control flow, so it is testable without trading anything.

Each test asserts OBSERVABLE behaviour — what the manager returns or raises, and
what the second broker saw — never the shape of the source.
"""
from __future__ import annotations

import asyncio

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermissionDenied,
    trading_permission,
)
from quant_nanggroe.exchange.manager import (
    ExchangeManager,
    ExchangeRegistration,
    ExchangeRole,
)

DENIAL = TradingPermissionDenied("NO_STRATEGY_VALIDATED")


class _Recorder:
    """A stand-in broker that records whether it was asked to execute."""

    def __init__(self, name: str, denial: Exception | None = None):
        self.name = name
        self._denial = denial
        self.executed: list[dict] = []

    async def place_order(self, **kwargs):
        if self._denial is not None:
            raise self._denial
        self.executed.append(kwargs)
        return f"ORDER-PLACED-ON-{self.name}"

    async def get_aggregated_portfolio(self):
        return type("P", (), {"positions": {}})()

    async def get_price(self, symbol):
        return 0.0

    async def disconnect(self):
        pass


def _manager(primary: _Recorder, failover: _Recorder, max_errors: int = 1) -> ExchangeManager:
    mgr = ExchangeManager()
    mgr._registrations = {
        "primary": ExchangeRegistration(
            name="primary", exchange=primary, role=ExchangeRole.PRIMARY,
            priority=0, connected=True, healthy=True,
        ),
        "failover": ExchangeRegistration(
            name="failover", exchange=failover, role=ExchangeRole.FAILOVER,
            priority=1, connected=True, healthy=True,
        ),
    }
    mgr._primary_name = "primary"
    mgr._max_errors = max_errors
    return mgr


async def _call(mgr: ExchangeManager, strategy: str | None = "ensemble"):
    return await mgr.place_order(
        symbol="EURUSD", side=None, order_type=None, quantity=0.01,
        strategy_name=strategy,
    )


# ── the invariant ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_permission_denial_is_not_a_failover():
    """One denial must not place the order on the second broker.

    `_max_errors = 1` is the point: the defect required only a single refusal
    before the broker was marked unhealthy and the failover promoted. With the
    real default it takes a few denials, which is worse — a repeated refusal
    degrades the broker a little more each time until the order goes somewhere
    that will take it.
    """
    primary = _Recorder("primary", denial=DENIAL)
    failover = _Recorder("failover")
    mgr = _manager(primary, failover, max_errors=1)

    with pytest.raises(TradingPermissionDenied):
        await _call(mgr)

    assert failover.executed == [], (
        "the failover broker executed an order that the permission gate "
        f"refused: {failover.executed}"
    )
    assert primary.executed == [], "the denying broker must not execute either"


@pytest.mark.asyncio
async def test_permission_denial_is_reraised_not_wrapped():
    """The caller must be able to tell a refusal from a connection failure.

    Wrapping it in ExchangeError("All trading exchanges failed") would tell the
    operator to retry — which is the exact wrong action for a refused trade.
    """
    primary = _Recorder("primary", denial=DENIAL)
    mgr = _manager(primary, _Recorder("failover"))

    with pytest.raises(TradingPermissionDenied):
        await _call(mgr)


@pytest.mark.asyncio
async def test_permission_denial_does_not_degrade_broker_health():
    """A correct refusal is not evidence that the broker is broken.

    Otherwise repeated refusals mark a healthy MT5 connection unhealthy and
    promote a paper broker, and the next order goes to the paper broker for a
    reason that has nothing to do with the paper broker.
    """
    primary = _Recorder("primary", denial=DENIAL)
    mgr = _manager(primary, _Recorder("failover"), max_errors=1)

    with pytest.raises(TradingPermissionDenied):
        await _call(mgr)

    assert mgr._registrations["primary"].healthy is True, (
        "a permission denial marked the broker unhealthy — the health signal "
        "now reports a policy decision as a connection fault"
    )
    assert mgr._registrations["primary"].error_count == 0, (
        "a permission denial counted toward the broker's error budget"
    )


# ── the guard must not have broken ordinary failover ────────────────────────

@pytest.mark.asyncio
async def test_a_real_broker_failure_still_fails_over():
    """Only POLICY denials stop. A connection error must still fail over.

    Without this, "always re-raise" would be a trivially safe change that
    silently removes failover entirely — losing the feature that keeps the
    system trading when one venue is down.
    """
    primary = _Recorder("primary", denial=ConnectionError("socket closed"))
    failover = _Recorder("failover")
    mgr = _manager(primary, failover)

    order = await _call(mgr)

    assert order == "ORDER-PLACED-ON-failover"
    assert len(failover.executed) == 1, "failover must still be attempted"


@pytest.mark.asyncio
async def test_a_denial_on_the_failover_leg_also_stops():
    """The second broker's refusal must not be retried into a third attempt."""
    primary = _Recorder("primary", denial=ConnectionError("socket closed"))
    failover = _Recorder("failover", denial=DENIAL)
    mgr = _manager(primary, failover)

    with pytest.raises(TradingPermissionDenied):
        await _call(mgr)


# ── the gate itself ─────────────────────────────────────────────────────────

def test_permission_is_currently_denied():
    """The failover tests above depend on the gate denying real orders.

    CORRECTION 2026-10-26: the map is no longer empty — `momentum` was promoted
    through the audited writer (`scripts/promote_strategy.py --yes`, evidence
    `data/oos_evidence/momentum_wf_v2.json`, 4-fold walk-forward, PF 1.530 over
    453 trades, v2 schema). So `ensemble` is refused with `STRATEGY_NOT_IN_EVIDENCE`,
    a per-strategy map-miss, not a whole-gate closure.

    CORRECTION 2026-10-23 (struck): the map was emptied by decision D1 after the
    2026-10-23 audit invalidated all four admissions (in-sample production, one
    producer behind two of the four series, a gross profit factor filed against
    the net basis, and producers that wrote their own permission map). At that
    point a named strategy was refused at FILE level: `NO_STRATEGY_VALIDATED`.
    That state is gone; the surviving entry is `momentum`.

    The invariant this file actually needs is unchanged and is what is asserted:
    the gate denies a real order. The reason is pinned to whichever evidence-gap
    class is true for the committed map, so a future promotion must change this
    test deliberately rather than silently disabling the file's premise.
    """
    perm = trading_permission("ensemble")
    assert perm.allowed is False
    assert perm.reason in ("NO_STRATEGY_VALIDATED", "STRATEGY_NOT_IN_EVIDENCE"), (
        f"expected an evidence-gap refusal, got {perm.reason!r} — if this is a "
        "session or account-policy reason the premise of this file is broken"
    )
    # The subject is still named even when the reason is file-level.
    assert perm.strategy == "ensemble"
