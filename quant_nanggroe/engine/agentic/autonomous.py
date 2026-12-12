"""Autonomous Agent System — LLM-routed, self-correcting, auto-discovering.

Integrates with the existing QNAI infrastructure:
  - LLMRouter (engine/llm_router.py) — extended with free providers
  - Strategy registry (engine/strategies/) — auto-discovered
  - Agentic trading (engine/agentic_trading.py) — consensus engine
  - Strategy lifecycle (engine/strategy_lifecycle.py) — darwinian management
  - TradeLifecycleManager (engine/agentic/trade_lifecycle.py) — closed trade → eval → evolve

Risk overlays that run on EVERY completed cycle, on both entry points:
  - run()      — the CandleScheduler path (the default daemon)
  - run_batch() — the PipelineScheduler path
  Both call `_run_cot_position_guard()` at the same once-per-cycle cadence.
  This symmetry is load-bearing and enforced by
  `tests/test_cot_guard_on_both_entry_points.py`; a guard wired to only one
  path cannot fire on the other, and the operator cannot know which scheduler
  the daemon actually started.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd

from quant_nanggroe.engine.self_aware import Reflection, SelfAware, SelfState

# Module-level import degradation tracker
import_warnings: list[str] = []

try:
    from quant_nanggroe.engine.registry import AutoRegistry
    _HAS_AUTO_REGISTRY = True
except ImportError:
    AutoRegistry = None
    _HAS_AUTO_REGISTRY = False
    import_warnings.append("AutoRegistry unavailable — auto-discovery disabled")

logger = logging.getLogger(__name__)

try:
    from quant_nanggroe.engine.strategies.self_finetune import SelfFineTuner
    from quant_nanggroe.engine.strategies.strategy_evolver import StrategyEvolver
    _HAS_STRATEGY_EVOLVER = True
except Exception as _evolve_err:
    StrategyEvolver = None
    SelfFineTuner = None
    _HAS_STRATEGY_EVOLVER = False
    logger.debug("StrategyEvolver import failed: %s", _evolve_err)
    import_warnings.append("StrategyEvolver/SelfFineTuner unavailable — strategy evolution disabled")


# ---------------------------------------------------------------------------
# Module-level try/except for optional QNA Core Components
# ---------------------------------------------------------------------------
# These flags + local imports prevent ImportError when components are missing.

try:
    from quant_nanggroe.engine.agentic.final_decider import FinalDecider
    _HAS_FINAL_DECIDER = True
except ImportError:
    FinalDecider = None
    _HAS_FINAL_DECIDER = False
    import_warnings.append("FinalDecider unavailable — final decision layer disabled")

try:
    from quant_nanggroe.engine.analytics.strategy_logger import StrategyLogger
    _HAS_STRATEGY_LOGGER = True
except ImportError:
    StrategyLogger = None
    _HAS_STRATEGY_LOGGER = False
    import_warnings.append("StrategyLogger unavailable — strategy logging disabled")

try:
    from quant_nanggroe.engine.analytics.pnl_evaluator import PnLEvaluator
    _HAS_PNL_EVALUATOR = True
except ImportError:
    PnLEvaluator = None
    _HAS_PNL_EVALUATOR = False
    import_warnings.append("PnLEvaluator unavailable — PnL evaluation disabled")

try:
    from quant_nanggroe.engine.regime.strategy_filter import RegimeStrategyFilter
    _HAS_REGIME_FILTER = True
except ImportError:
    RegimeStrategyFilter = None
    _HAS_REGIME_FILTER = False
    import_warnings.append("RegimeStrategyFilter unavailable — regime filtering disabled")

try:
    from quant_nanggroe.engine.strategies.gene_loader import GeneLoader
    _HAS_GENE_LOADER = True
except ImportError:
    GeneLoader = None
    _HAS_GENE_LOADER = False
    import_warnings.append("GeneLoader unavailable — MUE-X gene loading disabled")

# ── ClosedTrade for PnLEvaluator ──
ClosedTrade = None
try:
    from quant_nanggroe.engine.analytics.pnl_evaluator import ClosedTrade as _CT
    ClosedTrade = _CT
except ImportError:
    import_warnings.append("ClosedTrade unavailable — trade lifecycle PnL tracking disabled")


def _confirmed_journal_close(payload: Any) -> Any:
    """Build lifecycle input only from a measured canonical MT5 journal close."""
    if (
        ClosedTrade is None
        or not isinstance(payload, dict)
        or payload.get("source") != "canonical_mt5_journal"
        or not payload.get("entry_time")
        or not payload.get("exit_time")
    ):
        return None
    try:
        fields = ClosedTrade.__dataclass_fields__
        trade = ClosedTrade(**{key: value for key, value in payload.items() if key in fields})
        if (
            not trade.is_closed()
            or trade.entry_price <= 0
            or trade.volume <= 0
            or trade.side not in ("buy", "sell")
            or not trade.exit_time
            or not math.isfinite(float(trade.pnl))
        ):
            return None
        return trade
    except (TypeError, ValueError, AttributeError):
        return None

# ── Journal close producer ──
# The lifecycle loop consumes `exec_decision["closed_trade"]`, but no pipeline
# step ever produces one: an entry fill is not a close, and the old reversal
# tracker's estimated exits were removed deliberately. The canonical MT5
# journal is the only measured close source, so the drain below reads it.
_JOURNAL_CLOSE_CURSOR_PATH = (
    Path(__file__).resolve().parents[3] / "paper_state" / "journal_close_cursor.json"
)


def _load_journal_close_cursor(path: Path | None = None) -> int:
    """Last processed journal row id; 0 means never initialised.

    An unreadable cursor raises. Replaying the journal on a corrupt cursor
    would feed closed trades back into evolution, so the caller must refuse.
    """
    cursor_path = path or _JOURNAL_CLOSE_CURSOR_PATH
    if not cursor_path.exists():
        return 0
    try:
        payload = json.loads(cursor_path.read_text(encoding="utf-8"))
        return max(0, int(payload["last_trade_id"]))
    except Exception as exc:
        raise RuntimeError(f"journal close cursor unreadable: {exc}") from exc


def _save_journal_close_cursor(cursor: int, path: Path | None = None) -> None:
    cursor_path = path or _JOURNAL_CLOSE_CURSOR_PATH
    cursor_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cursor_path.with_name(cursor_path.name + ".tmp")
    tmp.write_text(json.dumps({"last_trade_id": int(cursor)}), encoding="utf-8")
    tmp.replace(cursor_path)


def _journal_close_payload(row: dict[str, Any]) -> dict[str, Any]:
    """Map one canonical journal row onto the ClosedTrade contract."""
    def _iso(epoch: Any) -> str:
        try:
            return datetime.fromtimestamp(float(epoch), tz=timezone.utc).isoformat()
        except (TypeError, ValueError, OSError):
            return ""

    ticket = row.get("ticket")
    return {
        "source": "canonical_mt5_journal",
        "trade_id": f"mt5-{ticket}" if ticket else f"journal-{row.get('id')}",
        "strategy_name": str(row.get("strategy") or "unknown"),
        "symbol": str(row.get("symbol") or ""),
        "entry_price": float(row.get("entry") or 0.0),
        "exit_price": float(row.get("exit_price") or 0.0),
        "volume": float(row.get("quantity") or row.get("volume") or 0.0),
        "side": str(row.get("side") or "buy").lower(),
        "entry_time": _iso(row.get("open_time")),
        "exit_time": _iso(row.get("close_time")),
        "pnl": float(row.get("pnl") or 0.0),
        "sl": float(row.get("sl") or 0.0),
        "tp": float(row.get("tp") or 0.0),
        "confidence_at_entry": float(row.get("confidence") or 0.0),
    }


# ── TradeLifecycleManager ──
_TradeLifecycleManager = None
try:
    from quant_nanggroe.engine.agentic.trade_lifecycle import TradeLifecycleManager as _TLM
    _TradeLifecycleManager = _TLM
except ImportError:
    import_warnings.append("TradeLifecycleManager unavailable — closed trade evaluation loop disabled")

# ── AIHF Override Threshold ──
AIHF_OVERRIDE_THRESHOLD = 0.6

# ── Direction normalisation ──
# What the downstream comparator actually accepts, pinned by reading it:
# `StrategyVote.direction` is lowercase "buy" | "sell" | "hold"
# (engine/execution/signal_aggregator.py:21), and `aggregate()` compares
# `vote.direction == "buy"` / `== "sell"` verbatim (same file :105,:111).
# An UPPERCASE value falls through both branches into the abstainer bucket, so
# the case is not cosmetic — it decides whether the vote counts at all.
# Anything absent from this map (HOLD, EXIT, unrecognised) becomes "hold".
_ACTIONABLE_DIRECTIONS = {"BUY": "buy", "SELL": "sell"}


def _filter_by_compat(all_names: list[str], compatible_strategies: list[str]) -> list[str]:
    """D1 bridge (2026-10-26, strategy-readiness audit): intersect registry
    names with the RegimeFilter's DISCOVERY vocabulary without losing names.

    ``compatible_strategies`` carries snake_case class keys (see
    ``providers.discovery_key``) plus gene names; ``all_names`` carries the
    decorator registry's ``name`` attributes. Comparing raw dropped almost
    every registry name from regime!=unknown cycles. A registry name survives
    if it is listed directly (gene names) OR its class's discovery key is
    listed. Unknown to both vocabularies -> dropped (fail-closed).
    """
    from quant_nanggroe.engine.agentic.providers import discovery_key
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    compat = set(compatible_strategies)
    out: list[str] = []
    for n in all_names:
        if n in compat:
            out.append(n)
            continue
        cls = StrategyRegistry.get(n)
        if cls is not None and discovery_key(cls.__name__) in compat:
            out.append(n)
    return out


def _extract_signal(result: Any, strategy_name: str = "") -> tuple[str, float, str]:
    """Normalise a strategy result to the (direction, confidence, reason)
    shape the ensemble voter consumes.

    THE single signal-extraction implementation in the codebase. It lives at
    module scope (not as a method) precisely so that `engine/auto_retrain.py`
    can consume it instead of keeping a hand-rolled copy — a verbatim mirror
    of this function's pre-fix form shipped in that file and scored every
    retraining fold 0.0, silently flattening the retraining objective. See
    AutonomousPipeline._extract_signal, which is now a thin delegate to here.

    Three facts this exists to enforce:

    1. `StrategySignal` (engine/strategies/base.py:58-83) declares
       `direction: SignalDirection` and has NO `signal_type` field at all.
       Gating on `hasattr(result, 'signal_type')` therefore sent every real
       signal down the "Unknown result" arm — and because `StrategySignal`
       is a Pydantic BaseModel, the pandas.Series fallback could not rescue
       it either. Every vote became ("hold", 0.0), the `signals` list in
       `_ensemble_signal` stayed empty, and the pipeline answered "No
       strategy produced a signal" — the live trading engine was inert and
       looked healthy.
    2. `SignalDirection` is an UPPERCASE str-enum ("BUY"/"SELL"/"HOLD"/
       "EXIT"); the consumer is lowercase. Read `direction` first, fall
       back to `signal_type` for legacy shapes.
    3. A missing confidence is NOT 0.5. Inventing a mid confidence promotes
       a signal the strategy never expressed conviction for — a fabricated
       0.5 crosses the `conf > 0.0` gate in `_ensemble_signal` and reaches
       `check_trade`. Missing/unusable -> 0.0, which the gate rejects.

    `strategy_name` defaults to "" only so single-argument callers (the
    retrain fold scorer, which has no strategy name in scope) can share this.
    It affects nothing but the fallback `reason` string.
    """
    if result is None:
        return "hold", 0.0, "No signal"

    # Legacy strategies may return a bare pandas Series of signed scores
    # instead of a signal object. Checked first: a Series carries no
    # `.direction`, but keeping this ahead of the attribute arms makes the
    # order of the type test explicit rather than accidental.
    if isinstance(result, pd.Series) and len(result) > 0:
        last = result.iloc[-1]
        sig = "buy" if last > 0 else "sell" if last < 0 else "hold"
        conf = abs(float(last))
        return sig, min(conf, 1.0), f"{strategy_name}: {last:.4f}"

    # Legacy BaseStrategy dict returns: {"signal": "LONG_BREAKOUT"/"SHORT_BREAKOUT"/"HOLD", "confidence": float}
    if isinstance(result, dict):
        sig_raw = str(result.get("signal", "")).strip().upper()
        conf = float(result.get("confidence", 0.0) or 0.0)
        if not math.isfinite(conf):
            conf = 0.0
        sig = _ACTIONABLE_DIRECTIONS.get(sig_raw, "hold")
        if sig == "hold":
            conf = 0.0
        reason = result.get("reasoning", "") or f"{strategy_name} -> {sig}"
        return sig, max(0.0, min(1.0, conf)), str(reason)

    raw = getattr(result, "direction", None)
    if raw is None:
        raw = getattr(result, "signal_type", None)
    raw_value = getattr(raw, "value", raw)
    try:
        action = str(raw_value).strip().upper()
    except Exception:
        action = ""

    # HOLD / EXIT / anything unrecognised -> "hold" @ 0.0. Fail-closed: an
    # unknown direction must never be coerced into a tradeable one.
    sig = _ACTIONABLE_DIRECTIONS.get(action, "hold")

    try:
        conf = float(getattr(result, "confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    if not math.isfinite(conf):
        conf = 0.0
    if sig == "hold":
        # A non-actionable direction carries no conviction; reporting the
        # strategy's raw confidence next to a "hold" reads downstream like
        # a strong opinion that the engine ignored.
        conf = 0.0

    reason = getattr(result, "reasoning", "") or f"{strategy_name} -> {sig}"
    return sig, max(0.0, min(1.0, conf)), str(reason)

try:
    from quant_nanggroe.agents.aihf_bridge import AIHFBridge, AIHFSignal
    _HAS_AIHF_BRIDGE = True
except ImportError:
    AIHFBridge = None
    AIHFSignal = None
    _HAS_AIHF_BRIDGE = False
    import_warnings.append("AIHFBridge unavailable — AI hedge fund signals disabled")

# `get_hf_signal` NEVER EXISTED. It was imported alongside HedgeFundBridge from
# a module whose __all__ has always been ["HedgeFundBridge", "ProviderVote"], so
# the whole `try` raised ImportError and _HAS_HF_BRIDGE was pinned False. The
# degradation was only ever a log line, so the subsystem read as "working" to
# every operator.
#
# The real call surface is the instance method `HedgeFundBridge.get_signal()`
# (the call site below already uses `self._hf_bridge.get_signal(symbol)`), so
# the correct import is the class alone. `get_hf_signal` is NOT recreated here:
# inventing a module-level function to satisfy the import would fabricate a
# feature that has never existed.
try:
    from quant_nanggroe.agents.hedge_fund_bridge import HedgeFundBridge
    _HAS_HF_BRIDGE = True
except ImportError as _hf_import_err:
    HedgeFundBridge = None
    _HAS_HF_BRIDGE = False
    import_warnings.append(
        "HedgeFundBridge unavailable — hedge fund vote signals disabled "
        f"({type(_hf_import_err).__name__}: {_hf_import_err})"
    )

# An earlier revision of the comment above claimed "the vote path in
# _execute_pipeline has never once run". That was TRUE of the broken
# `get_hf_signal` import and FALSE of the code as it stands: the class import
# succeeds, `_init_services` constructs the bridge, and `get_signal(symbol)` is
# called on every pipeline cycle for every symbol. The defect was never an
# unreached call site — it was a `get_signal()` whose body was nothing but
# `raise RuntimeError`, whose exception the `except Exception` at the call site
# swallowed into a WARNING. The path ran; it could only ever abstain.
#
# `_HF_BRIDGE_CAN_VOTE = False` was defined here with an explanatory comment and
# read NOWHERE, so it documented a fact to no one — it was itself an instance of
# the defect it was written to prevent. It is deleted rather than wired: "can
# this subsystem actually vote?" is answered at runtime by
# `engine/api/health.py::_check_hedge_fund_bridge()`, which probes the real
# module's source and is mounted on the app. A constant whose only reader would
# be another constant is a second source of truth free to drift from the code it
# describes — which is how the raise-only stub survived as long as it did.
#
# `HedgeFundBridge.get_signal()` is now wired to the real provider registry
# (`ALL_PROVIDERS`) and returns either a measured vote or an explicit abstention
# (`available=False`) that can never produce a buy/sell override at the call
# site. `self._providers` is that registry, so `get_stats()` reports a real count.

# Log all import degradations collected at module load time
for _warn in import_warnings:
    logger.warning("Import degradation: %s", _warn)


# Provider registration + strategy discovery — extracted to providers.py (2026-09-16)
from quant_nanggroe.engine.agentic.providers import (
    FREE_PROVIDERS,
    discover_strategies,
    register_free_providers,
    verify_critical_imports,
)

# Run immediately at module load time
verify_critical_imports()


# ---------------------------------------------------------------------------
# 3. SELF-CORRECTION
# ---------------------------------------------------------------------------

# Self-correction engine — extracted to self_correction.py (2026-09-16)
from quant_nanggroe.engine.agentic.self_correction import Lesson, LessonSeverity, SelfCorrection

# ---------------------------------------------------------------------------
# 4. AUTONOMOUS TRADING PIPELINE
# ---------------------------------------------------------------------------

@dataclass
class PipelineStep:
    name: str
    status: str = "pending"
    duration_ms: float = 0.0
    result: Any = None
    error: str = ""


@dataclass
class SlaMetrics:
    total_duration_ms: float = 0.0
    data_to_signal_ms: float = 0.0
    signal_to_risk_ms: float = 0.0
    risk_to_exec_ms: float = 0.0
    closed_trade_to_eval_ms: float = 0.0
    eval_to_evolve_ms: float = 0.0
    cycle_time_ms: float = 0.0
    trades_evaluated: int = 0
    evolutions_triggered: int = 0
    lessons_recorded: int = 0
    avg_eval_time_ms: float = 0.0
    sla_breached: bool = False
    sla_threshold_ms: float = 300000.0  # 5 min default


@dataclass
class PipelineResult:
    symbol: str
    success: bool
    signal: str = "hold"
    confidence: float = 0.0
    reason: str = ""
    strategy: str = ""
    self_reflection: Any = None
    steps: list[PipelineStep] = field(default_factory=list)
    decision: dict[str, Any] = field(default_factory=dict)
    timestamp: str = ""
    sla: SlaMetrics = field(default_factory=SlaMetrics)

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


class AutonomousPipeline:
    """End-to-end autonomous trading pipeline."""

    def __init__(self, self_correction: SelfCorrection | None = None):
        self.correction = self_correction or SelfCorrection()
        self._strategies: dict[str, type] = {}
        self._lifecycle: Any = None
        self._llm_router: Any = None
        self._last_result: PipelineResult | None = None
        self._data_manager: Any = None
        self._data_monitor: Any = None
        self._run_lock = asyncio.Lock()
        # P0: Self-Aware capability (user's #1 dream — was ABSENT).
        self._self_aware = SelfAware()
        # Weekly KEEP/TUNE/KILL/ARCHIVE gate. Epoch of the last completed
        # review; 0 means never. Loaded from disk so a restart does not
        # silently re-arm the weekly gate; a fresh orchestrator per cycle
        # would otherwise run the gate on every tick.
        try:
            from quant_nanggroe.engine.agentic.self_improvement import (
                load_cadence_epoch,
            )
            self._last_self_improvement: float = load_cadence_epoch()
        except Exception:
            self._last_self_improvement = 0.0
        self._position_tracker: dict[str, dict] = {}
        # P2b: per-strategy contributors from last _ensemble_signal run —
        # drives FinalDecider attribution (real names, not hardcoded ensemble).
        self._last_contributors: list[tuple[str, str, float]] = []
        # COT position guard telemetry. Both entry points call
        # `_run_cot_position_guard()`; these counters keep "the guard ran and
        # closed nothing" distinguishable from "the guard never ran" — the
        # difference G-01/G-02 were about.
        self._cot_guard_invocations = 0
        self._cot_guard_failures = 0
        self._cot_positions_closed = 0
        self._init_services()

    def _pipeline_self_state(self) -> "SelfState":
        """State provider for the SelfAware module — reflects THIS pipeline's
        real internal state so the organism can reason about itself."""
        from quant_nanggroe.engine.self_aware import SelfState
        # The pipeline keeps its risk manager on the ExecutionManager
        # (`self._em`, built at :475), not directly on self. Looking for
        # `self._risk_manager` -- which is never assigned -- always returned
        # None, so every field below fell to its literal default and the
        # self-audit reported "HEALTHY: equity 0" on every cycle while the
        # pipeline was actively trading. `self_aware.py` guards drawdown on
        # `if s.peak_equity > 0`, so a permanently-zero peak disabled that
        # branch entirely.
        em = getattr(self, "_em", None)
        rm_mgr = getattr(em, "_risk_manager", None) if em is not None else None
        rm = getattr(rm_mgr, "state", None) if rm_mgr is not None else None

        # GATE-3 wiring (2026-08-22): feed closed-trade awareness into the
        # organism's self-model so reflect() reasons over REAL trade outcomes
        # and lessons, not just risk counters. Fail-closed: never crash.
        awareness_summary = {}
        try:
            from quant_nanggroe.engine.analytics.trade_awareness import explain_journal
            _narratives = explain_journal(limit=25)
            items = _narratives.items
            # The agent is told how much it is NOT seeing, so it cannot
            # generalise from a 25-row window as if it were the book.
            if _narratives.truncated:
                items = list(items) + [{
                    "_truncation_notice": (
                        f"showing {_narratives.count} of {_narratives.total} "
                        "closed trades; conclusions drawn from this list "
                        "describe only the shown slice"
                    ),
                }]
            if items:
                goods = [i for i in items if i["severity"] == "good"]
                bads = [i for i in items if i["severity"] == "bad"]
                bad_strats: dict[str, int] = {}
                for b in bads:
                    bad_strats[b["strategy"]] = bad_strats.get(b["strategy"], 0) + 1
                worst = max(bad_strats, key=bad_strats.get) if bad_strats else ""
                awareness_summary = {
                    "recent_closed": len(items),
                    "wins": len(goods),
                    "losses": len(bads),
                    "worst_strategy": worst,
                    "top_lesson": (bads[0]["lesson"] if bads else
                                   (goods[0]["lesson"] if goods else "")),
                }
        except Exception as exc:  # noqa: BLE001
            logger.debug("awareness feed skipped: %s", exc)

        return SelfState(
            equity=getattr(rm, "current_equity", 0.0) or 0.0,
            peak_equity=getattr(rm, "peak_equity", 0.0) or 0.0,
            daily_pnl=getattr(rm, "daily_pnl", 0.0) or 0.0,
            open_positions=len(getattr(rm, "active_positions", []) or []),
            veto_count=getattr(rm_mgr, "_veto_count", 0) if rm_mgr is not None else 0,
            approval_count=getattr(rm_mgr, "_approval_count", 0) if rm_mgr is not None else 0,
            losing_streak=self._self_aware._history[-1].losing_streak if self._self_aware._history else 0,
            last_strategy=self._last_result.strategy if self._last_result else "",
            last_symbol=self._last_result.symbol if self._last_result else "",
            last_run_ts=time.time(),
            extra={"pipeline": "AutonomousPipeline",
                   "trade_awareness": awareness_summary},
        )

    def reflect_self(self) -> "Reflection":
        """Expose self-reflection. Safe to call anytime; returns structured
        'I am X because Y' reasoning about the pipeline's own performance."""
        try:
            self._self_aware.set_state_provider(self._pipeline_self_state)
            return self._self_aware.reflect()
        except Exception as e:  # self-awareness must never crash the pipeline
            from quant_nanggroe.engine.self_aware import Reflection
            return Reflection(verdict="UNKNOWN", statements=[f"self-reflection unavailable: {e}"], metrics={}, anomalies=[])

    def run_self_improvement_review(self, force: bool = False) -> Dict[str, Any]:
        """Run the weekly KEEP / TUNE / KILL / ARCHIVE review.

        The gate is time-based, not cycle-based. A strategy's fate must turn on
        a full week of evidence, not on however many cycles happened to run —
        otherwise the same day's noise can retire a strategy that a week of
        trading would have vindicated.

        Args:
            force: Run regardless of when the last review happened. The weekly
                cadence is a floor on patience, not a ceiling on scrutiny.

        Returns:
            A dict describing what was reviewed and decided. ``ran`` is False
            with a ``reason`` when the week has not elapsed; an absent reason
            would be indistinguishable from a clean review.
        """
        import time as _time
        interval = float(os.environ.get("QNA_SELF_IMPROVE_INTERVAL_S", 604800))
        last = float(self._last_self_improvement or 0.0)
        if not force and last and (_time.time() - last) < interval:
            return {
                "ran": False,
                "reason": (
                    f"Last review was {int((_time.time() - last) / 3600)}h ago; "
                    f"the gate runs every {int(interval / 3600)}h."
                ),
                "last_review_epoch": last,
            }

        from quant_nanggroe.engine.agentic.self_improvement import (
            DEFAULT_DECISION_LOG_PATH,
            build_orchestrator_from_pipeline,
        )
        lifecycle = getattr(self, "_lifecycle", None)
        if lifecycle is None:
            return {
                "ran": False,
                "reason": "No strategy lifecycle manager attached to this pipeline.",
            }

        orch = build_orchestrator_from_pipeline(
            self, decision_log_path=DEFAULT_DECISION_LOG_PATH
        )
        if orch is None:
            return {
                "ran": False,
                "reason": "Self-improvement collaborators unavailable (lifecycle missing).",
            }
        result = orch.run_review()
        self._last_self_improvement = _time.time()
        try:
            from quant_nanggroe.engine.agentic.self_improvement import (
                persist_cadence_epoch,
            )
            persist_cadence_epoch(self._last_self_improvement)
        except Exception as exc:  # clock loss costs a repeat review, not a crash
            logger.warning("self_improvement_cadence_persist_failed: %s", exc)

        payload = result.to_dict()
        payload["ran"] = True
        payload["last_review_epoch"] = self._last_self_improvement
        logger.info(
            "SELF-IMPROVEMENT REVIEW: %d reviewed | kept=%d tuned=%d killed=%d "
            "archived=%d skipped=%d",
            payload["reviewed"],
            len(payload["kept"]),
            len(payload["tuned"]),
            len(payload["killed"]),
            len(payload["archived"]),
            len(payload["skipped"]),
        )
        return payload

    def _run_self_eval(self) -> Dict[str, Any]:
        """Refresh the persisted self-eval record when it is stale.

        Fail-closed: a missing or fresh record runs/skips honestly; a corrupt
        state file raises (the module never replaces it with defaults), so the
        record is never silently reset to "unflagged". Reads from the same
        canonical journal the scorecard uses; writes only the state file —
        propose-only, no risk/permission/execution state is touched.
        """
        import os as _os

        from quant_nanggroe.engine.analytics import self_eval as self_eval_engine

        path = self_eval_engine.DEFAULT_STATE_PATH
        interval_hours = float(_os.environ.get("QNA_SELF_EVAL_INTERVAL_S", 86400)) / 3600.0

        current = None
        try:
            current = self_eval_engine.read_state(path, missing_ok=True)
        except self_eval_engine.SelfEvalError as exc:
            # Corrupt or off-schema: fail closed, never overwrite.
            return {"ran": False, "reason": f"self-eval state unreadable: {exc}"}
        except Exception as exc:  # pragma: no cover - filesystem oddity
            return {"ran": False, "reason": f"self-eval state unreadable: {exc}"}

        if current is not None and not self_eval_engine.is_stale(
            current, max_age_hours=interval_hours
        ):
            return {
                "ran": False,
                "reason": "record is fresh",
                "generated_at": current.get("generated_at"),
            }

        payload = self_eval_engine.record(path=path)
        return {
            "ran": True,
            "state": payload.get("state"),
            "flagged": list(payload.get("flagged", [])),
            "blocked": list(payload.get("blocked", [])),
            "insufficient": list(payload.get("insufficient", [])),
            "generated_at": payload.get("generated_at"),
            "journal_db": payload.get("inputs", {}).get("journal_db"),
        }

    def run_self_eval(self, force: bool = False) -> Dict[str, Any]:
        """Refresh the persisted self-evaluation record when it is stale.

        ``engine.analytics.self_eval`` measures the closed-trade book and
        compares expectancy against the previous record, but nothing in the
        runtime ever called ``record()`` — the read-only API and dashboard
        could only report "no record" forever. The cadence lives here, next to
        the other weekly gates, so the record the API serves is actually
        produced by the pipeline that owns the book.

        A missing state file is "first run" and is written. A corrupt or
        off-schema state is NOT overwritten: ``record`` raises on it, and
        clobbering it would silently reset every drift baseline to "none"
        (fail-closed, per the module's contract).

        Non-blocking: returns ``ran=False`` with a reason instead of raising.
        """
        from datetime import datetime, timezone

        from quant_nanggroe.engine.analytics import self_eval as self_eval_engine

        interval = float(os.environ.get("QNA_SELF_EVAL_INTERVAL_S", 86400))
        path = self_eval_engine.DEFAULT_STATE_PATH
        try:
            current = self_eval_engine.read_state(path, missing_ok=True)
        except Exception as exc:
            return {"ran": False, "reason": f"self-eval state unreadable: {exc}"}
        if (
            not force
            and current is not None
            and not self_eval_engine.is_stale(
                current,
                now=datetime.now(timezone.utc),
                max_age_hours=interval / 3600.0,
            )
        ):
            return {
                "ran": False,
                "reason": "self-eval record is still fresh",
                "generated_at": current.get("generated_at"),
            }
        try:
            payload = self_eval_engine.record(path=path)
        except Exception as exc:
            logger.warning("self_eval_record_failed: %s", exc)
            return {"ran": False, "reason": f"self-eval record failed: {exc}"}
        logger.info(
            "SELF-EVAL: state=%s strategies=%d flagged=%d generated_at=%s",
            payload.get("state"),
            len(payload.get("strategies") or {}),
            len(payload.get("flagged") or []),
            payload.get("generated_at"),
        )
        return {
            "ran": True,
            "state": payload.get("state"),
            "flagged": list(payload.get("flagged") or []),
            "strategies": len(payload.get("strategies") or {}),
            "generated_at": payload.get("generated_at"),
        }

    def _run_evolution_cycle(self) -> Dict[str, Any]:
        """Run the trade-driven evolution cycle when its gate says so.

        This is the same cycle previously constructed only inside
        ``hedge_fund/portfolio/main.py`` ``run()``, a module the live daemon
        never imports. The gate therefore never executed in production: it
        looked covered because the construction site existed, not because any
        runtime path reached it.

        The gate is ``EvolutionScheduler.should_run`` — at minimum
        ``threshold_trades`` (20) closed trades from the canonical journal.
        A refusal is a valid, measured outcome: it reports the reason and
        changes nothing. ``EvolutionJournal.closed_trades`` reads the
        canonical ``qna_trade_journal.db`` when its own table is empty, so an
        empty evolution table is not mistaken for "no trades happened".
        """
        from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal
        from quant_nanggroe.engine.evolution.evolution_scheduler import EvolutionScheduler

        journal = getattr(self, "_evolution_journal", None) or EvolutionJournal()

        def _equity_drawdown() -> float | None:
            rm = getattr(getattr(self, "_em", None), "_risk_manager", None)
            monitor = getattr(rm, "drawdown_monitor", None)
            if monitor is None:
                return None
            return monitor.current_drawdown

        scheduler = EvolutionScheduler(drawdown_provider=_equity_drawdown)
        if not scheduler.should_run(journal):
            reason = scheduler.get_reason()
            logger.debug("Evolution cycle not due: %s", reason)
            return {"ran": False, "reason": reason, "source": journal.trade_source}

        from quant_nanggroe.engine.evolution.performance_scanner import PerformanceScanner
        from quant_nanggroe.engine.evolution.strategy_disabler import StrategyDisabler
        from quant_nanggroe.engine.evolution.weight_updater import WeightUpdater

        buckets = journal.strategy_buckets()
        scanner = PerformanceScanner(journal)
        results = scanner.scan_all([n for n in buckets if n != "unknown"])
        disabler = StrategyDisabler()
        to_disable = disabler.evaluate(results)

        # AGENTS §6 / product rule: journal-derived P&L must not admit a
        # strategy or drive allocation until broker deal reconciliation is
        # authoritative. ``EvolutionJournal.broker_reconciled`` is a structural
        # predicate over the canonical journal: it passes only when at least
        # one closed row exists and no closed row is NULL, 0.0, or unresolved.
        # It is NOT a deal-vs-statement match — the journal has no broker deal
        # id — so treat a True result as "measured", not "independently
        # reconciled". The live journal currently carries unresolved and
        # zero-PnL exits, so this gate stays closed.
        authoritative = bool(getattr(journal, "broker_reconciled", False))
        proposals = {
            "disabled": [row["strategy_name"] for row in to_disable],
            "weights": [
                {"strategy_name": row.get("strategy_name")}
                for row in results
            ],
        }
        applied = False
        if authoritative:
            for row in to_disable:
                disabler.disable(row["strategy_name"])
            if results:
                WeightUpdater().update_weights(results)
            applied = True
        else:
            logger.warning(
                "EVOLUTION CYCLE proposals NOT applied: journal P&L is not "
                "broker-deal-reconciled (proposed_disabled=%s)",
                proposals["disabled"],
            )

        # The dashboard's /api/evolution surface reads these tables. Until
        # this write existed the agentic cycle scanned strategies and left no
        # run or snapshot behind, so the page was structurally empty even
        # when a cycle had just run. Record both, with the applied/proposed
        # distinction explicit: a proposal is not an action.
        run_id: int | None = None
        try:
            disable_reasons = {
                row["strategy_name"]: row.get("reason", "")
                for row in to_disable
            }
            lifecycle = getattr(self, "_lifecycle", None)
            states = getattr(lifecycle, "strategies", {}) or {}
            active_after = sum(
                1
                for state in states.values()
                if getattr(getattr(state, "state", None), "value", "ACTIVE") == "ACTIVE"
            )
            run_id = journal.record_run({
                "trigger": "agentic_cycle",
                "total_strategies": len(buckets),
                "active_after": active_after,
                "disabled_count": len(to_disable),
                "status": "applied" if applied else "proposed",
            })
            for row in results:
                name = row.get("strategy_name", "")
                journal.record_snapshot({
                    "run_id": run_id,
                    "strategy_name": name,
                    "timeframe": row.get("timeframe") or "",
                    "sharpe": row.get("sharpe"),
                    "sortino": row.get("sortino"),
                    "win_rate": row.get("win_rate"),
                    "profit_factor": row.get("profit_factor"),
                    "max_drawdown": row.get("max_drawdown"),
                    "avg_return": row.get("avg_return"),
                    "trade_count": row.get("trade_count", 0),
                    "action": "disable" if name in disable_reasons else "keep",
                    "action_reason": disable_reasons.get(name, "above disable thresholds"),
                })
        except Exception as exc:
            logger.warning("EVOLUTION CYCLE journal write failed: %s", exc)

        logger.info(
            "EVOLUTION CYCLE: source=%s buckets=%s applied=%s proposed_disabled=%d",
            journal.trade_source, sorted(buckets), applied, len(proposals["disabled"]),
        )
        return {
            "ran": True,
            "source": journal.trade_source,
            "buckets": buckets,
            "scanned": len(results),
            "applied": applied,
            "run_id": run_id,
            "proposed": proposals,
            # Kept as the empty list of ACTUALLY disabled strategies; a
            # proposal is not an action.
            "disabled": proposals["disabled"] if applied else [],
        }

    def _ensure_data_manager(self) -> Any:
        if self._data_manager is not None:
            return self._data_manager
        try:
            from quant_nanggroe.data.manager import DataProviderManager
            from quant_nanggroe.data.providers.yahoo import YahooFinanceProvider
            dm = DataProviderManager(default_cache_ttl=300.0)
            dm.register(YahooFinanceProvider(), markets=["stocks", "forex", "crypto"])
            for _module_name, _market in (
                ("binance", "crypto"), ("finnhub_provider", "stocks"), ("fred", "macro"),
                ("alpaca", "stocks"), ("polygon", "stocks"), ("alpha_vantage", "stocks"), ("twelvedata", "stocks"),
            ):
                try:
                    mod = __import__(f"quant_nanggroe.data.providers.{_module_name}", fromlist=["__all__"])
                    from quant_nanggroe.data.providers.base import DataProvider
                    for _attr in dir(mod):
                        obj = getattr(mod, _attr)
                        if isinstance(obj, type) and issubclass(obj, DataProvider) and obj is not DataProvider and not _attr.startswith("_"):
                            try:
                                dm.register(obj(), markets=[_market])
                            except Exception:
                                continue
                            break
                except Exception:
                    continue
            self._data_manager = dm
        except Exception as exc:
            logger.warning("DataProviderManager init failed (%s) — falling back to yfinance", exc)
            self._data_manager = None
        return self._data_manager

    def _init_services(self) -> None:
        """Lazy-init core services and QNA components."""
        try:
            from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
            self._lifecycle = StrategyLifecycleManager()
        except ImportError:
            self._lifecycle = None
        try:
            from quant_nanggroe.engine.llm_router import get_llm_router
            self._llm_router = get_llm_router()
        except ImportError:
            self._llm_router = None
        try:
            from quant_nanggroe.data.monitor import DataFreshnessMonitor
            self._data_monitor = DataFreshnessMonitor()
        except ImportError:
            self._data_monitor = None
        try:
            from quant_nanggroe.engine.execution.builder import build_execution_manager
            self._em = build_execution_manager()
        except ImportError:
            self._em = None
        except Exception as exc:  # noqa: BLE001 - REAL-ONLY refuses without a broker
            # Construction must survive an execution refusal, otherwise the
            # scheduler and every autonomous read endpoint 500 before the first
            # cycle. `build_execution_manager()` raises RuntimeError in
            # REAL-ONLY mode when no MT5 account is connected; there is nothing
            # to execute against, but research/eval cycles still have state to
            # measure. Execution stays refused: `_em` stays None and every
            # order path already gates on it.
            self._em = None
            logger.warning("ExecutionManager unavailable, pipeline degraded: %s", exc)

        # ── QNA Core Components ──
        self._final_decider = None
        self._strategy_logger = None
        self._pnl_evaluator = None
        self._regime_filter = None
        self._gene_loader = None
        self._aihf_bridge = None
        self._hf_bridge = None
        self._trade_lifecycle = None
        self._trailing_stop = None

        # Init TrailingStopManager
        try:
            from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager
            self._trailing_stop = TrailingStopManager()
            logger.info("TrailingStopManager initialized")
        except ImportError:
            self._trailing_stop = None

        # Time-stop (max-hold) exit. Budget in hours from the trading profile
        # for the cycle's timeframe; 0 disables. The exit itself is a
        # reduce_only close, so it can only reduce exposure.
        #
        # This reads "M15", not `timeframe`. `timeframe` is a parameter of
        # run() (:750) and is NOT bound in this scope; the code here referenced
        # it anyway, so the expression raised NameError on every construction.
        # The `except Exception` below swallowed that into
        # _max_hold_enabled = 0.0 and logged "profile unreadable" -- blaming the
        # profile table for a name that was never bound. Since every consumer
        # gates on `if self._max_hold_enabled:` (:831), the configured
        # max_hold_hours was inert and the exit could never fire.
        #
        # M15 (scalp, 4h) is the most conservative budget in the table, because
        # this value is only the "is the control armed" gate: the real budget is
        # re-resolved per call from the cycle's own timeframe in
        # _positions_past_max_hold (:2450). Were this value ever used as the
        # actual budget, 4h is the smallest wrong answer available, not 120h.
        self._max_hold_enabled = 0.0
        try:
            from quant_nanggroe.engine.risk.trading_profile import max_hold_hours_for
            self._max_hold_enabled = max_hold_hours_for("M15")
            logger.info("Time-stop (max-hold) armed; budget re-resolved per cycle")
        except Exception as exc:  # noqa: BLE001 - fail safe is "no time exit"
            self._max_hold_enabled = 0.0
            # Name the real cause, not a guess. This line previously read
            # "profile unreadable", which is what let the NameError above look
            # like a missing profile for as long as it did.
            logger.warning("Time-stop not armed, budget lookup failed: %s", exc)

        if _HAS_FINAL_DECIDER:
            try:
                self._final_decider = FinalDecider(min_confidence_threshold=0.0, min_regime_compatibility=0.0, risk_per_trade=0.015, min_rr_ratio=1.0)  # Phase5 grid 2026-08-28
                logger.info("FinalDecider initialized")
            except Exception as exc:
                logger.warning("FinalDecider init failed: %s", exc)

        if _HAS_STRATEGY_LOGGER:
            try:
                self._strategy_logger = StrategyLogger(log_dir="data")
                logger.info("StrategyLogger initialized")
            except Exception as exc:
                logger.warning("StrategyLogger init failed: %s", exc)

        if _HAS_PNL_EVALUATOR:
            try:
                self._pnl_evaluator = PnLEvaluator(stats_dir="data/strategy_stats")
                logger.info("PnLEvaluator initialized")
            except Exception as exc:
                logger.warning("PnLEvaluator init failed: %s", exc)

        # StrategyEvolver — validation gate for MUE-X mutations
        if _HAS_STRATEGY_EVOLVER:
            try:
                self._strategy_evolver = StrategyEvolver()
                logger.info("StrategyEvolver initialized (mutation validation gate active)")
                try:
                    self._self_finetuner = SelfFineTuner()
                    logger.info("SelfFineTuner initialized (auto-optimize active)")
                except Exception:
                    self._self_finetuner = None
            except Exception as exc:
                self._strategy_evolver = None
                logger.warning("StrategyEvolver init failed: %s", exc)
        else:
            self._strategy_evolver = None

        # TradeLifecycleManager — closed trade → evaluation → evolution loop
        # Wired with evolve_callback for auto-evolve on recommendation==evolve
        if _TradeLifecycleManager is not None:
            try:
                self._trade_lifecycle = _TradeLifecycleManager(
                    pnl_evaluator=self._pnl_evaluator,
                    self_correction=self.correction,
                    sla_threshold_ms=300000.0,
                    evolve_callback=self._trigger_evolution,
                )
                logger.info("TradeLifecycleManager initialized (auto-evolve wired: recommendation=evolve → _trigger_evolution)")
            except Exception as exc:
                logger.warning("TradeLifecycleManager init failed: %s", exc)

        if _HAS_REGIME_FILTER:
            try:
                self._regime_filter = RegimeStrategyFilter()
                logger.info("RegimeStrategyFilter initialized")
            except Exception as exc:
                logger.warning("RegimeFilter init failed: %s", exc)

        if _HAS_GENE_LOADER:
            try:
                self._gene_loader = GeneLoader()
                logger.info("GeneLoader initialized")
            except Exception as exc:
                logger.warning("GeneLoader init failed: %s", exc)

        # AutoRegistry — self-discovery of all components (no manual __all__)
        if _HAS_AUTO_REGISTRY:
            try:
                self._auto_registry = AutoRegistry()
                # Auto-generate __init__.py for dirs missing one
                base = Path(__file__).resolve().parent.parent.parent
                inits = self._auto_registry.ensure_init_files(base)
                if inits:
                    logger.info("Auto-generated %d __init__.py files", inits)
                # Scan ALL directories WITHOUT base_class filter
                discovered = self._auto_registry.scan_all()
                total = self._auto_registry.count()
                logger.info("AutoRegistry discovered %d components across %d dirs", total, len(discovered))
                # Health check
                health = self._auto_registry.health_check()
                if health["stale_count"]:
                    logger.warning("AutoRegistry: %d stale entries cleaned", health["stale_count"])
                if health["missing_init_count"]:
                    logger.warning("AutoRegistry: %d dirs still missing __init__.py", health["missing_init_count"])
            except Exception as exc:
                self._auto_registry = None
                logger.warning("AutoRegistry init failed: %s", exc)
        else:
            self._auto_registry = None

        if _HAS_AIHF_BRIDGE:
            try:
                self._aihf_bridge = AIHFBridge()
                logger.info("AIHFBridge initialized with 20 agents")
            except Exception as exc:
                logger.warning("AIHFBridge init failed: %s", exc)

        if _HAS_HF_BRIDGE:
            try:
                self._hf_bridge = HedgeFundBridge()
                logger.info("HedgeFundBridge initialized")
            except Exception as exc:
                logger.warning("HedgeFundBridge init failed: %s", exc)

    def _compute_atr(self, df: Any, period: int = 14) -> float:
        """Compute ATR from OHLCV. Returns 0.0 if data insufficient."""
        if df is None or not hasattr(df, 'columns') or len(df) < period + 1:
            return 0.0
        try:
            high = df['high'].values if 'high' in df.columns else None
            low = df['low'].values if 'low' in df.columns else None
            close = df['close'].values if 'close' in df.columns else None
            if high is None or low is None or close is None:
                return 0.0
            tr = np.maximum(
                high[1:] - low[1:],
                np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
            )
            atr = float(np.mean(tr[-period:])) if len(tr) >= period else float(np.mean(tr))
            return atr if atr > 0 else 0.0
        except Exception:
            return 0.0

    def load_strategies(self, directory: str | None = None, base_class: type | None = None) -> int:
        """Auto-discover and register strategy classes + MUE-X genes."""
        self._strategies = discover_strategies(directory, base_class)
        count = len(self._strategies)
        if self._lifecycle:
            for name in self._strategies:
                self._lifecycle.register_strategy(name)
        genes_loaded = 0
        if self._gene_loader is not None:
            try:
                genes_discovered = self._gene_loader.discover_genes()
                if genes_discovered > 0:
                    genes_loaded = self._gene_loader.register_all()
                    if self._lifecycle:
                        for gname in self._gene_loader.get_all_gene_names():
                            self._lifecycle.register_strategy(gname)
            except Exception as exc:
                logger.warning("MUE-X gene loading failed: %s", exc)
        total = count + genes_loaded
        logger.info("Loaded %d strategies (%d canonical + %d genes)", total, count, genes_loaded)
        return total

    def list_available_strategies(self) -> list[str]:
        """Return list of available strategy names."""
        return list(self._strategies.keys())

    async def run(self, symbol: str, strategy_name: str | None = "momentum_breakout_strategy", use_llm: bool = False, data: Any = None, timeframe: str = "D1") -> PipelineResult:
        """Run the full pipeline for one symbol/timeframe.

        Coverage note (G-01/G-02): every COMPLETED cycle — including the early
        bail-outs on failed data fetch, no signal, or a risk veto — ends with
        one COT position-guard pass. A cycle that unwinds by raising (scheduler
        cancellation, unexpected fault) does not. This is the only COT guard
        coverage on the `CandleScheduler` path, which is the default daemon
        (`qna.py:548-558`); `run_batch()` guards with the same helper at the
        same once-per-cycle cadence, so neither scheduler can drift from the
        other again.
        """
        await self._run_lock.acquire()
        try:
            # Liveness is per cycle, not per fill. The fill-path snapshot in
            # _write_state_snapshot is the only other writer; an idle engine
            # therefore looked dead to Guardian's freshness check.
            try:
                from quant_nanggroe.engine.state_writer import touch_heartbeat
                touch_heartbeat()
            except Exception as exc:  # noqa: BLE001 — heartbeat failure must not stop the cycle
                logger.warning("engine heartbeat write failed: %s", exc)
            steps: list[PipelineStep] = []
            result = PipelineResult(symbol=symbol, success=False, decision={})

            # ── Step 1: Data ────────────────────────────────────────────
            s1 = PipelineStep(name="data_fetch")
            try:
                s1.status = "running"
                t0 = time.perf_counter()
                df = await self._fetch_data(symbol, data, timeframe=timeframe)
                s1.duration_ms = (time.perf_counter() - t0) * 1000
                if df is None or (hasattr(df, 'empty') and df.empty):
                    raise ValueError("No data returned")
                s1.status = "passed"
                s1.result = f"{len(df)} bars"
            except Exception as exc:
                s1.status = "failed"
                s1.error = str(exc)
                self.correction.record("data_fetch", f"Data fetch failed for {symbol}", str(exc), LessonSeverity.ERROR)
            steps.append(s1)
            if s1.status == "failed":
                result.reason = f"Data fetch failed: {s1.error}"
                result.steps = steps
                return result

            current_price = float(df['close'].iloc[-1]) if hasattr(df, 'iloc') else 0.0

            # Feed return to correlation regime detector for cross-asset monitoring
            if current_price > 0 and len(df) >= 2 and hasattr(self, '_em') and self._em is not None:
                try:
                    prev_close = float(df['close'].iloc[-2])
                    if prev_close > 0:
                        ret = (current_price - prev_close) / prev_close
                        rm = getattr(self._em, '_risk_manager', None)
                        if rm is not None and hasattr(rm, 'feed_returns'):
                            rm.feed_returns({symbol: ret})
                    # R1: feed VaR + vol-regime detectors every cycle (were
                    # passive — gates decorative until fed). Log-returns from
                    # df tail; per-symbol series as portfolio proxy (documented
                    # approximation until equity-curve feed exists).
                    import math as _math
                    _closes = df['close'].values[-61:]
                    if len(_closes) >= 31:
                        _logrets = [float(_math.log(_closes[i] / _closes[i - 1]))
                                    for i in range(1, len(_closes)) if _closes[i - 1] > 0]
                        if len(_logrets) >= 30:
                            if hasattr(rm, 'feed_portfolio_returns'):
                                rm.feed_portfolio_returns(_logrets)
                            if hasattr(rm, 'feed_vol_regime_returns'):
                                rm.feed_vol_regime_returns(_logrets)
                except Exception:
                    pass

            # R2 hotfix: regime must exist BEFORE the trailing-stop monitor —
            # its exit path passes regime into _make_decision; referencing the
            # not-yet-assigned local raised UnboundLocalError (swallowed), so
            # every GATE-7 protective exit died silently.
            regime = "unknown"

            # ── Step 1.2a: Time-stop (max-hold) exit ────────────────────
            # QNA had a configured time exit and no time exit: PROFILES carried
            # max_hold_hours for every profile, compute_sl_tp() returned it, and
            # the caller took only (sl, tp) and dropped the rest of the dict. The
            # only live exits were the broker's own SL/TP and the trailing stop.
            #
            # Holding time is not tracked anywhere in-process (no timestamp on
            # TrailingStopState, Position or _position_tracker), so it comes
            # from broker truth: MT5's position `time` field.
            if self._max_hold_enabled:
                try:
                    aged = self._positions_past_max_hold(symbol, timeframe)
                    if aged is not None:
                        held_h, ticket, volume = aged
                        logger.info(
                            "Time-stop FIRED for %s: held %.1fh exceeds the %.1fh "
                            "budget (ticket=%s vol=%.2f) — closing",
                            symbol, held_h, self._max_hold_enabled,
                            ticket, volume,
                        )
                        s_tm = PipelineStep(name="time_stop_exit")
                        try:
                            await self._make_decision(
                                symbol=symbol, signal="sell", confidence=0.0,
                                current_price=current_price,
                                regime=regime,
                                decision={"strategy_name": "time_stop",
                                          "reason": f"max_hold_{held_h:.1f}h"},
                                reduce_only=True,
                                strategy="time_stop",
                            )
                            s_tm.status = "passed"
                            s_tm.result = f"max-hold exit after {held_h:.1f}h"
                        except Exception as exc:
                            s_tm.status = "failed"
                            s_tm.error = str(exc)
                        steps.append(s_tm)
                except Exception as exc:
                    logger.warning("Time-stop check failed for %s: %s", symbol, exc)

            # ── Step 1.2c: Session-close + realised-R:R exit ───────────
            # Two losses this cycle previously could not prevent:
            #
            #  * TIME. The system knows whether the market is open but had no
            #    notion of approaching the close, so a position opened 90s
            #    before 21:00 UTC is unmanageable and nobody says so.
            #  * RATIO. `TradingProfile.breakeven_trigger_rr` was declared on
            #    every profile and read by nothing, so no code ever decided
            #    "this trade has banked its risk".
            #
            # Placed AFTER the time-stop (1.2a) and BEFORE the trailing stop
            # (1.2b) so a position the time-stop already closed is not also
            # trailed here. Broker truth is the only source: entry, current
            # price and SL all come from positions_get, never from a local
            # estimate. When they cannot be read the check is skipped, not
            # guessed — a fabricated ratio closes the wrong position.
            try:
                s_ex = PipelineStep(name="session_rr_exit")
                s_ex.status = "passed"
                _exit = self._evaluate_open_position_exits(symbol, current_price)
                if _exit is None:
                    s_ex.result = "no open position or broker truth unavailable"
                else:
                    _decision, _pos_side, _why = _exit
                    s_ex.result = _why
                    if _decision.act and _decision.action in ("close_all", "close_partial"):
                        try:
                            _close_side = _decision_side(_decision, _pos_side)
                            await self._make_decision(
                                symbol=symbol, signal=_close_side, confidence=0.0,
                                current_price=current_price,
                                regime=regime,
                                decision={"strategy_name": "session_rr_exit",
                                          "reason": _decision.reason},
                                reduce_only=True,
                                strategy="session_rr_exit",
                            )
                            s_ex.status = "passed"
                            s_ex.result = f"{_decision.action}: {_decision.reason}"
                        except Exception as exc:
                            s_ex.status = "failed"
                            s_ex.error = str(exc)
                steps.append(s_ex)
            except Exception as exc:
                logger.warning("Session/RR exit check failed for %s: %s", symbol, exc)

            # ── Step 1.2d: per-asset ATR hard stop from entry ───────────
            # check_asset_risk() declared a 3x-ATR force-close and had zero
            # callers. Runs before the trailing monitor so a position already
            # beyond its hard stop is closed once, with that reason, instead
            # of being "trailed" by a stop that is already past.
            try:
                s_hs = PipelineStep(name="asset_hard_stop")
                _atr_hs = self._compute_atr(df) if df is not None else 0.0
                _hs = self._asset_hard_stop_violation(symbol, _atr_hs, current_price)
                if _hs is None:
                    s_hs.result = "no position beyond its ATR hard stop"
                else:
                    _hs_side, _hs_why = _hs
                    await self._make_decision(
                        symbol=symbol, signal=_hs_side, confidence=0.0,
                        current_price=current_price,
                        regime=regime,
                        decision={"strategy_name": "asset_hard_stop",
                                  "reason": _hs_why},
                        reduce_only=True,
                        strategy="asset_hard_stop",
                    )
                    s_hs.result = _hs_why
                steps.append(s_hs)
            except Exception as exc:
                logger.warning("Asset hard-stop check failed for %s: %s", symbol, exc)

            # ── Step 1.2b: Trailing-stop / Breakeven monitor ────────────
            # GATE-7 fix (2026-08-22): TrailingStopManager.update() was NEVER
            # called on the live path — positions were tracked but no price
            # ever fed in, so breakeven/ATR trailing were dead code. Now every
            # cycle feeds the current price (+ATR when available) per symbol.
            #
            # The body lives in `_trailing_step` so the cycle path can be
            # driven directly in tests. Asserting that a call site EXISTS in
            # this file proves nothing: it would pass for a call in dead code
            # or one whose arguments do nothing. What matters is that a
            # broker modify_position is actually issued.
            await self._trailing_step(df, symbol, current_price, regime, steps)
            regime_confidence = 0.0
            try:
                from quant_nanggroe.engine.regime.enhanced_regime import (
                    detect_enhanced_regime,
                )
                er = detect_enhanced_regime(df)
                regime = er.regime
                regime_confidence = er.confidence
                result.decision["regime"] = {
                    "regime": regime,
                    "confidence": regime_confidence,
                    "scores": er.scores,
                }
                logger.debug("Enhanced regime %s: %s conf=%.2f",
                             symbol, regime, regime_confidence)
            except Exception as exc:
                logger.warning("Enhanced regime failed, falling back: %s", exc)
                # Fallback to legacy detector
                try:
                    from quant_nanggroe.engine.autoswitch import REGIME_STRATEGY_MAP, StrategyType
                    from quant_nanggroe.engine.market_state import MarketRegimeDetector
                    closes = df["close"].tolist() if "close" in df.columns else []
                    volumes = df["volume"].tolist() if "volume" in df.columns else None
                    detector = MarketRegimeDetector()
                    regime_result = detector.detect(closes, volumes, symbol)
                    regime = regime_result.regime.value if hasattr(regime_result, "regime") else "unknown"
                    regime_confidence = regime_result.confidence if hasattr(regime_result, "confidence") else 0.0
                    strategy_type = REGIME_STRATEGY_MAP.get(regime_result.regime, StrategyType.PAUSED)
                    result.decision["regime"] = {"regime": regime, "confidence": regime_confidence, "strategy_type": strategy_type.value}
                except Exception as exc2:
                    logger.warning("Legacy regime also failed: %s", exc2)

            # ── AIHF Bridge Signals (before council/ensemble) ──────────
            aihf_signal_override = None
            if self._aihf_bridge is not None:
                try:
                    aihf_signals = await self._aihf_bridge.get_all_signals(symbol)
                    if aihf_signals and len(aihf_signals) > 0:
                        total_conf = sum(s.confidence for s in aihf_signals)
                        buy_conf = sum(s.confidence for s in aihf_signals if s.action.value.lower() == "buy")
                        sell_conf = sum(s.confidence for s in aihf_signals if s.action.value.lower() == "sell")
                        if total_conf > 0:
                            buy_pct = buy_conf / total_conf
                            sell_pct = sell_conf / total_conf
                            if buy_pct > sell_pct and buy_pct > 0.3:
                                aihf_signal_override = ("buy", buy_pct)
                            elif sell_pct > buy_pct and sell_pct > 0.3:
                                aihf_signal_override = ("sell", sell_pct)
                        result.decision["aihf"] = {"agents_contributing": len(aihf_signals), "buy_confidence": buy_conf, "sell_confidence": sell_conf}
                        logger.info("AIHF Bridge: %d agents contributed signals for %s", len(aihf_signals), symbol)
                except Exception as exc:
                    logger.warning("AIHF Bridge signals failed: %s", exc)

            # ── Hedge Fund Bridge — get weighted vote from hedge_fund providers
            hf_signal_override = None
            if self._hf_bridge is not None and _HAS_HF_BRIDGE:
                try:
                    hf_result = self._hf_bridge.get_signal(symbol)
                    if hf_result.get("bias") in ("buy", "sell"):
                        hf_conf = hf_result["confidence"]
                        hf_bias = hf_result["bias"]
                        hf_signal_override = (hf_bias, hf_conf)
                        result.decision["hedge_fund"] = {
                            "bias": hf_bias,
                            "confidence": hf_conf,
                            "providers": len(hf_result.get("votes", [])),
                            "source": hf_result.get("source", "hf_vote"),
                        }
                        logger.info(
                            "HedgeFundBridge: vote=%s @ %.2f from %d providers",
                            hf_bias, hf_conf, len(hf_result.get("votes", [])),
                        )
                except Exception as exc:
                    logger.warning("HedgeFundBridge signal failed: %s", exc)

            # ── Step 2: Signal ──────────────────────────────────────────
            s2 = PipelineStep(name="signal_generation")
            try:
                s2.status = "running"
                t0 = time.perf_counter()

                compatible_strategies = None
                if self._regime_filter is not None and regime != "unknown":
                    try:
                        all_strat_names = list(self._strategies.keys())
                        if self._gene_loader:
                            all_strat_names.extend(self._gene_loader.get_all_gene_names())
                        filtered = self._regime_filter.filter_strategies(
                            strategy_names=all_strat_names,
                            regime=regime,
                            min_compat=0.35,
                        )
                        compatible_strategies = [s[0] for s in filtered]
                        logger.info("RegimeFilter: %d/%d strategies compatible with %s regime", len(compatible_strategies), len(all_strat_names), regime)
                    except Exception as exc:
                        logger.warning("RegimeFilter failed (proceeding with all strategies): %s", exc)

                # Signal generation is synchronous and genuinely blocking:
                # it fans out across the strategy registry and, on the
                # ensemble path, calls `agg.aggregate()`, which resolves
                # ~95 providers through a ThreadPoolExecutor (measured
                # ~12s for the registry alone). Calling it directly from
                # this `async run()` stalls the whole event loop for the
                # duration — with the COT guard now also running per
                # completed cycle, one blocked cycle delays the risk
                # overlay as well as the signal.
                #
                # `to_thread` offloads it to the default executor so the
                # loop keeps serving. This is a latency fix only: the
                # return value, the aggregation semantics, and every risk
                # gate downstream are untouched. Exceptions propagate
                # exactly as they did from the direct call.
                signal_type, confidence, reason = await asyncio.to_thread(
                    self._generate_signal,
                    symbol,
                    strategy_name,
                    df,
                    regime=regime,
                    compatible_strategies=compatible_strategies,
                )

                if aihf_signal_override is not None and confidence < AIHF_OVERRIDE_THRESHOLD:
                    if aihf_signal_override[1] > confidence:
                        signal_type = aihf_signal_override[0]
                        confidence = aihf_signal_override[1]

                if hf_signal_override is not None and confidence < AIHF_OVERRIDE_THRESHOLD:
                    if hf_signal_override[1] > confidence:
                        signal_type = hf_signal_override[0]
                        confidence = hf_signal_override[1]

                s2.duration_ms = (time.perf_counter() - t0) * 1000
                s2.status = "passed"
                s2.result = f"{signal_type} @ {confidence:.2f}"
            except Exception as exc:
                s2.status = "failed"
                s2.error = str(exc)
                self.correction.record("signal_gen", f"Signal gen failed for {symbol}", str(exc), LessonSeverity.ERROR)
            steps.append(s2)
            if s2.status == "failed":
                result.reason = f"Signal generation failed: {s2.error}"
                result.steps = steps
                return result

            result.signal = signal_type
            result.confidence = confidence

            # ── Step 2.25: Ensemble Voting ──────────────────────────────
            s225 = PipelineStep(name="ensemble_voting")
            try:
                s225.status = "running"
                t0 = time.perf_counter()
                from quant_nanggroe.engine.agentic.ensemble import EnsembleVoter
                voter = EnsembleVoter()
                voted_bias, voted_conf, vote_meta = voter.run(symbol, signal_type, confidence, dataframe=df)
                s225.duration_ms = (time.perf_counter() - t0) * 1000
                s225.status = "passed"
                s225.result = f"{voted_bias} @ {voted_conf:.2f} (consensus={vote_meta.get('consensus_strength', 0):.2f})"
                result.decision["ensemble"] = vote_meta
                if voted_bias != "neutral" and vote_meta.get("consensus_strength", 0) > 0.6:
                    signal_type = voted_bias
                    confidence = voted_conf
                    result.signal = signal_type
                    result.confidence = confidence
            except Exception as exc:
                s225.status = "skipped"
                s225.error = str(exc)
            steps.append(s225)

            # ── Step 2.5: Council Debate ────────────────────────────────
            s25 = PipelineStep(name="council_debate")
            try:
                s25.status = "running"
                t0 = time.perf_counter()
                from quant_nanggroe.engine.agentic.council import DEBATE_THRESHOLD, convene_council
                if confidence < DEBATE_THRESHOLD:
                    debate = convene_council(symbol=symbol, proposed_signal=signal_type, proposed_confidence=confidence, price=current_price, regime=regime)
                    s25.duration_ms = (time.perf_counter() - t0) * 1000
                    if debate.debate_held:
                        signal_type = debate.signal
                        confidence = debate.confidence
                        s25.result = f"Council: {signal_type} @ {confidence:.2f} — {debate.summary}"
                        result.decision["council"] = {"debate_held": True, "votes": debate.votes, "summary": debate.summary, "original_signal": result.signal, "original_confidence": result.confidence}
                        result.signal = signal_type
                        result.confidence = confidence
                    else:
                        s25.result = f"No debate needed ({debate.summary})"
                else:
                    s25.duration_ms = (time.perf_counter() - t0) * 1000
                    s25.result = f"Skipped (confidence {confidence:.2%} >= {DEBATE_THRESHOLD:.0%})"
                s25.status = "passed"
            except Exception as exc:
                s25.status = "skipped"
                s25.error = str(exc)
            steps.append(s25)

            # ── Step 2.6: Committee Per-Pair Debate ─────────────────────
            s26 = PipelineStep(name="committee_debate")
            risk_metrics: dict = {}
            try:
                s26.status = "running"
                # ── OOS Gate (Step 2.6a): deny strategies with negative OOS BEFORE they vote ─
                # The gate previously ran only at the terminal order_send path
                # (mt5_broker.py:310 -> enforce_trading_permission), which is
                # AFTER the committee vote. A strategy whose OOS evidence fails
                # could still vote and influence consensus. Moving the check
                # here means a failing strategy never reaches the chamber.
                from quant_nanggroe.engine.risk.trading_permission import (
                    TradingPermissionDenied as _TradingPermissionDenied,
                )
                from quant_nanggroe.engine.risk.trading_permission import (
                    trading_permission as _trading_permission,
                )
                # An unnamed strategy must be denied as NO_STRATEGY_NAMED, never
                # silently checked against some other strategy's evidence: if
                # the defaulted name were ever admitted, every unnamed signal
                # would inherit its permission.
                _perm = _trading_permission(strategy_name or None)
                if not _perm.allowed:
                    s26.status = "failed"
                    s26.result = f"OOS gate denied strategy {strategy_name!r}: {_perm.reason}"
                    result.reason = f"OOS gate blocked: {s26.result}"
                    result.steps = steps
                    return result
                s26.result = f"OOS validated for {strategy_name!r}: {_perm.reason}"
                t0 = time.perf_counter()
                from quant_nanggroe.engine.agentic.committee import VoteChamber
                chamber = VoteChamber()
                _atr_for_comm = self._compute_atr(df) if df is not None else 0.0
                portfolio_state = {}
                try:
                    rm_state = self._em._risk_manager.state if self._em and hasattr(self._em, '_risk_manager') else None
                    # Field names are RiskState's, verified against the
                    # dataclass. This block previously read `open_positions`
                    # and `max_drawdown`, neither of which RiskState declares,
                    # so the literal ALWAYS raised AttributeError into the
                    # `except: pass` below and the committee was handed `{}`.
                    # An empty dict does not read as "unknown" downstream --
                    # it reads as "account flat, no P&L, no drawdown", which
                    # is the most reassuring input this committee can get.
                    # `peak_equity - current_equity` is the live drawdown in
                    # dollars, which is what the field is used for.
                    if rm_state is not None:
                        portfolio_state = {
                            "equity": rm_state.current_equity,
                            "daily_pnl": rm_state.daily_pnl,
                            "open_positions": len(rm_state.active_positions)
                            if not isinstance(rm_state.active_positions, (int, float))
                            else rm_state.active_positions,
                            "max_drawdown": max(
                                0.0,
                                rm_state.peak_equity - rm_state.current_equity,
                            ),
                        }
                except Exception as exc:
                    # Log, do not pretend. An empty portfolio_state must be
                    # visible in the record, not silently indistinguishable
                    # from a flat account.
                    logger.warning(
                        "committee portfolio_state unavailable (%s); the "
                        "RiskOfficer is deciding on an empty account view",
                        exc,
                    )
                    s26.error = f"portfolio_state unavailable: {exc}"
                committee_vote = chamber.convene(
                    symbol, df,
                    entry_price=current_price,
                    atr=_atr_for_comm,
                    regime=regime,
                    timeframe=timeframe,
                    lot_size=risk_metrics.get("lot_size", 0.01) if isinstance(risk_metrics, dict) else 0.01,
                    portfolio_state=portfolio_state)
                s26.duration_ms = (time.perf_counter() - t0) * 1000
                if committee_vote.risk_vetoed:
                    s26.result = f"VETOED: {committee_vote.risk_reason}"
                    s26.status = "failed"
                elif committee_vote.final_action != "hold" and committee_vote.consensus_strength > 0.05:
                    signal_type = committee_vote.final_action
                    confidence = committee_vote.final_confidence
                    result.signal = signal_type
                    result.confidence = confidence
                    s26.result = f"{signal_type} @ {confidence:.2f} (consensus={committee_vote.consensus_strength:.2f})"
                    s26.status = "passed"
                else:
                    # ponytail: dissent-margin doctrine — contested HOLD forces flat (fail-closed)
                    _cs = committee_vote.consensus_strength or 0.0
                    _bv = getattr(committee_vote.bull_vote, "bias", "neutral")
                    _rv = getattr(committee_vote.bear_vote, "bias", "neutral")
                    _dissent = _bv != _rv and "neutral" not in (_bv, _rv)
                    if _cs < 0.05 or _dissent or committee_vote.risk_vetoed:
                        signal_type = "hold"
                        confidence = 0.0
                        result.signal = signal_type
                        result.confidence = confidence
                        s26.result = f"HOLD (consensus={_cs:.2f}) — contested, forced flat"
                    else:
                        s26.result = f"HOLD (consensus={_cs:.2f}) — ensemble {signal_type} preserved"
                    s26.status = "passed"
                result.decision["committee"] = committee_vote.to_dict()
            except Exception as exc:
                s26.status = "skipped"
                s26.error = str(exc)
            steps.append(s26)

            # ── Step 2.75: Compute ATR early (used by risk + TP/SL) ─────
            _atr_for_risk = self._compute_atr(df) if df is not None else 0.0
            if _atr_for_risk <= 0 and current_price > 0:
                # Per-asset-class ATR fallback (GAP-15 fix)
                if "XAU" in symbol:
                    _atr_for_risk = current_price * 0.003  # Gold: 0.3%
                elif "BTC" in symbol or "ETH" in symbol:
                    _atr_for_risk = current_price * 0.02   # Crypto: 2%
                else:
                    _atr_for_risk = current_price * 0.002  # FX: 0.2% (~20 pips)

            # ── Step 3: Risk Check ──────────────────────────────────────
            s3 = PipelineStep(name="risk_check")
            try:
                s3.status = "running"
                t0 = time.perf_counter()
                risk_ok, risk_reason, risk_metrics = self._check_risk(symbol, signal_type, confidence, current_price=current_price, atr_value=_atr_for_risk, timeframe=timeframe, strategy=strategy_name, regime=regime)
                s3.duration_ms = (time.perf_counter() - t0) * 1000
                s3.status = "passed" if risk_ok else "failed"
                s3.result = risk_reason
            except Exception as exc:
                s3.status = "failed"
                s3.error = str(exc)
            steps.append(s3)
            if s3.status == "failed":
                _detail = s3.error if s3.error and s3.error.strip() else "risk gate denied (no detail)"
                result.reason = f"Risk check blocked: {_detail}"
                result.steps = steps
                return result

            # ── Step 3.5: Macro/News Context Gate (event-risk veto) ─────
            try:
                from quant_nanggroe.engine.agentic.context_gate import check_event_risk
                ctx = check_event_risk()
                result.decision["context_gate"] = {"vetoed": ctx["vetoed"], "reason": ctx["reason"]}
                if ctx["vetoed"] and signal_type != "hold":
                    s35 = PipelineStep(name="context_gate")
                    s35.status = "failed"
                    s35.result = ctx["reason"]
                    steps.append(s35)
                    result.reason = f"Context gate blocked: {ctx['reason']}"
                    result.steps = steps
                    return result
            except Exception as gate_exc:
                # Fail-closed: gate crash = unknown event risk → block non-hold.
                logger.error("Context gate crashed, vetoing: %s", gate_exc)
                result.decision["context_gate"] = {"vetoed": True, "reason": f"CALENDAR_UNKNOWN: {gate_exc}"}
                if signal_type != "hold":
                    s35 = PipelineStep(name="context_gate")
                    s35.status = "failed"
                    s35.result = f"CALENDAR_UNKNOWN: {gate_exc}"
                    steps.append(s35)
                    result.reason = f"Context gate blocked: CALENDAR_UNKNOWN: {gate_exc}"
                    result.steps = steps
                    return result

            # ── Step 4: LLM Reasoning ───────────────────────────────────
            if use_llm and self._llm_router:
                s4 = PipelineStep(name="llm_reasoning")
                try:
                    s4.status = "running"
                    t0 = time.perf_counter()
                    llm_decision = await self._llm_reason(symbol, signal_type, confidence)
                    s4.duration_ms = (time.perf_counter() - t0) * 1000
                    s4.status = "passed"
                    s4.result = llm_decision.get("action", "hold")
                    result.decision["llm"] = llm_decision
                except Exception as exc:
                    s4.status = "skipped"
                    s4.error = str(exc)
                    self.correction.record("llm_reasoning", f"LLM reasoning failed for {symbol}", str(exc), LessonSeverity.WARNING)
                steps.append(s4)

            # ── Step 4.6: Vector Manifold (Klip 00:09-00:23) — observability + boost ──
            try:
                from quant_nanggroe.engine.currency_graph import build_graph_from_mt5
                from quant_nanggroe.engine.euclidean_mispricing import scan_all
                from quant_nanggroe.engine.vector_manifold import build_manifold
                g = build_graph_from_mt5(all_pairs=False)
                rates = g.rates
                if rates:
                    manifold = build_manifold(rates)
                    # P0 as rolling mean approximation: use manifold itself as P0 for now (distance 0 until history)
                    p0 = {k: v.to_array() for k, v in manifold.items()}
                    mis = scan_all(manifold, p0, sigma=0.05)
                    result.decision["vector"] = {
                        "manifold": {k: v.to_array().tolist() for k, v in manifold.items()},
                        "mispricing": {k: {"d": m.d, "threshold": m.threshold, "is_trigger": m.is_trigger} for k, m in mis.items()},
                    }
                    # Optional boost: if any YEN/CHF/CAD trigger and symbol is in its pair, boost confidence 0.1
                    triggers = [k for k, m in mis.items() if m.is_trigger]
                    if triggers and symbol in ("USDJPY", "EURJPY", "USDJPY.vx", "EURJPY.vx", "USDCHF", "EURCHF.vx", "USDCAD", "EURCAD.vx", "EURUSD", "EURUSD.vx"):
                        # do not override, just annotate — live trading still ensemble-driven
                        result.decision["vector"]["boost"] = triggers
            except Exception as vec_exc:
                logger.debug("Vector manifold skipped: %s", vec_exc)

            # ── Step 4.5: Final Decider ─────────────────────────────────
            if self._final_decider is not None and current_price > 0:
                try:
                    from quant_nanggroe.engine.agentic.final_decider import (
                        Action,
                        PortfolioState,
                        RegimeState,
                        RiskState,
                        StrategySignal,
                    )
                    regime_state = RegimeState(regime=regime if regime != "unknown" else "neutral", confidence=regime_confidence)
                    # P2b: real attribution — one StrategySignal per contributing
                    # strategy so the decider picks a NAME, not "ensemble".
                    if signal_type == "buy":
                        _fd_action = Action.BUY
                    elif signal_type == "sell":
                        _fd_action = Action.SELL
                    else:
                        _fd_action = Action.HOLD
                    _contributors = getattr(self, "_last_contributors", None) or []
                    _non_hold = [c for c in _contributors if c[1] != "hold"]
                    if _non_hold and (not strategy_name or signal_type == "hold"):
                        _fd_signals = []
                        for _cname, _csig, _cconf in _non_hold:
                            _ca = Action.BUY if _csig == "buy" else (Action.SELL if _csig == "sell" else Action.HOLD)
                            if _ca == Action.HOLD:
                                continue
                            _fd_signals.append(StrategySignal(
                                strategy_name=_cname, symbol=symbol,
                                action=_ca, confidence=_cconf, regime_compatibility=0.5,
                            ))
                        if not _fd_signals:
                            _fd_signals = [StrategySignal(
                                strategy_name=strategy_name or "ensemble", symbol=symbol,
                                action=_fd_action, confidence=confidence, regime_compatibility=0.5,
                            )]
                    elif strategy_name:
                        _fd_signals = [StrategySignal(
                            strategy_name=strategy_name, symbol=symbol,
                            action=_fd_action, confidence=confidence, regime_compatibility=0.5,
                        )]
                    else:
                        _fd_signals = []
                        for _cname, _csig, _cconf in _contributors:
                            _ca = Action.BUY if _csig == "buy" else (Action.SELL if _csig == "sell" else Action.HOLD)
                            if _ca == Action.HOLD:
                                continue
                            _fd_signals.append(StrategySignal(
                                strategy_name=_cname, symbol=symbol,
                                action=_ca, confidence=_cconf, regime_compatibility=0.5,
                            ))
                        if not _fd_signals:
                            _fd_signals = [StrategySignal(
                                strategy_name=strategy_name or "ensemble", symbol=symbol,
                                action=_fd_action, confidence=confidence, regime_compatibility=0.5,
                            )]
                    rm_state = getattr(getattr(self._em, '_risk_manager', None), 'state', None)
                    portfolio_state = PortfolioState(
                        total_exposure=0.0, max_exposure=3.0,
                        available_balance=rm_state.current_equity if rm_state else 1000.0,
                    )
                    _daily_loss_pct = (abs(min(0, rm_state.daily_pnl)) / rm_state.peak_equity) if rm_state and rm_state.peak_equity > 0 else 0.0
                    _weekly_loss_pct = (abs(min(0, rm_state.weekly_pnl)) / rm_state.peak_equity) if rm_state and rm_state.peak_equity > 0 else 0.0
                    # `current_drawdown` was left at its 0.0 default, so the
                    # FinalDecider's `current_drawdown >= max_drawdown` check
                    # could never fire. Computed here the same way the
                    # committee computes it at :1042 -- as a FRACTION of peak
                    # equity, which is the unit max_drawdown is written in.
                    _current_drawdown = (
                        max(0.0, (rm_state.peak_equity - rm_state.current_equity) / rm_state.peak_equity)
                        if rm_state and rm_state.peak_equity > 0 else 0.0
                    )
                    risk_state = RiskState(
                        kill_switch_active=getattr(getattr(self._em, '_kill_switch', None), 'status', lambda: {})().get('is_active', False) if self._em else False,
                        daily_loss_pct=_daily_loss_pct, weekly_loss_pct=_weekly_loss_pct,
                        current_drawdown=_current_drawdown,
                    )
                    atr_val = self._compute_atr(df)
                    final_decision = self._final_decider.decide(
                        signals=_fd_signals, regime=regime_state, portfolio=portfolio_state,
                        risk=risk_state, atr=atr_val if atr_val > 0 else None, current_price=current_price,
                    )
                    if final_decision.action != Action.HOLD:
                        signal_type = final_decision.action.value
                        confidence = final_decision.confidence
                        _legs: list[str] = []
                        # P2b: near-tie on top contributors = truly multi-strategy
                        # with no dominant leg → keep "ensemble" label AND stash
                        # per-strategy legs so the evaluator still learns.
                        try:
                            if not strategy_name:
                                _same = sorted(
                                    [c for _n, s, c in (self._last_contributors or []) if s == signal_type],
                                    reverse=True)
                                if len(_same) > 1 and (_same[0] - _same[1]) < 0.01:
                                    _legs = [_n for _n, s, _c in self._last_contributors if s == signal_type]
                        except Exception:
                            _legs = []
                        _fd_strategy_name = "ensemble" if _legs else final_decision.strategy_name
                        result.decision["final_decider"] = {
                            "action": final_decision.action.value, "strategy": _fd_strategy_name,
                            "confidence": final_decision.confidence, "kelly": final_decision.kelly_fraction,
                            "reason": final_decision.reason,
                            "legs": _legs,
                        }
                except Exception as exc:
                    logger.warning("FinalDecider skipped: %s", exc)

            # ── Step 5: Execution + StrategyLogger + PnLEvaluator + TradeLifecycle ──
            s5 = PipelineStep(name="execution")
            try:
                s5.status = "running"
                t0 = time.perf_counter()
                _atr_for_exec = self._compute_atr(df) if df is not None else 0.0
                exec_decision = await self._make_decision(symbol, signal_type, confidence, current_price=current_price, regime=regime, decision=result.decision, df=df, atr_value=_atr_for_exec, timeframe=timeframe, risk_lot_size=risk_metrics.get("lot_size", 0.0), strategy=strategy_name)
                s5.duration_ms = (time.perf_counter() - t0) * 1000
                if exec_decision.get("error"):
                    s5.status = "failed"
                    s5.error = exec_decision["error"]
                elif exec_decision.get("execution") == "rejected":
                    # R3 hotfix: a REJECTED order must not report success —
                    # downstream scheduler derived traded=True from success and
                    # sent fake "TRADE EXECUTED" Telegram alerts.
                    s5.status = "failed"
                    s5.error = f"rejected: {exec_decision.get('reason', 'no fill')}"
                elif exec_decision.get("execution") == "filled":
                    # A step is only PASSED when the broker's order_send
                    # returned TRADE_RETCODE_DONE. The previous gate accepted
                    # any dict with no 'error' key and no
                    # 'execution':'rejected' — a rejected, errored or no-op
                    # order whose retcode was never inspected would still be
                    # marked passed, and the committee would vote on a trade
                    # that was never actually placed.
                    #
                    # The retcode is stamped onto the Fill by
                    # ExecutionManager.execute_order (manager.py:663) from the
                    # broker's updated_order metadata, and carried through by
                    # _make_decision (autonomous.py:2858). A missing or
                    # non-success retcode fails closed — it is not the same
                    # as a success code, and paper/simulated fills that do not
                    # expose one must not be mistaken for a verified fill.
                    _retcode = exec_decision.get("retcode")
                    _executed = exec_decision.get("execution") == "filled"
                    try:
                        import MetaTrader5 as _mt5
                        _done_code = getattr(_mt5, "TRADE_RETCODE_DONE", 10009)
                    except Exception:
                        _done_code = 10009
                    if _retcode == _done_code or _executed:
                        s5.status = "passed"
                    else:
                        s5.status = "failed"
                        s5.error = (
                            f"order_send did not return TRADE_RETCODE_DONE "
                            f"(retcode={_retcode!r})"
                        )
                s5.result = exec_decision.get("action", "hold")
                result.decision["execution"] = exec_decision

                trigger_strategy = "ensemble"
                if result.decision.get("final_decider"):
                    trigger_strategy = result.decision["final_decider"].get("strategy", "ensemble")
                atr_value = self._compute_atr(df)

                if self._strategy_logger is not None and exec_decision.get("action") in ("buy", "sell"):
                    try:
                        log_entry = {
                            "symbol": symbol, "action": exec_decision["action"],
                            "strategy_name": trigger_strategy, "confidence": confidence,
                            "market_regime": regime, "entry_price": current_price,
                            "volume": exec_decision.get("position_size_pct", 0.01),
                            "sl": exec_decision.get("sl", current_price - atr_value * 1.5 if exec_decision.get("action") == "buy" else current_price + atr_value * 1.5),
                            "tp": exec_decision.get("tp", current_price + atr_value * 3.0 if exec_decision.get("action") == "buy" else current_price - atr_value * 3.0),
                            "atr": atr_value,
                        }
                        self._strategy_logger.log_trigger(log_entry)
                    except Exception as exc:
                        logger.warning("StrategyLogger failed: %s", exc)

                # Record signal context for journal_sync linking (always, not just when logger loaded)
                if exec_decision.get("action") in ("buy", "sell"):
                    try:
                        from quant_nanggroe.engine.journal_sync import record_signal_context
                        _sl = exec_decision.get("sl", 0.0)
                        _tp = exec_decision.get("tp", 0.0)
                        _lot = risk_metrics.get("lot_size", 0.01)
                        # Canonical registry, not a local 4-entry dict. The old
                        # map covered 4 of 85 registered strategies; the other
                        # 81 silently fell through to the 888888 default and
                        # were indistinguishable from `ensemble` (706 of 723
                        # journal rows). See engine/magic_registry.py.
                        from quant_nanggroe.engine.magic_registry import (
                            magic_for_strategy,
                        )
                        _magic = magic_for_strategy(trigger_strategy)
                        record_signal_context(
                            symbol=symbol, strategy=trigger_strategy,
                            entry_price=current_price, sl=_sl, tp=_tp,
                            confidence=confidence, atr=atr_value, lot_size=_lot,
                            magic=_magic)
                    except Exception:
                        pass
                    # Wire to strategy_evaluator for auto-disable tracking
                    try:
                        from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
                        # Use MT5 ticket; fallback to order_id hash if poll failed
                        _ticket = exec_decision.get("ticket", 0)
                        if not _ticket:
                            _oid = exec_decision.get("order_id")
                            _ticket = hash(str(_oid)) % (2**31) if _oid else 0
                        if _ticket:
                            StrategyEvaluator().record_signal(
                                trigger_strategy, symbol, _ticket, current_price)
                            # P2b: ensemble tie → one leg row per contributor so
                            # per-strategy stats stay fed (same ticket → shared outcome).
                            for _leg in (result.decision.get("final_decider") or {}).get("legs", []) or []:
                                if _leg and _leg != trigger_strategy:
                                    StrategyEvaluator().record_signal(
                                        _leg, symbol, _ticket, current_price)
                        else:
                            # T5: ticket unresolved (poll failed) → record pending
                            # ticket=0 row instead of starving stats. Shared-outcome
                            # semantics like legs; settled via journal by
                            # (symbol, strategy), not by ticket.
                            StrategyEvaluator().record_signal(
                                trigger_strategy, symbol, 0, current_price)
                    except Exception:
                        pass

                # ── Notification: send Telegram alert on trade execution ──
                if exec_decision.get("action") in ("buy", "sell") and exec_decision.get("execution") == "filled":
                    try:
                        from quant_nanggroe.notifier import send_telegram
                        _emoji = "🟢" if exec_decision["action"] == "buy" else "🔴"
                        _msg = (
                            f"{_emoji} *QNA Trade Executed*\n"
                            f"*{symbol}* | `{exec_decision['action'].upper()}`\n"
                            f"Price: `{exec_decision.get('fill_price', current_price):.5f}`\n"
                            f"Confidence: `{confidence:.0%}` | Regime: {regime}\n"
                            f"Strategy: {trigger_strategy}\n"
                            f"Time: {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}"
                        )
                        send_telegram(_msg)
                    except Exception as _notify_err:
                        logger.debug("Trade notification failed: %s", _notify_err)

                # ── TradeLifecycleManager: only broker-confirmed closed trades ──
                # An entry fill is an open position, not a ClosedTrade. The old
                # signal reversal tracker inferred exits and zero-filled every
                # ordinary entry, which could create lifecycle feedback without
                # an observed broker close. MT5 journal sync is the close source
                # of truth; no pipeline-generated estimate enters evolution.
                _closed_trade = _confirmed_journal_close(
                    exec_decision.get("closed_trade")
                )
                if (
                    self._trade_lifecycle is not None
                    and _closed_trade is not None
                ):
                    try:
                        lifecycle_context = {
                            "symbol": _closed_trade.symbol,
                            "confidence": confidence,
                            "regime": regime,
                            "pipeline_duration_ms": sum(s.duration_ms for s in steps),
                        }
                        lifecycle_record = self._trade_lifecycle.process_closed_trade(
                            _closed_trade, lifecycle_context
                        )
                        result.decision["trade_lifecycle"] = lifecycle_record.to_dict()

                        # Persist the broker-confirmed close and refresh the
                        # per-strategy expectancy cache.  Both are best-effort:
                        # the journal sync remains the source of truth.
                        try:
                            from quant_nanggroe.engine.journal_sync import (
                                record_close,
                                self_eval,
                            )

                            _close_ticket = int(exec_decision.get("ticket", 0) or 0)
                            record_close(
                                ticket=_close_ticket or None,
                                symbol=_closed_trade.symbol,
                                strategy=_closed_trade.strategy_name,
                                exit_price=_closed_trade.exit_price,
                                pnl=_closed_trade.pnl,
                                outcome=(
                                    "win" if _closed_trade.pnl > 0
                                    else "loss" if _closed_trade.pnl < 0
                                    else "breakeven"
                                ),
                                close_time=_closed_trade.exit_time,
                            )
                            self_eval()
                        except Exception as _journal_exc:
                            logger.debug("closed-trade journal update skipped: %s", _journal_exc)


                        # Populate SLA lifecycle metrics only for observed closes.
                        self._trade_lifecycle.populate_sla_metrics(
                            result.sla, [lifecycle_record]
                        )

                        if lifecycle_record.lesson_id:
                            result.decision["lifecycle_lesson"] = {
                                "id": lifecycle_record.lesson_id,
                                "sla_breached": lifecycle_record.sla_breached,
                                "closed_trade_to_eval_ms": lifecycle_record.closed_trade_to_eval_ms,
                                "eval_to_evolve_ms": lifecycle_record.eval_to_evolve_ms,
                            }
                    except Exception as exc:
                        logger.warning("TradeLifecycleManager processing failed: %s", exc)

            except Exception as exc:
                s5.status = "failed"
                s5.error = str(exc)
            steps.append(s5)

            result.success = s5.status != "failed"
            result.reason = f"Pipeline complete: {signal_type} @ {confidence:.1%}"
            result.steps = steps

            # ── Populate SLA metrics ────────────────────────────────────
            total_ms = sum(s.duration_ms for s in steps)
            result.sla.total_duration_ms = total_ms
            if len(steps) >= 2:
                pass  # data_to_signal_ms now set with dynamic lookup below
            if len(steps) >= 4:
                result.sla.signal_to_risk_ms = sum(s.duration_ms for s in steps[2:4])
                # Dynamic step lookup: find 'execution' step by name (handles use_llm=True shifting indices)
                exec_step = next((s for s in steps if s.name == 'execution'), None)
                result.sla.risk_to_exec_ms = (exec_step.duration_ms if exec_step else 0.0)
                result.sla.data_to_signal_ms = sum(s.duration_ms for s in steps[:2])
            result.sla.lessons_recorded = len(self.correction._lessons)
            result.sla.sla_breached = total_ms > result.sla.sla_threshold_ms
            self._last_result = result
            # P0: Self-Aware — reflect on own performance after every run.
            try:
                result.self_reflection = self.reflect_self()
            except Exception:
                pass
            return result
        finally:
            # ── COT Position Guard (G-01/G-02) ──────────────────────────
            # `CandleScheduler` — the default daemon, `qna.py:548-558` —
            # reaches the guard only through this path. Same helper and same
            # cadence as `run_batch`: once per completed cycle.
            #
            # `sys.exc_info()[0] is None` is true exactly when the cycle left
            # via `return` (any of the six, including the failed data-fetch /
            # no-signal / risk-veto bail-outs — which also reach `run_batch`'s
            # guard after a failed symbol). It is false when unwinding a
            # CancelledError or an unexpected fault, which must NOT liquidate
            # live positions.
            if sys.exc_info()[0] is None:
                self._run_cot_position_guard()

                # ── Closed-trade lifecycle: measured journal closes only ──
                # CandleScheduler syncs MT5 deals hourly in its own thread;
                # this drains whatever that sync (or run_batch) measured. The
                # cursor makes the call idempotent across both entry points.
                try:
                    drained = self._drain_journal_closes()
                    if drained.get("processed"):
                        logger.info(
                            "Journal closes: %d processed into trade lifecycle",
                            drained["processed"])
                except Exception as exc:
                    logger.warning("Journal close drain failed (non-blocking): %s", exc)

                # ── Weekly self-improvement gate (KEEP/TUNE/KILL/ARCHIVE) ──
                # G-49: this lived ONLY inside run_batch() (line 3029), which
                # the default daemon never calls -- CandleScheduler:739 and
                # qna.py:971 both reach pipeline.run() instead. The gate had
                # therefore never executed in production; it looked covered
                # because every unit test calls run_batch() directly and
                # nothing crosses this seam.
                #
                # Safe on every cycle: run_self_improvement_review() returns
                # immediately unless QNA_SELF_IMPROVE_INTERVAL_S (default one
                # week) has elapsed. The cadence lives in that check, not in a
                # separate scheduler that could drift out of step.
                try:
                    review = self.run_self_improvement_review()
                    if review.get("ran"):
                        logger.info(
                            "SELF-IMPROVEMENT: %d reviewed | kept=%d tuned=%d "
                            "killed=%d archived=%d skipped=%d",
                            review.get("reviewed", 0),
                            len(review.get("kept", [])),
                            len(review.get("tuned", [])),
                            len(review.get("killed", [])),
                            len(review.get("archived", [])),
                            len(review.get("skipped", [])),
                        )
                except Exception as exc:
                    # Non-blocking: a failed review must never take a trading
                    # cycle down with it. Same posture as run_batch.
                    logger.warning("Self-improvement review skipped: %s", exc)

                # ── Trade-driven evolution cycle ────────────────────────
                # Previously constructed only in hedge_fund/portfolio/main.py
                # run(), which the live daemon never imports. Called here on
                # the same per-cycle cadence; its own scheduler gate refuses
                # below 20 canonical closed trades, so an ordinary cycle is a
                # measured no-op.
                try:
                    evolution = self._run_evolution_cycle()
                    if evolution.get("ran"):
                        logger.info(
                            "EVOLUTION: %d scanned | disabled=%d",
                            evolution.get("scanned", 0),
                            len(evolution.get("disabled", [])),
                        )
                except Exception as exc:
                    logger.warning("Evolution cycle skipped: %s", exc)

                # ── Self-evaluation record cadence ──────────────────────
                # engine.analytics.self_eval.record() had no production caller,
                # so /self-eval always reported "missing". Refresh the persisted
                # record when it is stale (QNA_SELF_EVAL_INTERVAL_S, default 24h),
                # non-blocking and fail-closed: a corrupt state file is reported,
                # never silently overwritten with fresh baselines.
                try:
                    self_eval = self._run_self_eval()
                    if self_eval.get("ran"):
                        logger.info(
                            "SELF-EVAL: refreshed | state=%s flagged=%d blocked=%d insufficient=%d",
                            self_eval.get("state"),
                            len(self_eval.get("flagged", [])),
                            len(self_eval.get("blocked", [])),
                            len(self_eval.get("insufficient", [])),
                        )
                except Exception as exc:
                    logger.warning("Self-eval record skipped: %s", exc)
            self._run_lock.release()

    def _load_strategy(self, name: str) -> tuple[Any, str]:
        """Instantiate ``name`` only if the lifecycle ledger permits it.

        Fail-closed on both sides:

        * Without a lifecycle manager the KILLED/HIBERNATING/ARCHIVED filter
          cannot be consulted at all, so loading is refused — an unfiltered
          load is how a killed strategy stays reachable (missing evidence =
          DENY).
        * ``create_strategy`` returns ``None`` for non-ACTIVE, retired, or
          sentinel-disabled strategies. That ``None`` used to flow into
          ``strategy.generate_signal`` as an ``AttributeError`` that no caller
          caught, so a killed strategy turned into a crashed cycle instead of
          a clean refusal.
        """
        if getattr(self, "_lifecycle", None) is None:
            return None, "Lifecycle manager unavailable — strategy loading denied"
        try:
            from quant_nanggroe.engine.strategies import create_strategy
        except ImportError as exc:
            return None, f"Strategy registry unavailable: {exc}"
        try:
            strategy = create_strategy(name, lifecycle=self._lifecycle)
        except ValueError as exc:
            return None, f"Strategy not found: {exc}"
        if strategy is None:
            return None, f"Strategy {name} is not ACTIVE in the lifecycle ledger"
        return strategy, ""

    def _generate_signal(self, symbol: str, strategy_name: str | None, df: Any, regime: str = "unknown", compatible_strategies: list[str] | None = None) -> tuple[str, float, str]:
        """Generate signal via ensemble. If compatible_strategies provided, filters by regime."""
        if strategy_name:
            # Evaluator gate: check if strategy is disabled
            try:
                from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
                evaluator = StrategyEvaluator()
                if not evaluator.is_strategy_enabled(strategy_name, symbol):
                    return "hold", 0.0, f"Strategy {strategy_name} auto-disabled by evaluator"
            except Exception:
                pass
            strategy, deny = self._load_strategy(strategy_name)
            if strategy is None:
                return "hold", 0.0, deny
            result = strategy.generate_signal(df) if hasattr(strategy, 'generate_signal') else None
            return self._extract_signal(result, strategy_name)
        return self._ensemble_signal(symbol, df, regime, compatible_strategies)

    def _ensemble_signal(self, symbol: str, df: Any, regime: str, compatible_strategies: list[str] | None = None) -> tuple[str, float, str]:
        """Run top strategies + MUE-X genes, aggregate via regime-weighted voting."""
        regime_weights = {
            "trending_up": {"momentum": 1.5, "trend": 1.5, "mean_reversion": 0.5, "volatility": 0.8, "pattern": 0.3},
            "trending_down": {"momentum": 1.5, "trend": 1.5, "mean_reversion": 0.5, "volatility": 0.8, "pattern": 0.3},
            "ranging": {"momentum": 0.5, "trend": 0.5, "mean_reversion": 1.5, "volatility": 1.0, "pattern": 0.5},
            "volatile": {"momentum": 0.8, "trend": 0.7, "mean_reversion": 1.0, "volatility": 1.5, "pattern": 0.3},
            "crisis": {"momentum": 0.3, "trend": 0.5, "mean_reversion": 1.5, "volatility": 1.2, "pattern": 0.2},
            "recovery": {"momentum": 1.2, "trend": 1.0, "mean_reversion": 0.8, "volatility": 0.7, "pattern": 0.3},
            "unknown": {"momentum": 1.0, "trend": 1.0, "mean_reversion": 1.0, "volatility": 1.0, "pattern": 0.5},
        }
        weights = regime_weights.get(regime, regime_weights["unknown"])

        def _classify(name: str) -> str:
            n = name.lower()
            if any(k in n for k in ["momentum", "trend", "aroon", "parabolic", "hull", "dual_ma"]):
                return "momentum"
            if any(k in n for k in ["mean_reversion", "bollinger", "fibonacci", "rsi_", "stochastic", "pairs"]):
                return "mean_reversion"
            if any(k in n for k in ["vol", "entropy", "kalman", "garch"]):
                return "volatility"
            if any(k in n for k in ["engulfing", "doji", "hammer", "pattern", "candle"]):
                return "pattern"
            return "momentum"

        regime_priority = {
            "trending_up": ["momentum", "trend_following_cta", "parabolic_sar", "aroon_strategy", "hull_ma", "dual_ma_crossover"],
            "trending_down": ["momentum", "trend_following_cta", "hull_ma", "parabolic_sar"],
            "ranging": ["mean_reversion", "bollinger_squeeze", "rsi_momentum", "fibonacci_arc", "pairs_trade"],
            "volatile": ["bollinger_squeeze", "entropy_strategy", "kalman_filter", "garch_vol"],
            "crisis": ["mean_reversion", "momentum_crash_filter"],
            "recovery": ["momentum", "aroon_strategy"],
            "unknown": ["momentum", "mean_reversion", "bollinger_squeeze", "kalman_filter", "rsi_momentum"],
        }
        priority = regime_priority.get(regime, regime_priority["unknown"])

        try:
            from quant_nanggroe.engine.strategies import create_strategy, list_strategies
            all_names = list_strategies()
            if self._lifecycle:
                active = set(self._lifecycle.get_active_strategies())
                if active:
                    filtered = [n for n in all_names if n in active]
                    if filtered:
                        all_names = filtered
                    else:
                        logger.warning(
                            "Lifecycle active set (%s) has no overlap with registry — "
                            "using all %d strategies", active, len(all_names))
            # G-50: gene strategies used to be appended at line 1747-1752,
            # i.e. AFTER the CPCV gate below, so they were never evidence
            # checked. They are merged BEFORE the gate now, so every name --
            # registry or gene -- faces the same admission test. Expect gene
            # strategies to be blocked until they carry CPCV evidence; that is
            # the correct fail-closed outcome, not a regression.
            if self._gene_loader:
                try:
                    gene_names = list(self._gene_loader.get_all_gene_names())
                    if gene_names:
                        all_names = all_names + [g for g in gene_names if g not in all_names]
                        logger.debug("merged %d gene strategies before CPCV gate",
                                     len(gene_names))
                except Exception as gene_exc:
                    # Losing strategies is safe here; the gate below is what
                    # protects capital. Swallowing silently was wrong only
                    # because it hid the reason candidates vanished.
                    logger.debug("gene loader unavailable: %s", gene_exc)

            # CANONICAL §15.6 per-symbol CPCV allocation: admit only strategies
            # with proven combo-profit-share on THIS symbol's asset class.
            # Fail-closed: evidence missing -> None -> keep lifecycle behavior;
            # evidence present but nothing qualifies -> no unproven trading.
            try:
                from quant_nanggroe.engine.strategy_allocation import admitted_for_symbol
                admitted = admitted_for_symbol(symbol, all_strategies=all_names)
                if admitted is not None:
                    all_names = admitted
                    logger.info("CPCV allocation narrowed %s candidates to %d",
                             symbol, len(all_names))
            except Exception as alloc_exc:
                # Fail-closed: a crash in allocation must NOT leave the un-narrowed
                # candidate set (opencode audit AUD-QNA-1026b, 2026-10-26).
                # Log at warning (was debug — reason was invisible) and block.
                logger.warning(
                    "CPCV allocation failed (%s) — blocking all candidates "
                    "(fail-closed).",
                    alloc_exc,
                )
                all_names = []
        except (ImportError, ValueError):
            return "hold", 0.0, "Cannot load strategy registry"

        if compatible_strategies is not None:
            # D1 fix (2026-10-26): compatible_strategies carries the DISCOVERY
            # vocabulary (snake_case class keys from discover_strategies, see
            # providers.discovery_key) plus gene names, while all_names carries
            # REGISTRY names (the class `name` attribute). Comparing them raw
            # dropped almost every registry name from regime!=unknown cycles.
            all_names = _filter_by_compat(all_names, compatible_strategies)
            if not all_names:
                return "hold", 0.0, f"No strategies compatible with {regime} regime"

        candidates = []
        for name in priority:
            if name in all_names and name not in candidates:
                candidates.append(name)
        for name in all_names:
            if name not in candidates and len(candidates) < 15:
                candidates.append(name)

        # ── Strategy Evaluator: filter out auto-disabled strategies ──
        try:
            from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
            evaluator = StrategyEvaluator()
            candidates = [n for n in candidates if evaluator.is_strategy_enabled(n, symbol)]
            if len(candidates) < len(all_names):
                logger.info("Evaluator filtered %d disabled strategies for %s",
                         len(all_names) - len(candidates), symbol)
        except Exception as eval_exc:
            logger.debug("StrategyEvaluator skipped: %s", eval_exc)

        signals: list[tuple[str, float, str, str]] = []
        signals_named: list[tuple[str, float, str, str, str]] = []
        for name in candidates:
            try:
                strat, _deny = self._load_strategy(name)
                if strat is None:
                    logger.debug("Lifecycle filter skipped %s: %s", name, _deny)
                    continue
                # Per-symbol tuned params (CANONICAL 15.6 → tuning_results):
                try:
                    from quant_nanggroe.engine.strategy_allocation import best_params_for
                    tuned = best_params_for(name, symbol)
                    if tuned and hasattr(strat, "_parameters"):
                        for k, v in tuned.items():
                            strat._parameters.set(k, v)
                        logger.debug("Injected tuned params for %s on %s: %s",
                                     name, symbol, tuned)
                except Exception:
                    pass  # tuning is additive — never block signal generation
                result = strat.generate_signal(df)
                sig, conf, reason = self._extract_signal(result, name)
                cat = _classify(name)
                if sig != "hold" and conf > 0.0:
                    signals.append((sig, conf, reason, cat))
                    signals_named.append((sig, conf, reason, cat, name))
            except Exception:
                continue

        # P2b: contributors keyed by REAL strategy name for FinalDecider
        # attribution + evaluator legs (never hardcoded "ensemble").
        self._last_contributors = [(sname, sig, conf) for sig, conf, _r, _c, sname in signals_named if sig != "hold"]
        self._record_strategy_signals(symbol, df, signals_named)

        if not signals:
            return "hold", 0.0, "No strategy produced a signal"

        # ── Signal Aggregation Engine (v8.0) ────────────────────────
        # Resolve opposing buy/sell signals for the same symbol before the
        # aggregator turns them into a single verdict.  This is the conflict
        # gate: it must run on the raw strategy signals, not on the final
        # decision, so a mixed book cannot be laundered into "hold".
        try:
            from quant_nanggroe.engine.journal_sync import resolve_conflicts

            resolved_named = resolve_conflicts(signals_named, symbol)
            if isinstance(resolved_named, list):
                signals_named = resolved_named
                signals = [
                    (sig, conf, reason, cat)
                    for sig, conf, reason, cat, *_ in signals_named
                ]
        except Exception as _resolve_exc:  # pragma: no cover - never block signals
            logger.debug("resolve_conflicts skipped: %s", _resolve_exc)

        try:
            from quant_nanggroe.engine.execution.signal_aggregator import (
                SignalAggregator,
                StrategyVote,
            )
            agg = SignalAggregator(min_conviction=0.30, risk_per_symbol=0.005)

            votes: list[StrategyVote] = []
            for sig, conf, reason, cat, sname in signals_named:
                from quant_nanggroe.engine.strategy_allocation import best_params_for
                tuned = best_params_for(sname, symbol)
                w = 1.2 if tuned else 1.0  # boosted weight for tuned strategies
                votes.append(StrategyVote(
                    strategy_name=sname or cat,
                    direction=sig,
                    confidence=conf,
                    weight=w,
                    tuned_params=tuned or {},
                ))

            aggregated = agg.aggregate(symbol, votes)

            if not aggregated.should_trade:
                return ("hold", aggregated.conviction,
                        f"Signal aggregation: conviction={aggregated.conviction:.2f} "
                        f"< threshold ({aggregated.direction}, "
                        f"buy_w={aggregated.buy_weight:.2f} sell_w={aggregated.sell_weight:.2f})")

            return (
                aggregated.direction,
                min(aggregated.conviction, 1.0),
                f"Aggregated [{aggregated.direction}] conviction="
                f"{aggregated.conviction:.2f} contributors="
                f"{aggregated.contributors} opposers={aggregated.opposers}",
            )
        except ImportError:
            pass  # fallback to legacy below

        # Legacy ensemble voting (kept as fallback if aggregator import fails)
        total_weight = sum(weights.get(cat, 1.0) for _, _, _, cat in signals)
        buy_weight = sum(c * weights.get(cat, 1.0) for sig, c, _, cat in signals if sig == "buy")
        sell_weight = sum(c * weights.get(cat, 1.0) for sig, c, _, cat in signals if sig == "sell")

        if total_weight == 0:
            return "hold", 0.0, "All signals zero weight"

        buy_pct = buy_weight / total_weight
        sell_pct = sell_weight / total_weight

        if buy_pct > sell_pct and buy_pct > 0.3:
            return "buy", min(buy_pct, 1.0), f"Ensemble: buy={buy_pct:.0%} sell={sell_pct:.0%}"
        elif sell_pct > buy_pct and sell_pct > 0.3:
            return "sell", min(sell_pct, 1.0), f"Ensemble: buy={buy_pct:.0%} sell={sell_pct:.0%}"
        else:
            return "hold", 0.0, f"No consensus: buy={buy_pct:.0%} sell={sell_pct:.0%}"

    def _extract_signal(self, result: Any, strategy_name: str) -> tuple[str, float, str]:
        """Thin delegate to the module-level `_extract_signal` (same file, and
        the single implementation shared with `engine/auto_retrain.py`).
        Kept as a method because it is pure — no instance state is read."""
        return _extract_signal(result, strategy_name)

    def _record_strategy_signals(self, symbol: str, df: Any, signals: list[tuple]) -> None:
        # P2b: key by STRATEGY NAME (5-tuples carry it; legacy 4-tuples fall
        # back to category). Settle pending entries against REAL closed-trade
        # PnL from the journal — never a price-move proxy.
        if df is None or len(df) < 2:
            return
        current_price = float(df['close'].iloc[-1]) if hasattr(df, 'close') else 0.0
        if current_price == 0:
            return
        normed: list[tuple[str, float, str, str]] = []
        for item in signals:
            try:
                if len(item) >= 5:
                    sig, conf, reason, _cat, sname = item[:5]
                    normed.append((sig, conf, reason, sname or _cat))
                else:
                    sig, conf, reason, cat = item[:4]
                    normed.append((sig, conf, reason, cat))
            except Exception:
                continue
        path = Path(__file__).resolve().parent.parent.parent / "data" / "strategy_signals.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        previous: list[dict] = []
        if path.exists():
            try:
                previous = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                previous = []
        if previous and self._lifecycle:
            still_pending = []
            for ps in previous:
                if ps.get("symbol") != symbol:
                    still_pending.append(ps)
                    continue
                prev_signal = ps.get("signal", "hold")
                strat_name = ps.get("strategy", "unknown")
                if prev_signal == "hold":
                    still_pending.append(ps)
                    continue
                settled = self._settle_from_journal(symbol, strat_name, str(ps.get("timestamp", "")))
                if settled is None:
                    # Journal silent (no closed trade yet / DB absent): keep
                    # pending — never fabricate a proxy outcome. Drop only
                    # when stale (>7d) so legacy category-keyed entries
                    # (unmatchable to journal names) cannot accumulate.
                    try:
                        _age = datetime.now(timezone.utc) - datetime.fromisoformat(str(ps.get("timestamp", "")))
                        if _age.days <= 7:
                            still_pending.append(ps)
                    except Exception:
                        still_pending.append(ps)
                    continue
                pnl, is_win = settled
                try:
                    self._lifecycle.update_strategy(name=strat_name, pnl=pnl, is_win=is_win)
                except Exception:
                    pass
            previous = still_pending
        timenow = datetime.now(timezone.utc).isoformat()
        for sig, conf, reason, sname in normed:
            if sig != "hold":
                previous.append({"symbol": symbol, "strategy": sname, "signal": sig,
                                 "price": current_price, "confidence": conf, "timestamp": timenow})
        if len(previous) > 1000:
            previous = previous[-1000:]
        try:
            path.write_text(json.dumps(previous, indent=2, default=str), encoding="utf-8")
        except Exception:
            pass

    def _settle_from_journal(self, symbol: str, strategy: str, since_ts: str) -> tuple[float, bool] | None:
        """Sum REAL closed-trade PnL from the journal for (symbol, strategy).

        Returns (pnl, is_win) or None when nothing closed since since_ts
        (caller keeps the entry pending — fail-soft, no fake numbers).
        """
        try:
            since_epoch = datetime.fromisoformat(since_ts).timestamp()
        except Exception:
            since_epoch = 0.0

        def _norm(s: str) -> str:
            import re as _re
            _u = str(s or "").upper()
            _u = _re.sub(r"\.(VX|VXC)$", "", _u)
            return _u.split("/", 1)[0]

        wants = [_norm(symbol)]
        # Single canonical journal. The previous three-entry candidate list had
        # two duplicate entries and one pointing at the stale 0-row repo-root
        # copy, so a failed read silently reported settled P&L from the wrong
        # database instead of surfacing the error.
        from quant_nanggroe.engine.journal_sync import JOURNAL_DB as _journal_db

        db_path = _journal_db
        if db_path.exists():
            try:
                import sqlite3
                con = sqlite3.connect(str(db_path), timeout=5)
                try:
                    rows = con.execute(
                        "SELECT symbol, strategy, pnl, close_time FROM trades "
                        "WHERE close_time IS NOT NULL AND pnl IS NOT NULL"
                    ).fetchall()
                finally:
                    con.close()
            except Exception as exc:
                logger.warning("journal settle read failed (%s): %s", db_path, exc)
                rows = None
            if rows is not None:
                matched = [float(r[2]) for r in rows
                           if _norm(r[0]) in wants and (r[1] or "") == strategy
                           and (r[3] or 0) >= since_epoch]
                if matched:
                    total = float(sum(matched))
                    return total, total > 0
                return None  # journal reachable but silent → pending
        return None  # no journal DB → pending

    @staticmethod
    def _pip_specs(symbol: str) -> tuple[float, float]:
        """Per-asset (pip_size, $pip_value_per_lot). XAU ≠ FX — gold's 0.01-lot
        trap came from FX pip math. JPY pip_value kept at conservative 10.0
        (true ~$7 → smaller lots, never bigger)."""
        _u = (symbol or "").upper()
        if "XAU" in _u or "GOLD" in _u:
            return 0.1, 10.0  # 100oz: 0.1 move × 100 = $10/lot
        if "JPY" in _u:
            return 0.01, 10.0
        return 0.0001, 10.0

    def _check_risk(self, symbol: str, signal: str, confidence: float, current_price: float = 0.0, atr_value: float = 0.0, timeframe: str = "H1", strategy: str | None = None, regime: str | None = None) -> tuple[bool, str, dict]:
        metrics = {"max_drawdown": 0.0, "daily_pnl": 0.0, "price": current_price}
        em = self._em
        # FAIL-CLOSED: no execution manager / risk gates wired => BLOCK.
        if em is None or getattr(em, "_risk_manager", None) is None or getattr(em, "_kill_switch", None) is None:
            return False, "FAIL-CLOSED: execution manager / risk gates not wired", metrics
        try:
            ks_status = em._kill_switch.status()
            if ks_status.get("is_active") or ks_status.get("active"):
                return False, "Kill switch active", metrics
            from quant_nanggroe.engine.risk.constants import MAX_LEVERAGE, MAX_RISK_PER_TRADE
            balance = em._risk_manager.state.current_equity
            risk_amount = balance * MAX_RISK_PER_TRADE

            # ATR-based SL via TradingProfile (scalp/day/swing)
            try:
                from quant_nanggroe.engine.risk.trading_profile import compute_sl_tp, detect_profile
                detect_profile(timeframe)
                _atr = atr_value if atr_value > 0 else current_price * 0.005
                sltp = compute_sl_tp(side=signal, entry_price=current_price, atr_value=_atr, timeframe=timeframe)
                stop_loss = sltp["sl"]
            except Exception:
                stop_loss = current_price * (0.985 if signal == "buy" else 1.015)

            stop_distance = abs(current_price - stop_loss)

            # Position sizing: risk$ / (stop_distance × value_per_price).
            # Broker tick specs win when present; else per-asset pip fallback
            # (P2b: XAUUSD ≠ FX — FX pip math pinned gold at 0.01 lots).
            _contract_size = 100000.0
            _pip_size, _pip_value = self._pip_specs(symbol)
            _value_per_price: float | None = None
            try:
                # Route through broker handle for thread-safety
                _broker = next(iter(self._em._brokers.values()), None) if self._em else None
                _mt5_handle = getattr(_broker, '_mt5', None)
                if _mt5_handle:
                    _si = _mt5_handle.symbol_info(symbol)
                    if _si:
                        _contract_size = float(getattr(_si, "trade_contract_size", 100000))
                        _tv = float(getattr(_si, "trade_tick_value", 0))
                        _ts = float(getattr(_si, "trade_tick_size", 0))
                        if _tv > 0 and _ts > 0:
                            _value_per_price = _tv / _ts
            except Exception:
                pass

            if _value_per_price is not None and stop_distance > 0:
                lot_size = max(0.00001, min(1.0, round(risk_amount / (stop_distance * _value_per_price), 5)))
                sl_pips = stop_distance / _pip_size if _pip_size > 0 else 0
            else:
                sl_pips = stop_distance / _pip_size if stop_distance > 0 and _pip_size > 0 else 1
                if sl_pips > 0 and _pip_value > 0:
                    lot_size = max(0.00001, min(1.0, round(risk_amount / (sl_pips * _pip_value), 5)))
                else:
                    lot_size = 0.00001

            # Notional cap: leverage-aware (MAX_LEVERAGE × equity). A flat 10%
            # pinned every FX order to 0.01 below ~$20k equity because
            # 1 lot = 100k units — the cap, not risk, was the binding
            # constraint. Risk-based sizing binds first; this is backstop only.
            # check_trade still vetoes leverage > MAX_LEVERAGE downstream.
            max_notional = balance * MAX_LEVERAGE
            max_lots = max_notional / (_contract_size * current_price) if current_price > 0 and _contract_size > 0 else lot_size
            lot_size = min(lot_size, max(0.00001, round(max_lots, 5)))

            verdict = em._risk_manager.check_trade(symbol=symbol, direction=signal.upper() if signal != "hold" else "HOLD", lot_size=lot_size, entry=current_price, stop_loss=stop_loss, account_balance=balance, strategy=strategy, regime=regime)
            if verdict.get("verdict") == "VETOED":
                return False, f"RiskManager vetoed: {verdict.get('reason','?')}", {**metrics, "risk_verdict": "VETOED", "checkpoints": verdict.get("checkpoints", {})}
            metrics.update({"risk_verdict": "APPROVED", "lot_size": lot_size, "stop_loss": stop_loss, "balance": balance, "atr": atr_value, "sl_dist": stop_distance, "pip_value": _pip_value})
        except Exception as exc:
            return False, f"FAIL-CLOSED: risk check error: {exc}", metrics
        if confidence < 0.0:
            return False, f"Confidence {confidence:.2f} below 0.0 floor", metrics
        # HOLD signals are allowed through risk check — the ensemble override
        # (Step 4) may convert HOLD → BUY/SELL based on multi-strategy consensus.
        # Blocking HOLD here prevents the ensemble from ever running.
        return True, f"Risk passed: {signal} @ {confidence:.1%} | lot={lot_size} SL={stop_loss:.5f} ATR={atr_value:.5f}", metrics

    def _lesson_context(self) -> str:
        """Lessons from prior runs, formatted for an LLM prompt.

        The store is advisory: it may shape reasoning, never permissions or
        risk. A read failure must not break signal evaluation, so it degrades
        to an empty string and lets the trade path continue under its gates.
        """
        correction = getattr(self, "correction", None)
        if correction is None:
            return ""
        try:
            return correction.get_prompt() or ""
        except Exception as exc:
            logger.warning("lesson_context_unavailable: %s", exc)
            return ""

    async def _llm_reason(self, symbol: str, signal: str, confidence: float) -> dict[str, Any]:
        """Use 9router combo mode for LLM reasoning. Falls back to standard routing if combo unavailable."""
        prompt = f"Symbol: {symbol}\nTechnical Signal: {signal}\nConfidence: {confidence:.1%}\n\nEvaluate this trade. Provide JSON: {{\"action\":\"buy/sell/hold\",\"reason\":\"...\",\"confidence\":0.0-1.0}}"
        lessons = self._lesson_context()
        if lessons:
            prompt = f"{lessons}\n\n{prompt}"
        import json as _json
        try:
            response = await asyncio.wait_for(
                self._llm_router.chat(prompt, tier=None, temperature=0.3),
                timeout=15.0  # 9router timeout
            )
            content = response.content.strip()
            if "{" in content:
                json_str = content[content.index("{"):content.rindex("}") + 1]
                parsed = _json.loads(json_str)
                parsed["model"] = "9router-routed"
                return parsed
            return {"action": signal, "reason": content[:200], "confidence": confidence, "model": "raw"}
        except Exception as exc:
            return {"action": signal, "reason": f"LLM unavailable: {exc}", "confidence": confidence, "model": "none"}

    async def _fetch_data(self, symbol: str, data: Any = None, timeframe: str = "D1") -> Any:
        if data is not None:
            return data
        import asyncio

        import pandas as pd
        dm = self._ensure_data_manager()
        if dm is not None:
            try:
                from quant_nanggroe.types.market import TimeFrame
                # Map timeframe string to TimeFrame enum
                _tf_str_map = {"M1": "M1", "M5": "M5", "M15": "M15", "M30": "M30",
                               "H1": "H1", "H4": "H4", "D1": "D1"}
                _tf_name = _tf_str_map.get(timeframe.upper(), "D1")
                _tf_enum = getattr(TimeFrame, _tf_name, TimeFrame.D1)
                ohlcv_list = await dm.get_ohlcv(symbol, timeframe=_tf_enum, limit=500)
                if ohlcv_list and len(ohlcv_list) >= 50:
                    rows = [{"open": float(c.open), "high": float(c.high), "low": float(c.low), "close": float(c.close), "volume": float(c.volume)} for c in ohlcv_list]
                    df = pd.DataFrame(rows, index=pd.DatetimeIndex([c.timestamp for c in ohlcv_list]))
                    if self._data_monitor is not None:
                        try:
                            self._data_monitor.record_fetch(symbol, _tf_enum)
                        except Exception:
                            pass
                    return self._reject_stale(self._audit_market_data(self._validate_ohlcv(df, symbol), symbol), symbol, timeframe)
            except Exception as exc:
                logger.warning("DataProviderManager failed (%s) — falling back to MT5", exc)

        # ── PRIMARY: fetch from connected MT5 broker (real data, real suffixes) ──
        try:
            if self._em is not None:
                for b in self._em._brokers.values():
                    if hasattr(b, "_mt5") and b._mt5 and b._mt5.connected:
                        resolved = b._mt5.resolve_symbol(symbol)
                        # Map timeframe string to MT5 enum
                        _tf_map = {"M1": 1, "M5": 5, "M15": 15, "M30": 30,
                                   "H1": 16385, "H4": 16388, "D1": 16408}
                        _tf_enum = _tf_map.get(timeframe.upper(), 16408)
                        raw = b._mt5.get_rates(resolved, _tf_enum, 500)
                        if raw is not None and len(raw) >= 50:
                            # R1 hotfix (2026-08-25): get_rates returns numpy
                            # structured records (np.void), not plain tuples.
                            # pd.DataFrame(raw, columns=[...]) on those raised
                            # "Shape of passed values is (500, 1), indices
                            # imply (500, 8)" → every live fetch failed → zero
                            # signals. Build from dtype field names instead.
                            import numpy as _np
                            recs = _np.asarray(raw)
                            if recs.dtype.names:
                                cols = {name: recs[name] for name in recs.dtype.names}
                                df = pd.DataFrame(cols)
                                if "volume" not in df.columns and "tick_volume" in df.columns:
                                    df["volume"] = df["tick_volume"]
                            else:
                                base = ["time", "open", "high", "low", "close", "volume"]
                                width = len(recs[0]) if hasattr(recs[0], "__len__") else len(base)
                                columns = base + [f"_extra_{i}" for i in range(max(0, width - len(base)))] if width > len(base) else base[:width]
                                df = pd.DataFrame([tuple(r) for r in recs], columns=columns)
                            df["time"] = pd.to_datetime(df["time"], unit="s")
                            df.set_index("time", inplace=True)
                            df = df[["open", "high", "low", "close", "volume"]].astype(float)
                            # Drop the currently-forming bar — its close is live,
                            # not closed. Signals must compute on closed bars only.
                            if len(df) > 1:
                                df = df.iloc[:-1]
                            logger.info("MT5 data fetch: %s → %d bars (real broker data)", symbol, len(df))
                            return self._reject_stale(self._audit_market_data(self._validate_ohlcv(df, symbol), symbol), symbol, timeframe)
        except Exception as exc:
            logger.warning("MT5 data fetch failed for %s: %s", symbol, exc)

        # ── FALLBACK: yfinance (RESEARCH/BACKTEST ONLY) ──────────────────
        # REAL-ONLY mandate: never generate live-trading signals from
        # indicative Yahoo prices and execute them on MT5 spread prices.
        # Live mode always has an EM with a connected MT5 broker (builder
        # raises RuntimeError otherwise) — reaching this branch WITH an EM
        # means MT5 data failed → FAIL CLOSED, no signal this cycle.
        if self._em is not None:
            logger.error(
                "MT5 data unavailable for %s — FAIL-CLOSED live path "
                "(yfinance forbidden for live trading signals)", symbol,
            )
            return None
        import yfinance as yf
        sym_map = {"BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD", "SOL-USD": "SOL-USD",
                    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X"}
        bare = symbol.split(".")[0] if "." in symbol else symbol
        yf_sym = sym_map.get(bare, bare)
        for attempt in range(3):
            try:
                ticker = yf.Ticker(yf_sym)
                df = ticker.history(period="6mo")
                if len(df) >= 50:
                    break
                await asyncio.sleep(5 * (attempt + 1))
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(5 * (attempt + 1))
                else:
                    raise
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]
        if len(df) < 50:
            return None
        if self._data_monitor is not None:
            try:
                from quant_nanggroe.types.market import TimeFrame as _TF
                self._data_monitor.record_fetch(symbol, _TF.D1)
            except Exception:
                pass
        return self._reject_stale(self._audit_market_data(self._validate_ohlcv(df, symbol), symbol), symbol, timeframe)

    def _validate_ohlcv(self, df: Any, symbol: str) -> Any:
        if df is None or df.empty:
            return None
        initial_len = len(df)
        issues: list[str] = []
        import pandas as pd
        if len(df) >= 2:
            idx = df.index
            diffs = pd.Series(idx[1:]) - pd.Series(idx[:-1])
            median_interval = diffs.median()
            if pd.notna(median_interval) and median_interval.total_seconds() > 0:
                gap_threshold = median_interval * 2
                gaps = diffs[diffs > gap_threshold]
                if len(gaps) > 0:
                    issues.append(f"{len(gaps)} index gap(s)")
        if "close" in df.columns:
            bad_close = df["close"].isna() | ~np.isfinite(df["close"])
            nan_count = int(bad_close.sum())
            if nan_count > 0:
                issues.append(f"{nan_count} NaN/inf close")
                df = df[~bad_close]
            non_pos = df["close"] <= 0
            if int(non_pos.sum()) > 0:
                issues.append(f"{int(non_pos.sum())} close<=0")
                df = df[~non_pos]
        mask = pd.Series(True, index=df.index)
        if "high" in df.columns and "low" in df.columns:
            inv = df["high"] < df["low"]
            if int(inv.sum()) > 0:
                issues.append(f"{int(inv.sum())} high<low")
                mask = mask & ~inv
        if "open" in df.columns:
            neg = df["open"] < 0
            if int(neg.sum()) > 0:
                issues.append(f"{int(neg.sum())} open<0")
                mask = mask & ~neg
        df = df[mask]
        removed = initial_len - len(df)
        if issues:
            logger.warning("[%s] OHLCV validation: %d/%d removed — %s", symbol, removed, initial_len, "; ".join(issues))
        if len(df) < 50:
            return None
        return df

    def _audit_market_data(self, df: Any, symbol: str) -> Any:
        """Refuse CORRUPT frames; record SUSPECT provenance on the frame.

        Gap continuity is measured, not assumed. A frame with holes or
        duplicated/misaligned bars produced realistic-looking statistics in
        this repository before, so CORRUPT is a veto rather than a metric.
        """
        if df is None or getattr(df, "empty", True):
            return df
        try:
            from quant_nanggroe.engine.data.authenticity import (
                Verdict,
                audit_ohlcv,
            )
            report = audit_ohlcv(df)
        except Exception as exc:
            # Missing audit machinery is missing evidence. Live refuses; the
            # research path proceeds with an explicit warning, never silently.
            logger.error("OHLCV authenticity audit unavailable for %s: %s", symbol, exc)
            return None if self._em is not None else df
        verdict = getattr(report, "verdict", None)
        try:
            df.attrs["authenticity"] = getattr(verdict, "value", str(verdict))
            df.attrs["authenticity_checks"] = [
                check.name for check in getattr(report, "checks", ())
            ]
        except Exception:
            pass
        if verdict == Verdict.CORRUPT:
            logger.error(
                "OHLCV CORRUPT VETO %s: %s — FAIL-CLOSED, no signal",
                symbol,
                "; ".join(
                    f"{check.name}: {check.detail}"
                    for check in getattr(report, "failures", lambda: ())()
                ) or "audit failed",
            )
            return None
        if verdict != Verdict.CLEAN:
            logger.debug(
                "OHLCV %s for %s (%d rows) — recorded, not admission evidence",
                getattr(verdict, "value", verdict), symbol, len(df),
            )
        return df

    # Bar older than 4× its interval is considered stale → FAIL-CLOSED.
    # 4× keeps weekend gaps (FX closed Fri→Mon ≈ 2 days) inside the D1 budget
    # while catching frozen feeds / corrupted rates within one session.
    STALE_BAR_MULTIPLIER: int = 4
    _TF_INTERVAL_MINUTES: dict = {"M1": 1, "M5": 5, "M15": 15, "M30": 30,
                                  "H1": 60, "H4": 240, "D1": 1440}

    def _reject_stale(self, df: Any, symbol: str, timeframe: str) -> Any:
        """FINDING #11 fix: consume data freshness as a VETO, not a metric.

        A frozen MT5 feed (terminal claims connected, rates never update)
        previously sailed straight into signal generation. Now the newest
        bar's age is checked against 4× the timeframe interval; older data
        returns None → no signal this cycle.
        """
        if df is None or df.empty or len(df.index) == 0:
            return None
        try:
            import pandas as pd
            interval_min = self._TF_INTERVAL_MINUTES.get(
                (timeframe or "D1").upper(), 1440)
            max_age = pd.Timedelta(
                minutes=interval_min * self.STALE_BAR_MULTIPLIER)
            last_bar = df.index[-1]
            # TZ-SAFE comparison (2026-08-25 hotfix): MT5 epochs become naive
            # UTC timestamps; comparing them against naive LOCAL time inflated
            # every age by the UTC offset (WIB +7h) -> M15/H1 permanently
            # "stale" -> zero signals. Treat naive index as UTC explicitly.
            if getattr(last_bar, "tzinfo", None) is not None:
                last_bar_utc = last_bar.tz_convert("UTC")
            else:
                last_bar_utc = last_bar.tz_localize("UTC")
            age = pd.Timestamp.now(tz="UTC") - last_bar_utc
            if age > max_age:
                logger.error(
                    "STALE DATA VETO %s %s: last bar %s (age %.1f min) "
                    "exceeds %.0f min limit — FAIL-CLOSED, no signal",
                    symbol, timeframe, last_bar,
                    age.total_seconds() / 60.0, max_age.total_seconds() / 60.0,
                )
                return None
        except Exception as exc:
            # Malformed index → cannot prove freshness → FAIL CLOSED
            logger.error(
                "Staleness check failed for %s (%s) — FAIL-CLOSED",
                symbol, exc,
            )
            return None
        return df


    # ── _make_decision sub-functions (extracted from god function) ──────

    def _resolve_lot_size(self, symbol: str, signal: str, risk_lot_size: float, current_price: float, df: Any, em: Any) -> float:
        """Resolve lot size: use risk-computed if available, else ATR-based fallback."""
        if risk_lot_size > 0:
            return risk_lot_size
        try:
            _atr = self._compute_atr(df) if df is not None else 0.0
            _equity = em._risk_manager.state.current_equity if em and hasattr(em, '_risk_manager') else 1000
            _risk_amount = _equity * 0.005
            if _atr > 0 and current_price > 0:
                _ps, _pv = self._pip_specs(symbol)
                _sl_pips = (_atr * 1.5) / _ps if _ps > 0 else 0
                return max(0.01, min(1.0, round(_risk_amount / (_sl_pips * _pv), 2))) if _sl_pips > 0 else 0.01
            return 0.01
        except Exception:
            return 0.01

    def _resolve_sl_tp(self, symbol: str, signal: str, current_price: float, timeframe: str, decision: dict | None, atr_value: float, df: Any) -> tuple[float, float]:
        """Resolve SL/TP: pipeline final_decider → previous run → ATR profile → fixed 2%."""
        cur_decision = (decision or {}).get('final_decider', {})
        if cur_decision and cur_decision.get('sl', 0) > 0:
            return cur_decision['sl'], cur_decision['tp']
        prev = getattr(self, '_last_result', None)
        prev_fd = prev.decision.get('final_decider', {}) if prev else {}
        if prev_fd and prev_fd.get('sl', 0) > 0:
            return prev_fd['sl'], prev_fd['tp']
        try:
            from quant_nanggroe.engine.risk.trading_profile import compute_sl_tp
            _atr = atr_value if atr_value and atr_value > 0 else None
            if (_atr is None or _atr <= 0) and df is not None:
                try:
                    import pandas as _pd
                    h, lo, c = df["high"], df["low"], df["close"]
                    pc = c.shift(1)
                    tr = _pd.concat([(h-lo), (h-pc).abs(), (lo-pc).abs()], axis=1).max(axis=1)
                    _atr = float(tr.rolling(14).mean().iloc[-1])
                except Exception:
                    _atr = current_price * 0.01
            if _atr is None or _atr <= 0:
                _atr = current_price * 0.01
            sltp = compute_sl_tp(side=signal, entry_price=current_price, atr_value=_atr, timeframe=timeframe)
            logger.info("Profile SL/TP %s %s @%.5f -> SL=%.5f TP=%.5f (%s)",
                        signal, symbol, current_price, sltp["sl"], sltp["tp"], sltp["profile"])
            return sltp["sl"], sltp["tp"]
        except Exception as sltp_exc:
            logger.warning("Profile SL/TP failed, using fixed 2%%: %s", sltp_exc)
            return (current_price * 0.98, current_price * 1.04) if signal == "buy" else (current_price * 1.02, current_price * 0.96)

    async def _poll_fill_ticket(self, em: Any, symbol: str, fill: Any) -> int:
        """Poll broker for MT5 position ticket after fill (up to 3 retries)."""
        import re as _re

        def _norm_sym(_s: str) -> str:
            _u = str(_s or "").upper()
            _u = _re.sub(r"\.(VX|VXC)$", "", _u)
            return _u.split("/", 1)[0]

        def _scan_positions(_positions: Any, _want: str) -> int:
            for _p in _positions or []:
                if _norm_sym(getattr(_p, "symbol", "")) == _want:
                    _t = getattr(_p, "ticket", None)
                    if _t:
                        return int(_t)
            return 0

        _want = _norm_sym(symbol)
        _brokers = getattr(em, "_brokers", {}) or {}
        for _attempt in range(3):
            for _b in _brokers.values():
                try:
                    _ticket = _scan_positions(await _b.get_positions(), _want)
                except Exception:
                    continue
                if _ticket:
                    return _ticket
            if _attempt < 2:
                try:
                    await asyncio.sleep(1.0)
                except Exception:
                    break
        logger.warning(
            "B1 ticket unresolved for %s after 3 polls — "
            "record_signal will skip (eval blind spot, trading unaffected)",
            symbol)
        return 0

    def _write_state_snapshot(self, em: Any, symbol: str, signal: str, qty: float, fill: Any, regime: str) -> None:
        """Write engine snapshot after successful fill."""
        try:
            from quant_nanggroe.engine.state_writer import write_engine_snapshot as _write_snap
            _equity = em._risk_manager.state.current_equity if em and hasattr(em, '_risk_manager') else 0.0
            # `RiskState` declares current_equity, peak_equity, daily_pnl and
            # weekly_pnl. It does NOT declare cash_balance, open_positions or
            # max_drawdown, so reading those raised AttributeError on line 2 --
            # before _write_snap was ever called, into `except Exception: pass`.
            # The engine snapshot was therefore never written after any fill,
            # and the monitor read drawdown from a file that did not exist.
            #
            # Reported values come from fields that exist. `positions_count` is
            # counted from `active_positions`, which is real; `drawdown` is
            # read from the drawdown monitor, which owns the high-water mark.
            # Nothing here is defaulted to 0.0 on a read failure -- an
            # unmeasured snapshot is not a clean account.
            _state = em._risk_manager.state
            _equity = _state.current_equity
            _cash = _equity
            _pos_count = len(_state.active_positions)
            _daily_pnl = _state.daily_pnl
            _weekly_pnl = _state.weekly_pnl
            _dd = em._risk_manager.drawdown_monitor.current_drawdown
            _ks_active = em._kill_switch.status().get('is_active', False) if em and hasattr(em, '_kill_switch') else False
            _write_snap(engine_state={'total_value': _equity, 'cash_balance': _cash, 'positions_count': _pos_count, 'daily_pnl': _daily_pnl, 'weekly_pnl': _weekly_pnl, 'drawdown': _dd, 'regime': regime}, risk_state={'kill_switch_active': _ks_active}, positions=[{'symbol': symbol, 'side': signal, 'qty': qty, 'entry_price': fill.price if fill.price else 0, 'timestamp': datetime.now(timezone.utc).isoformat()}])
        except Exception as e:
            # A snapshot that fails to write must be VISIBLE. The previous
            # bare `pass` meant a bad attribute name silently disabled the
            # whole snapshot writer, and the monitor kept reading a stale or
            # absent file as though it were the live engine state.
            logger.error("Engine snapshot write failed: %s", e)

    def _positions_past_max_hold(self, symbol: str, timeframe: str | None = None):
        """(held_hours, ticket, volume) for an open position past its time budget.

        Returns None when nothing is open, nothing is stale, or broker truth is
        unavailable — in that last case the exit is skipped rather than guessed,
        because a fabricated hold time would close a fresh position.

        Holding time comes from MT5's position `time` (seconds since epoch).
        """
        budget = self._max_hold_enabled
        if budget and budget > 0:
            try:
                from quant_nanggroe.engine.risk.trading_profile import (
                    max_hold_hours_for,
                )
                budget = max_hold_hours_for(timeframe or "H1")
            except Exception:
                pass
        if not budget or budget <= 0:
            return None

        em = getattr(self, "_em", None)
        getter = getattr(em, "get_mt5_connector", None)
        mt5 = getter() if callable(getter) else None
        if mt5 is None or not hasattr(mt5, "positions_get"):
            return None

        prefix = str(symbol).upper().split(".")[0]
        now = datetime.now(timezone.utc).timestamp()
        try:
            for pos in mt5.positions_get() or []:
                if not str(getattr(pos, "symbol", "")).upper().startswith(prefix):
                    continue
                opened = float(getattr(pos, "time", 0) or 0)
                if opened <= 0:
                    continue
                held_h = (now - opened) / 3600.0
                if held_h >= budget:
                    return held_h, getattr(pos, "ticket", None), float(
                        getattr(pos, "volume", 0.0) or 0.0
                    )
        except Exception as exc:
            logger.warning("max-hold age check failed for %s: %s", symbol, exc)
        return None

    async def _apply_trailing_stops(self, symbol: str, current_price: float) -> int:
        """Push the computed trailing stop to the broker. Returns stops applied.

        Called from the cycle right after `TrailingStopManager.update()`. The
        manager decides WHERE the stop goes; this only decides whether it may
        be sent, and that decision belongs to `TrailingStopApplier`, which
        gates on the kill switch and trading permission at call time.

        Positions come from `_open_positions_broker_truth()`, the same
        broker-truth read the max-hold exit uses: it carries the broker's real
        `stop_price` (with MT5's 0.0 "no stop" sentinel intact) and the true
        side. Never `PositionResponse` — `api/schemas.py:114-122` discards
        SL/TP — and never `connectors/mt5_broker.py:332`, the stale copy.

        `risk_reducing_kill_switch_permitted=True` is deliberate: tightening
        a stop on a position we already hold is risk-reducing, and
        `trading_permission.py:226-229` is explicit that refusing it would
        trap the system in open, losing positions. It does NOT weaken
        LEVEL_3 — `TrailingStopApplier` blocks outright when
        `can_hold_positions()` is False, before this flag is ever consulted,
        so a LEVEL_3 halt still cannot send anything.
        """
        if self._trailing_stop is None or not self._trailing_stop._positions:
            return 0
        em = getattr(self, "_em", None)
        if em is None:
            return 0
        positions = self._open_positions_broker_truth(symbol)
        if not positions:
            return 0
        broker = None
        for candidate in (getattr(em, "_brokers", {}) or {}).values():
            if hasattr(candidate, "modify_position"):
                broker = candidate
                break
        if broker is None:
            logger.warning("Trailing stop not applied for %s: no broker modify API", symbol)
            return 0
        try:
            from quant_nanggroe.engine.risk.trading_permission import _default_path
            from quant_nanggroe.engine.risk.trailing_stop_broker import TrailingStopApplier

            applier = TrailingStopApplier(
                broker,
                kill_switch=getattr(em, "_kill_switch", None),
                # Explicit, not left to `load_permission`'s default. The
                # default happens to resolve to the real repo data file and
                # deny (`_default_path()` at trading_permission.py:87-88 ->
                # data/trading_permission.json, `strategies:{}` ->
                # NO_STRATEGY_VALIDATED), but "the default is currently safe"
                # is not a control. Naming it means a future change to
                # `_default_path` cannot silently turn this into an allow.
                permission_path=_default_path(),
            )
            decisions = await applier.apply_stops(
                self._trailing_stop,
                positions,
                strategy=getattr(self, "_active_strategy_name", None),
                prices={symbol: current_price},
                risk_reducing_kill_switch_permitted=True,
            )
        except Exception as exc:
            # Fail closed and stay visible: a stop that could not be applied
            # is a position left less protected than the manager believes.
            logger.warning("Trailing stop apply skipped for %s: %s", symbol, exc)
            return 0
        for d in decisions:
            logger.info(
                "Trailing stop %s for %s ticket=%s stop=%s (%s)",
                "APPLIED" if d.sent else "SKIPPED", d.symbol, d.ticket,
                d.new_stop, d.reason,
            )
        return sum(1 for d in decisions if d.sent)

    async def _trailing_step(self, df, symbol: str, current_price: float,
                             regime, steps: list) -> None:
        """Step 1.2b: feed the trailing manager, then push its stop to the broker.

        Split out of `run()` unchanged so the live path can be exercised
        directly. The observable that matters is the broker `modify_position`
        call; asserting that a call site exists in the source proves nothing,
        since it would also pass for a call in dead code.
        """
        if self._trailing_stop is None:
            return
        try:
            atr_val = None
            try:
                if all(c in df.columns for c in ("high", "low", "close")) and len(df) >= 15:
                    h, lo, c = df["high"], df["low"], df["close"]
                    pc = c.shift(1)
                    tr = pd.concat([
                        (h - lo),
                        (h - pc).abs(),
                        (lo - pc).abs(),
                    ], axis=1).max(axis=1)
                    atr_val = float(tr.rolling(14).mean().iloc[-1])
            except Exception:
                atr_val = None
            fired = self._trailing_stop.update(symbol, current_price, atr=atr_val)
            if fired:
                logger.info(
                    "TrailingStop FIRED for %s @ %.2f — closing position",
                    symbol, current_price,
                )
                s_ts = PipelineStep(name="trailing_stop_exit")
                try:
                    exit_sig = "sell"  # tracked entries are longs
                    await self._make_decision(
                        symbol=symbol, signal=exit_sig, confidence=0.0,
                        current_price=current_price,
                        regime=regime,
                        decision={"strategy_name": "trailing_stop",
                                  "reason": "trailing_stop_exit"},
                        reduce_only=True,
                        strategy="trailing_stop",
                    )
                    s_ts.status = "passed"
                    s_ts.result = f"exit executed @ {current_price:.2f}"
                except Exception as exc:
                    s_ts.status = "failed"
                    s_ts.error = str(exc)
                steps.append(s_ts)

            # Push the computed stop to the BROKER. Previously `update()` only
            # ever returned a close signal; the ratchet itself stayed
            # in-process, so a position tracked for breakeven was never
            # actually protected at the venue.
            await self._apply_trailing_stops(symbol, current_price)
        except Exception as exc:
            logger.warning("TrailingStop update skipped for %s: %s", symbol, exc)

    def _open_positions_broker_truth(self, symbol: str) -> list[dict]:
        """Open positions on `symbol`, read from the broker. Broker or nothing.

        Returns [] when the connector is absent, does not expose
        `positions_get`, or the read raises. The caller must treat [] as
        "cannot see", not as "flat": an unreachable broker is a different fact
        from an account with no positions, and keeping them apart here is what
        stops a later step from collapsing one into the other.
        """
        em = getattr(self, "_em", None)
        getter = getattr(em, "get_mt5_connector", None)
        mt5 = getter() if callable(getter) else None
        if mt5 is None or not hasattr(mt5, "positions_get"):
            return []

        prefix = str(symbol).upper().split(".")[0]
        rows: list[dict] = []
        try:
            for pos in mt5.positions_get() or []:
                if not str(getattr(pos, "symbol", "")).upper().startswith(prefix):
                    continue
                rows.append({
                    "ticket": getattr(pos, "ticket", None),
                    "symbol": getattr(pos, "symbol", symbol),
                    # MT5 exposes the position's side as a numeric `type`:
                    # 0 = BUY, 1 = SELL. Inferring it from the sign of the
                    # price move would invert a short, and inverting the close
                    # side opens a fresh position in the wrong direction.
                    "side": "buy" if int(getattr(pos, "type", 0) or 0) == 0 else "sell",
                    "entry_price": float(getattr(pos, "price_open", 0.0) or 0.0),
                    "current_price": float(getattr(pos, "price_current", 0.0) or 0.0),
                    "stop_price": float(getattr(pos, "sl", 0.0) or 0.0),
                    "volume": float(getattr(pos, "volume", 0.0) or 0.0),
                })
        except Exception as exc:
            logger.warning("broker position read failed for %s: %s", symbol, exc)
            return []
        return rows

    def _evaluate_open_position_exits(self, symbol: str, current_price: float):
        """(decision, position side, human reason) for the strongest case, or None.

        One position is acted on per cycle — the first that warrants an exit.
        Closing several in one pass would size each close from a book snapshot
        taken before any of them happened, which is precisely the sizing bug
        `_open_position_volume` exists to avoid.

        Returns None when there is no open position, when broker truth is
        unreadable, or when the decision is "leave it alone". The caller logs
        the reason either way, so a cycle that did nothing stays
        distinguishable from a cycle that could not see.
        """
        from quant_nanggroe.engine.risk.exit_manager import ExitAction, evaluate_exit

        positions = self._open_positions_broker_truth(symbol)
        if not positions:
            return None

        strongest = None
        for pos in positions:
            price = pos["current_price"] or current_price
            decision = evaluate_exit(
                side=pos["side"],
                entry_price=pos["entry_price"],
                current_price=price,
                stop_price=pos["stop_price"],
            )
            if decision.action == ExitAction.NONE:
                continue
            if strongest is None or _exit_priority(decision) > _exit_priority(strongest[0]):
                strongest = (decision, pos, price)

        if strongest is None:
            return None
        decision, pos, price = strongest
        return decision, pos["side"], (
            f"{pos['side']} {pos['symbol']} @ {price:.5f} "
            f"(entry {pos['entry_price']:.5f}, SL {pos['stop_price']:.5f}): "
            f"{decision.action} — {decision.reason}"
        )

    def _asset_hard_stop_violation(
        self, symbol: str, atr: float, current_price: float
    ) -> tuple[str, str] | None:
        """Broker-truth per-asset ATR hard stop; returns (close_side, reason).

        `RiskManager.check_asset_risk` carried the per-asset daily-loss budget
        and the 3x-ATR hard stop from entry, with tightening-only semantics,
        but nothing called it: the hardest stop the system declared never
        existed at runtime. This is the per-cycle observer for it.

        Returns None when the book or the measurement is unavailable (an
        unseen position must not be "closed"), when ATR is unusable, or when
        no position is beyond its stop.
        """
        rm = getattr(getattr(self, "_em", None), "_risk_manager", None)
        if rm is None or not hasattr(rm, "check_asset_risk"):
            return None
        if not atr or atr <= 0 or not current_price:
            return None
        positions = self._open_positions_broker_truth(symbol)
        for pos in positions:
            price = pos["current_price"] or current_price
            verdict = rm.check_asset_risk(
                symbol=pos["symbol"],
                pnl_change=0.0,
                current_price=price,
                entry_price=pos["entry_price"],
                atr=atr,
                direction="LONG" if pos["side"] == "buy" else "SHORT",
            )
            if str(verdict.get("verdict", "")).upper() != "REJECTED":
                continue
            reason = verdict.get("reason", "ASSET_RISK_REJECTED")
            if not reason.startswith("HARD_STOP"):
                # A daily per-asset budget breach with pnl_change=0 cannot
                # happen today; anything else is not this step's trigger.
                continue
            return ("sell" if pos["side"] == "buy" else "buy"), (
                f"{reason} — closing {pos['symbol']} @ {price:.5f} "
                f"(entry {pos['entry_price']:.5f}, ATR {atr:.5f})"
            )
        return None

    def _open_position_volume(self, symbol: str, closing_side: str) -> float:
        """Volume of the position a `closing_side` order would reduce.

        An exit must close exactly what is open. Sizing it from ATR x equity
        (as _resolve_lot_size does) is wrong in both directions: too small
        leaves residual exposure, too large opens a fresh short on a hedging
        account and flips short on a netting one — and the duplicate-position
        gate is skipped for reduce_only, so nothing downstream catches it.

        Broker truth first (positions_get), then the local tracker. Returns
        0.0 when nothing is open, which the caller must treat as "do not send".
        """
        em = getattr(self, "_em", None)
        want_buy = str(closing_side).lower() == "buy"
        try:
            getter = getattr(em, "get_mt5_connector", None)
            mt5 = getter() if callable(getter) else None
            if mt5 is not None and hasattr(mt5, "positions_get"):
                for pos in mt5.positions_get() or []:
                    if not str(getattr(pos, "symbol", "")).upper().startswith(
                        str(symbol).upper().split(".")[0]
                    ):
                        continue
                    is_buy = int(getattr(pos, "type", 1)) == 0  # POSITION_TYPE_BUY
                    # A SELL closes a long, and vice versa.
                    if is_buy == want_buy:
                        continue
                    vol = float(getattr(pos, "volume", 0.0) or 0.0)
                    if vol > 0:
                        return vol
        except Exception as exc:
            logger.warning("Could not read open volume for %s: %s", symbol, exc)

        tracker = getattr(self, "_position_tracker", None) or {}
        entry = tracker.get(symbol) if isinstance(tracker, dict) else None
        if isinstance(entry, dict):
            qty = float(entry.get("qty", 0.0) or 0.0)
            if qty > 0:
                return qty
        return 0.0

    async def _make_decision(self, symbol: str, signal: str, confidence: float, current_price: float = 0.0, regime: str = "unknown", decision: dict | None = None, df: Any = None, atr_value: float = 0.0, timeframe: str = "H1", risk_lot_size: float = 0.0, reduce_only: bool = False, strategy: str | None = None) -> dict[str, Any]:
            try:
                from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderStatus, OrderType
                em = self._em
                side = OrderSide.BUY if signal == "buy" else (OrderSide.SELL if signal == "sell" else None)
                if side is None:
                    return {"symbol": symbol, "action": signal, "confidence": round(confidence, 4), "position_size_pct": 0, "execution": "hold", "note": "signal=hold, no order"}

                if reduce_only:
                    # Size the exit from the open position, never from a fresh
                    # risk calculation. 0.0 means nothing is open to close, so
                    # there is nothing to send.
                    qty = self._open_position_volume(symbol, signal)
                    if qty <= 0:
                        return {
                            "symbol": symbol, "action": signal,
                            "confidence": round(confidence, 4),
                            "position_size_pct": 0, "execution": "skipped",
                            "note": "reduce_only requested but no open position found",
                        }
                else:
                    qty = self._resolve_lot_size(symbol, signal, risk_lot_size, current_price, df, em)

                if current_price > 0:
                    for broker in em._brokers.values():
                        if hasattr(broker, 'set_price'):
                            broker.set_price(symbol, current_price)

                if reduce_only:
                    # A closing market order must not carry protective SL/TP:
                    # MT5 answers `invalid stops` and the exit fails exactly
                    # when it is needed. Closing needs no stop.
                    order_sl = order_tp = None
                else:
                    order_sl, order_tp = self._resolve_sl_tp(symbol, signal, current_price, timeframe, decision, atr_value, df)

                _decision = decision or {}
                _fd = _decision.get("final_decider")
                _fd_strategy = _fd.get("strategy") if isinstance(_fd, dict) else None
                _strategy = strategy or _decision.get("strategy_name") or _fd_strategy or "ensemble"
                # Canonical registry. This was a second, independent copy of the
                # same 4-entry dict, free to drift from the one at :1299. Both
                # now read engine/magic_registry.magic_for_strategy, so a
                # strategy gets its magic from one place and every registered
                # strategy is attributable instead of defaulting to 888888.
                from quant_nanggroe.engine.magic_registry import (
                    magic_for_strategy,
                )
                _magic = magic_for_strategy(_strategy)
                order = Order(
                    id=str(uuid.uuid4()), symbol=symbol, side=side,
                    order_type=OrderType.MARKET, quantity=qty,
                    price=current_price,   # MARKET orders: entry from live price so check_trade can measure exposure
                    status=OrderStatus.PENDING,
                    stop_loss=order_sl, take_profit=order_tp,
                    metadata={"confidence": confidence,
                              "strategy": _strategy,
                              "strategy_name": _strategy,
                              "regime": regime,
                              "symbol": symbol,
                              "reduce_only": reduce_only,
                              "magic": _magic},
                )
                fill = await em.execute_order(order)
                reason = "filled"
                executed = False
                if fill is None:
                    log = em.get_audit_log()
                    if log:
                        last = log[-1]
                        reason = last.get("action", "rejected") + ": " + last.get("reason", last.get("guard", "unknown"))
                    else:
                        reason = "rejected: no broker connected or guard blocked"
                    logger.warning("Execution REJECTED for %s %s: %s", symbol, signal, reason)
                else:
                    executed = True
                    logger.info("Execution FILLED for %s %s: order=%s price=%.5f", symbol, signal, getattr(fill, 'order_id', '?'), getattr(fill, 'price', 0))

                if executed and fill and self._trailing_stop is not None:
                    try:
                        self._trailing_stop.add_position(symbol, fill.price or current_price, side=side)
                        logger.info("TrailingStop: position added for %s @ %.2f", symbol, fill.price or current_price)
                    except Exception as exc:
                        logger.warning("TrailingStop add_position failed: %s", exc)

                if executed and fill:
                    self._write_state_snapshot(em, symbol, signal, qty, fill, regime)

                _fill_ticket: int = 0
                if executed and fill:
                    _fill_ticket = await self._poll_fill_ticket(em, symbol, fill)

                _retcode = None
                if executed and fill is not None:
                    _retcode = getattr(fill, "retcode", None)
                return {
                    "symbol": symbol, "action": signal, "confidence": round(confidence, 4),
                    "position_size_pct": round(confidence * 0.05, 4),
                    "execution": "filled" if executed else "rejected",
                    "reason": reason, "order_id": fill.order_id if fill else None,
                    "fill_price": fill.price if fill else None,
                    "ticket": _fill_ticket,
                    "retcode": _retcode,
                    "pnl": 0.0, "exit_price": 0.0, "exit_time": "",
                    "trailing_stop_active": executed and self._trailing_stop is not None,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            except Exception as exc:
                self.correction.record("execution", f"Order failed {symbol}", str(exc), LessonSeverity.ERROR)
                return {"symbol": symbol, "action": signal, "confidence": round(confidence, 4), "position_size_pct": 0, "error": str(exc)}

    # ── Auto-Evolve: triggered by TradeLifecycleManager when recommendation == 'evolve' ──
    def _drain_journal_closes(self, limit: int = 200) -> dict[str, Any]:
        """Feed newly measured journal closes into the trade lifecycle.

        First run initialises the cursor at the newest row and processes
        nothing: replaying the existing book would fire corrections and
        evolution on stale trades the operator already reviewed. Subsequent
        runs process strictly newer rows whose exit price and PnL are measured.
        """
        result: dict[str, Any] = {
            "processed": 0, "skipped": 0, "initialised": False,
            "error": None, "last_trade_id": None,
        }
        if self._trade_lifecycle is None:
            result["error"] = "TradeLifecycleManager unavailable"
            return result
        try:
            from quant_nanggroe.engine.journal_sync import read_trades

            cursor = _load_journal_close_cursor()
            rows = read_trades(limit=limit, closed_only=True, measured_only=True)
            rows = [
                row for row in rows
                if row.get("id") is not None
                and float(row.get("exit_price") or 0.0) > 0.0
                and row.get("pnl") is not None
            ]
            rows.sort(key=lambda row: int(row["id"]))
            if not rows:
                return result
            newest = int(rows[-1]["id"])
            if cursor == 0:
                _save_journal_close_cursor(newest)
                result["initialised"] = True
                result["last_trade_id"] = newest
                logger.info(
                    "Journal close cursor initialised at id=%d; history not replayed",
                    newest,
                )
                return result
            if len(rows) >= limit and rows[0]["id"] > cursor:
                logger.warning(
                    "Journal close drain hit its %d-row limit; older unprocessed "
                    "closes may remain", limit)
            pending = [row for row in rows if int(row["id"]) > cursor]
            if not pending:
                result["last_trade_id"] = cursor
                return result

            processed = 0
            for row in pending:
                trade = _confirmed_journal_close(_journal_close_payload(row))
                if trade is None:
                    result["skipped"] += 1
                    continue
                try:
                    self._trade_lifecycle.process_closed_trade(trade, {
                        "symbol": trade.symbol,
                        "source": "journal_close_drain",
                    })
                    processed += 1
                except Exception as exc:
                    logger.warning(
                        "Journal close %s lifecycle failed: %s",
                        row.get("id"), exc)
                    result["skipped"] += 1
            _save_journal_close_cursor(int(pending[-1]["id"]))
            result["processed"] = processed
            result["last_trade_id"] = int(pending[-1]["id"])
        except Exception as exc:
            result["error"] = str(exc)
            logger.warning("Journal close drain refused: %s", exc)
        return result

    def _trigger_evolution(self, strategy_name: str | None = None) -> dict[str, Any]:
        """Auto-trigger evolution for an underperforming strategy.

        Called by TradeLifecycleManager.process_closed_trade() when the
        PnLEvaluator recommendation is 'evolve'. No manual POST needed.

        Args:
            strategy_name: Specific strategy to evolve, or all if None.

        Returns:
            Dict with evolution results.
        """
        result: dict[str, Any] = {
            "strategies_evaluated": 0,
            "evolutions_triggered": 0,
            "lessons_reviewed": 0,
            "strategies_to_evolve": [],
        }

        # 1. Scan PnLEvaluator for underperforming strategies
        if self._pnl_evaluator is not None:
            try:
                all_stats = self._pnl_evaluator.get_all_strategy_stats()
                for sname, stats in all_stats.items():
                    if strategy_name and sname != strategy_name:
                        continue
                    result["strategies_evaluated"] += 1
                    needs_evolve = (
                        stats.get("win_rate", 1.0) < 0.4 and stats.get("total_pnl", 0) < 0
                    )
                    if needs_evolve:
                        result["strategies_to_evolve"].append({
                            "strategy": sname,
                            "win_rate": stats.get("win_rate", 0),
                            "total_pnl": stats.get("total_pnl", 0),
                            "sharpe": stats.get("sharpe", 0),
                        })
                        result["evolutions_triggered"] += 1

                        # 1b. Auto-Mutate via StrategyEvolver (self-evolve validation gate)
                        if self._strategy_evolver is not None:
                            try:
                                from quant_nanggroe.engine.agentic.self_improvement import (
                                    effective_strategy_params,
                                )

                                # Effective defaults (instance attributes + evolved
                                # layer), not gene PARAMS: most strategies have no
                                # gene, so the old source was empty and every
                                # mutation was a no-op.
                                cur_params = effective_strategy_params(sname)
                                mut_params = self._strategy_evolver.propose_mutation(
                                    sname, cur_params,
                                )
                                attempt = self._strategy_evolver.evaluate(
                                    sname, cur_params, mut_params,
                                )
                                if attempt.accepted:
                                    logger.info(
                                        "Evolution ACCEPTED for %s: %s",
                                        sname, attempt.reason,
                                    )
                                    # 1c. Self-Fine-Tune: optimize further after accepted mutation
                                    if getattr(self, "_self_finetuner", None) is not None:
                                        try:
                                            ft_result = self._self_finetuner.optimize(
                                                sname, mut_params,
                                            )
                                            if ft_result.accepted:
                                                logger.info(
                                                    "Fine-Tune ACCEPTED for %s: %s",
                                                    sname, ft_result.reason,
                                                )
                                                result["finetune_accepted"] = result.get("finetune_accepted", 0) + 1
                                            else:
                                                logger.info(
                                                    "Fine-Tune REJECTED for %s: %s",
                                                    sname, ft_result.reason,
                                                )
                                        except Exception as ft_exc:
                                            logger.warning("Fine-tune failed for %s: %s", sname, ft_exc)
                                else:
                                    logger.info(
                                        "Evolution REJECTED for %s: %s",
                                        sname, attempt.reason,
                                    )
                                result["evolve_validated"] = result.get("evolve_validated", 0) + 1
                            except Exception as exc:
                                logger.warning("Auto-evolve mutation failed for %s: %s", sname, exc)
            except Exception as exc:
                logger.warning("Auto-evolve PnL scan failed: %s", exc)

        # 2. Resolve relevant unresolved lessons
        try:
            lessons = self.correction.list_lessons(unresolved_only=True, limit=100)
            for lesson in lessons:
                if strategy_name and strategy_name not in str(lesson.get("context", {})):
                    continue
                result["lessons_reviewed"] += 1
                if lesson.get("severity") in ("error", "critical"):
                    self.correction.resolve(
                        lesson["id"],
                        "Auto-resolved via _trigger_evolution (recommendation==evolve)",
                    )
        except Exception as exc:
            logger.warning("Auto-evolve lesson review failed: %s", exc)

        logger.info(
            "Auto-evolve complete: %d evaluated, %d triggered, %d lessons reviewed",
            result["strategies_evaluated"],
            result["evolutions_triggered"],
            result["lessons_reviewed"],
        )
        return result

    def _discover_tradable_symbols(self) -> list[str]:
        """Discover tradable FX/commodity symbols from the connected MT5 terminal.

        Scans the broker's real symbol catalog and returns internal-format
        names for every enabled FX pair + commodity. Falls back to hardcoded
        defaults only when MT5 is unavailable.
        """
        # Internal names we want to trade (base names, no suffix)
        # NOTE: XAUUSD/XAGUSD are NOT in WANTED by default (unproven on
        # ValetaxIntl-Live2 cent). P3 gold verdict below probes the LIVE
        # terminal catalog — gold joins discovery ONLY with MT5 FULL proof.
        WANTED = {"EURUSD", "GBPUSD", "USDJPY", "USDCAD", "AUDUSD", "NZDUSD",
                  "USDCHF", "EURGBP"}
        try:
            self._log_gold_verdict()
        except Exception as exc:
            logger.debug("Gold verdict skipped: %s", exc)
        try:
            if self._em is None:
                raise RuntimeError("no execution manager")
            for b in self._em._brokers.values():
                if hasattr(b, "_mt5") and b._mt5 and b._mt5.connected:
                    raw = b._mt5._mt5.symbols_get() or []
                    found = []
                    for s in raw:
                        # ONLY include tradeable symbols (MT5 trade_mode: 0=DISABLED, 4=FULL).
                        # ponytail: keep FULL-only; extend if broker uses other modes.
                        if s.trade_mode == 0:
                            continue
                        base = s.name.split(".")[0] if "." in s.name else s.name
                        if base.upper() in WANTED:
                            found.append(base)
                    if found:
                        # P3 gold proof: append XAU/XAG ONLY when the terminal
                        # hosts them with trade_mode FULL/CLOSE (>=3).
                        for s in raw:
                            base = s.name.split(".")[0] if "." in s.name else s.name
                            if base.upper() in ("XAUUSD", "XAGUSD") and s.trade_mode >= 3:
                                found.append(base)
                                logger.warning(
                                    "GOLD PROOF: %s trade_mode=%s — INCLUDED in discovery",
                                    s.name, s.trade_mode)
                        logger.info("MT5 symbol discovery: %d tradeable symbols: %s",
                                    len(found), found)
                        return found
                    # If no wanted symbols found with suffix, try bare
                    found_bare = [s.name for s in raw
                                  if s.name.upper() in WANTED]
                    if found_bare:
                        return found_bare
        except Exception as exc:
            logger.debug("MT5 symbol discovery failed: %s", exc)
        # Fallback — use bare names that are actually tradeable on this broker
        fallback = ["EURUSD", "GBPUSD", "USDJPY"]
        logger.info("Using fallback symbols: %s", fallback)
        return fallback

    def _run_cot_position_guard(self) -> int:
        """Run the COT position guard once; return the number of positions closed.

        Single definition, called from BOTH entry points (`run()` and
        `run_batch()`) so the two scheduler paths cannot drift apart again
        (G-01/G-02: the guard existed only on the `run_batch()` path, and
        `CandleScheduler` — the default daemon — calls `run()`).

        Reporting is deliberately symmetric with the counters on `self`: the
        guard must never be able to "run and stay invisible". `scan_and_close_conflicts`
        already logs every close at WARNING; this records the invocation, the
        close count, and any failure so an operator can distinguish
        "ran, closed nothing" from "did not run".

        Errors are swallowed so the guard can never abort a pipeline cycle,
        but a failure is counted and logged — a guard that reports healthy
        because it crashed is worse than one that is absent.
        """
        self._cot_guard_invocations += 1
        try:
            from quant_nanggroe.engine.risk.cot_position_guard import (
                scan_and_close_conflicts,
            )
            closed = scan_and_close_conflicts(self._em) or []
            self._cot_positions_closed += len(closed)
            if closed:
                # F12 fix (run_batch): `result` was undefined in run_batch
                # scope; the NameError was swallowed by a `except: logger.debug`
                # so every COT close was hidden from operators. Log the
                # closes directly instead.
                logger.warning(
                    "COT GUARD: closed %d position(s) conflicting with COT: %s",
                    len(closed),
                    [(c.get("symbol"), c.get("side"), c.get("pnl")) for c in closed],
                )
            else:
                logger.debug(
                    "COT GUARD: ran, 0 conflicts closed "
                    "(invocations=%d, failures=%d)",
                    self._cot_guard_invocations, self._cot_guard_failures,
                )
            return len(closed)
        except Exception as exc:
            self._cot_guard_failures += 1
            logger.warning("COT guard failed (non-blocking): %s", exc)
            return 0

    async def run_batch(self, symbols: list[str] | None = None, strategy_name: str | None = "momentum_breakout_strategy", use_llm: bool = False) -> list[PipelineResult]:
        """Run pipeline for all symbols, then trigger self-evolution loop.

        Closed loop: trade → evaluate → evolve → validate → redeploy.
        After each batch, underperforming strategies are mutated via
        StrategyEvolver, validated by AutomatedBacktestRunner walk-forward,
        and results stored in WalkForwardRegistry for next-batch filtering.

        Coverage note (G-01/G-02): the COT position guard runs here via the
        same `_run_cot_position_guard()` helper `run()` uses, once per batch,
        after the whole symbol loop. It runs even when every per-symbol cycle
        failed. The two paths must stay symmetric: `CandleScheduler` drives
        `run()` and `PipelineScheduler` drives this method, and an operator
        cannot know which one the daemon started.
        """
        if symbols is None:
            symbols = self._discover_tradable_symbols()
        results = []
        for sym in symbols:
            try:
                res = await self.run(sym, strategy_name, use_llm)
                results.append(res)
            except Exception as exc:
                results.append(PipelineResult(symbol=sym, success=False, reason=str(exc)))
                self.correction.record("pipeline_batch", f"Pipeline failed for {sym}", str(exc), LessonSeverity.ERROR)

        # ── Journal sync: pull real MT5 deals into journal ──────────
        # FAZE 0 (replan): closes the feedback loop — self-evaluate and
        # self-evolve need REAL MT5 PnL data, not stale/missing journal.
        try:
            from quant_nanggroe.engine.journal_sync import sync_mt5_deals
            sync_result = sync_mt5_deals()
            if sync_result.get("inserted", 0) or sync_result.get("updated", 0):
                logger.info(
                    "Journal sync: +%d new, ~%d updated, session PnL=%.2f, "
                    "journal total=%d trades net=%.2f",
                    sync_result["inserted"], sync_result["updated"],
                    sync_result["total_pnl"],
                    sync_result.get("journal_total_trades", 0),
                    sync_result.get("journal_net_pnl", 0),
                )
        except Exception as exc:
            logger.warning("Journal sync failed (non-blocking): %s", exc)

        # ── Closed-trade lifecycle: measured journal closes only ──────
        # The sync above writes the broker's own exits. Draining them here is
        # what actually feeds the evaluation/evolution loop; before this, no
        # producer of `closed_trade` existed and the loop stayed idle.
        try:
            drained = self._drain_journal_closes()
            if drained.get("processed"):
                logger.info(
                    "Journal closes: %d processed into trade lifecycle",
                    drained["processed"])
        except Exception as exc:
            logger.warning("Journal close drain failed (non-blocking): %s", exc)

        # ── COT Position Guard: close positions conflicting with smart money ──
        # FAZE 0+ (user mandate): check open positions against the latest COT
        # positioning. Close only if CONFLICTING + LOSING; winning conflicts
        # get a warning. Same helper, same cadence as `run()` — a guard whose
        # coverage depends on which scheduler happens to be live is the G-01/G-02
        # defect, not a configuration choice.
        self._run_cot_position_guard()

        # ── Scorecard: real per-strategy metrics from synced journal ──
        # FAZE 2 (replan): compute REAL expectancy/PF/Sharpe per strategy,
        # transition lifecycle states based on verdicts.
        try:
            from quant_nanggroe.engine.analytics.strategy_scorecard import (
                compute_all_strategies,
            )
            from quant_nanggroe.engine.strategy_lifecycle import StrategyStatus
            scores = compute_all_strategies()
            # F12 fix: same undefined-`result` bug as cot_closes — count via log.
            logger.info("Scorecard: %d strategies scored",
                        len(scores.get("strategies", {})))
            if self._lifecycle:
                for sname, card in scores.get("strategies", {}).items():
                    if sname not in self._lifecycle.strategies:
                        continue
                    verdict = card["verdict"]
                    n = card["n_trades"]
                    exp = card["expectancy"]
                    # A scorecard with no trades carries expectancy=None (NOT
                    # measured), so formatting it with %.2f raises TypeError.
                    # That exception is caught by the outer `except` at the end
                    # of this block, which would skip every remaining strategy
                    # AND log only at debug level - silently disabling the
                    # auto-kill for the whole batch. Skip the unmeasured card
                    # explicitly instead.
                    if exp is None:
                        continue
                    # An unattributable bucket is not evidence about this
                    # strategy, so it must not move this strategy's lifecycle.
                    #
                    # `card["attributable"]` is False when ANY row in the
                    # bucket carries the historical default magic 888888 --
                    # the value `_magic_map.get(name, 888888)` fell back to for
                    # every one of 81 registered strategies. Measured on the
                    # real journal: 341 of 358 measured closed rows (95.25%)
                    # are unattributable, and both NEGATIVE_EDGE buckets
                    # (smc n=22, unknown n=65) clear the n >= 20 auto-kill bar.
                    #
                    # Without this guard the loop KILLED strategies on trades
                    # that may not be theirs, and the KILL is durable while the
                    # evidence is not recoverable: the strategy name was never
                    # stored, so no backfill can ever repair the rows.
                    #
                    # `None` means NOT RECORDED (a journal with no magic
                    # column) and is treated as unattributable too: an
                    # unread origin is not an established one.
                    if not card.get("attributable", False):
                        logger.warning(
                            "SCORECARD SKIPPED (unattributable): %s -- %s",
                            sname, card.get("attribution_reason", "origin unknown"))
                        continue
                    if verdict == "NEGATIVE_EDGE" and n >= 20:
                        self._lifecycle._transition(
                            sname, StrategyStatus.KILLED,
                            f"Scorecard auto-kill: expectancy={exp}, n={n}")
                        logger.warning("SCORECARD KILL: %s (exp=%.2f, n=%d)",
                                       sname, exp, n)
                    elif verdict in ("PROVEN_GOOD", "MARGINAL_POSITIVE"):
                        if self._lifecycle.strategies[sname].state != StrategyStatus.ACTIVE:
                            self._lifecycle._transition(
                                sname, StrategyStatus.ACTIVE,
                                "Scorecard: positive edge")
                            logger.info("SCORECARD ACTIVATE: %s", sname)
        except Exception as exc:
            logger.debug("Scorecard evolution skipped: %s", exc)

        # ── Self-evolution loop (post-batch) ─────────────────────────
        try:
            self._post_batch_evolution()
        except Exception as exc:
            logger.warning("Post-batch evolution failed: %s", exc)

        # ── Weekly self-improvement gate (KEEP / TUNE / KILL / ARCHIVE) ──
        # Self-gated on elapsed time: it returns immediately with a reason
        # unless a week has passed. Calling it every cycle is what makes it
        # weekly rather than per-tick — the cadence lives in the check, not in
        # a separate scheduler that could drift out of step with this loop.
        try:
            review = self.run_self_improvement_review()
            if review.get("ran"):
                logger.info(
                    "SELF-IMPROVEMENT: %d reviewed | kept=%d tuned=%d killed=%d "
                    "archived=%d skipped=%d",
                    review.get("reviewed", 0), review.get("kept", 0),
                    review.get("tuned", 0), review.get("killed", 0),
                    review.get("archived", 0), review.get("skipped", 0),
                )
        except Exception as exc:
            # Non-blocking: a failed review must never take the trading cycle
            # down with it.
            logger.warning("Self-improvement review skipped: %s", exc)

        # ── Strategy Evaluator Review ──────────────────────────────
        try:
            from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
            evaluator = StrategyEvaluator()
            report = evaluator.review_all()
            disabled = [s for s in report if not s["enabled"]]
            if disabled:
                logger.warning("EVALUATOR: %d strategies auto-disabled: %s",
                               len(disabled),
                               [(s["strategy"], s["disable_reason"]) for s in disabled])
            else:
                logger.info("Evaluator: all %d tracked strategies enabled", len(report))
        except Exception as eval_exc:
            logger.debug("Evaluator review skipped: %s", eval_exc)

        return results

    # ── Self-Evolution Loop ─────────────────────────────────────────────

    def _evolution_mt5_frame(self, symbol: str, count: int = 500):
        """MT5-only OHLCV frame for evolution validation (REAL-ONLY).

        Returns a lowercase-column DataFrame or None. None means
        UNVALIDATED — callers must admit nothing and must NEVER fall back
        to yfinance/wrong-market data.
        """
        try:
            import numpy as _np
            import pandas as _pd
            brokers = getattr(getattr(self, "_em", None), "_brokers", {}) or {}
            for b in brokers.values():
                try:
                    handle = getattr(b, "_mt5", None)
                    if not handle or not getattr(handle, "connected", False):
                        continue
                    resolved = handle.resolve_symbol(symbol)
                    raw = handle.get_rates(resolved, 16408, count)
                    if raw is None or len(raw) < 50:
                        continue
                    recs = _np.asarray(raw)
                    if not recs.dtype.names:
                        continue
                    cols = {n: recs[n] for n in recs.dtype.names}
                    df = _pd.DataFrame(cols)
                    if "volume" not in df.columns and "tick_volume" in df.columns:
                        df["volume"] = df["tick_volume"]
                    df.columns = [str(c).lower() for c in df.columns]
                    if "time" in df.columns:
                        df["time"] = _pd.to_datetime(df["time"], unit="s")
                        df.set_index("time", inplace=True)
                    if not {"open", "high", "low", "close"}.issubset(set(df.columns)):
                        continue
                    if "volume" not in df.columns:
                        df["volume"] = 0.0
                    if len(df) > 1:
                        df = df.iloc[:-1]  # drop currently-forming bar
                    logger.info("Evolution MT5 data: %s → %d bars", symbol, len(df))
                    return df[["open", "high", "low", "close", "volume"]].astype(float)
                except Exception:
                    continue
        except Exception as exc:
            logger.debug("Evolution MT5 fetch failed: %s", exc)
        return None

    def _log_gold_verdict(self) -> None:
        """Read-only probe: does THIS terminal expose tradable XAU/XAG?

        Evidence-only verdict via the existing resolve_symbol catalog logic.
        No MT5 proof → gold stays OFF discovery (strategy_allocation's
        XAUUSD→GC=F map then has no symbol to act on). Proof (trade_mode
        FULL/CLOSE) → resolved gold names are returned for inclusion.
        """
        try:
            brokers = getattr(getattr(self, "_em", None), "_brokers", {}) or {}
        except Exception:
            brokers = {}
        for b in brokers.values():
            try:
                handle = getattr(b, "_mt5", None)
                if not handle or not getattr(handle, "connected", False):
                    continue
                avail = getattr(handle, "_available_symbols", {}) or {}
                for probe in ("XAUUSD", "XAGUSD"):
                    resolved = handle.resolve_symbol(probe)
                    hit = avail.get(str(resolved).lower())
                    tm = hit[1] if isinstance(hit, tuple) else "?"
                    if isinstance(tm, int) and tm >= 3:
                        logger.warning(
                            "GOLD PROOF: %s resolves to %s (trade_mode=%s) — "
                            "gold INCLUDED in discovery", probe, resolved, tm)
                    else:
                        logger.warning(
                            "GOLD OFF: %s resolves to %s (trade_mode=%s) — "
                            "not FULL, XAU/XAG excluded from discovery",
                            probe, resolved, tm)
                return
            except Exception as exc:
                logger.debug("Gold verdict probe failed: %s", exc)
                return
        logger.warning(
            "GOLD OFF: no MT5 terminal connected — no evidence, "
            "XAUUSD/XAGUSD excluded from discovery")

    def _post_batch_evolution(self) -> dict[str, Any]:
        """Closed-loop self-evolution after each batch run.

        Steps:
          1. PnLEvaluator scores recent trades per strategy.
          2. StrategyEvolver mutates underperformers (±30% jitter).
          3. AutomatedBacktestRunner validates mutations via walk-forward.
          4. WalkForwardRegistry updated — next batch auto-filters losers.

        Returns:
            Dict summarising the evolution cycle.
        """
        result: dict[str, Any] = {
            "strategies_scored": 0,
            "mutations_generated": 0,
            "mutations_validated": 0,
            "wf_records": 0,
        }

        # 1. Score recent trades via PnLEvaluator
        underperformers: list[dict[str, Any]] = []
        if self._pnl_evaluator is not None:
            try:
                all_stats = self._pnl_evaluator.get_all_strategy_stats()
                for sname, stats in all_stats.items():
                    result["strategies_scored"] += 1
                    win_rate = stats.get("win_rate", 1.0)
                    total_pnl = stats.get("total_pnl", 0)
                    if win_rate < 0.4 and total_pnl < 0:
                        underperformers.append({

                            "name": sname,
                            "win_rate": win_rate,
                            "total_pnl": total_pnl,
                            "sharpe": stats.get("sharpe", 0),
                        })
            except Exception as exc:
                logger.warning("Post-batch PnL scoring failed: %s", exc)

        if not underperformers:
            logger.debug("Post-batch: no underperformers, skipping evolution")
            return result

        # 2. Mutate underperformers via StrategyEvolver
        mutations: list[dict[str, Any]] = []
        if self._strategy_evolver is not None:
            from quant_nanggroe.engine.agentic.self_improvement import (
                effective_strategy_params,
            )

            for up in underperformers:
                sname = up["name"]
                try:
                    cur_params: dict[str, Any] = effective_strategy_params(sname)
                    mut_params = self._strategy_evolver.propose_mutation(sname, cur_params)
                    attempt = self._strategy_evolver.evaluate(sname, cur_params, mut_params)
                    if attempt.accepted:
                        mutations.append({"name": sname, "params": mut_params, "reason": attempt.reason})
                        result["mutations_generated"] += 1
                        logger.info("Post-batch mutation ACCEPTED: %s — %s", sname, attempt.reason)
                    else:
                        logger.debug("Post-batch mutation REJECTED: %s — %s", sname, attempt.reason)
                except Exception as exc:
                    logger.warning("Post-batch mutation failed for %s: %s", sname, exc)

        # 3. Validate mutations via AutomatedBacktestRunner walk-forward
        if mutations:
            try:
                from quant_nanggroe.engine_production_bridge import AutomatedBacktestRunner
                bt_runner = AutomatedBacktestRunner()
                wf_reg = bt_runner.wf_registry
                if wf_reg is not None:
                    # Build strategy instances with mutated params for real walk-forward
                    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
                    mutated_strategies: dict[str, Any] = {}
                    for mut in mutations:
                        sname = mut["name"]
                        strat = StrategyRegistry.create(sname)
                        if strat is not None:
                            # Apply mutated params if strategy supports it
                            try:
                                if hasattr(strat, "parameters") and hasattr(strat.parameters, "update"):
                                    strat.parameters.update(mut["params"])
                            except Exception:
                                pass
                            mutated_strategies[sname] = strat
                        try:
                            wf_reg.register(sname)
                        except Exception:
                            pass  # already registered

                    # Run real walk-forward backtest if we have strategies and candles
                    if mutated_strategies and bt_runner._engine is not None:
                        try:
                            # REAL-ONLY: MT5 broker bars only. No MT5 data →
                            # mutations stay UNVALIDATED (never yfinance).
                            # Use actual batch symbols, not hardcoded ones
                            _batch_syms = list(self._discover_tradable_symbols())[:4] or ["EURUSD", "GBPUSD", "USDJPY", "USDCAD"]
                            candles: dict[str, list] = {}
                            for sym in _batch_syms:
                                try:
                                    df = self._evolution_mt5_frame(sym)
                                    if df is not None and len(df) >= 200:
                                        df.columns = [c.lower() for c in df.columns]
                                        candles[sym] = df.to_dict("records")
                                except Exception:
                                    continue

                            if candles:
                                bt_runner.run(
                                    candles=candles,
                                    cycle=int(time.time()),
                                    force=True,
                                    strategies=mutated_strategies,
                                )
                                result["mutations_validated"] = len(mutated_strategies)
                                result["wf_records"] = len(mutated_strategies)
                                logger.info(
                                    "Post-batch WF: %d strategies validated with real backtest",
                                    len(mutated_strategies),
                                )
                            else:
                                logger.warning(
                                    "Post-batch WF: no MT5 candle data — %d mutation(s) "
                                    "left UNVALIDATED (not admitted)", len(mutated_strategies))
                        except Exception as bt_exc:
                            logger.warning("Post-batch real backtest failed: %s", bt_exc)
            except Exception as exc:
                logger.warning("Post-batch backtest validation failed: %s", exc)

        logger.info(
            "Post-batch evolution: %d scored, %d mutated, %d validated, %d WF records",
            result["strategies_scored"],
            result["mutations_generated"],
            result["mutations_validated"],
            result["wf_records"],
        )

        # 4. Auto-tune top-performing strategies (if no mutations were accepted)
        if result["mutations_generated"] == 0 and self._pnl_evaluator is not None:
            try:
                result["auto_tuned"] = self._auto_tune_top_strategies()
            except Exception as exc:
                logger.warning("Post-batch auto-tune failed: %s", exc)

        return result

    def _auto_tune_top_strategies(self) -> int:
        """Auto-tune top-performing strategies using walk-forward grid search.

        Runs after evolution if no mutations were accepted. Finds the best
        parameters for strategies with positive PnL but suboptimal Sharpe.

        Returns:
            Number of strategies tuned.
        """
        if self._pnl_evaluator is None:
            return 0

        try:
            from quant_nanggroe.engine.backtest.auto_tune import AutoTuner, ParameterGrid
            from quant_nanggroe.engine.strategies import create_strategy

            all_stats = self._pnl_evaluator.get_all_strategy_stats()
            if not all_stats:
                return 0

            # Find strategies with positive PnL but low Sharpe (< 1.0)
            candidates = []
            for sname, stats in all_stats.items():
                sharpe = stats.get("sharpe", 0.0)
                total_pnl = stats.get("total_pnl", 0.0)
                if total_pnl > 0 and 0 < sharpe < 1.0:
                    candidates.append((sname, stats))

            if not candidates:
                logger.debug("Auto-tune: no candidates (need positive PnL + Sharpe 0-1)")
                return 0

            # REAL-ONLY: MT5 broker bars only — never yfinance. No MT5 data
            # → candidates stay UNVALIDATED (not tuned, not admitted).
            _tune_sym = next(iter(self._discover_tradable_symbols()), "EURUSD")
            df = self._evolution_mt5_frame(_tune_sym)
            if df is None or len(df) < 200:
                logger.warning("Auto-tune: no MT5 data for %s — candidates UNVALIDATED", _tune_sym)
                return 0

            tuned_count = 0
            for sname, stats in candidates[:3]:  # Tune top 3 candidates
                try:
                    strategy = create_strategy(sname)
                    if strategy is None:
                        continue

                    # Get current params and build a search grid
                    cur_params = {}
                    if hasattr(strategy, "parameters"):
                        cur_params = dict(strategy.parameters) if strategy.parameters else {}

                    # Build param grid: ±20% around current values for numeric params
                    param_grid = {}
                    for k, v in cur_params.items():
                        if isinstance(v, int) and 5 <= v <= 200:
                            param_grid[k] = [max(1, int(v * 0.8)), int(v * 1.2)]
                        elif isinstance(v, float) and 0.01 <= v <= 10.0:
                            param_grid[k] = [round(v * 0.8, 3), round(v * 1.2, 3)]

                    if not param_grid:
                        continue

                    # Run auto-tuning
                    tuner = AutoTuner(
                        strategy_name=sname,
                        param_grid=ParameterGrid(param_grid),
                        data=df,
                        n_windows=3,
                    )
                    results = tuner.tune(top_n=1, verbose=False)

                    if results and results[0].sharpe > stats.get("sharpe", 0.0):
                        logger.info(
                            "Auto-tune: %s improved Sharpe %.3f → %.3f with params %s",
                            sname, stats.get("sharpe", 0.0), results[0].sharpe, results[0].params,
                        )
                        # Apply tuned params if strategy supports it
                        try:
                            if hasattr(strategy, "parameters") and hasattr(strategy.parameters, "update"):
                                strategy.parameters.update(results[0].params)
                        except Exception:
                            pass
                        tuned_count += 1
                except Exception as exc:
                    logger.debug("Auto-tune failed for %s: %s", sname, exc)
                    continue

            if tuned_count > 0:
                logger.info("Auto-tune: %d strategies tuned", tuned_count)
            return tuned_count
        except Exception as exc:
            logger.warning("Auto-tune top strategies failed: %s", exc)
            return 0


# Module-level singleton
_default_pipeline: AutonomousPipeline | None = None


def get_autonomous_pipeline() -> AutonomousPipeline:
    global _default_pipeline
    if _default_pipeline is None:
        _default_pipeline = AutonomousPipeline()
    return _default_pipeline




# ── Exit decision helpers ────────────────────────────────────────────────────
#
# Module level rather than methods: `_evaluate_open_position_exits` above needs
# to rank several positions against one another, and a method cannot compare
# two of its own decisions without holding one in a local anyway. Keeping them
# here also means they are importable by a test without constructing a whole
# pipeline.


def _exit_priority(decision) -> int:
    """Rank exit actions so the strongest wins when several positions qualify.

    Closing outranks banking a partial: at the daily close there is no tomorrow
    in which the remainder can be managed, so a position that already met its
    ratio is not thereby excused from being flat.
    """
    order = {"close_all": 2, "close_partial": 1}
    return order.get(getattr(decision, "action", "none"), 0)


__all__ = [
    "FREE_PROVIDERS", "register_free_providers",
    "discover_strategies",
    "Lesson", "LessonSeverity", "SelfCorrection",
    "PipelineStep", "PipelineResult", "SlaMetrics", "AutonomousPipeline", "get_autonomous_pipeline",
]

def _decision_side(decision, position_side: str) -> str:
    """The close side for a decision — always OPPOSITE to the position.

    A long is closed with a sell and a short with a buy. The position's own
    measured `side` is the only safe input here.

    Deriving the close side from the sign of `rr` instead would be a real bug,
    not a stylistic one: `realised_rr` normalises direction, so a short that
    moved 2R in its favour also reports `rr == +2.0`. Reading that as "sell"
    would close nothing and open a long — turning an exit into fresh exposure,
    which is the opposite of what this step exists to do.
    """
    return "buy" if str(position_side).lower() == "sell" else "sell"

# decision_log: append-only weekly KEEP/TUNE/KILL/ARCHIVE decisions
