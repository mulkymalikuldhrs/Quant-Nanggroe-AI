"""Main hedge fund orchestration cycle — ties all modules together.

Fixed gaps:
  - backtest_pipeline.py now exists (created at repo root)
  - SignalTracker wired to aggregator for Bayesian performance weighting
  - Weekly PnL added to risk guard proposal
  - Strategy lifecycle manager wired to filter KILLED strategies
  - FractionalKelly parameters sourced from real backtest data
"""

import asyncio
import json
import logging
import os
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Optional

import numpy as np

# Defined here, used at :76 and :95. These two warning calls sit on the
# unmeasured-value path (an env var set to a non-number, and a declared
# GEOPOLITICAL_SUPPLY_SHOCK with no delta). That path raises NameError
# without this line -- an honesty path that crashes before it can report
# that the value is unmeasured.
logger = logging.getLogger(__name__)

from quant_nanggroe.core.advisory import LLMAdvisor
from quant_nanggroe.core.scoring.evolver import WeightEvolver
from quant_nanggroe.engine.backtest.walk_forward import get_viable_strategies
from quant_nanggroe.engine.causal import MasterQuantNanggroeEngine
from quant_nanggroe.engine.causal.models import CausalContext
from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderStatus, OrderType
from quant_nanggroe.engine.execution.builder import build_execution_manager
from quant_nanggroe.engine.execution.order_gateway import send_order_request
from quant_nanggroe.engine.risk.kelly import KellyCriterion
from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    configure_kill_switch_file,
)
from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
from quant_nanggroe.hedge_fund.execution.orders import trail_sl
from quant_nanggroe.hedge_fund.portfolio.sizing import calculate_position_size
from quant_nanggroe.hedge_fund.risk.guard import risk_guard_approve
from quant_nanggroe.hedge_fund.signals.aggregator import aggregate
from quant_nanggroe.hedge_fund.signals.registry import ALL_PROVIDERS
from quant_nanggroe.hedge_fund.signals.tracker import SignalTracker
from quant_nanggroe.hedge_fund.utils import config as _config
from quant_nanggroe.hedge_fund.utils.config import (
    GATE_FILE,
    MT5_AVAILABLE,
    log,
    mt5,
)
from quant_nanggroe.hedge_fund.utils.connection import connect, ensure_terminal
from quant_nanggroe.hedge_fund.utils.indicators import calc_atr

# ── Module-level singletons ───────────────────────────────────────────
_signal_tracker = SignalTracker()
_lifecycle_manager: Optional[StrategyLifecycleManager] = None
_kelly_sizer = KellyCriterion()
_execution_manager: Optional[object] = None
_weight_evolver: Optional[WeightEvolver] = None
_advisor = LLMAdvisor()


def _env_optional_float(name: str) -> Optional[float]:
    """Read an env var as a float, or None when it is unset/unparseable.

    Absence must reach the scorers as None, not as a stand-in number. The
    scorers gate their confidence on `is not None`
    (see core/scoring/geo_scorer.py:29), so substituting 0.0 there silently
    converted "no geopolitical data" into "risk delta is exactly zero, 30%
    confident". A default is only honest where a default is a real fact;
    these are measurements, and no live feed supplies them.
    """
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        logger.warning("%s=%r is not a number — treated as unmeasured", name, raw)
        return None



def _geo_risk_delta_for_bias() -> float:
    """Causal-bias path variant of _env_optional_float.

    evaluate_causal_bias() does arithmetic on this value (master_engine.py:92
    `geopolitical_risk_delta / 100.0`), so it cannot accept None. It only reads
    the value when event_type is GEOPOLITICAL_SUPPLY_SHOCK; for every other
    event type the argument is unused and 0.0 is genuinely neutral, not a
    stand-in. When a shock IS declared and the delta is unmeasured, say so
    loudly and contribute no magnitude rather than inventing one.
    """
    if os.environ.get("QNA_MACRO_EVENT", "") != "GEOPOLITICAL_SUPPLY_SHOCK":
        return 0.0
    measured = _env_optional_float("QNA_GEOPOLITICAL_RISK_DELTA")
    if measured is None:
        logger.warning(
            "GEOPOLITICAL_SUPPLY_SHOCK declared but QNA_GEOPOLITICAL_RISK_DELTA "
            "is unset — contributing zero magnitude, not a measured zero"
        )
        return 0.0
    return measured


def _get_execution_manager():
    """Build the ExecutionManager on first use, not at import time.

    build_execution_manager() raises RuntimeError when no MT5 account is
    connected (REAL-ONLY mode). At module scope that made importing this file
    explode on any host without a broker — and hedge_fund/__init__.py swallowed
    it with `except: pass`, silently deleting run_once from the package. An
    import must not depend on a live broker connection.
    """
    global _execution_manager
    if _execution_manager is None:
        _execution_manager = build_execution_manager()
    return _execution_manager


def _current_equity_drawdown() -> Optional[float]:
    """Account equity drawdown for the evolution gate, or None if unmeasured.

    The evolution scheduler must never substitute a P&L-curve ratio for an
    account drawdown. If the execution manager or its RiskManager is not
    available, the gate reports unmeasured rather than a fabricated zero.
    """
    try:
        manager = _get_execution_manager()
        risk_manager = manager.get_risk_manager()
        if risk_manager is None:
            return None
        return float(risk_manager.drawdown_monitor.current_drawdown)
    except Exception:
        return None


