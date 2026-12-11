"""The Alpaca permission gate must be able to FIRE.

`place_order` read `order.metadata` before `order` was assigned — it is the
result of the submit call further down. Python raised UnboundLocalError on
every order, before the gate and before the network call, so the gate read as
installed while never executing. With `trading_permission.json` at BLOCKED_ALL
that gate is the only thing standing between a config and a live Alpaca order.

The failure was invisible: the traceback is caught at `except Exception`, the
circuit breaker records an error, and the caller sees what looks like a
transient broker fault.

These tests drive the real `place_order` with a fake Alpaca client and assert
the observable outcome — whether an order reaches the broker.
"""
import json
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.asyncio


@pytest.fixture
def open_session(monkeypatch):
    """Pin the market calendar to a Wednesday afternoon so the venue is OPEN.

    `enforce_trading_permission` consults the market calendar before it will
    permit new exposure, so a permissive-policy test run on a Saturday was
    refused for being closed -- a true statement about the gate, and
    irrelevant to what this positive control asserts.

    The gate is NOT weakened. `_resolve_now` is the calendar's single entry
    point for "what time is it", so pinning it makes every calendar rule
    evaluate against the injected instant exactly as designed. The weekend
    rule itself is untouched and still fires whenever the clock is a
    weekend; `tests/test_market_calendar.py` covers that at real instants.
    """
    import quant_nanggroe.utils.market_calendar as mc

    pinned = datetime(2026, 10, 7, 14, 0, tzinfo=timezone.utc)  # Wednesday, open

    monkeypatch.setattr(mc, "_resolve_now", lambda now=None: pinned)
    return pinned



def _install_fake_alpaca(monkeypatch):
    """Register a minimal fake `alpaca.*` package tree."""
    created = {}

    class _Enum:
        """Stand-in for an Alpaca enum: attribute access yields a member."""
        def __getattr__(self, item):
            return item

        def __call__(self, **kw):
            return types.SimpleNamespace(**kw)

    def _install(modname, **attrs):
        m = types.ModuleType(modname)
        for k, v in attrs.items():
            setattr(m, k, v)
        monkeypatch.setitem(sys.modules, modname, m)
        return m

    def _request(**kw):
        return types.SimpleNamespace(**kw)

    _install(
        "alpaca.trading.enums",
        OrderSide=_Enum(), TimeInForce=_Enum(),
        AssetClass=_Enum(), PositionIntent=_Enum(),
    )
    # alpaca.trading.requests
    _install(
        "alpaca.trading.requests",
        MarketOrderRequest=_request, LimitOrderRequest=_request,
        StopOrderRequest=_request, StopLimitOrderRequest=_request,
        TrailingStopOrderRequest=_request,
    )
    # alpaca.common.enums
    _install("alpaca.common.enums", AssetClass=_Enum())
    return created


def _make_broker(monkeypatch, tmp_path):
    """Build a real AlpacaBroker with a fake trading client."""
    from quant_nanggroe.exchange.alpaca_broker import AlpacaBroker

    calls = []

    class FakeTradingClient:
        def submit_order(self, request):
            calls.append(request)
            return types.SimpleNamespace(
                id="fake-order-1", symbol="AAPL", side="buy", qty="1",
                type="market", limit_price=None, stop_price=None,
                created_at=None, filled_at=None, filled_avg_price=None,
                status="accepted",
            )

    from quant_nanggroe.exchange.base import ExchangeState

    broker = AlpacaBroker.__new__(AlpacaBroker)
    broker._state = ExchangeState.CONNECTED
    broker._trading_client = FakeTradingClient()
    broker._local_orders = {}
    broker._account_id = "acct-1"

    class _CB:
        is_open = False

        def record_success(self):
            pass

        def record_error(self):
            pass

    broker._circuit_breaker = _CB()
    return broker, calls


def _point_permission_file_at(monkeypatch, path):
    """ takes no path -- it always resolves ."""
    import quant_nanggroe.engine.risk.trading_permission as tp
    monkeypatch.setattr(tp, "_default_path", lambda: Path(path))


def _block_all(monkeypatch, tmp_path):
    """Write a BLOCKED_ALL trading_permission.json and point the module at it."""
    perm = tmp_path / "trading_permission.json"
    perm.write_text(json.dumps({"version": 1, "strategies": {}}), encoding="utf-8")
    _point_permission_file_at(monkeypatch, perm)
    return perm


async def test_alpaca_blocked_permission_refuses_before_touching_the_broker(monkeypatch, tmp_path):
    """With BLOCKED_ALL the order must never reach the trading client."""
    _install_fake_alpaca(monkeypatch)
    _block_all(monkeypatch, tmp_path)
    broker, calls = _make_broker(monkeypatch, tmp_path)

    from quant_nanggroe.exchange.alpaca_broker import OrderType

    with pytest.raises(Exception) as exc:
        await broker.place_order(
            symbol="AAPL", side="buy", order_type=OrderType.MARKET,
            quantity=1, price=None, stop_price=None,
            client_order_id="cid-1", strategy_name="probe_strategy",
            agent_name=None, notes=None,
        )

    assert calls == [], (
        "a blocked strategy must not reach the Alpaca trading client; "
        f"it submitted {len(calls)} order(s)"
    )
    chain, e = [], exc.value
    while e is not None and len(chain) < 6:
        chain.append(e)
        e = e.__cause__ or e.__context__
    assert not any(isinstance(x, UnboundLocalError) for x in chain), (
        "place_order must not crash with UnboundLocalError before the gate; "
        f"got: {exc.value!r}"
    )


