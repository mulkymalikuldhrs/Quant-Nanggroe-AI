"""MT5 read paths must not block the API event loop.

The dashboard's market routes call this broker directly. A synchronous
``symbol_info_tick`` / ``copy_rates_from_pos`` against a terminal without a
session used to freeze every request on the loop. These tests prove the read
methods run off-loop: a heartbeat task keeps ticking while the (deliberately
slow) MT5 call is in flight.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

from quant_nanggroe.exchange.base import ExchangeConfig, ExchangeState
from quant_nanggroe.exchange.mt5_broker import MT5Broker
from quant_nanggroe.types.orders import OrderSide, OrderType


class _SlowMT5:
    """Fake terminal whose reads sleep, like a stalled IPC call."""

    def symbol_select(self, symbol: str, enable: bool = True) -> bool:
        return True

    def symbol_info(self, symbol: str):
        return SimpleNamespace(trade_mode=4)

    def symbol_info_tick(self, symbol: str):
        time.sleep(0.3)
        return SimpleNamespace(
            time=int(time.time()), last=1.1, bid=1.0999, ask=1.1001, volume=10
        )


def _connected_broker() -> MT5Broker:
    broker = MT5Broker(ExchangeConfig(exchange_id="mt5"))
    broker._mt5 = _SlowMT5()
    broker._state = ExchangeState.CONNECTED
    return broker


async def _max_heartbeat_gap(coro) -> float:
    gaps: list[float] = []
    stop = asyncio.Event()

    async def heartbeat() -> None:
        last = time.monotonic()
        while not stop.is_set():
            await asyncio.sleep(0.02)
            now = time.monotonic()
            gaps.append(now - last)
            last = now

    beat = asyncio.create_task(heartbeat())
    try:
        await coro
    finally:
        stop.set()
        await beat
    return max(gaps)


def test_get_ticker_does_not_block_the_event_loop():
    broker = _connected_broker()
    gap = asyncio.run(_max_heartbeat_gap(broker.get_ticker("EURUSD")))
    assert gap < 0.15, f"event loop stalled {gap:.3f}s during a 0.3s MT5 read"


def test_symbol_resolution_does_not_block_the_event_loop():
    broker = _connected_broker()
    gap = asyncio.run(_max_heartbeat_gap(broker._resolve("EURUSD")))
    assert gap < 0.15, f"event loop stalled {gap:.3f}s during MT5 symbol resolution"


class _SlowPlaceMT5(_SlowMT5):
    """Terminal whose pre-send reads stall, like a deployed terminal."""

    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    ORDER_TIME_GTC = 0
    TRADE_RETCODE_DONE = 10009

    def symbol_info(self, symbol: str):
        time.sleep(0.3)
        return SimpleNamespace(filling_mode=2, trade_mode=4)

    def account_info(self):
        time.sleep(0.3)
        return SimpleNamespace(login=1, balance=10000.0)


def test_place_order_reads_do_not_block_the_event_loop():
    """The tick, filling-mode, and balance reads are pre-send, not the send.

    The order submission itself stays on the caller's thread on purpose: the
    MT5 C API write path has no documented thread-safety contract. These reads
    do, because an IPC stall here froze every concurrent API request.
    """
    broker = MT5Broker(ExchangeConfig(exchange_id="mt5"))
    broker._mt5 = _SlowPlaceMT5()
    broker._state = ExchangeState.CONNECTED

    async def attempt() -> None:
        try:
            await broker.place_order("EURUSD", OrderSide.BUY, OrderType.MARKET, 0.01)
        except Exception:
            # The sanctioned gateway refuses this fake account; the read
            # timings are the subject under test.
            pass

    gap = asyncio.run(_max_heartbeat_gap(attempt()))
    assert gap < 0.15, f"event loop stalled {gap:.3f}s during MT5 place_order reads"