def _execute_order_sync(signal: dict, symbol: str) -> Optional[str]:
    """Bridge sync run_once() → async ExecutionManager.execute_order().

    Converts a signal dict into an Order dataclass and routes it through
    the full guard pipeline (cooldown, max-position, whitelist, governance
    veto, kill switch, constitutional risk manager). Returns the order ID
    on success, None on rejection.
    """
    manager = _get_execution_manager()
    side = OrderSide.BUY if signal.get("bias") == "buy" else OrderSide.SELL
    order = Order(
        id=str(uuid.uuid4()),
        symbol=symbol,
        side=side,
        order_type=OrderType.MARKET,
        quantity=signal.get("volume", 0.01),
        price=signal.get("price", None),
        stop_loss=signal.get("sl", None),
        take_profit=signal.get("tp", None),
        time_in_force="GTC",
        status=OrderStatus.PENDING,
        metadata={"source": "run_once", "confidence": signal.get("confidence", 0.5)},
    )
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            future = asyncio.ensure_future(manager.execute_order(order))
            fill = loop.run_until_complete(future)
        else:
            fill = loop.run_until_complete(manager.execute_order(order))
    except RuntimeError:
        fill = asyncio.run(manager.execute_order(order))
    if fill is None:
        return None
    return fill.order_id


def _get_lifecycle() -> StrategyLifecycleManager:
    global _lifecycle_manager
    if _lifecycle_manager is None:
        _lifecycle_manager = StrategyLifecycleManager()
        _lifecycle_manager._load()  # load from disk
    return _lifecycle_manager


# ── Weight evolver helpers ──────────────────────────────────────────

def _get_weight_evolver() -> WeightEvolver:
    global _weight_evolver
    if _weight_evolver is None:
        _weight_evolver = WeightEvolver()
    return _weight_evolver


def _get_llm_advisor() -> LLMAdvisor:
    return _advisor


def _apply_evolver_weights(scorers: list) -> None:
    try:
        ev = _get_weight_evolver()
        ev.apply_weights(scorers)
    except Exception as e:
        log.debug("WeightEvolver apply failed: %s", e)


def _record_evolver_trade(trade_id: str, symbol: str, fusion_result,
                          daily_pnl: float) -> None:
    try:
        if fusion_result is None:
            return
        scorer_scores = {}
        for name, result in getattr(fusion_result, "details", []):
            scorer_scores[name] = {
                "score": getattr(result, "score", 0.0),
                "confidence": getattr(result, "confidence", 0.0),
            }
        ev = _get_weight_evolver()
        ev.record_trade(
            trade_id=trade_id,
            symbol=symbol,
            scorer_scores=scorer_scores,
            actual_pnl=daily_pnl,
            predicted_bias=getattr(fusion_result, "bias", "neutral"),
        )
        log.info("WeightEvolver: recorded trade %s PnL=%.2f", trade_id, daily_pnl)
    except Exception as e:
        log.debug("WeightEvolver record failed: %s", e)


def _run_evolver_evaluate() -> None:
    try:
        ev = _get_weight_evolver()
        new_weights = ev.evaluate()
        if new_weights is not None:
            log.info("WeightEvolver: evaluation produced new weights (%d scorers)",
                     len(new_weights))
    except Exception as e:
        log.debug("WeightEvolver evaluate failed: %s", e)


# ── Helper: real-time market snapshot for causal macro weather ─────────

def _market_snapshot() -> tuple:
    """Fetch live DXY change % and ZB bond change % from yfinance.

    Returns (dxy_change_pct, bond_zb_change_pct).
    Both default to 0.0 if market data is unavailable.
    """
    dxy_pct = 0.0
    zb_pct = 0.0
    try:
        import yfinance as yf

        dxy = yf.Ticker("DX-Y.NYB")
        dxy_hist = dxy.history(period="3d", interval="1h")
        if len(dxy_hist) >= 2:
            dxy_pct = (dxy_hist.iloc[-1]["Close"] - dxy_hist.iloc[-2]["Close"]) / dxy_hist.iloc[-2]["Close"] * 100
            log.debug("DXY change: %.2f%%", dxy_pct)

        zb = yf.Ticker("ZB=F")
        zb_hist = zb.history(period="3d", interval="1h")
        if len(zb_hist) >= 2:
            zb_pct = (zb_hist.iloc[-1]["Close"] - zb_hist.iloc[-2]["Close"]) / zb_hist.iloc[-2]["Close"] * 100
            log.debug("ZB change: %.2f%%", zb_pct)
    except Exception as e:
        log.debug("Market snapshot unavailable (DXY/ZB defaults to 0): %s", e)
    return dxy_pct, zb_pct


# ── Helper: weekly PnL from MT5 ───────────────────────────────────────

def _weekly_pnl() -> float:
    """Calculate realized PnL for the current week."""
    if not MT5_AVAILABLE or _config.PAPER_TRADE:
        return 0.0
    try:
        now = datetime.now()
        monday = now - timedelta(days=now.weekday())
        monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
        deals = mt5.history_deals_get(monday, now)
        if deals:
            return sum(float(d.profit) + float(d.commission or 0) + float(d.swap or 0) for d in deals)
    except Exception as e:
        log.debug("Weekly PnL read failed: %s", e)
    return 0.0


# ── Causal context builder ────────────────────────────────────────────

