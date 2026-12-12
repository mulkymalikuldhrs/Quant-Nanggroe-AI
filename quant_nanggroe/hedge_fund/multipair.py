"""
Multi-Pair Hedge Fund Executor
Scan ALL valid pairs → run Wyckoff + MeanReversion → rank → execute best signal
Logs all activity to data/trades.csv

Packaged version of trading/hedge_fund_multipair.py for QNA integration.
Imports support tools from the local ``tools`` subpackage.
"""
import csv
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent / "tools"
sys.path.insert(0, str(_TOOLS_DIR))

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None  # type: ignore[assignment]
try:
    from mtf_framework import STYLES, load_mtf, mtf_signal, strategy_wrapper
except ImportError:
    STYLES = ()
    load_mtf = None
    mtf_signal = None
    strategy_wrapper = None
try:
    from risk_module import adaptive_risk
except ImportError:
    adaptive_risk = None

from quant_nanggroe.engine.execution.order_gateway import (
    OrderGatewayRefused,
    send_order_request,
)

_HF_DIR = Path(__file__).resolve().parent
_DATA_DIR = _HF_DIR.parent / "data"
os.makedirs(_DATA_DIR, exist_ok=True)
LOG_FILE = _DATA_DIR / 'trades.csv'

log = logging.getLogger('mp_hf')

# Phase 5: best params from 24.5k-bar backtest (verified SR>0.5, DD>-25%)
BEST_STRATEGIES = [
    ("DhaherSystem", {"lookback": 20, "atr_mult": 1.2, "rr_min": 2.5, "min_confluence": 2, "kelly_fraction": 0.25}, "Dhaher v1.1 gate-pass", 1.0),
    ("WyckoffStrategy", {"lookback": 50, "volume_mult": 1.3, "kelly_fraction": 0.25}, "Wyckoff", 1.0),
    ("MeanReversionStrategy", {"k_period": 14, "d_period": 5, "oversold": 25, "overbought": 75, "kelly_fraction": 0.25}, "MeanRev", 0.85),
]

# The KellyCriterion engine was imported and instantiated here but NEVER
# called: `calc_lot` sizes lots from the balance/confidence formula below
# under an explicit user directive, and its own 0.5% risk cap is applied as a
# literal rather than through MAX_RISK_PER_TRADE. So the object, the parameter
# dict, and the import existed only to make the module look like it did Kelly
# sizing. A reader auditing risk would see "Kelly engine" wired up and conclude
# the sizing was derived. It is not.
#
# Wiring Kelly in is a STRATEGY decision and is out of scope: it would change
# every lot size on a money path. Removing the dead wiring makes the real rule
# visible; it does not alter it.


def compute_atr(symbol, period=14, tf=None):
    if tf is None:
        tf = mt5.TIMEFRAME_M15 if mt5 else None
    if not mt5 or tf is None:
        log.warning("MT5 unavailable, cannot compute ATR")
        return 0.0010
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, period + 2)
    if rates is None or len(rates) < period + 1:
        return 0.0010
    trs = []
    for i in range(-period, 0):
        h, l, pc = rates[i][2], rates[i][3], rates[i - 1][4]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return round(sum(trs) / len(trs), 6)


