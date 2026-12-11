"""Strategy registry with walk-forward framework.

Central registry for all trading strategies — tracks metadata, validation
results, and performance metrics across walk-forward windows. Single source
of truth for strategy state.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd


@dataclass
class WalkForwardResult:
    window_index: int
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    # WHERE THIS LIVES: this module is TRACKED and is the sole definition of
    # WalkForwardResult; quant_nanggroe/engine/strategy/registry.py is a thin
    # shim that re-exports these names. This file used to live at
    # archive/strategy_legacy_2026-08-28/engine_strategy/registry.py, be
    # untracked and gitignored, and be loaded by path -- so the null-tolerance
    # below was in no diff and no fresh clone, while the tracked shim reloaded
    # the stale copy. The fix and its pinning test
    # (tests/test_wf_null_train_reference.py) must both be committed together;
    # until this file is staged, git status must show it as new.
    # The train_* reference may be None: a walk-forward window that starts at
    # bar 0 has no history behind it, so there is no in-sample figure to
    # report. Inventing 0.0 there would be a fabricated measurement, and the
    # OOS leg is the only thing that feeds a validation decision -- so the
    # reference is recorded as unavailable instead. Consumers MUST skip None
    # rather than sum it; summary()/decayed() do, and report how many folds
    # actually contributed. The test_* fields are never None.
    train_sharpe: Optional[float]
    test_sharpe: float
    train_return: Optional[float]
    test_return: float
    train_max_dd: Optional[float]
    test_max_dd: float
    # Provenance of the data behind this window ("real" | "synthetic"). A
    # registry row without it cannot be told apart from observed-market
    # evidence, so every writer MUST stamp it.
    data_source: str = "real"
    parameter_set: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyMetadata:
    name: str
    display_name: str = ""
    description: str = ""
    params_schema: Dict[str, type] = field(default_factory=dict)
    timeframe: str = ""
    asset_classes: List[str] = field(default_factory=list)
    status: str = "active"
    walk_forward_results: List[WalkForwardResult] = field(default_factory=list)
    oos_sharpes: List[float] = field(default_factory=list)
    insample_sharpes: List[float] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    custom_metrics: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now
        if not self.display_name:
            self.display_name = self.name


def _serialize_type(t: type) -> str:
    return t.__name__


def _deserialize_type(name: str) -> type:
    mapping: Dict[str, type] = {
        "int": int,
        "float": float,
        "str": str,
        "bool": bool,
        "list": list,
        "dict": dict,
    }
    return mapping.get(name, str)


def _encode(obj: Any) -> Any:
    if isinstance(obj, WalkForwardResult):
        return {"__walk_forward_result__": True, **asdict(obj)}
    if isinstance(obj, StrategyMetadata):
        return {
            "__strategy_metadata__": True,
            "name": obj.name,
            "display_name": obj.display_name,
            "description": obj.description,
            "params_schema": {k: _serialize_type(v) for k, v in obj.params_schema.items()},
            "timeframe": obj.timeframe,
            "asset_classes": obj.asset_classes,
            "status": obj.status,
            "walk_forward_results": [_encode(r) for r in obj.walk_forward_results],
            "oos_sharpes": obj.oos_sharpes,
            "insample_sharpes": obj.insample_sharpes,
            "created_at": obj.created_at,
            "updated_at": obj.updated_at,
            "custom_metrics": obj.custom_metrics,
        }
    return obj


def _decode(obj: Any) -> Any:
    if isinstance(obj, dict):
        if obj.get("__walk_forward_result__"):
            d = {k: v for k, v in obj.items() if not k.startswith("__")}
            return WalkForwardResult(**d)
        if obj.get("__strategy_metadata__"):
            d = {k: v for k, v in obj.items() if not k.startswith("__")}
            d["params_schema"] = {k: _deserialize_type(v) for k, v in d["params_schema"].items()}
            d["walk_forward_results"] = [_decode(r) for r in d["walk_forward_results"]]
            return StrategyMetadata(**d)
    return obj


class _RegistryEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        encoded = _encode(obj)
        if encoded is not obj:
            return encoded
        return super().default(obj)


class WalkForwardRegistry:
    """Central registry for all trading strategies with walk-forward framework."""

    def __init__(self, alpha_decay: Optional[Any] = None) -> None:
        self._strategies: Dict[str, StrategyMetadata] = {}
        self._alpha_decay = alpha_decay

    def register(
        self,
        name: str,
        display_name: str = "",
        description: str = "",
        params_schema: Optional[Dict[str, type]] = None,
        timeframe: str = "",
        asset_classes: Optional[List[str]] = None,
        status: str = "active",
    ) -> StrategyMetadata:
        meta = StrategyMetadata(
            name=name,
            display_name=display_name or name,
            description=description,
            params_schema=params_schema or {},
            timeframe=timeframe,
            asset_classes=asset_classes or [],
            status=status,
        )
        self._strategies[name] = meta
        return meta

    def get(self, name: str) -> Optional[StrategyMetadata]:
        return self._strategies.get(name)

    def list(self, status: Optional[str] = None) -> List[StrategyMetadata]:
        if status is None:
            return list(self._strategies.values())
        return [s for s in self._strategies.values() if s.status == status]

    def record_walk_forward(
        self, name: str, result: WalkForwardResult
    ) -> None:
        meta = self._strategies.get(name)
        if meta is None:
            raise KeyError(f"Strategy '{name}' not registered")
        meta.walk_forward_results.append(result)
        meta.oos_sharpes.append(result.test_sharpe)
        # Only record a training reference that actually exists. Appending
        # None would put a null inside a List[float] that callers average, and
        # a shorter list would silently misalign with walk_forward_results.
        if result.train_sharpe is not None:
            meta.insample_sharpes.append(result.train_sharpe)
        meta.updated_at = datetime.now(timezone.utc).isoformat()

    def summary(self, name: str) -> Dict[str, Any]:
        meta = self._strategies.get(name)
        if meta is None:
            raise KeyError(f"Strategy '{name}' not registered")
        results = meta.walk_forward_results
        if not results:
            return {
                "name": name,
                "n_windows": 0,
                "n_windows_used": 0,
                "avg_train_sharpe": None,
                "avg_test_sharpe": 0.0,
                "decay": None,
                "stability": 0.0,
            }
        # A fold whose training reference is unavailable contributes to
        # n_windows but NOT to avg_train_sharpe: averaging over the folds that
        # actually have a reference is the only honest denominator, and
        # n_windows_used reports how many that was, so a caller can see the
        # difference rather than infer a better strategy than it is.
        train_refs = [r.train_sharpe for r in results if r.train_sharpe is not None]
        n_used = len(train_refs)
        avg_train = sum(train_refs) / n_used if n_used else None
        avg_test = sum(r.test_sharpe for r in results) / len(results)
        # decay is a COMPARISON between the same folds' in-sample and
        # out-of-sample Sharpe, so it needs both. With no training reference at
        # all it is unavailable, NOT 0.0 -- a zero would read as "no decay",
        # which is a claim this data cannot support.
        decay = (avg_train - avg_test) if avg_train is not None else None
        test_sharpes = [r.test_sharpe for r in results]
        stability = float(__import__("numpy").std(test_sharpes)) if len(test_sharpes) > 1 else 0.0
        return {
            "name": name,
            # n_windows counts EVERY recorded fold; it must not shrink to the
            # subset that has a training reference.
            "n_windows": len(results),
            "n_windows_used": n_used,
            "avg_train_sharpe": round(avg_train, 4) if avg_train is not None else None,
            "avg_test_sharpe": round(avg_test, 4),
            "decay": round(decay, 4) if decay is not None else None,
            "stability": round(stability, 4),
        }

    def best_oos(self, n: int = 3) -> List[Dict[str, Any]]:
        candidates = []
        for name, meta in self._strategies.items():
            if meta.oos_sharpes:
                avg = sum(meta.oos_sharpes) / len(meta.oos_sharpes)
                candidates.append((avg, name))
        candidates.sort(key=lambda x: x[0], reverse=True)
        return [self.summary(name) for _, name in candidates[:n]]

    def decayed(self, name: str, threshold: float = 0.5) -> Optional[bool]:
        """True/False once decay is decidable, None when it is not.

        Decay is a COMPARISON between a fold's in-sample and out-of-sample
        Sharpe. With no fold carrying a training reference there is no left
        side of that comparison, so the honest answer is None -- "unknown".
        Returning a confident False there reads as "did not decay", a claim
        this data cannot make.

        Callers MUST branch on `is None` rather than relying on falsiness:
        None is falsy, so a bare `if decayed(...)` silently launders an
        undecidable strategy into the "healthy" bucket. On a live-money
        admission path that is fail-open; branch explicitly.
        """
        meta = self._strategies.get(name)
        if meta is None or not meta.walk_forward_results:
            return None
        results = meta.walk_forward_results
        train_refs = [r.train_sharpe for r in results if r.train_sharpe is not None]
        # No training reference anywhere means decay is UNKNOWN. Reporting a
        # confident False here would assert a clean bill of health for a
        # comparison that was never made.
        if not train_refs:
            return None
        avg_train = sum(train_refs) / len(train_refs)
        avg_test = sum(r.test_sharpe for r in results) / len(results)
        return avg_test - avg_train < -threshold

    def to_json(self, path: str) -> None:
        data = {
            name: _encode(meta)
            for name, meta in self._strategies.items()
        }
        with open(path, "w") as f:
            json.dump(data, f, cls=_RegistryEncoder, indent=2)

    @classmethod
    def from_json(cls, path: str) -> WalkForwardRegistry:
        with open(path) as f:
            raw = json.load(f)
        registry = cls()
        for name, meta_dict in raw.items():
            meta = _decode(meta_dict)
            if isinstance(meta, StrategyMetadata):
                registry._strategies[name] = meta
        return registry


# ── Analysis Integration ─────────────────────────────────────────────────


def compute_factor_exposures(
    registry: "WalkForwardRegistry",
    strategy_name: str,
    returns: pd.Series,
    factors: pd.DataFrame,
) -> Dict[str, Any]:
    """Run factor regression on a strategy and store results in registry.

    Args:
        registry: WalkForwardRegistry instance.
        strategy_name: Name of the registered strategy.
        returns: Strategy returns Series.
        factors: Factor returns DataFrame.

    Returns:
        Dict of factor exposure metrics stored in registry metadata.
    """
    from quant_nanggroe.engine.analysis.factors import FactorModel

    model = FactorModel()
    result = model.fit(returns, factors)

    meta = registry.get(strategy_name)
    if meta is None:
        raise KeyError(f"Strategy '{strategy_name}' not registered")

    exposures = {
        "alpha": round(result.alpha, 6),
        "alpha_t_stat": round(result.alpha_t_stat, 6),
        "alpha_p_value": round(result.alpha_p_value, 6),
        "r_squared": round(result.r_squared, 6),
        "adj_r_squared": round(result.adj_r_squared, 6),
        "f_stat": round(result.f_stat, 6),
        "n_obs": result.n_obs,
        "factors": {k: round(v, 6) for k, v in result.factors.items()},
        "factor_t_stats": {k: round(v, 6) for k, v in result.t_stats.items()},
        "factor_p_values": {k: round(v, 6) for k, v in result.p_values.items()},
    }
    meta.custom_metrics["factor_exposures"] = exposures
    meta.updated_at = datetime.now(timezone.utc).isoformat()
    return exposures


def sharpe_ci_to_registry(
    registry: "WalkForwardRegistry",
    strategy_name: str,
    returns: pd.Series,
    n_bootstrap: int = 5_000,
    confidence: float = 0.95,
) -> Dict[str, Any]:
    """Compute bootstrap CI on Sharpe and store in registry.

    Args:
        registry: WalkForwardRegistry instance.
        strategy_name: Name of the registered strategy.
        returns: Strategy returns Series.
        n_bootstrap: Number of bootstrap replications.
        confidence: Confidence level.

    Returns:
        Dict of Sharpe CI metrics stored in registry metadata.
    """
    from quant_nanggroe.engine.analysis.bootstrap import BootstrapCI

    ci = BootstrapCI()
    result = ci.sharpe_ci(returns, confidence=confidence, n_bootstrap=n_bootstrap)

    meta = registry.get(strategy_name)
    if meta is None:
        raise KeyError(f"Strategy '{strategy_name}' not registered")

    meta.custom_metrics["sharpe_ci"] = {
        "lower": result["lower"],
        "upper": result["upper"],
        "point_estimate": result["point_estimate"],
        "std_error": result["std_error"],
        "confidence": confidence,
        "n_bootstrap": n_bootstrap,
        "block_size": result.get("block_size", 0),
    }
    meta.updated_at = datetime.now(timezone.utc).isoformat()
    return result


def __getattr__(name: str) -> Any:
    if name == "StrategyRegistry":
        warnings.warn(
            "StrategyRegistry is deprecated, use WalkForwardRegistry instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return WalkForwardRegistry
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


StrategyMetaRegistry = WalkForwardRegistry

__all__ = ["WalkForwardRegistry", "StrategyMetaRegistry"]