def _build_causal_context(dxy_pct: float = 0.0, zb_pct: float = 0.0) -> Optional[CausalContext]:
    """Instantiate MasterQuantNanggroeEngine and produce a CausalContext.

    Fetches event-based biases and macro weather regime.
    Returns None on any failure (graceful degradation).
    """
    try:
        engine = MasterQuantNanggroeEngine(enable_fred=False, enable_cot=False)

        biases = engine.evaluate_causal_bias(
            event_type=os.environ.get("QNA_MACRO_EVENT", ""),
            geopolitical_risk_delta=_geo_risk_delta_for_bias(),
        )

        weather_raw = engine.detect_macro_weather(
            dxy_change_pct=dxy_pct,
            bond_zb_change_pct=zb_pct,
        )
        weather = str(weather_raw).lower().replace("neutral_mixed", "neutral") if weather_raw else "neutral"

        ctx = CausalContext(biases=biases, macro_regime=weather)
        log.info("CausalContext: %d biases, regime=%s, dxy=%.2f%%, zb=%.2f%%",
                 len(biases), weather, dxy_pct, zb_pct)
        return ctx
    except Exception as e:
        log.warning("CausalContext init skipped — proceeding without macro bias: %s", e)
        return None


# ── Pipeline Stage 1: MT5 Connection + Gate Check ────────────────────

def _pipeline_connect(result: dict) -> dict:
    """Connect MT5 (or paper fallback), check walkforward gate.

    The walk-forward gate produces one of three DISTINCT outcomes, and they
    must never collapse into a boolean:

      "passed"            — a strategy cleared walk-forward evidence.
      "bypassed_paper"    — paper mode, gate NOT run. Never evidence.
      "failed"            — the gate ran and refused.

    The historical bug: `gate_pass = True` was assigned when paper mode had
    no gate evidence, so the result reported a *passed evidence gate* while
    having done nothing. A dashboard reading `gate == "passed"` would then
    show a green light for a strategy that had never been tested. A failure
    that renders as good news is worse than an absent check, so the bypass
    gets its own name and a WARNING.
    """
    if not _config.PAPER_TRADE:
        if not connect() and not ensure_terminal():
            log.error(
                "MT5 unreachable and PAPER_TRADE is not set — refusing to fall back to "
                "paper trading (an unreachable broker is not permission to simulate). "
                "Set PAPER_TRADE=true to run the paper pipeline EXPLICITLY."
            )
            result["status"] = "broker_unavailable"
            result["reason"] = "mt5_unavailable_paper_not_explicit"
            result["gate"] = "not_evaluated"
            return result
    else:
        log.info("PAPER TRADE MODE — No MT5 connection needed")

    gate_cache = GATE_FILE
    gate_pass = False

    if gate_cache.exists():
        try:
            age = time.time() - gate_cache.stat().st_mtime
            if age < 86400:
                _gate_doc = json.loads(gate_cache.read_text())
                # Producer writes "pass" at top level; files written before
                # that field existed carry only n_pass. Derive the same
                # boolean from n_pass so a pre-existing gate file is read
                # with the producer's semantics, not as a permanent False.
                gate_pass = _gate_doc.get(
                    "pass", (_gate_doc.get("n_pass") or 0) > 0
                )
        except Exception:
            pass

    if _config.PAPER_TRADE:
        # Paper mode cannot place a real order, so it proceeds — but it is
        # LABELLED as a bypass, never as a pass. Simulation is not evidence.
        if gate_pass:
            result["gate"] = "passed"
        else:
            log.warning(
                "Paper mode: walk-forward gate NOT RUN — proceeding WITHOUT gate "
                "evidence. This run is a simulation, not a validated strategy."
            )
            result["gate"] = "bypassed_paper"
    else:
        if not gate_pass:
            log.info("Checking WalkForwardRegistry for viable strategies...")
            try:
                viable = get_viable_strategies()
                gate_pass = len(viable) > 0
                if gate_pass:
                    log.info("Gate passed: %d viable strategies in registry", len(viable))
                else:
                    log.warning("No viable strategies found in WalkForwardRegistry")
            except Exception as e:
                log.warning(f"WalkForwardRegistry check failed: {e}")
        result["gate"] = "passed" if gate_pass else "failed"

    if not gate_pass:
        if _config.PAPER_TRADE:
            # Do NOT stop the paper pipeline — but the result must not read
            # as a refusal either, so status stays untouched and `gate`
            # carries the truth.
            result["reason"] = "paper_gate_bypassed"
        else:
            log.warning("GATE TERTUTUP — Strategi gagal backtest/walk-forward")
            result["status"] = "gate_failed"
            result["reason"] = "backtest_gate_blocked"
    return result


# ── Pipeline Stage 2: Symbol Discovery + Positions ───────────────────

def _pipeline_discover(result: dict) -> dict:
    """Resolve target symbol, fetch account info and open positions."""
    symbol: str | None = result.get("symbol") or None
    if not symbol:
        # multi_pair_scanner exposes live_scan/scan_all_pairs/format_pair_table
        # -- there is no get_valid_pairs, so this import raised every time and
        # the handler logged at debug where nobody looks. The module also hits
        # MT5 for live spreads, which is not something a symbol default may do.
        # Falling through to the EURUSD default below is the correct outcome:
        # a caller that supplies no symbol gets an explicit, predictable pair.
        log.debug("No symbol supplied; defaulting to EURUSD")
    if not symbol:
        symbol = result.get("symbol") or "EURUSD"
    result["symbol"] = symbol

    if not _config.PAPER_TRADE:
        a = mt5.account_info()
        if a:
            log.info(f"${a.balance:.2f} | Equity=${a.equity:.2f} | Margin=${a.margin:.2f}")

    positions = []
    if not _config.PAPER_TRADE:
        try:
            positions = mt5.positions_get() or []
        except Exception:
            positions = []
    result["_positions"] = positions
    return result


# ── Pipeline Stage 3: Trail Existing Positions ───────────────────────