def calc_lot(balance, confidence, kelly_fraction=0.25):
    """Size a lot from balance and signal confidence, per user directive.

    `confidence` interpolates between balance/20000 and balance/10000, and
    `kelly_fraction` scales the result around its 0.25 baseline.

    NOTE ON RISK: this function caps the lot, not the risk. It never multiplies
    by stop distance, so the actual currency at risk per trade scales with the
    ATR of the instrument, not with a fixed fraction of the account. A comment
    here used to assert "Risk per trade capped at MAX_RISK_PER_TRADE (0.5%)"
    and described a `(balance * 0.005) / (sl_pips * pip_value)` computation.
    Neither was ever implemented — no such expression is in this function, and
    `MAX_RISK_PER_TRADE` was imported solely to be named in those comments.

    `execute_best` does call `RiskManager.check_trade` before `order_send`, so a
    risk check does run on this path. It is not this function. Whether the
    sizing rule should be expressed as an explicit risk budget is a strategy
    decision, deliberately not changed here — this only removes the claim that
    a cap this function does not apply is applied.
    """
    lot_min = max(0.01, round(balance / 20000, 2))
    lot_max = max(0.02, round(balance / 10000, 2))
    base_lot = round(lot_min + (lot_max - lot_min) * confidence, 2)
    # Scale by Kelly fraction: 0.25 baseline, higher → larger, lower → smaller
    lot = round(base_lot * (kelly_fraction / 0.25), 2)
    return max(lot_min, min(lot, lot_max))


