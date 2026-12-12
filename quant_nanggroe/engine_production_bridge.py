
"""
QNA Production Bridge v2 — Full engine/ wiring for live_engine.py

Wires:
  - engine/strategies via create_strategy() factory
  - engine/regime/ (HMMRegimeDetector)
  - engine/execution/ (Order, ExecutionManager)
  - engine/risk/ (KillSwitch, DrawdownMonitor, PositionSizer)
  - engine/backtest/ (WalkForwardEngine)

Self-contained: graceful degradation if any engine module fails to import.
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("QNA-Prod")

# ---------------------------------------------------------------------------
# Internal Signal (avoids engine/types dependency)
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    symbol: str
    side: str  # "buy", "sell", "hold", "close"
    confidence: float = 0.5
    strategy: str = ""
    price: float = 0.0
    quantity: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    reason: str = ""
    metadata: Dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

# ---------------------------------------------------------------------------
# ProductionStrategyRunner
# ---------------------------------------------------------------------------

# ponytail: local self-correction — record failure to JSON (MCP-independent, cron-safe). Upgrade to mcp__self_correction when running in Hermes session.
import json as _json
import time as _time
from pathlib import Path as _Path

# ponytail: ring buffer contract — cap is ENFORCED on every write (fail-closed on load error)
QNA_LESSONS_CAP = 50
QNA_LESSONS_PATH = "data/qna_lessons.json"


def _record_lesson(error: Exception, context: str):
    try:
        _Path("data").mkdir(exist_ok=True)
        p = _Path(QNA_LESSONS_PATH)
        try:
            lessons = _json.loads(p.read_text()) if p.exists() else []
            if not isinstance(lessons, list):
                lessons = []  # defend against corrupted file -> reset ring
        except (ValueError, OSError):
            lessons = []  # corrupted JSON -> reset ring, don't silently drop
        lessons.append({"ts": _time.time(), "ctx": context, "err": repr(error)})
        if len(lessons) > QNA_LESSONS_CAP:
            lessons = lessons[-QNA_LESSONS_CAP:]  # explicit, testable cap
        p.write_text(_json.dumps(lessons, indent=2))
    except Exception as e:
        log.warning(f"Failed to record lesson: {e}")


def get_lessons() -> list:
    """Read-back for audit/tests. Returns [] if missing/corrupt (fail-soft, not silent)."""
    p = _Path(QNA_LESSONS_PATH)
    if not p.exists():
        return []
    try:
        data = _json.loads(p.read_text())
        return data if isinstance(data, list) else []
    except (ValueError, OSError):
        return []


class ProductionStrategyRunner:
    """Loads ALL engine/ strategies via create_strategy() factory.

    Walk-forward filtering: when a WalkForwardRegistry is available and
    contains results, strategies with negative average OOS Sharpe, that have
    decayed, or whose walk-forward evidence is INCOMPLETE (no training
    reference to compare against, or no out-of-sample folds at all) are
    excluded from signal generation. An unmeasured strategy is not a
    validated one, so the filter fails closed.
    Falls back to empty set if engine imports fail.
    """
    
    def __init__(self, price_provider=None, risk_manager=None):
        self.price_provider = price_provider
        self.risk_manager = risk_manager
        self.strategies: Dict[str, Any] = {}
        self.available: List[str] = []
        self._lifecycle: Any = None
        self._wf_registry: Any = None
        self._loaded = False
        self._load_strategies()

    def _lazy_lifecycle(self):
        """Instantiate the lifecycle manager lazily and defensively.

        Returns None when unavailable — in that case all registry
        strategies are loaded (no lifecycle filtering).
        """
        if self._lifecycle is not None:
            return self._lifecycle
        try:
            from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
            lifecycle = StrategyLifecycleManager()
            lifecycle._load()  # load persisted ACTIVE/HIBERNATING/KILLED states
            self._lifecycle = lifecycle
        except Exception as e:
            log.debug(f"Lifecycle manager unavailable — loading all registry strategies: {e}")
        return self._lifecycle

    def _load_walk_forward_registry(self):
        """Lazy-load WalkForwardRegistry for strategy filtering.

        FIX (2026-07-28): previously instantiated an EMPTY WalkForwardRegistry(),
        so the walk-forward skip-filter was a silent no-op at runtime even after
        the WF batch wrote data/walk_forward_registry.json. Now we load the
        persisted registry from disk so negative-OOS strategies are actually skipped.
        """
        if self._wf_registry is not None:
            return self._wf_registry
        try:
            from pathlib import Path as _Path

            from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry
            # FIX: resolve repo root by walking up until we find data/walk_forward_registry.json
            _here = _Path(__file__).resolve()
            _reg_path = None
            for _p in [_here.parents[2], _here.parents[3], _here.parents[1]]:
                _cand = _p / "data" / "walk_forward_registry.json"
                if _cand.exists():
                    _reg_path = _cand
                    break
            if _reg_path is not None:
                self._wf_registry = WalkForwardRegistry.from_json(str(_reg_path))
                log.debug("WalkForwardRegistry loaded from %s (%d strategies)", _reg_path, len(self._wf_registry._strategies))
            else:
                self._wf_registry = WalkForwardRegistry()
                log.debug("WalkForwardRegistry: data/walk_forward_registry.json not found, using empty registry")
        except Exception as e:
            log.debug(f"WalkForwardRegistry unavailable: {e}")
        return self._wf_registry

    def _load_strategies(self):
        try:
            from quant_nanggroe.engine.strategies import create_strategy, list_strategies
            self.available = list_strategies()
            lifecycle = self._lazy_lifecycle()
            wf_reg = self._load_walk_forward_registry()
            loaded = 0
            skipped_wf = 0
            for name in self.available:
                try:
                    # Walk-forward filter: skip strategies that failed validation
                    if wf_reg is not None:
                        meta = wf_reg.get(name)
                        if meta is not None and meta.walk_forward_results:
                            # decayed() is three-state: None means "no fold
                            # carries a training reference", i.e. the decay
                            # comparison was never made. None is falsy, so a
                            # bare `if decayed(...)` would fall through and
                            # admit a strategy whose decay is unknown. This is
                            # a live-money admission path, so it fails CLOSED:
                            # unknown is excluded, not admitted.
                            decay_verdict = wf_reg.decayed(name)
                            if decay_verdict is None:
                                skipped_wf += 1
                                log.debug(
                                    "Skip %s: walk-forward decay UNDECIDABLE "
                                    "(no training reference)",
                                    name,
                                )
                                continue
                            if decay_verdict:
                                skipped_wf += 1
                                log.debug("Skip %s: walk-forward decayed", name)
                                continue
                            # A strategy with recorded folds but no OOS sharpes
                            # was never measured out-of-sample. Defaulting that
                            # to 0.0 fabricates a measured-zero Sharpe, and
                            # `0.0 < 0.0` is False, so the strategy is admitted.
                            # Absent folds are undecidable, not zero -- fail
                            # closed for the same reason.
                            if not meta.oos_sharpes:
                                skipped_wf += 1
                                log.debug(
                                    "Skip %s: no out-of-sample folds to judge",
                                    name,
                                )
                                continue
                            avg_oos = sum(meta.oos_sharpes) / len(meta.oos_sharpes)
                            if avg_oos < 0.0:
                                skipped_wf += 1
                                log.debug("Skip %s: negative OOS sharpe (%.4f)", name, avg_oos)
                                continue
                    # create_strategy enforces ACTIVE-only when lifecycle given;
                    # returns None for KILLED/HIBERNATING strategies.
                    strategy = create_strategy(name, lifecycle=lifecycle)
                    if strategy is not None:
                        self.strategies[name] = strategy
                        loaded += 1
                except Exception as e:
                    log.debug(f"  Skip {name}: {e}")
            self._loaded = True
            log.info(
                f"Strategy runner: {loaded} active / {len(self.available)} available"
                + (f" ({skipped_wf} skipped by walk-forward)" if skipped_wf else "")
            )
        except Exception as e:
            log.warning(f"Strategy engine unavailable: {e}")
    
    def generate_signals(
        self,
        market_data: Dict[str, Any],
        prices: Dict[str, float],
        active_strategies: Optional[List[str]] = None
    ) -> List[Signal]:
        """Generate signals from all active strategies."""
        if not self._loaded or not self.strategies:
            return []
        
        import pandas as pd
        
        signals = []
        active = active_strategies or list(self.strategies.keys())
        
        for sym, price in prices.items():
            if not price or price <= 0:
                continue
            candles = market_data.get(sym, [])
            if len(candles) < 30:
                continue
            
            df = pd.DataFrame(candles)
            if df.empty:
                continue
            
            for sname in active:
                if sname not in self.strategies:
                    continue
                try:
                    strategy = self.strategies[sname]
                    result = strategy.generate_signal(df)
                    if result is not None:
                        side = "hold"
                        if hasattr(result, "signal_type"):
                            st = result.signal_type
                            if hasattr(st, "value"):
                                st = st.value
                            side = str(st)
                        elif isinstance(result, str):
                            side = result
                        elif hasattr(result, "side"):
                            side = result.side
                        
                        if side in ("buy", "sell"):
                            signals.append(Signal(
                                symbol=sym,
                                side=side,
                                confidence=getattr(result, "confidence", 0.5),
                                strategy=sname,
                                price=price,
                                reason=getattr(result, "reasoning", ""),
                            ))
                except Exception as e:
                    log.debug(f"Signal error {sname} {sym}: {e}")
        
        return signals

# ---------------------------------------------------------------------------
# RegimeAwareExecution
# ---------------------------------------------------------------------------

class RegimeAwareExecution:
    """Wires engine/regime/ for market regime detection."""
    
    def __init__(self):
        self.current_regime = "unknown"
        self.regime_confidence = 0.0
        self._detector = None
    
    def _lazy_detector(self):
        if self._detector is None:
            try:
                from quant_nanggroe.engine.regime.hmm_detector import HMMRegimeDetector
                self._detector = HMMRegimeDetector(n_regimes=4)
                log.info("HMMRegimeDetector loaded")
            except Exception as e:
                log.debug(f"No regime detector: {e}")
        return self._detector
    
    def detect(self, prices: Dict[str, float], candles: Dict[str, List]) -> str:
        detector = self._lazy_detector()
        if detector is None:
            return self._fallback_detect(candles)
        try:
            # Use USDT pair returns for regime detection
            for sym in ("BTCUSDT", "ETHUSDT"):
                data = candles.get(sym, [])
                if len(data) > 30:
                    closes = [c["close"] for c in data]
                    returns = [(closes[i] - closes[i-1]) / closes[i-1] 
                               for i in range(1, len(closes))]
                    result = detector.predict(returns)
                    if result:
                        regime = getattr(result, "regime", None)
                        if regime is not None:
                            if hasattr(regime, "value"):
                                self.current_regime = regime.value
                            else:
                                self.current_regime = str(regime)
                        self.regime_confidence = getattr(result, "confidence", 0.0)
                        return self.current_regime
        except Exception as e:
            log.debug(f"Regime detect error: {e}")
        return self._fallback_detect(candles)
    
    def _fallback_detect(self, candles: Dict[str, List]) -> str:
        """Fallback-only simple SMA trend detection. Production regime detection uses HMMRegimeDetector."""
        for sym in ("BTCUSDT", "ETHUSDT"):
            data = candles.get(sym, [])
            if len(data) > 20:
                closes = [c["close"] for c in data[-20:]]
                sma5 = sum(closes[-5:]) / 5
                sma20 = sum(closes) / 20
                if sma5 > sma20 * 1.02:
                    self.current_regime = "trending_up"
                elif sma5 < sma20 * 0.98:
                    self.current_regime = "trending_down"
                else:
                    vol = (max(closes) - min(closes)) / min(closes)
                    if vol > 0.05:
                        self.current_regime = "volatile"
                    else:
                        self.current_regime = "ranging"
                return self.current_regime
        return "unknown"
    
    def select_strategies(self, regime: str) -> List[str]:
        mapping = {
            "trending_up": ["trend_follow", "crypto_specific"],
            "trending_down": ["mean_rev", "crypto_specific"],
            "ranging": ["mean_rev", "regime_detection"],
            "volatile": ["mean_rev"],
            "crisis": [],
            "unknown": ["mean_rev", "trend_follow"],
        }
        return mapping.get(regime, list(mapping.values())[0])

# ---------------------------------------------------------------------------
# ProductionExecutionManager
# ---------------------------------------------------------------------------

class ProductionExecutionManager:
    """Wires exchange layer + engine/execution/ for order management."""

    def __init__(self, db=None):
        self.db = db
        self._exec_mgr = None
        self._order_mgr = None
        self._mt5 = None

    def _lazy_init(self):
        """Initialize exactly one broker path through the canonical builder.

        The previous bridge created a second MT5Broker beside ExecutionManager
        and submitted directly to it. That bypassed the manager's permission,
        liquidity, cooldown, position, governance, and risk guard pipeline.
        """
        if self._exec_mgr is not None and self._mt5 is not None:
            return

        live_intent = (
            os.environ.get("QNA_LIVE_TRADING") == "1"
            or os.environ.get("QNA_MT5_LIVE") == "1"
        )
        if not live_intent:
            raise RuntimeError(
                "Live execution is disabled: set QNA_LIVE_TRADING=1 only after "
                "the account and strategy have been explicitly authorized"
            )

        try:
            from quant_nanggroe.engine.execution.builder import build_execution_manager
            from quant_nanggroe.engine.risk.kill_switch import configure_kill_switch_file

            configure_kill_switch_file()
            self._exec_mgr = build_execution_manager(allow_live=True)
            self._mt5 = self._exec_mgr.get_mt5_connector()
            if self._mt5 is None or not getattr(self._mt5, "connected", False):
                self._exec_mgr = None
                self._mt5 = None
                raise RuntimeError(
                    "Canonical ExecutionManager has no connected, policy-approved MT5 broker"
                )
            log.info("Canonical ExecutionManager loaded; all orders use its guarded pipeline")
        except Exception as exc:
            self._exec_mgr = None
            self._mt5 = None
            log.error("Canonical execution initialization failed closed: %s", exc)
            raise

    def execute_signal(
        self, signal, price: float, balance: float
    ) -> Optional[Dict]:
        """Synchronous compatibility wrapper for non-async engine callers."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.execute_signal_async(signal, price, balance))
        raise RuntimeError(
            "execute_signal() cannot run inside an active event loop; "
            "use await execute_signal_async()"
        )

    async def execute_signal_async(
        self, signal, price: float, balance: float
    ) -> Optional[Dict]:
        """Convert a validated signal to an Order and use the canonical gateway."""
        try:
            return await self._execute_signal_inner(signal, price, balance)
        except Exception as exc:
            _record_lesson(exc, f"execute_signal {getattr(signal, 'symbol', None)}")
            log.error("execute_signal failed (recorded): %s", exc)
            raise

    async def execute_order(self, order):
        """Submit a fully specified Order through the canonical manager."""
        self._lazy_init()
        return await self._exec_mgr.execute_order(order)

    async def _execute_signal_inner(
        self, signal, price: float, balance: float
    ) -> Optional[Dict]:
        if signal is None:
            raise ValueError("Signal is required")

        symbol = str(getattr(signal, "symbol", "") or "").strip()
        side = str(getattr(signal, "side", "") or "").strip().lower()
        strategy = str(getattr(signal, "strategy", "") or "").strip()
        try:
            reference_price = float(price)
            account_balance = float(balance)
            quantity = float(
                getattr(signal, "quantity", None)
                or (getattr(signal, "metadata", {}) or {}).get("quantity", 0.0)
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Signal price, balance, and quantity must be numeric") from exc

        if not symbol:
            raise ValueError("Signal symbol is required")
        if side not in ("buy", "sell"):
            raise ValueError("Signal side must be buy or sell")
        if not strategy:
            raise ValueError("Signal must identify its strategy")
        if not math.isfinite(reference_price) or reference_price <= 0:
            raise ValueError("Signal reference price must be finite and positive")
        if not math.isfinite(account_balance) or account_balance <= 0:
            raise ValueError("Account balance must be finite and positive")
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError(
                "Signal has no validated positive quantity; automatic notional "
                "guessing is disabled until position sizing is supplied"
            )

        self._lazy_init()

        from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType

        signal_metadata = getattr(signal, "metadata", {})
        metadata = dict(signal_metadata) if isinstance(signal_metadata, dict) else {}
        metadata.update({
            "strategy": strategy,
            "source": "qna_production_bridge",
        })
        if getattr(signal, "reduce_only", False):
            metadata["reduce_only"] = True
        if getattr(signal, "regime", None):
            metadata["regime"] = signal.regime

        order = Order(
            id=uuid.uuid4().hex,
            symbol=symbol,
            side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=quantity,
            price=reference_price,
            stop_loss=getattr(signal, "stop_loss", None),
            take_profit=getattr(signal, "take_profit", None),
            metadata=metadata,
        )

        fill = await self._exec_mgr.execute_order(order)
        if fill is None:
            reason = (
                order.metadata.get("reason")
                or order.metadata.get("error")
                or "guard or broker rejected the order"
            )
            log.warning(
                "ExecutionManager rejected %s %s (%s): %s",
                side, symbol, strategy, reason,
            )
            return {
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "price": reference_price,
                "strategy": strategy,
                "status": "rejected",
                "executed": False,
                "mode": "execution-manager",
                "error": reason,
                "order_id": order.id,
            }

        result = {
            "symbol": fill.symbol,
            "side": fill.side.value.lower(),
            "quantity": fill.quantity,
            "qty": fill.quantity,
            "price": fill.price,
            "strategy": strategy,
            "status": "filled",
            "executed": True,
            "mode": "mt5-live",
            "order_id": fill.order_id,
            "fill_id": fill.id,
            "ticket": order.metadata.get("broker_order_id"),
            "stop_loss": order.stop_loss,
            "take_profit": order.take_profit,
            "commission": fill.commission,
            "slippage_bps": fill.slippage,
            "retcode": fill.retcode,
        }
        log.info("ExecutionManager confirmed fill: %s", result)
        return result


    def get_mt5_connector(self):
        """Return the already-approved MT5 connector for read-only reconciliation."""
        self._lazy_init()
        return self._mt5

    def get_exchange_balance(self) -> float:
        self._lazy_init()
        balance = float(self._mt5.get_balance())
        if not math.isfinite(balance) or balance <= 0:
            raise RuntimeError("MT5 returned an invalid or unavailable account balance")
        return balance

    def get_current_price(self, symbol: str, side: str) -> float:
        """Return the live executable ask/bid for the requested side."""
        self._lazy_init()
        return self._mt5.get_current_price(symbol, side)

    def calculate_position_size(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        stop_loss_price: float,
        risk_pct: Optional[float] = None,
    ) -> float:
        """Calculate broker-native lots from actual equity and stop loss."""
        self._lazy_init()
        if risk_pct is None:
            from quant_nanggroe.engine.risk.constants import MAX_RISK_PER_TRADE
            risk_pct = float(MAX_RISK_PER_TRADE)
        return self._mt5.calculate_position_size(
            symbol, side, float(entry_price), stop_loss_price, float(risk_pct)
        )

    async def get_position(self, symbol: str):
        """Return a normalized position view for the trader tools."""
        from types import SimpleNamespace

        self._lazy_init()
        matches = [
            position for position in self._mt5.get_positions()
            if str(position.symbol).upper() == str(symbol).upper()
        ]
        if not matches:
            return None
        position = matches[0]
        quantity = float(position.quantity)
        return SimpleNamespace(
            symbol=position.symbol,
            quantity=quantity,
            entry_price=float(position.entry_price),
            current_price=float(position.current_price),
            unrealized_pnl=float(getattr(position, "pnl", 0.0)),
            direction="LONG" if quantity > 0 else "SHORT",
            stop_loss=getattr(position, "stop_loss", None),
            take_profit=getattr(position, "take_profit", None),
        )

    async def get_account_summary(self) -> Dict[str, Any]:
        """Return account and open-position values from the connected broker."""
        self._lazy_init()
        balance = float(self._mt5.get_balance())
        equity = float(self._mt5.get_equity())
        positions = self._mt5.get_positions()
        if not math.isfinite(balance) or balance <= 0 or not math.isfinite(equity) or equity <= 0:
            raise RuntimeError("MT5 returned invalid account values")
        return {
            "balance": balance,
            "equity": equity,
            "open_positions": len(positions),
            "unrealized_pnl": sum(float(getattr(position, "pnl", 0.0)) for position in positions),
            "symbols": sorted({str(position.symbol) for position in positions}),
            "source": "ExecutionManager/MT5Broker",
        }

# ---------------------------------------------------------------------------
# RiskEnforcer
# ---------------------------------------------------------------------------

class RiskEnforcer:
    """Wires engine/risk/ for kill switch, drawdown, position sizing, DCC-GARCH, COT, and thesis drift guard."""
    
    def __init__(self, db=None):
        self.db = db
        self._kill_switch = None
        self._drawdown = None
        self._sizer = None
        self._dcc: Any = None  # DCCGARCH instance
        self._cot: Any = None  # COTAnalyzer instance
        self._thesis: Any = None  # ThesisDriftGuard instance
        # True when _lazy_init could not build every control. The bridge then
        # keeps working — refusing to initialise at all would take the whole
        # engine down — but it says so instead of running silently unguarded.
        self._risk_degraded = False
        self._daily_pnl = 0.0
        self._weekly_pnl = 0.0
        self._lazy_init()
    
    def _lazy_init(self):
        try:
            from quant_nanggroe.engine.cot import COTAnalyzer
            from quant_nanggroe.engine.risk.dcc_garch import DCCGARCH
            from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor
            from quant_nanggroe.engine.risk.kill_switch import KillSwitch, KillSwitchConfig
            from quant_nanggroe.engine.risk.position_sizing import PositionSizer
            from quant_nanggroe.engine.risk.thesis_drift_guard import ThesisDriftGuard
            initial_equity = 10000.0
            if self.db is not None:
                try:
                    row = self.db.execute("SELECT value FROM portfolio WHERE key='balance'").fetchone()
                    if row and row[0] is not None:
                        initial_equity = float(row[0])
                except Exception:
                    pass
            self._kill_switch = KillSwitch(KillSwitchConfig())
            self._drawdown = DrawdownMonitor(max_drawdown=0.15, initial_equity=initial_equity)
            self._sizer = PositionSizer()
            self._dcc = DCCGARCH(dcc_a=0.05, dcc_b=0.90, target_vol=0.15, safety_factor=0.25)
            self._cot = COTAnalyzer(years_history=3)
            self._thesis = ThesisDriftGuard(advisory_threshold=1, warning_threshold=2)
            log.info("RiskEnforcer: KillSwitch + Drawdown + Sizer + DCC-GARCH + COT + ThesisDriftGuard loaded")
        except Exception as e:
            # This used to log at DEBUG and continue. A partial init leaves
            # _kill_switch, _drawdown and _sizer as None, and every caller
            # treats None as "no limit configured" — so a failed import
            # silently disabled the kill switch and the drawdown monitor.
            # That is `CANONICAL.md` §5.11: a control that cannot fire is
            # worse than an absent one. Record it at WARNING so an operator
            # sees that risk enforcement is degraded.
            log.warning(
                "Risk engine PARTIAL — protection is degraded, not absent. "
                "Failed to construct: %s. Any control left un-initialised is "
                "NOT enforcing until this resolves.", e, exc_info=True,
            )
            self._risk_degraded = True
    
    def update_pnl(self, daily_pnl: float, weekly_pnl: float) -> None:
        self._daily_pnl = daily_pnl
        self._weekly_pnl = weekly_pnl

    # ── DCC-GARCH correlation / volatility interface ────────────────────────

    def update_correlation(self, returns: Any) -> bool:
        """
        Fetch historical returns and re-fit DCC-GARCH.

        Args:
            returns: (n_days x n_assets) DataFrame of historical returns.

        Returns:
            True if fit succeeded.
        """
        try:
            import numpy as np
            import pandas as pd
            if isinstance(returns, np.ndarray):
                returns = pd.DataFrame(returns)
            if returns.empty or returns.shape[0] < 30:
                # WARNING, not DEBUG: this is the correlation model that sizes
                # positions. Staying quiet here means the portfolio silently
                # keeps using whatever the last fit was.
                log.warning(
                    "DCC-GARCH: insufficient returns data (%d rows, need 30) — "
                    "correlation-based sizing is not updating", len(returns),
                )
                return False
            self._dcc.fit(returns)
            return self._dcc.fitted
        except Exception as e:
            log.warning("DCC-GARCH update failed; correlation is stale: %s", e)
            return False

    def get_correlation_matrix(self) -> Any:
        """Latest DCC correlation matrix (n_assets x n_assets)."""
        if self._dcc is not None and self._dcc.fitted:
            return self._dcc.correlation
        return None

    def get_volatilities(self) -> Any:
        """Latest GARCH volatilities array (n_assets,)."""
        if self._dcc is not None and self._dcc.fitted:
            return self._dcc.volatilities
        return None

    def get_covariance_matrix(self) -> Any:
        """Latest covariance matrix derived from DCC-GARCH."""
        if self._dcc is not None and self._dcc.fitted:
            return self._dcc.covariance
        return None

    def get_dcc_kelly_weights(
        self,
        expected_returns: Any,
        target_vol: Optional[float] = None,
    ) -> Any:
        """
        Compute Volatility-Regulated Kelly weights from DCC-GARCH.

        Args:
            expected_returns: (n_assets,) array of expected returns.
            target_vol: Optional override for target portfolio volatility.

        Returns:
            (n_assets,) array of portfolio weights, or zeros if not fitted.
        """
        if self._dcc is None or not self._dcc.fitted:
            import numpy as np
            return np.zeros(len(expected_returns))
        return self._dcc.kelly_weights(
            expected_returns=expected_returns,
            target_vol=target_vol,
        )

    def get_dcc_status(self) -> dict:
        """DCC-GARCH diagnostic summary."""
        if self._dcc is not None and self._dcc.fitted:
            return self._dcc.get_status()
        return {"fitted": False, "n_assets": 0}

    # ── Kill switch / drawdown ─────────────────────────────────────────────

    def is_kill_switch_triggered(self) -> bool:
        """True when trading is blocked — by the switch, or because it cannot be read.

        FAIL-CLOSED. This used to wrap its whole body in
        ``try: ... except Exception: pass`` and then ``return False``, and
        ``False`` means "trading allowed". So any failure inside the drawdown
        read or ``check_auto_activate`` reported "not triggered" and trading
        proceeded with no kill switch at all. A guard that reports healthy
        because it crashed is more dangerous than an absent guard: it looks
        armed.

        Now: no kill switch object -> BLOCKED (there is nothing to enforce
        with); any read failure -> BLOCKED, logged at critical.
        """
        if self._kill_switch is None:
            log.critical(
                "KILL SWITCH UNEVALUABLE: no KillSwitch is wired into "
                "RiskEnforcer — blocking trading rather than reporting 'not "
                "triggered' with no switch behind the answer."
            )
            return True
        try:
            # DrawdownMonitor has no `_initial_equity` attribute — its peak
            # lives in `_peak`. Reading the nonexistent name raised
            # AttributeError on EVERY call, and the old `except Exception:
            # pass` turned a 100%-broken check into a permanent "not
            # triggered". The kill switch here was armed in source and dead in
            # practice. Read the attribute that actually exists.
            # The equity basis must be MEASURED. `_lazy_init` swallows its
            # own exception, so a failed DrawdownMonitor construction leaves
            # `self._drawdown is None` while the switch beside it works fine.
            # This used to substitute a fixed 10000.0 in that case, so a real
            # loss was divided by an invented account size: a 2% daily loss
            # on a $1,000 account became 0.02%, under the 1.6% kill
            # threshold, and the halt never fired. Same for drawdown, which
            # defaulted to 0.0 and hid a real 9% breach of an 8% limit.
            # An unmeasurable basis is not a healthy one — refuse.
            if self._drawdown is None:
                log.critical(
                    "KILL SWITCH UNEVALUABLE: no DrawdownMonitor is wired into "
                    "RiskEnforcer — blocking trading. Equity (the denominator "
                    "of every P&L limit) and drawdown are both UNMEASURED, and "
                    "substituting a default account size reports a real loss "
                    "as a small one."
                )
                return True
            equity = self._drawdown._peak
            equity = float(equity)
            if not math.isfinite(equity) or equity <= 0:
                log.error(
                    "Kill switch P&L basis is unusable (%r) — blocking. P&L "
                    "percentages cannot be computed against it.", equity,
                )
                return True
            daily_pnl_pct = (self._daily_pnl / equity
                             if self._daily_pnl < 0 else 0.0)
            weekly_pnl_pct = (self._weekly_pnl / equity
                              if self._weekly_pnl < 0 else 0.0)
            # The monitor is known non-None here (the guard above returned), so
            # `dd` is always MEASURED. The old `dd = 0.0` default meant a
            # failed monitor read as a healthy 0% drawdown.
            dd_info = self._drawdown.get_status()
            if not isinstance(dd_info, dict):
                log.error(
                    "DrawdownMonitor.get_status returned %r, not a dict — "
                    "blocking trading", type(dd_info).__name__)
                return True
            dd = float(dd_info.get("current_drawdown", 0.0) or 0.0)
            if not math.isfinite(dd):
                # `float('nan') or 0.0` is still nan (NaN is truthy), so a
                # non-finite drawdown reached check_auto_activate, where
                # every `nan >= threshold` comparison is False — the
                # drawdown trigger silently never fired.
                log.critical(
                    "Drawdown is non-finite (%r) — blocking trading. A "
                    "non-finite drawdown is an unmeasured figure, not a "
                    "healthy one.", dd,
                )
                return True
            self._kill_switch.check_auto_activate(
                daily_pnl_pct=daily_pnl_pct,
                weekly_pnl_pct=weekly_pnl_pct,
                max_drawdown_pct=dd,
            )
            # ENFORCED: already-active switch also blocks (check_auto_activate returns None when already ACTIVE)
            return not self._kill_switch.can_trade()
        except Exception as ks_err:
            log.critical(
                "KILL SWITCH CHECK FAILED (%s) — blocking trading. Reporting "
                "'not triggered' on an unevaluated switch is exactly how a "
                "real halt gets silently lifted.", ks_err,
            )
            return True

    def assert_can_trade(self) -> None:
        """Fail-closed enforcement: raise if kill switch blocks trading."""
        if self.is_kill_switch_triggered():
            raise RuntimeError(f"KILL_SWITCH_ACTIVE: {self._kill_switch.status() if self._kill_switch else 'active'}")

    def check_trade_allowed(self) -> dict:
        """Return VETOED dict when blocked, APPROVED otherwise — for caller veto chains."""
        if self.is_kill_switch_triggered():
            return {"verdict": "VETOED", "reason": "KILL_SWITCH_ACTIVE", "kill_switch": self._kill_switch.status() if self._kill_switch else {}}
        return {"verdict": "APPROVED"}
    
    def update_drawdown(self, equity: float):
        if self._drawdown:
            try:
                self._drawdown.update(equity)
            except Exception:
                pass
    
    def is_drawdown_breached(self) -> bool:
        if self._drawdown:
            try:
                return bool(self._drawdown.is_breached)
            except Exception:
                pass
        return False
    
    def current_drawdown(self) -> float:
        if self._drawdown:
            try:
                return float(self._drawdown.current_drawdown)
            except Exception:
                pass
        return 0.0
    
    def position_size(
        self, price: float, balance: float, kelly: float = 0.25
    ) -> float:
        if self._sizer:
            try:
                result = self._sizer.kelly_based(balance, kelly, price)
                if result is not None:
                    return getattr(result, "quantity", 0.0) or 0.0
            except Exception:
                pass
        # Fallback: fixed fraction
        return (balance * kelly * 0.1) / max(price, 1)
    
    # ── COT institutional positioning interface ─────────────────────────────

    def load_cot_data(self) -> bool:
        """Fetch and load COT data."""
        if self._cot is None:
            return False
        try:
            return self._cot.fetch_history()
        except Exception as e:
            log.debug("COT load failed: %s", e)
            return False

    def evaluate_cot(self, symbol: str = "GC1!") -> dict:
        """Evaluate COT positioning for a CME futures symbol."""
        if self._cot is None:
            return {"signal": "NOT_LOADED", "symbol": symbol}
        if not self._cot.is_loaded:
            if not self.load_cot_data():
                return {"signal": "LOAD_FAILED", "symbol": symbol}
        return self._cot.evaluate(symbol)

    def get_cot_summary(self) -> dict:
        """Get summary of current COT landscape."""
        if self._cot is None or not self._cot.is_loaded:
            return {"loaded": False, "n_extreme": 0, "signals": {}}
        return self._cot.get_summary()

    def get_cot_available_symbols(self) -> list:
        """List CME symbols with available COT data."""
        if self._cot is not None:
            return self._cot.available_symbols
        return []

    # ── Thesis Drift Guard interface ─────────────────────────────────────────

    def thesis_register_position(
        self, symbol: str, side: str, event_type: str = "UNKNOWN",
        entry_price: float = 0.0,
    ) -> bool:
        """Register a position for thesis drift monitoring.

        Returns False when the guard is unavailable or the registration
        failed. A position that is not registered is a position whose thesis
        can never be invalidated — it silently opts out of the hard-exit
        circuit breaker — so both failure paths are logged at WARNING.
        """
        if self._thesis is None:
            log.warning(
                "ThesisDriftGuard unavailable — %s is NOT registered for drift "
                "monitoring and cannot be hard-exited by thesis", symbol,
            )
            return False
        try:
            from quant_nanggroe.engine.risk.thesis_drift_guard import TradeThesis
            thesis = TradeThesis(
                direction="bullish" if side == "long" else "bearish",
                event_type=event_type,
            )
            self._thesis.register_position(symbol, side, thesis, entry_price)
            return True
        except Exception as e:
            log.warning(
                "Thesis register failed for %s — it will NOT be drift-monitored: %s",
                symbol, e, exc_info=True,
            )
            return False

    def thesis_check(
        self, event_type: str, weather: str = "NEUTRAL_MIXED",
        cot_signal: str = "BALANCED", smt_divergence: bool = False,
    ) -> dict:
        """Run thesis drift check against macro context."""
        if self._thesis is None:
            return {"has_hard_exit": False, "stage_int": 0, "positions": {}}
        return self._thesis.check_all(event_type, weather, cot_signal, smt_divergence)

    def thesis_unregister(self, symbol: str) -> None:
        """Remove a position from thesis monitoring."""
        if self._thesis is not None:
            self._thesis.unregister_position(symbol)

    def thesis_get_status(self) -> dict:
        """Get thesis drift guard diagnostics."""
        if self._thesis is None:
            return {"active": False, "n_positions": 0}
        return self._thesis.get_status()

    # ── Signal filtering ────────────────────────────────────────────────────

    def filter_signals(self, signals: List[Signal]) -> List[Signal]:
        """Remove signals that violate risk rules — ENFORCED BLOCK."""
        if self.is_kill_switch_triggered():
            log.critical("KILL SWITCH ACTIVE: all signals BLOCKED (VETOED)")
            return []
        if self.is_drawdown_breached():
            log.critical("DRAWDOWN BREACHED: buy signals BLOCKED (VETOED)")
            return [s for s in signals if s.side != "buy"]
        return signals

# ---------------------------------------------------------------------------
# AutomatedBacktestRunner
# ---------------------------------------------------------------------------

class AutomatedBacktestRunner:
    """Automated walk-forward backtesting every N cycles.

    After each walk-forward run, results are stored in WalkForwardRegistry
    so ProductionStrategyRunner can filter out decayed / negative-OOS
    strategies before generating live signals.
    """

    # Minimum out-of-sample Sharpe for a strategy to remain eligible.
    WF_MIN_OOS_SHARPE = 0.0

    def __init__(self, db=None):
        self.db = db
        self._engine = None
        self._wf_registry = None
        self.last_run = 0
        self.last_results: Dict[str, Any] = {}
        self._lazy_init()

    def _lazy_init(self):
        try:
            from quant_nanggroe.engine.backtest.engine import BacktestEngine
            self._engine = BacktestEngine()
            log.info("BacktestEngine loaded")
        except Exception as e:
            log.debug(f"No backtest engine: {e}")
        # Lazy-load WalkForwardRegistry
        try:
            from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry
            self._wf_registry = WalkForwardRegistry()
            log.info("WalkForwardRegistry loaded in AutomatedBacktestRunner")
        except Exception as e:
            log.debug(f"WalkForwardRegistry unavailable: {e}")

    @property
    def wf_registry(self):
        """Access the WalkForwardRegistry (may be None)."""
        return self._wf_registry

    def run(self, candles: Dict[str, List], cycle: int,
            force: bool = False, strategies: Optional[Dict[str, Any]] = None) -> bool:
        """Run walk-forward optimization every 100 cycles.

        Args:
            candles: Dict of symbol -> list of OHLCV dicts.
            cycle: Current pipeline cycle number.
            force: Skip the 100-cycle cooldown.
            strategies: Optional dict of name -> strategy instance to
                evaluate.  When provided, signals are generated from each
                strategy and fed into walk-forward analysis.  Results are
                recorded in WalkForwardRegistry.
        """
        if not self._engine:
            return False
        if not force and (cycle - self.last_run) < 100:
            return False

        if len(candles) < 2:
            return False

        log.info("Running automated backtest optimization...")
        self.last_run = cycle
        try:
            import pandas as pd

            # Run walk-forward on primary pairs
            for sym in ("BTCUSDT", "ETHUSDT"):
                data = candles.get(sym, [])
                if len(data) < 200:
                    continue
                df = pd.DataFrame(data)
                if df.empty:
                    continue

                prices = df
                # Build a simple close-price series as the signal baseline
                close_col = "close" if "close" in df.columns else df.columns[0]
                signals = df[[close_col]].rename(columns={close_col: sym})

                result = self._engine.run_walk_forward(
                    prices=prices,
                    signals=signals,
                    train_window=100,
                    test_window=50,
                    # A close-price baseline has no trainable parameters, so
                    # the pre-computed path is safe here; it is opted into
                    # explicitly because the default refuses it (F-08).
                    force_precomputed=True,
                )
                if result:
                    log.info(f"Walk-forward {sym}: {result}")
                    self.last_results[sym] = result

                # ── Per-strategy walk-forward ──────────────────────────
                if strategies and self._wf_registry is not None:
                    self._evaluate_strategies(
                        strategies, prices, sym, close_col,
                    )
            return True
        except Exception as e:
            log.debug(f"Auto-backtest error: {e}")
            return False

    # ── Walk-forward strategy evaluation ────────────────────────────────

    def _evaluate_strategies(
        self,
        strategies: Dict[str, Any],
        prices: Any,
        symbol: str,
        close_col: str,
    ) -> None:
        """Generate per-strategy signals and record walk-forward results."""
        from quant_nanggroe.engine.strategy.registry import WalkForwardResult

        for sname, strat in strategies.items():
            try:
                sig_result = strat.generate_signal(prices)
                if sig_result is None:
                    continue
                # Build a simple signal DataFrame from strategy output
                side = getattr(sig_result, "signal_type", None)
                if side is None:
                    continue
                if hasattr(side, "value"):
                    side = side.value
                direction = 1.0 if str(side) == "buy" else (-1.0 if str(side) == "sell" else 0.0)
                sig_df = prices[[close_col]].copy()
                sig_df.iloc[:, 0] = direction

                wf = self._engine.run_walk_forward(
                    prices=prices,
                    signals=sig_df,
                    train_window=100,
                    test_window=50,
                    # Re-fit the real strategy on every training fold. The
                    # pre-computed constant-direction frame above leaks for any
                    # fitted model and was the default this path silently used.
                    strategy_class=type(strat),
                    strategy_params=dict(getattr(strat, "params", {}) or {}),
                )
                if wf and isinstance(wf, dict):
                    # Record in WalkForwardRegistry
                    try:
                        self._wf_registry.register(sname)  # no-op if exists
                    except Exception:
                        pass  # already registered
                    wr = WalkForwardResult(
                        window_index=wf.get("window_index", self.last_run),
                        train_start=str(wf.get("train_start", "")),
                        train_end=str(wf.get("train_end", "")),
                        test_start=str(wf.get("test_start", "")),
                        test_end=str(wf.get("test_end", "")),
                        train_sharpe=float(wf.get("train_sharpe", 0.0)),
                        test_sharpe=float(wf.get("test_sharpe", wf.get("oos_sharpe", 0.0))),
                        train_return=float(wf.get("train_return", 0.0)),
                        test_return=float(wf.get("test_return", wf.get("oos_return", 0.0))),
                        train_max_dd=float(wf.get("train_max_dd", 0.0)),
                        test_max_dd=float(wf.get("test_max_dd", wf.get("oos_max_dd", 0.0))),
                        parameter_set=wf.get("parameters", {}),
                    )
                    self._wf_registry.record_walk_forward(sname, wr)
                    log.debug("WF recorded for %s: OOS sharpe=%.4f", sname, wr.test_sharpe)
            except Exception as e:
                log.debug(f"WF eval error for {sname}: {e}")

    def is_strategy_viable(self, name: str) -> bool:
        """Check whether a strategy passes walk-forward validation.

        A strategy is viable if:
        - No walk-forward results exist yet (never evaluated → allow by default)
        - Decay is decidable AND the strategy has not decayed
          (train-test gap < 0.5)
        - It has out-of-sample folds AND average OOS Sharpe >= WF_MIN_OOS_SHARPE

        Undecidable is NOT viable. A missing training reference means the
        decay comparison was never made, and a strategy with folds but no OOS
        sharpes was never measured out-of-sample -- neither is evidence of
        viability, so both fail closed. This gates live capital.
        """
        if self._wf_registry is None:
            return True  # no registry → allow all
        meta = self._wf_registry.get(name)
        if meta is None or not meta.walk_forward_results:
            return True  # never evaluated → allow
        # Three-state: None must not fall through to the viability check.
        # `if decayed(...)` is a truthiness test, so unknown would admit.
        if self._wf_registry.decayed(name) is not False:
            return False
        if not meta.oos_sharpes:
            return False  # never measured out-of-sample → not viable
        avg_oos = sum(meta.oos_sharpes) / len(meta.oos_sharpes)
        return avg_oos >= self.WF_MIN_OOS_SHARPE

# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_production_engine(price_provider=None, risk_manager=None, db=None):
    """Factory: creates fully wired production engine components."""
    return {
        "strategy_runner": ProductionStrategyRunner(price_provider, risk_manager),
        "regime": RegimeAwareExecution(),
        "execution": ProductionExecutionManager(db),
        "risk": RiskEnforcer(db),
        "backtest": AutomatedBacktestRunner(db),
    }