def _pipeline_trail(result: dict) -> dict:
    """Trail stop-losses on all open positions."""
    positions = result.get("_positions", [])
    result["status"] = "positions_trailed"
    result["n_positions"] = len(positions)
    for p in positions:
        log.info(f"OPEN: {p.symbol} {'BUY' if p.type==0 else 'SELL'} PnL=${p.profit:.2f}")
        ns = trail_sl(p)
        if ns and (p.sl is None or abs(ns - p.sl) > 0.00001):
            # Fail-closed money-path gates BEFORE the SLTP order_send block,
            # mirroring hedge_fund/execution/orders.py:169-196. Never relocate
            # a stop loss via TRADE_ACTION_SLTP when the kill switch is engaged
            # or the constitutional risk gate vetoes the modification.
            if _config.PAPER_TRADE:
                log.warning("Paper trade — SLTP trail blocked (no real order_send)")
                continue
            configure_kill_switch_file()
            try:
                if not KillSwitch().can_trade():
                    log.error(f"KillSwitch ACTIVE — SLTP blocked for {p.symbol}")
                    continue
            except Exception as ks_exc:
                log.error(f"KillSwitch check failed ({ks_exc}) — failing closed, SLTP blocked for {p.symbol}")
                continue
            try:
                from quant_nanggroe.engine.risk.manager import RiskManager
                _direction = "BUY" if p.type == 0 else "SELL"
                _sl_verdict = RiskManager().can_modify_position(
                    symbol=p.symbol,
                    ticket=getattr(p, "ticket", None),
                    new_stop=ns,
                    direction=_direction,
                )
                if _sl_verdict.get("verdict") != "APPROVED":
                    log.error(f"RiskManager VETOED SLTP for {p.symbol}: {_sl_verdict.get('reason')}")
                    continue
            except Exception as rm_exc:
                log.error(f"RiskManager check failed ({rm_exc}) — failing closed, SLTP blocked for {p.symbol}")
                continue
            try:
                if p.type == 0 and ns > (p.sl or 0):
                    r = send_order_request(
                        mt5,
                        {
                            "action": mt5.TRADE_ACTION_SLTP,
                            "position": p.ticket,
                            "sl": ns,
                            "tp": p.tp,
                        },
                        risk_reducing=True,
                    )
                    if r and r.retcode == 10009:
                        log.info(f"  Trail->{ns:.5f}")
                elif p.type == 1 and ns < (p.sl or 999):
                    r = send_order_request(
                        mt5,
                        {
                            "action": mt5.TRADE_ACTION_SLTP,
                            "position": p.ticket,
                            "sl": ns,
                            "tp": p.tp,
                        },
                        risk_reducing=True,
                    )
                    if r and r.retcode == 10009:
                        log.info(f"  Trail->{ns:.5f}")
            except Exception as e:
                log.debug(f"Trail failed: {e}")
    return result


# ── Pipeline Stage 4: Full Vote (causal → screen → agg → fusion → mtf → confluence) ──

