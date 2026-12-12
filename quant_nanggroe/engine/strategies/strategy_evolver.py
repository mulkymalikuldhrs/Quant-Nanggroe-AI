"""Strategy Evolver — Self-Evolve validation gate for QNA.

This is the missing "self-evolve" capability upgrade. MUE-X already generates 
parameter mutations, but they are accepted WITHOUT backtest validation. This 
module adds the gate: mutate → validate via backtest → only promote if improved.

Ponytail: minimal (~150 lines), focused on ONE gap — no framework, just a gate.
"""
from __future__ import annotations

# evidence: oos_evidence required for real evolution
import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin

logger = logging.getLogger(__name__)

@dataclass
class EvolveAttempt:
    """Record of a single evolve attempt: what was tried and whether it won."""
    timestamp: float
    strategy_name: str
    baseline_params: dict[str, Any]
    mutated_params: dict[str, Any]
    metric: str          # e.g. "sharpe", "profit_factor", "win_rate"
    baseline_value: float
    mutated_value: float
    accepted: bool
    reason: str          # why accepted or rejected

@dataclass
class EvolveConfig:
    """Configuration for evolution validation."""
    min_improvement_pct: float = 5.0    # must beat baseline by at least 5%
    validation_bars: int = 500          # bars of recent data for backtest
    max_consecutive_rejects: int = 5    # stop evolving if too many rejects
    history_path: str = "data/evolution_history.json"
    metric: str = "sharpe"       # primary metric for comparison
    dsr_threshold: float = 0.95  # T5: mutated Sharpe must clear DSR (Bailey-LdP)
    dsr_min_obs: int = 30        # below this many OOS obs the DSR is skipped

