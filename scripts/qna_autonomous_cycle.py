#!/usr/bin/env python3
"""QNA Autonomous Live Cycle v2 — strategy-engine driven, fail-closed.

no_agent cron script. ONE full cycle:
  1. require an explicit operator live choice, then verify live mode via
     LiveModeGuard (kill switch not engaged, MT5 connected + authenticated,
     sanctioned account) and build_execution_manager
  2. manage trailing stops on open positions (dynamic protection)
  3. for each symbol: build OHLCV from MT5, run the registered strategy
     ENSEMBLE (wyckoff/smc/dhaher_system/kronos/tradebobby_smc),
     majority-vote BUY/SELL, compute ATR SL/TP, guard against double
     positions + exposure cap, risk-check, submit via the ExecutionManager.
  4. report result

This replaces the v1 hardcoded mean-reversion bias. The 130+ strategy
arsenal in quant_nanggroe.engine.strategies/ is now LIVE via
StrategyRegistry — the fund actually thinks, not gambles on one heuristic.

Fail-closed, and it fails closed on its OWN choices as much as on the market's:
  - This script never enables live trading. It used to `setdefault(...,"1")`
    both live flags, i.e. it elected itself into real capital whenever the
    operator had configured nothing. An unset flag now means "not permitted".
  - Orders go through ExecutionManager.execute_order, which enforces the
    kill switch. Reaching into `em._brokers[primary]` directly skipped it.
  - MT5 unavailable -> PAPER ONLY, reports degraded. Never silent-trades.

Guarded by LiveModeGuard, the KillSwitch (via execute_order), and RiskManager
(constitutional daily/weekly veto).

Env (set by cron wrapper or system — this script sets neither):
  QNA_LIVE_TRADING=1     operator consent to run this cycle live
  QNA_MT5_LIVE=1         equivalent consent, as consumed by engine_production_bridge
  VALETAX_PASSWORD       MT5 password (from mt5_accounts.yaml ${...})
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("qna.cycle")

# ── Config ────────────────────────────────────────────────────────────────
#: Repo root, anchored to this file's own location: <repo>/scripts/<this file>
#: -> parents[1] is <repo>. A hardcoded D:\... literal named a DIFFERENT
#: directory (a near-empty decoy tree), so this script resolved its imports
#: against a repo it was not part of. Same parents[N] convention as
#: engine/risk/trading_permission.py:77 and kill_switch.py:116.
QNA_DIR = str(Path(__file__).resolve().parents[1])
SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "AUDUSD"]
RISK_PCT = 0.01          # 1% account balance per trade
SL_ATR_MULT = 1.5
TP_ATR_MULT = 2.5
MAX_OPEN_POSITIONS = 3   # exposure cap across all symbols
ACTIVE_STRATEGIES = ["wyckoff", "smc", "dhaher_system", "kronos", "tradebobby_smc",
                      "mean_rev", "msnr", "ict", "unified_retail"]

#: Hermes venv interpreter, supplied by the operator. Hermes lives outside this
#: repo, so there is no portable default to derive.
VENV_PYTHON = os.environ.get("QNA_HERMES_PYTHON", "").strip()
if not VENV_PYTHON:
    log.warning(
        "QNA_HERMES_PYTHON is not set; Hermes-backed steps are skipped. "
        "Set it to the Hermes venv python executable to enable them."
    )

# Demo Valetax account (no real funds). Hardcode fallback so the autonomous
# cron never silently falls back to paper due to a missing env var.
VALETAX_PASSWORD_FALLBACK = os.environ.get("MT5_PASSWORD", "")


def compute_sl_tp(atr: float, entry: float, side: str):
    """ATR-based protective SL/TP. side='buy' -> SL below, TP above."""
    if atr <= 0:
        atr = entry * 0.001
    sl = entry - SL_ATR_MULT * atr if side == "buy" else entry + SL_ATR_MULT * atr
    tp = entry + TP_ATR_MULT * atr if side == "buy" else entry - TP_ATR_MULT * atr
    return round(sl, 5), round(tp, 5)


def build_ohlcv(broker, symbol: str, tf=None, count=300):
    """Fetch MT5 rates via the broker adapter's own MT5 handle and build a
    strategy-ready OHLCV DataFrame.

    MT5Broker.get_rates() returns a list of numpy.void tuples in the canonical
    MT5 field order (time, open, high, low, close, tick_volume, spread,
    real_volume). We map them to named columns so strategies that read
    df['close'] etc. work — pd.DataFrame(raw) would give integer-index
    columns [0..7] and break every strategy that expects named OHLC.
    """
    raw = broker.get_rates(symbol, tf, count)
    if not raw or len(raw) < 30:
        raw = broker.get_rates(symbol.replace(".vx", ""), tf, count)
    if not raw or len(raw) < 30:
        return None
    import pandas as pd
    cols = ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    rows = [tuple(r) for r in raw]
    df = pd.DataFrame(rows, columns=cols)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df["symbol"] = symbol
    return df


async def manage_trailing(mt5, trailing, applier=None, strategy: str | None = None) -> int:
    """Periodic trailing-stop management for open positions.

    Called each cycle (cron 30m). Reads live MT5 positions via bare mt5
    (read-only, safe — proven stable across runs) and updates the trailing
    manager.

    The SL write goes through `TrailingStopApplier` (`applier`), never a raw
    `order_send`. The body used to send TRADE_ACTION_SLTP directly behind a
    `0 < new_sl != p.sl` test, which had no kill switch, no trading
    permission, no side check, no stops-level distance check, and compared
    against the raw `p.sl` — where MT5's 0.0 "no stop" sentinel is neither a
    stop nor a value to trail from. Two ungated writers to the broker is the
    defect this file used to contribute; there is now exactly one, and it is
    gated.

    The close on a triggered trail goes through the sanctioned order gateway
    as a risk-reducing send: the kill switch may only forbid it at LEVEL_3
    (where holding is itself forbidden), and an exit is never blocked by the
    opening-edge or size gates.
    """
    from quant_nanggroe.engine.execution.order_gateway import (
        OrderGatewayRefused,
        send_order_request,
    )

    modified = 0
    positions = mt5.positions_get() or []
    sl_requests: list[dict] = []
    for p in positions:
        sym = p.symbol
        tick = mt5.symbol_info_tick(sym)
        if not tick:
            continue
        price = tick.bid if p.type == mt5.ORDER_TYPE_BUY else tick.ask
        if sym not in trailing._positions:
            trailing.add_position(sym, p.price_open, side="BUY" if p.type == mt5.ORDER_TYPE_BUY else "SELL")
        triggered = trailing.update(sym, price)
        if triggered:
            close_type = mt5.ORDER_TYPE_SELL if p.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
            try:
                cr = send_order_request(
                    mt5,
                    {
                        "action": mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": p.volume,
                        "type": close_type, "position": p.ticket, "price": price,
                        "deviation": 20, "magic": 888888, "type_filling": mt5.ORDER_FILLING_FOK,
                        "type_time": mt5.ORDER_TIME_GTC,
                    },
                    strategy=strategy,
                    risk_reducing=True,
                )
            except OrderGatewayRefused as exc:
                log.error("TRAILING CLOSE REFUSED %s ticket=%s: %s", sym, p.ticket, exc)
                continue
            log.info("TRAILING CLOSE %s ticket=%s retcode=%s", sym, p.ticket, cr.retcode)
            modified += 1
        else:
            sl_requests.append({
                "ticket": int(p.ticket), "symbol": sym,
                "side": "BUY" if p.type == mt5.ORDER_TYPE_BUY else "SELL",
                "current_price": float(price), "broker_stop": float(p.sl or 0.0),
                "tp": float(p.tp or 0.0) or None,
                "stop": trailing.get_stop_price(sym),
            })

    # The stop write happens in ONE place, behind the applier's gates. No raw
    # order_send for SL remains in this file.
    if sl_requests:
        if applier is None:
            log.warning("Trailing stops not applied: no gated applier wired")
            return modified
        decisions = await applier.apply_stops(
            trailing,
            sl_requests,
            strategy=strategy,
            prices={r["symbol"]: r["current_price"] for r in sl_requests},
        )
        for d in decisions:
            log.info(
                "TRAILING SL %s ticket=%s stop=%s (%s)",
                d.symbol, d.ticket, d.new_stop, d.reason,
            )
        modified += sum(1 for d in decisions if d.sent)
    return modified


def ensemble_signal(registry, df, symbol: str):
    """Run all active strategies, majority-vote direction, take best SL/TP.

    Returns (direction, confidence, sl, tp, strategy, reasoning) or
    (None,...) if HOLD. ``strategy`` is the winning strategy name so the
    risk gate can apply perStrategy overrides (A-CALLSITES).
    """
    from quant_nanggroe.engine.strategies.base import SignalDirection
    votes = {"BUY": [], "SELL": []}
    best = None
    for name in ACTIVE_STRATEGIES:
        cls = registry.get(name)
        if cls is None:
            continue
        try:
            inst = cls()
            sig = inst.generate_signal(df)
        except Exception as e:
            log.warning("strategy %s error: %s", name, e)
            continue
        if sig.direction == SignalDirection.BUY:
            votes["BUY"].append((sig.confidence, sig.stop_loss, sig.take_profit, name))
        elif sig.direction == SignalDirection.SELL:
            votes["SELL"].append((sig.confidence, sig.stop_loss, sig.take_profit, name))
    if not votes["BUY"] and not votes["SELL"]:
        return None, 0.0, None, None, None, "All strategies HOLD"
    # Confidence-WEIGHTED voting (not count-based) — conviction > headcount.
    # A single strong signal (conf 0.8) beats three weak ones (0.4 each = 1.2 but
    # each below conviction threshold). This prevents trend+reversion ties from
    # deadlocking into HOLD and raises trade frequency without lowering the bar.
    buy_w = sum(c for c, _, _, _ in votes["BUY"])
    sell_w = sum(c for c, _, _, _ in votes["SELL"])
    buy_n, sell_n = len(votes["BUY"]), len(votes["SELL"])
    if buy_w == sell_w:
        return None, 0.0, None, None, None, "Tied conviction — no edge"
    side = "BUY" if buy_w > sell_w else "SELL"
    pool = votes[side]
    pool.sort(key=lambda x: x[0], reverse=True)
    # Aggregate confidence = weighted avg, but never below best single conviction
    best_conf = pool[0][0]
    conf = max(best_conf, sum(c for c, _, _, _ in pool) / len(pool))
    sl, tp, src = pool[0][1], pool[0][2], pool[0][3]
    return side, conf, sl, tp, src, f"{side} conv={buy_w:.2f}/{sell_w:.2f} (best={src} conf={conf:.2f})"


def run_cycle() -> int:
    sys.path.insert(0, QNA_DIR)
    # Live trading is NEVER self-selected. This script used to
    # `setdefault("QNA_LIVE_TRADING", "1")`, i.e. "if the operator never said
    # otherwise, assume live" — a maintenance/cycle script quietly electing
    # itself into moving real capital on a machine where the operator had
    # configured nothing. Absence of a choice is now absence of permission.
    # A live cycle requires the operator to ask for it explicitly, and even
    # then live_mode_guard (the repo's fail-closed gate) has the final word
    # before any order is built.
    _live_requested = (
        os.environ.get("QNA_LIVE_TRADING") == "1"
        or os.environ.get("QNA_MT5_LIVE") == "1"
    )
    if not _live_requested:
        log.error(
            "REFUSING TO TRADE: no explicit operator live choice. "
            "Set QNA_LIVE_TRADING=1 (or QNA_MT5_LIVE=1) to run this cycle live. "
            "This script will not enable live trading on its own."
        )
        return 1  # fail-closed: no permission means no cycle, not a paper cycle
    # Demo account: ensure password available for mt5_accounts.yaml ${...}
    if not os.environ.get("MT5_PASSWORD"): log.warning("MT5_PASSWORD not set!")

    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
    from quant_nanggroe.engine.execution.builder import build_execution_manager
    from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    registry = StrategyRegistry

    import MetaTrader5 as mt5  # noqa: F811 — already imported at module top

    t0 = time.time()
    em = build_execution_manager(allow_live=_live_requested)
    brokers = list(em._brokers.keys())
    primary = em._primary_broker
    log.info("ExecutionManager built in %.1fs brokers=%s primary=%s", time.time() - t0, brokers, primary)

    # Force-sync realized PnL from MT5 BEFORE any risk check, so the
    # constitutional veto uses live data — not stale persisted state.
    try:
        em._risk_manager._sync_realized_pnl()
    except Exception as e:
        log.warning("PnL sync failed: %s", e)

    if not (primary and primary.startswith("mt5")):
        log.warning("MT5 not live (paper fallback). Trading PAPER ONLY — no market impact.")
        return 1  # degraded, not crash

    # Constitutional live-mode gate. An operator setting the env var is a
    # REQUEST, not a verification: it says nothing about whether MT5 is even
    # connected, authenticated, or pointed at the sanctioned account. This is
    # the repo's existing fail-closed gate (kill switch not engaged, MT5
    # connected + authenticated, login 372044706, server ValetaxIntl-Live2),
    # used the same way qna.py:508-526 uses it. Unverifiable means blocked.
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch
    from quant_nanggroe.engine.risk.live_mode_guard import get_live_mode_guard

    live_status = get_live_mode_guard(KillSwitch()).verify(force_refresh=True)
    if not live_status.allowed:
        log.error("LIVE MODE BLOCKED: %s — no orders will be built", live_status.reason)
        return 1


    trailing = TrailingStopManager()
    broker = em._brokers[primary]  # MT5ExecutionBroker adapter (owns live MT5 session)

    # The SL write goes through TrailingStopApplier, gated on the kill switch
    # and trading permission. Passing the applier is mandatory: with `None`
    # the script performs NO stop writes at all rather than falling back to a
    # raw order_send, so there is exactly one gated writer to the broker.
    from quant_nanggroe.engine.risk.trading_permission import _default_path
    from quant_nanggroe.engine.risk.trailing_stop_broker import TrailingStopApplier

    trailing_applier = TrailingStopApplier(
        broker,
        kill_switch=getattr(em, "_kill_switch", None),
        # Explicit path, not `load_permission`'s implicit default.
        permission_path=_default_path(),
    )
    n_trail = asyncio.run(manage_trailing(mt5, trailing, trailing_applier, strategy=None))
    if n_trail:
        log.info("Trailing actions: %d", n_trail)

    # read open positions via bare mt5 (read-only, safe) for the guard
    import MetaTrader5 as mt5
    open_positions = mt5.positions_get() or []
    open_symbols = {p.symbol for p in open_positions}
    log.info("Open positions: %d (%s)", len(open_positions), ", ".join(sorted(open_symbols)) or "none")

    executed = 0
    for symbol in SYMBOLS:
        try:
            # GUARD 1: never stack a second position on a symbol that already
            # has one open (prevents opposing BUY/SELL on XAUUSD, etc.)
            if symbol in open_symbols:
                log.info("%s already open — skip (no double-entry)", symbol)
                continue
            # GUARD 2: global exposure cap
            if len(open_symbols) + executed >= MAX_OPEN_POSITIONS:
                log.info("Exposure cap %d reached — skip %s", MAX_OPEN_POSITIONS, symbol)
                continue

            df = build_ohlcv(broker, symbol)
            if df is None:
                log.warning("%s no rates — skip", symbol)
                continue

            side, conf, strat_sl, strat_tp, strat_name, reason = ensemble_signal(registry, df, symbol)
            if side is None:
                log.info("%s %s", symbol, reason)
                continue

            tick = mt5.symbol_info_tick(symbol)
            if not tick:
                continue
            entry = (tick.bid + tick.ask) / 2

            # ATR from the fetched rates
            highs = df["high"].values[-10:]
            lows = df["low"].values[-10:]
            atr = sum(max(h - l, 1e-6) for h, l in zip(highs, lows)) / 10
            if atr <= 0:
                atr = entry * 0.001

            # Prefer strategy-provided SL/TP; fall back to ATR-based
            sl = strat_sl if strat_sl else compute_sl_tp(atr, entry, side.lower())[0]
            tp = strat_tp if strat_tp else compute_sl_tp(atr, entry, side.lower())[1]

            acc = mt5.account_info()
            bal = float(acc.balance) if acc else 1000.0
            # Risk-based lot sizing: risk_amount = balance * RISK_PCT;
            # lot = risk_amount / (stop_loss_distance * contract_size).
            sl_distance = abs(entry - sl) if sl else (atr * SL_ATR_MULT)
            contract_size = 100 if "XAU" in symbol or "GOLD" in symbol else 100000
            risk_amount = bal * RISK_PCT
            if sl_distance > 0:
                lot = risk_amount / (sl_distance * contract_size)
            else:
                lot = 0.01
            # Broker floor + sane cap (never blow the account on one ticket)
            lot = max(0.01, round(lot, 2))
            lot = min(lot, 1.0)

            # Risk gate — constitutional veto (realized PnL fed from broker).
            # A-CALLSITES: winning strategy name feeds perStrategy overrides.
            # `strategy` also rides on the order metadata below, so the SAME
            # attribution reaches the permission gate at order_send. Without it
            # the connector saw None and the denial named no strategy at all.
            verdict = em._risk_manager.check_trade(
                symbol=symbol, direction=side,
                lot_size=lot, entry=entry, stop_loss=sl,
                account_balance=bal, take_profit=tp,
                strategy=strat_name,
            )
            if verdict.get("verdict") != "APPROVED":
                log.warning("RISK VETO %s %s: %s", symbol, side, verdict.get("failed_checkpoints"))
                continue

            order = Order(
                id=f"qna_{symbol}_{int(time.time())}",
                symbol=symbol,
                side=OrderSide.BUY if side == "BUY" else OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=lot,
                price=entry,
                stop_loss=sl,
                take_profit=tp,
                metadata={"strategy": strat_name, "strategy_name": strat_name},
            )
            # ROUTE THROUGH THE EXECUTION MANAGER, NOT THE BROKER DIRECTLY.
            #
            # This used to be `em._brokers[primary].submit_order(order)`: it
            # reached into the manager's private broker dict and called the
            # adapter itself, which SKIPS the entire guard pipeline — the kill
            # switch above all. An engaged kill switch (level 1+) was reported
            # as "kill switch active" in the API while this script's orders
            # sailed straight to the broker. The comment nearby claimed the
            # script "follows the correct pattern" because it called
            # check_trade; check_trade is one gate, not the kill switch.
            #
            # `execute_order` additionally enforces the guard pipeline, the
            # broker-truth one-position-per-symbol mandate, and a fill-status
            # gate that refuses to build a Fill from a non-FILLED order. It
            # returns None for every refusal (kill switch, veto, deny) and a
            # Fill only on a real fill, so the order's economics — symbol,
            # side, lot, SL, TP — are unchanged; only the paths that could
            # reach MT5 without approval are gone.
            fill = asyncio.run(em.execute_order(order))
            if fill is None:
                # The manager refused and recorded why. Never retry here: an
                # ambiguous submission must be settled by broker
                # reconciliation, not by a second live ticket.
                log.warning("%s %s not executed — blocked or unfilled (see execution audit)", side, symbol)
                continue
            log.info("%s %s %.2f lot=%.2f SL=%.5f TP=%.5f -> FILLED @ %.5f | %s",
                     side, symbol, entry, lot, sl, tp, fill.price, reason)
            trailing.add_position(symbol, fill.price or entry)
            executed += 1
        except Exception as e:
            log.error("%s cycle error: %s", symbol, e)

    log.info("Cycle done. executed=%d", executed)
    # Autonomous fund: executed=0 is NORMAL (no edge / positions full / market flat),
    # not a failure. Return 0 on healthy cycle; exceptions propagate as non-zero.
    return 0


if __name__ == "__main__":
    sys.exit(run_cycle())