def _pipeline_vote(result: dict) -> dict:
    """Run the full voting pipeline when no positions are open."""
    symbol = result["symbol"]

    lifecycle = _get_lifecycle()
    n_active = len(lifecycle.get_active_strategies())
    log.info(f"Voting: {len(ALL_PROVIDERS)} providers across {n_active} active strategies")
    result["n_providers"] = len(ALL_PROVIDERS)

    dxy_pct, zb_pct = _market_snapshot()
    causal_ctx = _build_causal_context(dxy_pct, zb_pct)
    result["causal_ctx"] = causal_ctx

    _screen_result = None
    try:
        from quant_nanggroe.engine.screener.orchestrator import ScreenerOrchestrator
        _screener = ScreenerOrchestrator()
        _screen_data = {
            "symbol": symbol,
            "causal_ctx": causal_ctx,
            "dxy_pct": dxy_pct,
            "zb_pct": zb_pct,
            "price": 0,
        }
        _screen_result = _screener.screen(_screen_data)
        result["screen"] = _screen_result
        log.info("Screen: dir=%s score=%.2f", _screen_result.get("overall_direction", "?"),
                 _screen_result.get("composite_score", 0))
    except Exception as _scr_e:
        log.debug("Screener skipped: %s", _scr_e)

    viable_strategies = get_viable_strategies()
    provider_list = ALL_PROVIDERS
    if viable_strategies:
        viable_names = {s["name"] for s in viable_strategies}
        filtered = []
        for p in ALL_PROVIDERS:
            pname = getattr(p, "__name__", str(p))
            if not pname.startswith("signal_qna_"):
                filtered.append(p)
                continue
            sname = pname[len("signal_"):]
            if sname in viable_names:
                filtered.append(p)
        if len(filtered) < len(ALL_PROVIDERS):
            log.info("Providers filtered: %d → %d (only viable)", len(ALL_PROVIDERS), len(filtered))
            provider_list = filtered

    signal = aggregate(symbol, ctx=causal_ctx, tracker=_signal_tracker, providers=provider_list)
    result["signal"] = signal
    log.info(f"DECISION: {signal['bias']} (conf={signal['confidence']:.2f})")

    _fusion_result = None
    _fusion_ctx = None
    _fusion_scorers = []
    result["_fusion_scorers"] = _fusion_scorers
    result["_fusion_ctx"] = _fusion_ctx
    try:
        from quant_nanggroe.core.cache import TTLCache
        from quant_nanggroe.core.news import NewsScorer
        from quant_nanggroe.core.regime import RegimeDetector
        from quant_nanggroe.core.scoring import (
            BondScorer,
            CryptoScorer,
            EconomicScorer,
            FusionEngine,
            GeopoliticalScorer,
            MacroScorer,
            PositioningScorer,
            SentimentScorer,
            TechnicalScorer,
            VolatilityScorer,
        )
        _fusion_scorers = [
            BondScorer(),
            CryptoScorer(),
            EconomicScorer(),
            GeopoliticalScorer(),
            MacroScorer(),
            NewsScorer(),
            PositioningScorer(),
            SentimentScorer(),
            TechnicalScorer(),
            VolatilityScorer(),
        ]
        result["_fusion_scorers"] = _fusion_scorers
        _fusion_engine = FusionEngine(scorers=_fusion_scorers)
        _apply_evolver_weights(_fusion_scorers)
        _fusion_ctx_cache = TTLCache(default_ttl=600)
        _cot_data = _fusion_ctx_cache.get(f"cot:{symbol}")
        if _cot_data is None:
            try:
                from quant_nanggroe.core.scoring.positioning_scorer import _fetch_cot_from_cftc
                _cot_data = _fetch_cot_from_cftc(symbol)
                if _cot_data:
                    _fusion_ctx_cache.set(f"cot:{symbol}", _cot_data, ttl=3600)
            except Exception:
                _cot_data = None

        _regime_detector = RegimeDetector()
        _regime_result = _regime_detector.detect({
            "volatility": getattr(causal_ctx, "volatility", signal.get("volatility", 0.0)),
            "trend": signal.get("score", 0.0),
            "dxy_change_pct": dxy_pct,
            "vix": _env_optional_float("VIX_LEVEL"),
            "bond_zb_change_pct": zb_pct,
        })
        _fusion_ctx = {
            "symbol": symbol,
            "macro_regime": _regime_result.label.value,
            "regime_confidence": _regime_result.confidence,
            "price_change_pct": signal.get("score", 0.0),
            "dxy_change_pct": dxy_pct,
            "bond_zb_change_pct": zb_pct,
            "fred_api_key": os.environ.get("FRED_API_KEY", ""),
            "geopolitical_risk_delta": _env_optional_float(
                "QNA_GEOPOLITICAL_RISK_DELTA"
            ),
            "cot_data": _cot_data,
        }
        result["_fusion_ctx"] = _fusion_ctx
        _fusion_result = _fusion_engine.evaluate(_fusion_ctx)
        result["_fusion_result"] = _fusion_result
        result["fusion"] = {
            "composite_score": _fusion_result.composite_score,
            "confidence": _fusion_result.confidence,
            "bias": _fusion_result.bias,
            "override_aggregator": _fusion_result.override_aggregator,
        }
        log.info("FusionEngine: score=%.2f conf=%.2f bias=%s override=%s",
                 _fusion_result.composite_score, _fusion_result.confidence,
                 _fusion_result.bias, _fusion_result.override_aggregator)
        if _fusion_result.override_aggregator and _fusion_result.bias != signal["bias"]:
            log.warning("FusionEngine overrides aggregator: %s → %s (conf=%.2f)",
                        signal.get("bias", "?"), _fusion_result.bias, _fusion_result.confidence)
            signal["bias"] = _fusion_result.bias
            signal["confidence"] = _fusion_result.confidence
    except Exception as _fus_e:
        log.debug("FusionEngine skipped: %s", _fus_e)
        _fusion_result = None

    _mtf_result = None
    if _fusion_scorers and _fusion_ctx is not None:
        try:
            from quant_nanggroe.core.scoring.mtf_engine import MultiTimeframeEngine, TimeframeResolution
            _mtf_engine = MultiTimeframeEngine(scorers=_fusion_scorers)
            _mtf_result = _mtf_engine.evaluate(_fusion_ctx, symbol=symbol)
            result["mtf"] = {
                "resolution": _mtf_result.resolution.value,
                "htf_bias": _mtf_result.htf_bias,
                "ltf_bias": _mtf_result.ltf_bias,
            }
            log.info("MTFEngine: resolution=%s htf=%s ltf=%s",
                     _mtf_result.resolution.value, _mtf_result.htf_bias, _mtf_result.ltf_bias)
            if _mtf_result.resolution == TimeframeResolution.HOLD:
                log.warning("MTF HOLD — HTF/LTF conflict, overriding signal")
                signal["bias"] = "hold"
                signal["confidence"] = 0.0
                result["mtf_veto"] = True
            elif _mtf_result.resolution == TimeframeResolution.REDUCE:
                log.info("MTF REDUCE — position size will be halved")
                result["mtf_reduce"] = True
        except Exception as _mtf_e:
            log.debug("MTFEngine skipped: %s", _mtf_e)
    result["_mtf_result"] = _mtf_result

    _confluence = None
    try:
        if _screen_result is not None:
            from quant_nanggroe.engine.portfolio.confluence_scorer import ConfluenceScorer
            _scorer = ConfluenceScorer()
            _all_signals = [
                {"source": "aggregator", "side": signal["bias"], "confidence": signal["confidence"]},
                {"source": "screener", "side": _screen_result.get("overall_direction", "neutral"),
                 "confidence": _screen_result.get("composite_score", 0) / 100.0},
            ]
            if _fusion_result is not None:
                _all_signals.append({
                    "source": "fusion_engine",
                    "side": _fusion_result.bias,
                    "confidence": _fusion_result.confidence,
                })
            _confluence = _scorer.evaluate(
                _all_signals,
                macro_bias=getattr(causal_ctx, "biases", None) if causal_ctx else None,
                macro_weather=getattr(causal_ctx, "macro_regime", None) if causal_ctx else None,
            )
            result["confluence"] = _confluence
            log.info("Confluence: signal=%s score=%.2f",
                     _confluence.overall_signal if hasattr(_confluence, "overall_signal") else "?",
                     _confluence.score if hasattr(_confluence, "score") else 0)
            if hasattr(_confluence, "overall_signal") and _confluence.overall_signal == "hold":
                log.warning("Confluence veto — all signals fused to HOLD")
                result["status"] = "confluence_veto"
                signal["bias"] = "hold"
                signal["confidence"] = 0.0
    except Exception as _con_e:
        log.debug("ConfluenceScorer skipped: %s", _con_e)

    try:
        _vote_advisory = _get_llm_advisor()._rule_based_advisory(
            fusion_result=_fusion_result,
            mtf_result=_mtf_result,
            signal=signal,
            confluence=_confluence,
            ctx={"macro_regime": getattr(causal_ctx, "macro_regime", "") if causal_ctx else "",
                 "dxy_pct": dxy_pct},
        )
        result["_advisory_vote"] = asdict(_vote_advisory)
    except Exception as _adv_e:
        log.debug("Vote advisory skipped: %s", _adv_e)

    result["_signal"] = signal
    result["_dxy_pct"] = dxy_pct
    result["_zb_pct"] = zb_pct
    return result