class StrategyEvolver:
    """Gate that validates strategy mutations before accepting them.

    Usage:
        evolver = StrategyEvolver()
        decision = evolver.evaluate("WyckoffStrategy", baseline_params, mutated_params)
        if decision.accepted:
            # promote mutated params to active
            apply_new_params(decision)
    """

    # Class-level data cache: key = (symbol, period, interval) → DataFrame
    _data_cache: dict[tuple[str, str, str], "pd.DataFrame"] = {}  # noqa: F821

    def __init__(self, config: Optional[EvolveConfig] = None):
        self.config = config or EvolveConfig()
        self._history: list[EvolveAttempt] = []
        self._rejects_in_a_row = 0
        self._load_history()

    # ── Public API ────────────────────────────────────────────────

    def propose_mutation(
        self, strategy_name: str, baseline_params: dict[str, Any]
    ) -> dict[str, Any]:
        """Perturb exactly one numeric baseline parameter.

        The weekly self-improvement gate needs a real mutator; without one it
        refused every TUNE as ``INSUFFICIENT_DATA``. A mutation changes one
        parameter at a time so the walk-forward comparison attributes the
        result to that change rather than to a bundle of edits.

        Raises ``ValueError`` when the baseline carries no numeric parameter:
        a tune that cannot name what it changes is not a tune.
        """
        import os
        import random

        numeric = {
            key: value
            for key, value in baseline_params.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
        if not numeric:
            raise ValueError(
                f"{strategy_name} exposes no numeric parameter to mutate"
            )

        seed = os.environ.get("QNA_EVOLVE_SEED")
        rng = random.Random(int(seed) if seed else time.time_ns())
        key = rng.choice(sorted(numeric))
        current = numeric[key]
        factor = rng.choice((0.8, 0.9, 1.1, 1.2))

        if isinstance(current, int):
            proposed = max(1, int(round(current * factor)))
            if proposed == current:
                proposed = current + 1 if factor >= 1 else max(1, current - 1)
        else:
            proposed = float(current) * factor

        return {**baseline_params, key: proposed}

    def evaluate(
        self,
        strategy_name: str,
        baseline_params: dict[str, Any],
        mutated_params: dict[str, Any],
        *,
        backtest_fn: Optional[callable] = None,
        apply: bool = True,
    ) -> EvolveAttempt:
        """Run a mutated strategy through the validation gate.

        Args:
            strategy_name: Name of the strategy being evolved.
            baseline_params: Current active parameters.
            mutated_params: Proposed new parameters from MUE-X evolution.
            backtest_fn: Optional callable(strategy_name, params) -> dict
                         of metrics. Must return {"sharpe": float, ...}.
                         If None, a real walk-forward backtest is used
                         (via WalkForwardAnalyzer.analyze_strategy).

        Returns:
            EvolveAttempt with accepted=True/False.
        """
        if backtest_fn is None:
            # Phase C: default to REAL backtest, fail-closed. No silent mock.
            backtest_fn = self._real_backtest
        else:
            self._reject_mock_backtest(backtest_fn)

        baseline_metrics = backtest_fn(strategy_name, baseline_params)
        # Fail-closed: if real backtest returns None (failed), reject
        if baseline_metrics is None:
            self._rejects_in_a_row += 1
            return EvolveAttempt(
                timestamp=time.time(), strategy_name=strategy_name,
                baseline_params=baseline_params, mutated_params=mutated_params,
                metric=self.config.metric, baseline_value=0.0, mutated_value=0.0,
                accepted=False, reason="REAL BACKTEST FAILED — reject (fail-closed)")
        mutated_metrics = backtest_fn(strategy_name, mutated_params)
        if mutated_metrics is None:
            self._rejects_in_a_row += 1
            return EvolveAttempt(
                timestamp=time.time(), strategy_name=strategy_name,
                baseline_params=baseline_params, mutated_params=mutated_params,
                metric=self.config.metric, baseline_value=baseline_metrics.get(self.config.metric, 0.0),
                mutated_value=0.0, accepted=False,
                reason="MUTATED BACKTEST FAILED — reject (fail-closed)")

        metric = self.config.metric
        baseline_val = baseline_metrics.get(metric, 0.0)
        mutated_val = mutated_metrics.get(metric, 0.0)

        # Calculate improvement
        if baseline_val == 0:
            improvement_pct = 100.0 if mutated_val > 0 else 0.0
        else:
            improvement_pct = ((mutated_val - baseline_val) / abs(baseline_val)) * 100

        # Decision: must exceed baseline by threshold
        accepted = improvement_pct >= self.config.min_improvement_pct
        dsr_info = ""

        # T5 DSR promotion gate (Bailey & Lopez de Prado): an improvement
        # that is indistinguishable from selection bias must NOT reach live.
        # Disabled with QNA_DSR_GATE=0; skipped when the backtest reports no
        # usable OOS history (documented fallback to improvement-only).
        import os as _os

        _dsr_on = _os.environ.get("QNA_DSR_GATE", "1") == "1"
        _n_obs = int(mutated_metrics.get("n_obs", 0) or 0)
        if accepted and _dsr_on:
            if _n_obs >= self.config.dsr_min_obs:
                from quant_nanggroe.engine.analytics.deflated_sharpe import dsr_gate

                _trials = sum(1 for a in self._history
                              if a.strategy_name == strategy_name) + 1
                _sk = mutated_metrics.get("oos_skew") or 0.0
                _ku = mutated_metrics.get("oos_kurtosis") or 3.0
                _thr = float(_os.environ.get("QNA_DSR_THRESHOLD",
                                             str(self.config.dsr_threshold)))
                _passes, _dsr = dsr_gate(float(mutated_val), _n_obs, _trials,
                                         float(_sk), float(_ku), _thr)
                dsr_info = f" DSR={_dsr:.3f} (trials={_trials}, thr={_thr})"
                if not _passes:
                    accepted = False
            else:
                dsr_info = " DSR skipped (no OOS history)"

        if accepted and not apply:
            # Evaluation-only: an unattended loop may measure a mutation but
            # must not promote it into the live registry by itself. Promotion
            # is a human admission decision (lifecycle ledger), not an
            # evolver side effect.
            reason = (f"{metric}: {baseline_val:.4f} → {mutated_val:.4f} "
                      f"(+{improvement_pct:.1f}%){dsr_info} — EVALUATED_ONLY "
                      "(apply=False: not persisted)")
            accepted = False
        elif accepted:
            reason = (f"{metric}: {baseline_val:.4f} → {mutated_val:.4f} "
                      f"(+{improvement_pct:.1f}%){dsr_info}")
            # Close the loop: persist accepted params so future instances inherit them.
            # A mutation that cannot be persisted is NOT accepted (P1-12): the
            # improvement is real but unrecorded, so promoting it would be an
            # unlogged parameter change.
            try:
                from quant_nanggroe.engine.strategies.registry import StrategyRegistry
                StrategyRegistry.update_params(
                    strategy_name, mutated_params, actor="strategy_evolver")
            except Exception as exc:  # noqa: BLE001 - unpersisted mutation must not pass
                accepted = False
                self._rejects_in_a_row += 1
                reason = (
                    f"{metric}: {baseline_val:.4f} → {mutated_val:.4f} "
                    f"(+{improvement_pct:.1f}%){dsr_info} — PERSIST_FAILED: {exc}"
                )
                logger.warning(
                    "EVOLVE REJECTED (persist failed) — '%s': %s", strategy_name, exc)
            else:
                self._rejects_in_a_row = 0
                logger.info("EVOLVE ACCEPTED — '%s' params updated in registry", strategy_name)
        else:
            reason = (f"{metric}: {baseline_val:.4f} → {mutated_val:.4f} "
                      f"({improvement_pct:+.1f}%, need >{self.config.min_improvement_pct}%){dsr_info}")
            self._rejects_in_a_row += 1

        attempt = EvolveAttempt(
            timestamp=time.time(),
            strategy_name=strategy_name,
            baseline_params=baseline_params,
            mutated_params=mutated_params,
            metric=metric,
            baseline_value=baseline_val,
            mutated_value=mutated_val,
            accepted=accepted,
            reason=reason,
        )

        self._history.append(attempt)
        self._persist_history(attempt)

        # Halt evolution if too many consecutive rejects
        if self._rejects_in_a_row >= self.config.max_consecutive_rejects:
            self._log_halt(strategy_name)

        return attempt

    def get_history(self, strategy_name: Optional[str] = None) -> list[EvolveAttempt]:
        """Get evolution history, optionally filtered by strategy."""
        if strategy_name:
            return [a for a in self._history if a.strategy_name == strategy_name]
        return list(self._history)

    def get_stats(self) -> dict:
        """Summary statistics for the evolver."""
        total = len(self._history)
        accepted = sum(1 for a in self._history if a.accepted)
        return {
            "total_attempts": total,
            "accepted": accepted,
            "rejected": total - accepted,
            "accept_rate_pct": round(accepted / total * 100, 1) if total else 0.0,
            "consecutive_rejects": self._rejects_in_a_row,
            "max_consecutive_rejects": self.config.max_consecutive_rejects,
            "halted": self._rejects_in_a_row >= self.config.max_consecutive_rejects,
        }

    # ── Internal ──────────────────────────────────────────────────

    @staticmethod
    def _reject_mock_backtest(backtest_fn: callable) -> None:
        """Refuse mock/double evidence at the evolution gate.

        Real-only means the improvement that promotes parameters was measured
        on market data. A mock returns whatever the test scripted, so accepting
        it would promote parameters on fabricated metrics. Detection is
        structural (``unittest.mock`` module, mock class names, or a recorder
        attribute such as ``assert_called_once``), not name-based.
        """
        module = getattr(backtest_fn, "__module__", "") or ""
        cls_name = type(backtest_fn).__name__
        looks_like_mock = (
            module.startswith("unittest.mock")
            or cls_name in {"Mock", "MagicMock", "AsyncMock", "NonCallableMock", "MagicMockProxy"}
            or any(hasattr(backtest_fn, attr) for attr in
                   ("assert_called", "assert_called_once", "mock_calls"))
        )
        if looks_like_mock:
            raise ValueError(
                "mock backtest rejected: evolution gate requires real OOS "
                f"evidence (got {cls_name} from {module or 'unknown module'})"
            )

    def _real_backtest(self, name: str, params: dict) -> dict | None:
        """Phase C: real walk-forward backtest via the strategy's own signals.
        
        Uses WalkForwardAnalyzer.analyze_strategy() to instantiate the real
        strategy per fold and generate its actual signals — no placebo momentum.
        Returns aggregate OOS Sharpe as the primary fitness metric.
        Fail-closed: returns None if anything fails.
        """
        try:
            import warnings

            import pandas as pd
            import yfinance as yf
            warnings.filterwarnings("ignore")

            # Ponytail: cache fetched data so baseline + mutated calls
            # (and repeated evolutions) share one download.
            sym = "EURUSD=X"
            cache_key = (sym, "1mo_15m")
            cached = self._data_cache.get(cache_key)
            if cached is not None and len(cached) > 0:
                df = cached
            else:
                df = yf.Ticker(sym).history(period="1mo", interval="15m")
                if df is None or df.empty:
                    cache_key = (sym, "6mo_1d")
                    cached = self._data_cache.get(cache_key)
                    if cached is not None and len(cached) > 0:
                        df = cached
                    else:
                        df = yf.Ticker(sym).history(period="6mo", interval="1d")
                if df is not None and not df.empty:
                    self._data_cache[cache_key] = df
            if df is None or df.empty:
                return None

            # Flatten MultiIndex columns (yfinance returns MultiIndex for FX)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            # Get the real strategy class from the registry
            from quant_nanggroe.engine.strategies.base import StrategyParameters
            from quant_nanggroe.engine.strategies.registry import StrategyRegistry

            strategy_class = StrategyRegistry.get(name)
            if strategy_class is None:
                logger.error("Strategy '%s' not found in registry", name)
                return None

            # Set up backtest engine and walk-forward analyzer
            from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine
            from quant_nanggroe.engine.backtest.walk_forward import WalkForwardAnalyzer

            med_delta = df.index.to_series().diff().median()
            bars_per_year = int(pd.Timedelta(days=365) / med_delta) if med_delta is not None and med_delta.total_seconds() > 0 else 35040

            engine = BacktestEngine(BacktestConfig(
                initial_capital=10000.0,
                commission_rate=0.001,
                slippage_bps=5.0,
                bars_per_year=bars_per_year,
            ))

            n_bars = len(df)
            train_window = max(120, int(n_bars * 0.6))
            test_window = max(60, int(n_bars * 0.2))
            if train_window + test_window >= n_bars:
                return None

            analyzer = WalkForwardAnalyzer(
                engine=engine,
                train_window=train_window,
                test_window=test_window,
                mode="rolling",
                min_observations=60,
            )

            # Walk-forward with per-fold strategy re-fit — eliminates lookahead bias
            wf_result = analyzer.analyze_strategy(
                prices=df,
                strategy_class=strategy_class,
                strategy_params={"parameters": StrategyParameters(params=params)},
                purge_gap=5,
                embargo=3,
            )

            windows = wf_result.get("windows", [])
            if not windows:
                return None

            aggregate = wf_result.get("aggregate", {})
            oos_sharpe = aggregate.get("avg_oos_sharpe", 0.0)
            oos_return = aggregate.get("avg_oos_return", 0.0)
            oos_max_dd = aggregate.get("avg_oos_max_dd", 0.0)
            oos_win_rate = aggregate.get("win_rate", 0.0)

            # Profit factor from OOS fold returns
            oos_returns_list = [w.out_of_sample_return for w in windows]
            pos = sum(r for r in oos_returns_list if r > 0) or 0.0
            neg = abs(sum(r for r in oos_returns_list if r < 0)) or 0.0
            profit_factor = pos / neg if neg > 0 else (10.0 if pos > 0 else 1.0)


            oos_n = len(oos_returns_list)
            _skew = _kurt = None
            if oos_n >= 4:
                _mean = sum(oos_returns_list) / oos_n
                _var = sum((r - _mean) ** 2 for r in oos_returns_list) / oos_n
                if _var > 0:
                    _m3 = sum((r - _mean) ** 3 for r in oos_returns_list) / oos_n
                    _m4 = sum((r - _mean) ** 4 for r in oos_returns_list) / oos_n
                    _skew = _m3 / (_var ** 1.5)
                    _kurt = _m4 / (_var ** 2)
            return {
                "sharpe": oos_sharpe,
                "profit_factor": profit_factor,
                "win_rate": oos_win_rate,
                "total_return_pct": oos_return * 100,
                "max_drawdown_pct": oos_max_dd * 100,
                "n_folds": len(windows),
                # T5: OOS bar count + shape for the DSR promotion gate.
                "n_obs": len(windows) * test_window,
                "oos_skew": _skew,
                "oos_kurtosis": _kurt,
            }
        except Exception as e:
            logger.error("Real backtest failed for %s: %s", name, e)
            return None

    def _persist_history(self, attempt: EvolveAttempt) -> None:
        """Append attempt to JSON history file."""
        path = Path(self.config.history_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.exists():
                data = json.loads(path.read_text())
            else:
                data = []
            data.append(asdict(attempt))
            path.write_text(json.dumps(data, indent=2, default=str))
        except Exception:
            pass  # non-fatal persistence failure

    def _load_history(self) -> None:
        """Replay history on init to reconstruct consecutive-reject counter."""
        path = Path(self.config.history_path)
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text())
            for entry in data[-100:]:  # only check recent history
                if not entry.get("accepted", False):
                    self._rejects_in_a_row += 1
                else:
                    self._rejects_in_a_row = 0
        except Exception:
            pass

    def _log_halt(self, strategy_name: str) -> None:
        """Log when evolution halts due to too many rejects."""
        msg = (
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] EVOLVE HALTED for "
            f"{strategy_name}: {self._rejects_in_a_row} consecutive rejects "
            f"(limit {self.config.max_consecutive_rejects}). Manual review needed."
        )
        # Also record as a file for cron monitoring
        with Path("data/evolve_halt_warnings.txt").open("a") as f:
            f.write(msg + "\n")

    def check_take_profit(self, entry_price: float, current_price: float, side: str = "LONG") -> bool:
        """Check if take profit target is reached."""
        if side == "LONG":
            return current_price >= entry_price * (1 + self.take_profit_pct / 100)
        return current_price <= entry_price * (1 - self.take_profit_pct / 100)

    def check_stop_loss(self, entry_price: float, current_price: float, side: str = "LONG") -> bool:
        """Check if stop loss is triggered."""
        if side == "LONG":
            return current_price <= entry_price * (1 - self.stop_loss_pct / 100)
        return current_price >= entry_price * (1 + self.stop_loss_pct / 100)

    def calculate_exit_price(self, entry_price: float, side: str = "LONG", 
                              target: str = "take_profit") -> float:
        """Calculate exit price based on strategy type."""
        pct = self.take_profit_pct if target == "take_profit" else self.stop_loss_pct
        if side == "LONG":
            return entry_price * (1 + pct / 100) if target == "take_profit" else entry_price * (1 - pct / 100)
        return entry_price * (1 - pct / 100) if target == "take_profit" else entry_price * (1 + pct / 100)

    def trailing_stop_update(self, entry_price: float, current_price: float, 
                              trailing_pct: float = 1.0) -> float:
        """Update trailing stop price."""
        if current_price > entry_price:
            return current_price * (1 - trailing_pct / 100)
        return entry_price * (1 - trailing_pct / 100)

    def dynamic_position_exit(self, position: dict, market_volatility: float) -> str:
        """Determine exit decision based on market conditions."""
        if market_volatility > self.max_volatility:
            return "EXIT_IMMEDIATE"
        if position.get("pnl_pct", 0) > self.take_profit_pct:
            return "EXIT_TAKE_PROFIT"
        if position.get("pnl_pct", 0) < -self.stop_loss_pct:
            return "EXIT_STOP_LOSS"
        return "HOLD"