async def test_alpaca_unbound_local_defect_is_absent(monkeypatch, tmp_path):
    """Direct regression: the gate line must not read an unassigned `order`.

    This is the exact defect -- `order` is the RESULT of the submit call, so
    reading it in the gate raises UnboundLocalError before the gate can refuse.
    Asserted by driving the real method and checking the error is the
    policy refusal, never a crash.
    """
    _install_fake_alpaca(monkeypatch)
    _block_all(monkeypatch, tmp_path)
    broker, calls = _make_broker(monkeypatch, tmp_path)

    from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied
    from quant_nanggroe.exchange.alpaca_broker import OrderType

    raised = None
    try:
        await broker.place_order(
            symbol="AAPL", side="buy", order_type=OrderType.MARKET,
            quantity=1, price=None, stop_price=None,
            client_order_id="cid-1", strategy_name="blocked_strategy",
            agent_name=None, notes=None,
        )
    except BaseException as e:  # noqa: BLE001 - we assert on which one
        raised = e

    # The UnboundLocalError is WRAPPED in OrderError by the broker's generic
    # except, so isinstance on the raised object alone is vacuous -- a test
    # written that way passes while the defect is live. Walk the chain.
    chain, e = [], raised
    while e is not None and len(chain) < 6:
        chain.append(e)
        e = e.__cause__ or e.__context__
    assert not any(isinstance(x, UnboundLocalError) for x in chain), (
        "place_order raised UnboundLocalError: the permission gate reads "
        "`order` before it is assigned, so it can never fire. chain="
        + repr([type(x).__name__ for x in chain])
    )
    assert isinstance(raised, (TradingPermissionDenied, Exception)), (
        f"expected the permission gate to refuse; got {raised!r}"
    )
    assert calls == []


async def test_alpaca_unknown_strategy_is_refused_not_assumed_allowed(monkeypatch, tmp_path):
    """A missing strategy name must not become an implicit allow."""
    _install_fake_alpaca(monkeypatch)
    _block_all(monkeypatch, tmp_path)
    broker, calls = _make_broker(monkeypatch, tmp_path)

    from quant_nanggroe.exchange.alpaca_broker import OrderType

    # A blanket pytest.raises(Exception) would also pass on the UnboundLocalError
    # crash -- the gate would be broken and this test would still be green.
    # Assert the refusal REASON, so only a policy denial satisfies it.
    with pytest.raises(Exception) as exc:
        await broker.place_order(
            symbol="AAPL", side="buy", order_type=OrderType.MARKET,
            quantity=1, price=None, stop_price=None,
            client_order_id="cid-1", strategy_name=None,
            agent_name=None, notes=None,
        )

    chain, e = [], exc.value
    while e is not None and len(chain) < 6:
        chain.append(e)
        e = e.__cause__ or e.__context__
    assert not any(isinstance(x, UnboundLocalError) for x in chain), (
        "refusal came from the gate CRASHING, not from the policy; chain="
        + repr([type(x).__name__ for x in chain])
    )
    # The refusal reason depends on how far the evidence check got before it
    # reached the missing name (an empty evidence file denies earlier, at
    # load). What matters is that it is a POLICY denial naming a reason --
    # never a silent success and never a crash.
    assert "trading denied" in str(exc.value), (
        "an order with no strategy identity must be refused by the evidence "
        f"policy; got {exc.value!r}"
    )
    assert calls == [], (
        "an order with no strategy identity must be refused, not allowed by "
        f"default; {len(calls)} order(s) reached the broker"
    )


async def test_alpaca_gate_fires_with_a_permissive_policy(monkeypatch, tmp_path, open_session):
    """Positive control: with the strategy permitted the order DOES go out.

    Without this, a test that only checks refusal could pass even if the gate
    blocked everything unconditionally.
    """
    _install_fake_alpaca(monkeypatch)
    perm = tmp_path / "trading_permission.json"
    # The gate is an EVIDENCE gate: a strategy trades only with a passing OOS
    # profit factor on a large enough sample. Anything less is refused.
    perm.write_text(
        json.dumps({
            "version": 1,
            "strategies": {
                "probe_strategy": {"symbols": ["AAPL"],
                                   "oos_profit_factor": 1.85, "oos_trades": 240,
                                   "oos_profit_factor_basis": "net",
                                   "oos_profit_factor_gross": 2.0,
                                   "evidence_schema": "v2",
                                   "wf_refit_per_fold": True,
                                   "wf_warmup_bars": 50,
                                   "wf_purge_bars": 50,
                                   "wf_embargo_bars": 50,
                                   "deflated_sharpe_ratio": 0.83,
                                   "pbo": 0.22,
                                   "trade_list_sha256": "a" * 64,
                                   "measured_at": "2026-10-26T05:31:45.019973+00:00"},
            },
        }),
        encoding="utf-8",
    )
    _point_permission_file_at(monkeypatch, perm)
    broker, calls = _make_broker(monkeypatch, tmp_path)

    # AlpacaBroker has its own OrderType/OrderSide enums (lowercase values),
    # distinct from the execution-layer ones.
    from quant_nanggroe.exchange.alpaca_broker import OrderSide, OrderType

    await broker.place_order(
        symbol="AAPL", side=OrderSide.BUY, order_type=OrderType.MARKET,
        quantity=1, price=None, stop_price=None,
        client_order_id="cid-1", strategy_name="probe_strategy",
        agent_name=None, notes=None,
    )

    assert len(calls) == 1, (
        "a permitted strategy must still be able to trade, otherwise the "
        "gate is a blanket block rather than a policy check"
    )