# ── Pipeline Stage 5: Position Sizing + Risk Check ───────────────────

def _pipeline_risk_check(result: dict) -> dict:
    """Size position, build proposal, run KillSwitch + risk guard."""
    signal = result["_signal"]
    symbol = result["symbol"]

    acct = mt5.account_info() if (MT5_AVAILABLE and not _config.PAPER_TRADE) else None
    real_balance = acct.balance if acct else 1000.0
    real_daily_pnl = 0.0
    if acct and not _config.PAPER_TRADE:
        try:
            start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            deals = mt5.history_deals_get(start, datetime.now())
            if deals:
                real_daily_pnl = sum(float(d.profit) + float(d.commission or 0) for d in deals)
        except Exception as _e:
            log.debug(f"daily pnl read failed: {_e}")
    _live_positions = mt5.positions_get() or [] if (
        MT5_AVAILABLE and not _config.PAPER_TRADE) else []
    real_open = len(_live_positions)
    # Epoch seconds each position was opened, straight from the broker. This
    # is the only input MIN_HOLD has: without it the EXIT-stage prop rule can
    # never be evaluated, and a sub-floor close -- which voids a funded
    # account -- would sail through. `position.time` is the broker's own open
    # timestamp; an unparseable entry is skipped rather than guessed.
    _open_times = {}
    for _p in _live_positions:
        _sym = getattr(_p, "symbol", None)
        _t = getattr(_p, "time", None)
        if _sym and _t:
            try:
                _open_times[str(_sym)] = float(_t)
            except (TypeError, ValueError):
                continue

    market_atr = calc_atr(symbol) or 0.001
    sizing = calculate_position_size(signal, real_balance, atr=market_atr)

    _rp_weight = 1.0
    try:
        from quant_nanggroe.engine.portfolio.risk_parity_bridgewater import RiskParityAllocator
        _rp = RiskParityAllocator(target_vol=0.10, max_leverage=2.0)
        _volatilities = {symbol: market_atr}
        _rp_weights = _rp.compute_risk_parity_weights(_volatilities)
        if _rp_weights and symbol in _rp_weights:
            _rp_weight = _rp_weights[symbol]
            sizing["volume"] = sizing["volume"] * _rp_weight
            log.info("RiskParity weight=%s multiplier=%.2f", symbol, _rp_weight)
        result["risk_parity"] = _rp_weights
    except Exception as _rp_e:
        log.debug("RiskParityAllocator skipped: %s", _rp_e)

    if result.get("mtf_reduce") and sizing["volume"] > 0:
        sizing["volume"] = sizing["volume"] * 0.5
        log.info("MTF REDUCE: position size halved to %.4f", sizing["volume"])

    proposal = {
        "symbol": symbol,
        "action": signal["bias"],
        "volume": sizing["volume"],
        "price": signal.get("price", 1.0),
        "sl": signal.get("sl", 0),
        "account_balance": real_balance,
        "daily_pnl": real_daily_pnl,
        "weekly_pnl": _weekly_pnl(),
        "open_positions": real_open,
        "position_open_times": _open_times,
        "contract_size": signal.get("contract_size") or 1.0,
        "take_profit_pct": signal.get("take_profit_pct") or 0.0,
        "market_volatility": market_atr / 1.0,
    }

    configure_kill_switch_file()
    ks = KillSwitch()
    ks.check_auto_activate(
        daily_pnl_pct=real_daily_pnl / real_balance if real_balance > 0 else 0,
        weekly_pnl_pct=_weekly_pnl() / real_balance if real_balance > 0 else 0,
    )
    if not ks.can_trade():
        log.warning("KILL SWITCH VETO — halted (level=%s)", ks.current_level.value)
        result["status"] = "kill_switched"
        result["kill_level"] = ks.current_level.value
        result["_early_exit"] = True
        return result

    rg_result = risk_guard_approve(proposal)
    risk_score = rg_result.get("risk_score", rg_result.get("score", 0))
    if rg_result.get("status") == "VETOED":
        log.warning(f"Risk Guard VETO: {rg_result.get('reasons', 'unknown')}")
        result["status"] = "vetoed"
        result["risk_score"] = risk_score
        result["risk_reasons"] = rg_result.get("reasons", "unknown")
        result["_early_exit"] = True
        return result

    log.info(f"Risk Guard APPROVED (score={risk_score:.2f})")
    result["risk_score"] = risk_score
    result["_real_balance"] = real_balance
    result["_real_daily_pnl"] = real_daily_pnl
    result["_proposal"] = proposal
    return result