def log_trade(action, symbol, lot, price, sl, tp, atr, result, pnl=""):
    fieldnames = ["time", "action", "symbol", "volume", "price", "sl", "tp", "atr", "result", "pnl"]
    exists = LOG_FILE.exists() and LOG_FILE.stat().st_size > 0
    with open(LOG_FILE, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if not exists:
            w.writeheader()
        w.writerow({
            "time": datetime.now().isoformat(), "action": action, "symbol": symbol,
            "volume": lot, "price": price, "sl": sl, "tp": tp, "atr": atr,
            "result": result, "pnl": pnl,
        })


def run_signal_on_pair(symbol, strategy_name, strategy_params, bars=300):
    if not load_mtf or not strategy_wrapper or not mtf_signal or not STYLES:
        log.warning("mtf_framework unavailable, cannot generate signal")
        return None
    mtf_data = load_mtf(symbol, bars)
    if not mtf_data:
        return None
    func = strategy_wrapper(strategy_name, **strategy_params)
    best = {"bias": "neutral", "confidence": 0, "style": ""}
    for style_name in STYLES:
        try:
            sig = mtf_signal(mtf_data, style_name, func)
        except Exception:
            continue
        if sig['confidence'] > best['confidence'] and sig['bias'] != 'neutral':
            best = {**sig, "style": style_name}
    return best if best['bias'] != 'neutral' else None


def evaluate_all_pairs(valid_pairs):
    candidates = []
    for pair in valid_pairs:
        symbol = pair['symbol']
        for strat_name, strat_params, strat_label, strat_weight in BEST_STRATEGIES:
            sig = run_signal_on_pair(symbol, strat_name, strat_params)
            if sig is None:
                continue
            combined = round(sig['confidence'] * strat_weight, 3)
            candidates.append({
                "symbol": symbol, "bias": sig['bias'], "confidence": combined,
                "style": sig['style'], "strategy": strat_label,
                "strat_params": dict(strat_params),
                "htf_bias": sig.get('htf_bias', 'neutral'),
                "bid": pair['bid'], "ask": pair['ask'], "spread": pair['spread'],
            })
            log.info(f"  📊 {symbol:8s} {strat_label:12s} {sig['bias']:5s} conf={combined:.2f} style={sig['style']}")
    candidates.sort(key=lambda c: c['confidence'], reverse=True)
    return candidates


def execute_best(candidate, balance):
    symbol = candidate['symbol']
    bias = candidate['bias']
    conf = candidate['confidence']
    if not mt5:
        log.error("MT5 unavailable, cannot execute trade")
        log_trade(f"fail_{bias}", symbol, 0, 0, 0, 0, 0, "mt5_unavailable")
        return False
    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        log.warning(f"  ❌ No tick for {symbol}")
        log_trade(f"fail_{bias}", symbol, 0, 0, 0, 0, 0, "no_tick")
        return False
    # Phase 5: use strategy params for SL/TP (was hardcoded 2.0×ATR / 2.5×RR)
    strat_params = candidate.get('strat_params', {})
    atr_mult = strat_params.get('atr_mult', 2.0)
    rr_min = strat_params.get('rr_min', 2.5)
    kelly_fraction = strat_params.get('kelly_fraction', 0.25)
    lot = calc_lot(balance, conf, kelly_fraction)
    atr_val = compute_atr(symbol)
    sl_dist = round(max(atr_val * atr_mult, 0.0010), 5)
    tp_multiplier = rr_min
    if bias == "buy":
        price = tick.ask
        sl = round(price - sl_dist, 5)
        tp = round(price + sl_dist * tp_multiplier, 5)
        order_type = mt5.ORDER_TYPE_BUY
    else:
        price = tick.bid
        sl = round(price + sl_dist, 5)
        tp = round(price - sl_dist * tp_multiplier, 5)
        order_type = mt5.ORDER_TYPE_SELL
    req = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": lot,
        "type": order_type, "price": price, "sl": sl, "tp": tp,
        "deviation": 10, "magic": 20260719,
        "comment": f"MP {candidate['strategy']} {candidate['style']} {bias}",
        "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC,
    }
    # Fail-closed guard: block execution when the cross-process kill switch is active.
    try:
        from quant_nanggroe.engine.risk.kill_switch import (
            KillSwitch,
            configure_kill_switch_file,
        )

        # A private KillSwitch() reads NO state file, so with a live halt on
        # disk this guard reported can_trade()==True and the order proceeded.
        # Converge on the shared cross-process truth before asking.
        configure_kill_switch_file()
        if not KillSwitch().can_trade():
            log.warning(f"  ❌ KillSwitch ACTIVE — order blocked for {symbol}")
            log_trade(f"fail_{bias}", symbol, 0, 0, 0, 0, 0, "kill_switch_active")
            return False
    except Exception as ks_exc:
        log.warning(f"  ⚠ KillSwitch check failed ({ks_exc}) — failing closed, order blocked")
        return False
    # Fail-closed: RiskManager.check_trade before order_send (money path).
    # The send itself is routed through the sanctioned gateway, which applies
    # the same RiskManager size/exposure checkpoint (plus the kill switch and
    # edge gate) immediately before the terminal call.
    # Fail-closed edge gate: no validated OOS evidence => no new position.
    try:
        from quant_nanggroe.engine.risk.trading_permission import (
            enforce_trading_permission,
        )
        enforce_trading_permission(
            candidate.get("strategy"),
            symbol=symbol,
        )
    except Exception as tp_exc:
        log.warning(f"  ⚠ Trading permission denied ({tp_exc}) — failing closed, order blocked")
        log_trade(f"fail_{bias}", symbol, 0, 0, 0, 0, 0, "no_validated_edge")
        return False
    try:
        _acct = mt5.account_info()
        res = send_order_request(
            mt5, req,
            strategy=candidate.get("strategy"),
            symbol=symbol,
            entry=price, stop_loss=sl, take_profit=tp, account_balance=balance,
            account_login=int(getattr(_acct, "login", 0) or 0),
        )
    except OrderGatewayRefused as gw_exc:
        log.warning(f"  ⚠ Order gateway refused {symbol}: {gw_exc}")
        log_trade(f"fail_{bias}", symbol, 0, 0, 0, 0, 0, "gateway_refused")
        return False
    if res and res.retcode == 10009:
        log.info(f"  ✅ {bias.upper()} {lot} {symbol} @ {price:.5f} SL={sl} TP={tp}")
        # Journal the open fill (best-effort; never blocks execution).
        try:
            from quant_nanggroe.engine.journal_sync import record_open
            record_open(
                symbol=symbol,
                strategy=candidate.get("strategy", "multipair"),
                side=bias,
                entry=price,
                sl=sl,
                tp=tp,
                ticket=getattr(res, "order", 0) or 0,
                magic=20260718,
                source="live",
                quantity=lot,
                account_login=int(getattr(_acct, "login", 0) or 0),
            )
        except Exception as _jrnl_exc:
            log.warning(f"Journal record_open failed (non-blocking): {_jrnl_exc}")
        log_trade(f"open_{bias}", symbol, lot, price, sl, tp, atr_val, f"executed (order={res.order})", pnl="")
        return True
    else:
        ret = res.retcode if res else "NONE"
        msg = res.comment if res else ""
        log.warning(f"  ❌ Order fail: code={ret} {msg}")
        log_trade(f"fail_{bias}", symbol, lot, price, sl, tp, atr_val, f"code={ret}")
        return False