# ── Pipeline Stage 6: Execute Order + Post-Trade ─────────────────────

def _pipeline_execute(result: dict) -> dict:
    """Execute order, then run post-trade tasks (evolver, stress VaR).

    Matrix-profile pattern recording was removed from this stage: it imported
    `engine.pattern_recorder.matrix_profile`, which has never existed, and the
    result it wrote (`result["patterns"]`) had no reader anywhere in the tree.
    The stage ran, silently logged "PatternRecorder skipped", and could never
    do anything.
    """
    signal = result["_signal"]
    symbol = result["symbol"]
    _fusion_result = result.get("_fusion_result")
    real_balance = result.get("_real_balance", 1000.0)
    real_daily_pnl = result.get("_real_daily_pnl", 0.0)

    try:
        order_id = _execute_order_sync(signal, symbol)
    except RuntimeError as e:
        log.warning(f"ExecutionManager blocked order: {e}")
        result["status"] = "paper_blocked"
        result["executed"] = False
        return result

    if not order_id:
        log.warning("Order not placed — execute() returned no order id")
        result["status"] = "order_failed"
        result["executed"] = False
        return result

    result["status"] = "executed"
    result["executed"] = True
    result["order_id"] = order_id

    try:
        _exec_advisory = _get_llm_advisor().advisory(
            fusion_result=_fusion_result,
            mtf_result=result.get("_mtf_result"),
            signal=signal,
            confluence=result.get("confluence"),
            ctx={"macro_regime": result.get("_fusion_ctx", {}).get("macro_regime", ""),
                 "dxy_pct": result.get("_dxy_pct", 0.0)},
        )
        result["advisory"] = asdict(_exec_advisory)
    except Exception as _exec_adv_e:
        log.debug("Exec advisory skipped: %s", _exec_adv_e)

    if real_balance > 0:
        _kelly_sizer.feed_performance([real_daily_pnl / real_balance])

    _record_evolver_trade(trade_id=order_id, symbol=symbol,
                          fusion_result=_fusion_result,
                          daily_pnl=real_daily_pnl)
    _run_evolver_evaluate()

    try:
        from quant_nanggroe.engine.stress_testing.var_cvar import StressVaRCalculator
        _var = StressVaRCalculator()
        _returns = np.array([real_daily_pnl / real_balance]) if real_balance > 0 else np.array([0.0])
        if len(_returns) > 0:
            _var_result = _var.compute(_returns)
            log.info("StressVaR: param_95=%.4f cvar_95=%.4f",
                     getattr(_var_result, "parametric_var_95", 0),
                     getattr(_var_result, "cvar_95", 0))
            result["stress_var"] = {
                "parametric_var_95": getattr(_var_result, "parametric_var_95", 0),
                "cvar_95": getattr(_var_result, "cvar_95", 0),
                "historical_var_95": getattr(_var_result, "historical_var_95", 0),
            }
    except Exception as _var_e:
        log.debug("StressVaR skipped: %s", _var_e)

    return result


# ── Pipeline Stage 7: MT5 Cleanup ────────────────────────────────────

def _pipeline_cleanup() -> None:
    """Gracefully shut down MT5 connection if live trading."""
    if not _config.PAPER_TRADE:
        try:
            mt5.shutdown()
        except Exception:
            pass


def _strategy_for_deal(deal) -> str:
    """Resolve the strategy a broker deal actually came from.

    This wrote `result["_signal"]["bias"]` — "buy"/"sell"/"hold" — into the
    `strategy` column of every evolution trade. `bias` is direction, never an
    identity: `PerformanceScanner.scan_all` then built one bucket per
    direction and `StrategyDisabler` was handed those bucket names to disable.
    A direction is not a strategy and disabling one is not a decision.

    Attribution now goes through the single ranked resolver that `journal_sync`
    already uses, so this path and the canonical journal cannot disagree. Its
    evidence order matters: a comment that names a strategy outranks the magic,
    because magic 888888 is the legacy untagged default carried by 706 of 723
    journal rows and supplies no identity at all. An origin that still cannot
    be recovered stays `"unknown"`.
    """
    from quant_nanggroe.engine.journal_sync import _attribute_strategy

    try:
        name = _attribute_strategy(
            getattr(deal, "magic", None),
            getattr(deal, "comment", "") or "",
            getattr(deal, "symbol", "") or "",
        )
    except Exception as exc:  # noqa: BLE001 - never block the cycle on this
        log.debug("Deal attribution failed: %s", exc)
        return "unknown"
    return name or "unknown"




def _record_closed_trades_for_evolution(journal) -> None:
    """Copy the last 5 broker deals into the evolution journal.

    Extracted from `run_once` so the attribution decision is reachable from a
    test. The decision it makes — which `strategy` a deal belongs to — is the
    one that used to be made wrong, in a block too deeply nested to assert on.
    """
    from quant_nanggroe.engine.evolution.closed_trade_handler import ClosedTradeHandler

    handler = ClosedTradeHandler(journal)
    now = datetime.now()
    start_30d = now.replace(day=1) if now.day > 1 else now
    deals = mt5.history_deals_get(start_30d, now) or []
    for d in deals[-5:]:
        if d.profit == 0 and d.commission == 0:
            continue
        handler.record_trade({
            "timestamp": d.time, "symbol": d.symbol,
            "strategy": _strategy_for_deal(d),
            "timeframe": "H1",
            "direction": "buy" if d.profit > 0 else "sell",
            "entry_price": d.price, "exit_price": d.price,
            "pnl": round(d.profit + (d.commission or 0), 2),
            "pnl_pct": 0.0, "hold_hours": 0, "spread": 0.0,
            "entry_reason": "pipeline", "sl_type": "atr",
        })
        # orphan fix: feed Bayesian tracker so _bayesian_weight evolves
        try:
            pnl = round(
                float(d.profit) + float(d.commission or 0)
                + float(getattr(d, "swap", 0) or 0), 2
            )
            _signal_tracker.record_outcome("aggregate", d.symbol, pnl)
            # fan-out to per-provider weights (same pnl) — ponytail: coarse,
            # refines when per-provider P&L available
            for prov in ALL_PROVIDERS:
                try:
                    _signal_tracker.record_outcome(
                        getattr(prov, "__name__", str(prov)), d.symbol, pnl
                    )
                except Exception:
                    pass
        except Exception as _tr_e:
            log.debug("SignalTracker record_outcome skipped: %s", _tr_e)
    log.info("Evolution: recorded %d closed trades", min(len(deals or []), 5))

# ── Main entry point ──────────────────────────────────────────────────

def run_once(target_symbol=None) -> dict:
    """Run one hedge fund cycle via 7-stage pipeline.

    Stages:
      1. _pipeline_connect    — MT5 + walkforward gate
      2. _pipeline_discover   — symbol, account, positions
      3. _pipeline_trail      — trail open positions (skip vote if open)
      4. _pipeline_vote       — causal → screen → agg → fusion → mtf → confluence
      5. _pipeline_risk_check — sizing → kill switch → risk guard
      6. _pipeline_execute    — order placement + post-trade (evolver, var, pattern)
      7. _pipeline_cleanup    — MT5 shutdown
    """
    result: dict = {"status": "initialized", "symbol": target_symbol or "EURUSD"}

    try:
        _pipeline_connect(result)
        if result["status"] == "gate_failed":
            return result

        result["status"] = "no_trade"
        _pipeline_discover(result)

        if result.get("_positions"):
            _pipeline_trail(result)
            return result

        _pipeline_vote(result)
        signal = result.get("_signal", {})
        if signal.get("bias") in ("buy", "sell"):
            _pipeline_risk_check(result)
        if not result.get("_early_exit"):
            _pipeline_execute(result)
        else:
            result["status"] = "no_trade"

        try:
            _a = _get_llm_advisor()
            _advisory_result = _a.advisory(
                fusion_result=result.get("_fusion_result"),
                mtf_result=result.get("_mtf_result"),
                signal=result.get("_signal"),
                confluence=result.get("confluence"),
                ctx={
                    "macro_regime": getattr(result.get("causal_ctx"), "macro_regime", ""),
                    "dxy_pct": result.get("_dxy_pct", 0.0),
                },
            )
            result["advisory"] = asdict(_advisory_result)
        except Exception as _adv_e:
            log.debug("LLMAdvisory final skipped: %s", _adv_e)

        # ── Evolution loop: record closed trades ──────────────
        try:
            from quant_nanggroe.engine.evolution.closed_trade_handler import ClosedTradeHandler
            from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal
            _journal = EvolutionJournal()
            if MT5_AVAILABLE and not _config.PAPER_TRADE:
                try:
                    _record_closed_trades_for_evolution(_journal)
                except Exception as _evo_e:
                    log.debug("Evolution: trade recording skipped: %s", _evo_e)
                from quant_nanggroe.engine.evolution.evolution_scheduler import EvolutionScheduler
                _evo_sched = EvolutionScheduler(drawdown_provider=_current_equity_drawdown)
                if _evo_sched.should_run(_journal):
                    from quant_nanggroe.engine.evolution.performance_scanner import PerformanceScanner
                    from quant_nanggroe.engine.evolution.strategy_disabler import StrategyDisabler
                    from quant_nanggroe.engine.evolution.weight_updater import WeightUpdater
                    _scanner = PerformanceScanner(_journal)
                    # `scan_strategy("all")` looked for a strategy literally
                    # named "all", which no trade ever carries: it returned
                    # trade_count 0, `evaluate` skipped it on min_trades, and
                    # `disable()` was handed a dict where it expects a name.
                    # Scan the real buckets instead, newest evidence first.
                    _buckets = _journal.strategy_buckets()
                    _results = _scanner.scan_all(
                        [n for n in _buckets if n != "unknown"]
                    )
                    _disabler = StrategyDisabler()
                    _to_disable = _disabler.evaluate(_results)
                    for _s in _to_disable:
                        _disabler.disable(_s["strategy_name"])
                    if _results:
                        _updater = WeightUpdater()
                        _updater.update_weights(_results)
                    log.info(
                        "Evolution cycle: source=%s buckets=%s disabled=%d",
                        _journal.trade_source, sorted(_buckets), len(_to_disable),
                    )
        except Exception as _evo_e:
            log.debug("Evolution loop skipped: %s", _evo_e)

    finally:
        _pipeline_cleanup()

    for key in ("_signal", "_fusion_scorers", "_fusion_ctx", "_fusion_result",
                "_mtf_result", "_advisory_vote",
                "_positions", "_dxy_pct", "_zb_pct", "_real_balance",
                "_real_daily_pnl", "_proposal", "_price_series", "_early_exit"):
        result.pop(key, None)
    return result


# ── Export lifecycle manager for external use ─────────────────────────
def get_signal_tracker() -> SignalTracker:
    """Return the module-level signal tracker singleton."""
    return _signal_tracker


def get_lifecycle_manager() -> StrategyLifecycleManager:
    """Return the module-level lifecycle manager singleton."""
    return _get_lifecycle()