def run_multipair_cycle():
    log.info("══════════════════════════════════════════")
    log.info("  Multi-Pair Hedge Fund Executor")
    log.info("══════════════════════════════════════════")
    if not mt5 or not mt5.initialize():
        log.error("MT5 unavailable")
        return
    acc = mt5.account_info()
    balance = acc.balance if acc else 1000
    log.info(f"💰 ${balance:.2f}  |  Account #{acc.login if acc else '?'}")
    try:
        from multi_pair_scanner import scan_all_pairs
        valid_pairs, skipped_pairs = scan_all_pairs()
    except Exception as e:
        log.error(f"Pair scan failed: {e}")
        valid_pairs, skipped_pairs = [], []
    if not valid_pairs:
        log.warning("No valid pairs after spread filter")
        mt5.shutdown()
        return
    log.info(f"  Valid: {len(valid_pairs)} pair(s)  Skipped: {len(skipped_pairs)}")
    # One-position-per-symbol mandate (non-negotiable rule #5): only skip the
    # candidate's own symbol, not every other pair. Opposite-side reduces are
    # allowed (handled by the broker/manager on the daemon path).
    positions = mt5.positions_get() or []
    open_symbols = {str(p.symbol).upper().split(".")[0] for p in positions}
    if open_symbols:
        for p in positions:
            log.info(f"📌 OPEN: {p.symbol} {p.type_name} Vol={p.volume} PnL=${p.profit:.2f}")
        valid_pairs = [s for s in valid_pairs if s.upper().split(".")[0] not in open_symbols]
        if not valid_pairs:
            log.info("  All valid pairs already have an open position — skipping new entries")
            mt5.shutdown()
            return
        log.info(f"  {len(valid_pairs)} pair(s) still eligible after open-position filter")
    log.info(f"\n── Evaluating {len(BEST_STRATEGIES)} strategies × {len(valid_pairs)} pairs ──")
    candidates = evaluate_all_pairs(valid_pairs)
    if not candidates:
        log.info("⏸ No signal on any pair")
        mt5.shutdown()
        return
    best = candidates[0]
    log.info(f"\n🏆 TOP SIGNAL: {best['symbol']:8s} {best['bias'].upper():5s}  conf={best['confidence']:.2f}  strategy={best['strategy']}  style={best['style']}")
    log.info(f"   Spread={best['spread']}p  HTF={best['htf_bias']}")
    if adaptive_risk is None:
        log.warning("adaptive_risk unavailable, using default risk")
        risk = {"risk_per_trade_pct": 0.15, "max_lot": min(balance / 10000, 0.02)}
    else:
        risk = adaptive_risk(balance, 0.0015, 63, best.get('htf_bias', 'neutral'))
    log.info(f"   Risk: {risk['risk_per_trade_pct']}% per trade | Max lot {risk['max_lot']}")
    success = execute_best(best, balance)
    if success:
        log.info(f"🎯 Trade placed: {best['symbol']} {best['bias'].upper()} @ conf={best['confidence']:.2f}")
    else:
        log.warning("⚠️  Trade failed for top candidate")
    log.info(f"\n── Full ranking ({len(candidates)} candidate(s)) ──")
    for i, c in enumerate(candidates, 1):
        log.info(f"  #{i} {c['symbol']:8s} {c['bias']:5s}  conf={c['confidence']:.2f}  {c['strategy']:12s}  {c['style']}")
    mt5.shutdown()
    log.info("═══ Done ═══")

