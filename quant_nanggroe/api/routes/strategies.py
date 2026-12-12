"""API routes for strategy management, selection, and backtesting."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from quant_nanggroe.engine.strategies import (
    create_strategy,
    list_strategies,
)
from quant_nanggroe.types.engine import StrategyStatus

# Metadata with REAL backtest results — verified 2026-07-14.
# Sources: QNAI standalone backtest (BTC-USD, EURUSD) + TradingView MCP (10 symbols, 2y daily).
_STRATEGY_META = {
    "mean_reversion": {
        "description": "Mean reversion on close price",
        "category": "statistical", "asset_classes": ["forex", "crypto"], "timeframes": ["1h", "4h", "1d"],
        "backtest": {"btc_return": -90.94, "btc_sharpe": -4.0, "eur_return": -31.48, "eur_sharpe": -4.37, "verdict": "ELIMINATE", "reason": "Negative on both symbols, high frequency losses"},
    },
    "momentum": {
        "description": "Price momentum over N bars",
        "category": "trend", "asset_classes": ["crypto", "equity"], "timeframes": ["4h", "1d"],
        "backtest": {"btc_return": 80.74, "btc_sharpe": 0.80, "eur_return": 9.89, "eur_sharpe": 1.12, "verdict": "KEEP", "reason": "Positive both symbols, high R:R (4.75 BTC)"},
    },
    "pairs_trading": {
        "description": "Statistical pairs arbitrage",
        "category": "statistical", "asset_classes": ["equity", "forex"], "timeframes": ["1d"],
        "backtest": {"btc_return": -10.99, "btc_sharpe": -0.74, "eur_return": 1.73, "eur_sharpe": 0.88, "verdict": "MARGINAL", "reason": "Mixed — weak on crypto, marginal on forex"},
    },
    "trend_follow": {
        "description": "Trend following with moving averages",
        "category": "trend", "asset_classes": ["forex", "crypto", "commodity"], "timeframes": ["4h", "1d"],
        "backtest": {"verdict": "KEEP", "reason": "Core trend strategy, EMA Cross positive on 7/10 TradingView symbols"},
    },
    "smc_strategy": {
        "description": "Smart Money Concepts — order blocks, FVG, liquidity",
        "category": "price_action", "asset_classes": ["forex", "crypto"], "timeframes": ["15m", "1h", "4h"],
        "backtest": {"btc_return": 173.23, "btc_sharpe": 1.21, "eur_return": 46.68, "eur_sharpe": 3.45, "verdict": "KEEP", "reason": "Strong on both crypto and forex, Sharpe 3.45 on EURUSD"},
    },
    "ict_strategy": {
        "description": "Inner Circle Trader — OB, FVG, liquidity sweeps",
        "category": "price_action", "asset_classes": ["forex", "crypto"], "timeframes": ["15m", "1h"],
        "backtest": {"btc_return": 45.46, "btc_sharpe": 1.20, "eur_return": 0, "eur_sharpe": 0, "verdict": "KEEP", "reason": "Solid on BTC (66.7% WR), no signals on range-bound EURUSD"},
    },
    "cot_strategy": {
        "description": "Commitment of Traders positioning",
        "category": "fundamental", "asset_classes": ["forex", "commodity"], "timeframes": ["1d", "1w"],
        "backtest": {"btc_return": -34.88, "btc_sharpe": -1.25, "eur_return": 0, "eur_sharpe": 0, "verdict": "ELIMINATE", "reason": "Negative Sharpe on BTC, no data on EURUSD"},
    },
    "fundamental_strategy": {
        "description": "Fundamental analysis — earnings, macro",
        "category": "fundamental", "asset_classes": ["equity"], "timeframes": ["1d", "1w"],
        "backtest": {"btc_return": 1365.64, "btc_sharpe": 2.78, "eur_return": 55.02, "eur_sharpe": 3.27, "verdict": "KEEP", "reason": "Massive returns both symbols, but likely overfitting — needs walk-forward"},
    },
    "market_making": {
        "description": "Spread capture / liquidity provision",
        "category": "market_microstructure", "asset_classes": ["crypto"], "timeframes": ["1m", "5m"],
        "backtest": {"btc_return": -90.94, "btc_sharpe": -4.0, "eur_return": -31.48, "eur_sharpe": -4.37, "verdict": "ELIMINATE", "reason": "Identical to mean_reversion — likely same signal logic"},
    },
    "regime_based": {
        "description": "Adaptive strategy based on market regime detection",
        "category": "adaptive", "asset_classes": ["forex", "crypto", "equity"], "timeframes": ["1h", "4h", "1d"],
        "backtest": {"btc_return": 1880.68, "btc_sharpe": 4.53, "eur_return": 0, "eur_sharpe": 0, "verdict": "KEEP", "reason": "Highest Sharpe on BTC (4.53), needs walk-forward validation"},
    },
    "statistical_arbitrage": {
        "description": "Mean-revert spread between correlated assets",
        "category": "statistical", "asset_classes": ["equity", "crypto"], "timeframes": ["1h", "4h"],
        "backtest": {"btc_return": 6.54, "btc_sharpe": 0.25, "eur_return": -3.03, "eur_sharpe": -0.54, "verdict": "MARGINAL", "reason": "Weak positive on BTC, negative on EURUSD"},
    },
    "supply_demand_strategy": {
        "description": "Supply/demand zone identification and trading",
        "category": "price_action", "asset_classes": ["forex", "crypto"], "timeframes": ["1h", "4h"],
        "backtest": {"btc_return": -38.61, "btc_sharpe": -0.54, "eur_return": 3.93, "eur_sharpe": 0.55, "verdict": "ELIMINATE", "reason": "Deep loss on BTC, marginal on EURUSD"},
    },
    "support_resistance_strategy": {
        "description": "S/R level breakout and bounce",
        "category": "price_action", "asset_classes": ["forex", "crypto", "equity"], "timeframes": ["4h", "1d"],
        "backtest": {"btc_return": -23.92, "btc_sharpe": -0.41, "eur_return": 5.93, "eur_sharpe": 0.63, "verdict": "ELIMINATE", "reason": "Negative on BTC, marginal on EURUSD"},
    },
    "volatility_arbitrage": {
        "description": "Vol expansion/contraction arbitrage",
        "category": "volatility", "asset_classes": ["crypto", "equity"], "timeframes": ["1h", "4h"],
        "backtest": {"btc_return": 24.26, "btc_sharpe": 0.47, "eur_return": -8.06, "eur_sharpe": -1.18, "verdict": "MARGINAL", "reason": "Works on BTC vol, fails on EURUSD"},
    },
    "wyckoff_strategy": {
        "description": "Wyckoff accumulation/distribution phases",
        "category": "price_action", "asset_classes": ["equity", "crypto"], "timeframes": ["4h", "1d"],
        "backtest": {"btc_return": 0, "btc_sharpe": 0, "eur_return": 0, "eur_sharpe": 0, "verdict": "SKIP", "reason": "0 trades on both symbols — pattern thresholds too strict"},
    },
    "crypto_specific": {
        "description": "Crypto-specific signals — funding, OI, on-chain",
        "category": "crypto", "asset_classes": ["crypto"], "timeframes": ["1h", "4h"],
        "backtest": {"verdict": "UNTESTED", "reason": "Needs on-chain data not available in Yahoo Finance"},
    },
}


# Repo-relative paths; a drive letter is never assumed (AGENTS.md).
_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKTEST_RESULTS_PATH = _REPO_ROOT / "data" / "backtest_all_results.md"
# The constants above were transcribed from a 2026-07-14 external run. They
# cannot be reproduced from this repository, so they are served as unverified
# metadata and never as evidence.
_STATIC_META_AS_OF = "2026-07-14"
_STATIC_META_SOURCE = "static_metadata"


def _backtest_payload(name: str, meta: dict, file_results: dict) -> dict:
    """Merge one strategy's backtest block and label where it came from."""
    if name in file_results:
        bt = dict(file_results[name])
        bt["provenance"] = {
            "source": "file",
            "path": str(_BACKTEST_RESULTS_PATH),
            "verified": False,
        }
        return bt
    static = meta.get("backtest") or {}
    if static:
        bt = dict(static)
        bt["provenance"] = {
            "source": _STATIC_META_SOURCE,
            "as_of": _STATIC_META_AS_OF,
            "verified": False,
        }
        return bt
    return {"verdict": "UNTESTED", "provenance": {"source": "none", "verified": False}}


def get_strategy_metadata(name: str) -> dict:
    """Get metadata for a strategy by name."""
    meta = _STRATEGY_META.get(name, None)
    if meta:
        return meta
    # Dynamic category from module name — ponytail: no import needed
    cat = "unclassified"
    if any(x in name for x in ["fibonacci", "retracement", "extension", "fan", "arc"]): cat = "fibonacci"
    elif any(x in name for x in ["pattern", "hammer", "engulfing", "star", "crows", "soldiers", "harami", "piercing", "dark_cloud", "doji"]): cat = "candlestick"
    elif any(x in name for x in ["adx", "cci", "mfi", "obv", "williams", "stochastic", "ichimoku", "parabolic", "aroon", "vortex", "dmi", "kaufman", "t3_", "hull_", "dema_", "tema_", "trix_", "elder", "pivot", "camarilla", "woodie"]): cat = "technical"
    elif any(x in name for x in ["regime", "kmeans", "kalman", "linear_reg", "polynomial", "bayesian", "adaptive_", "multi_indicator", "particle"]): cat = "ml"
    elif any(x in name for x in ["garch", "ewma_vol", "squeeze", "atr_break", "volatility", "vix_", "vol_surface"]): cat = "volatility"
    elif any(x in name for x in ["commodity", "gold_inf", "yield", "dxy_", "em_carry", "funding", "on_chain", "sentiment", "put_call", "dark_pool"]): cat = "macro"
    elif any(x in name for x in ["pairs", "stat_arb", "cointegration"]): cat = "statistical"
    elif any(x in name for x in ["momentum", "value_factor", "quality", "size_factor"]): cat = "factor"
    elif any(x in name for x in ["kelly", "risk_parity", "monte_carlo"]): cat = "risk"
    elif any(x in name for x in ["hurst", "half_life", "entropy", "pca_", "rsi_div", "choppiness", "relative_vigor"]): cat = "statistical"
    elif any(x in name for x in ["carry_trade", "trend_following_cta", "mean_reversion_stat"]): cat = "trend"
    elif any(x in name for x in ["options_straddle", "macro_rates", "macro_fx"]): cat = "macro"
    return {"description": name.replace("_", " ").title(), "category": cat, "asset_classes": [], "timeframes": []}

# Regime-based strategy selection. This previously imported
# `engine.strategy.strategy_selector.StrategySelector`, a module and class that
# exist nowhere in the tree, so `_HAS_SELECTOR` was permanently False and the
# /selector/strategies endpoint below could only ever answer
# {"selected": [], "note": "selector unavailable"}.
#
# The real selector is RegimeStrategyFilter: it scores every registered
# strategy against a regime and returns them ranked. It ships in this tree and
# is already used by engine/agentic/autonomous.py.
try:
    from quant_nanggroe.engine.regime.strategy_filter import RegimeStrategyFilter

    _HAS_SELECTOR = True
except ImportError:  # pragma: no cover - only if the regime module is removed
    RegimeStrategyFilter = None  # type: ignore
    _HAS_SELECTOR = False

router = APIRouter()


class StrategyToggle(BaseModel):
    name: str
    enabled: bool
    params: Optional[Dict] = None


class BacktestRequest(BaseModel):
    strategy_name: str
    params: Optional[Dict] = None
    symbol: str = "BTC"
    days: int = 365


# Strategy toggle/param state. Persisted so a restart does not silently
# re-enable a strategy the operator disabled. This is display/selection state,
# not execution authority — runtime disable still goes through the lifecycle
# manager.
_STRATEGY_CONFIG_PATH = Path(__file__).resolve().parents[3] / "data" / "strategy_config.json"

def _load_strategy_config() -> Dict[str, StrategyToggle]:
    try:
        raw = json.loads(_STRATEGY_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    loaded: Dict[str, StrategyToggle] = {}
    for name, cfg in raw.items():
        try:
            loaded[name] = StrategyToggle.model_validate({"name": name, **cfg})
        except Exception:
            continue
    return loaded

def _save_strategy_config() -> None:
    _STRATEGY_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        name: cfg.model_dump()
        for name, cfg in _strategy_config.items()
    }
    tmp = _STRATEGY_CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp.replace(_STRATEGY_CONFIG_PATH)

_strategy_config: Dict[str, StrategyToggle] = _load_strategy_config()


@router.get("")
async def list_all_strategies_root():
    """List all registered strategies with metadata and backtest results.

    Root of the strategies router: GET /api/strategies returns the same
    shape as GET /api/strategies/list, so callers can use either path.
    """
    return await list_all_strategies()


@router.get("/list")
async def list_all_strategies():
    """List all registered strategies with metadata and backtest results."""
    # Repo-relative, never a drive letter: the previous absolute path pointed
    # at a retired external volume, was dead on every checkout, and silently
    # fell through to the static table below.
    results_path = _BACKTEST_RESULTS_PATH
    bt_results = {}
    if results_path.is_file():
        with open(results_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("|") and not line.startswith("|--") and not line.startswith("| Strategy"):
                    parts = [p.strip() for p in line.split("|")[1:-1]]
                    if len(parts) >= 10:
                        name = parts[0].strip()
                        try:
                            bt_results[name] = {
                                "btc_return": float(parts[1].replace("%", "")),
                                "btc_sharpe": float(parts[2]),
                                "btc_wr": float(parts[3].replace("%", "")),
                                "btc_trades": int(parts[5]),
                                "eur_return": float(parts[6].replace("%", "")),
                                "eur_sharpe": float(parts[7]),
                                "verdict": parts[9].replace("\u2705", "").replace("\u274c", "").replace("\u26a0\ufe0f", "").replace("\u23ed\ufe0f", "").strip(),
                            }
                        except (ValueError, IndexError):
                            continue
    
    names = list_strategies()
    result = []
    for name in names:
        meta = get_strategy_metadata(name)
        config = _strategy_config.get(
            name, StrategyToggle(name=name, enabled=True)
        )
        # Merge backtest results (file first, then labelled static metadata)
        bt = _backtest_payload(name, meta, bt_results)
        
        result.append({
            "name": name,
            "description": meta.get("description", ""),
            "category": meta.get("category", ""),
            "asset_classes": meta.get("asset_classes", []),
            "timeframes": meta.get("timeframes", []),
            "enabled": config.enabled if hasattr(config, 'enabled') else True,
            "backtest": bt,
        })
    return {"strategies": result, "total": len(result)}


def _get_strategy_disabler():
    """Return the runtime disabler (the same one the evolver uses).

    Deliberately not a display-only write: a toggle that only edits
    data/strategy_config.json lets the UI say "disabled" while the strategy
    keeps trading.
    """
    from quant_nanggroe.engine.evolution.strategy_disabler import StrategyDisabler

    return StrategyDisabler()


@router.post("/{name}/toggle")
async def toggle_strategy(name: str, toggle: StrategyToggle, http_request: Request):
    """Enable or disable a strategy. ADMIN only; runtime effect + display state.

    Disable goes through StrategyDisabler/StrategyLifecycleManager first; the
    config flag is persisted only after the lifecycle accepted the transition.
    Enable never resurrects a KILLED/HIBERNATING/ARCHIVED (or unregistered)
    strategy: mark_active bypasses the validated re-fit evidence the evolver
    produces, so re-enable is refused with 409.
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.ADMIN)
    valid = list_strategies()
    if name not in valid:
        raise HTTPException(status_code=404, detail=f"Strategy '{name}' not found")

    disabler = _get_strategy_disabler()
    lifecycle = disabler._lifecycle
    state = lifecycle.strategies.get(name)
    stage = state.state if state is not None else None

    if toggle.enabled:
        if stage != StrategyStatus.ACTIVE:
            current = stage.value if stage is not None else "not registered in the lifecycle"
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Strategy '{name}' is {current}; re-enable requires a validated "
                    "re-fit through the evolver. mark_active would bypass that evidence."
                ),
            )
        applied_enabled = True
    else:
        if not disabler.disable(name, reason="Operator disabled via strategy API"):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Runtime refused to disable '{name}' (no lifecycle transition); "
                    "the config flag was not changed."
                ),
            )
        stage = lifecycle.strategies[name].state
        if stage == StrategyStatus.ACTIVE:
            raise HTTPException(
                status_code=409,
                detail=f"Strategy '{name}' is still ACTIVE after disable; config not changed.",
            )
        applied_enabled = False

    _strategy_config[name] = StrategyToggle(
        name=name, enabled=applied_enabled, params=toggle.params
    )
    _save_strategy_config()
    return {
        "name": name,
        "enabled": applied_enabled,
        "runtime_state": stage.value if stage is not None else None,
        "applied": True,
        "params": toggle.params or {},
    }


class CompareRequest(BaseModel):
    ids: List[str]


def _resolve_strategy(sid: str) -> str | None:
    """Resolve a dashboard id (underscores stripped) to the canonical registry name."""
    valid = list_strategies()
    if sid in valid:
        return sid
    nospace = {n.replace("_", ""): n for n in valid}
    return nospace.get(sid.replace("_", ""))


_WF_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "data" / "walk_forward_registry.json"


def _load_wf_registry() -> Dict[str, Any]:
    """Read the real walk-forward registry file (empty dict when absent)."""
    try:
        if _WF_REGISTRY_PATH.exists():
            return json.loads(_WF_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _wf_summary(name: str, entry: Dict[str, Any]) -> Dict[str, Any]:
    """Aggregate real walk-forward windows into summary metrics (fail-closed: zeros)."""
    results = entry.get("walk_forward_results", []) or []
    test_sharpes = [float(r.get("test_sharpe", 0.0) or 0.0) for r in results]
    test_returns = [float(r.get("test_return", 0.0) or 0.0) for r in results]
    n = len(results)
    avg_sharpe = sum(test_sharpes) / n if n else 0.0
    avg_return = sum(test_returns) / n if n else 0.0
    win_rate = sum(1 for s in test_sharpes if s > 0) / n * 100 if n else 0.0
    return {
        "name": name,
        "n_windows": n,
        "avg_oos_sharpe": round(avg_sharpe, 4),
        "avg_oos_return": round(avg_return, 4),
        "total_oos_return": round(sum(test_returns), 4),
        "win_rate_pct": round(win_rate, 2),
        "status": entry.get("status", "unknown"),
    }


@router.put("/{name}/params")
async def update_strategy_params(name: str, params: Dict[str, Any], http_request: Request):
    """Update stored params for a strategy. ADMIN only; persisted."""
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.ADMIN)
    canonical = _resolve_strategy(name)
    if canonical is None:
        raise HTTPException(status_code=404, detail=f"Strategy '{name}' not found")
    name = canonical
    cfg = _strategy_config.get(name, StrategyToggle(name=name, enabled=True))
    merged = dict(cfg.params or {})
    merged.update(params or {})
    cfg.params = merged
    _strategy_config[name] = cfg
    _save_strategy_config()
    schema: Dict[str, Any] = {}
    try:
        schema = dict(create_strategy(name).params or {})
    except Exception:
        schema = {}
    return {
        "name": name,
        "enabled": cfg.enabled,
        "params": merged,
        "schema": schema,
        "runtime_applied": False,
        "note": (
            "Params are persisted for display/config only; they do not reach the "
            "engine until the evolver admits a validated re-fit."
        ),
    }


@router.get("/performance")
async def get_all_performance():
    """Batch walk-forward performance for all strategies (one call, not N).

    ponytail: dashboard rendered 180 rows x 1 request each and tripped the
    60/min limiter. Missing entries map to null; client skips them.
    """
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    wf = _load_wf_registry()
    out: Dict[str, Any] = {}
    for raw in StrategyRegistry.list_strategies():
        canonical = _resolve_strategy(raw) or raw
        entry = wf.get(canonical)
        if not entry:
            out[raw] = None
            continue
        summary = _wf_summary(canonical, entry)
        out[raw] = {
            "winRate": summary["win_rate_pct"],
            "sharpe": summary["avg_oos_sharpe"],
            "totalPnl": summary["total_oos_return"],
            "trades": summary["n_windows"],
            "period": "walk-forward",
            "name": canonical,
        }
    return out


@router.get("/{name}/performance")
async def get_strategy_performance(name: str):
    """Walk-forward performance for a strategy (404 JSON when no WF entry exists)."""
    canonical = _resolve_strategy(name)
    if canonical is None:
        raise HTTPException(status_code=404, detail=f"Strategy '{name}' not found")
    name = canonical
    entry = _load_wf_registry().get(name)
    if not entry:
        raise HTTPException(
            status_code=404,
            detail=f"No walk-forward entry for strategy '{name}'",
        )
    summary = _wf_summary(name, entry)
    return {
        "winRate": summary["win_rate_pct"],
        "sharpe": summary["avg_oos_sharpe"],
        "totalPnl": summary["total_oos_return"],
        "trades": summary["n_windows"],
        "period": "walk-forward",
        "name": name,
        "summary": summary,
    }


@router.post("/compare")
async def compare_strategies(body: CompareRequest):
    """Side-by-side walk-forward entries for two or more strategies (real registry data)."""
    if not body.ids or len(body.ids) < 2:
        raise HTTPException(status_code=400, detail="Provide at least two strategy ids: {\"ids\": [...]}")
    registry = _load_wf_registry()
    strategies: List[Dict[str, Any]] = []
    metrics: Dict[str, Dict[str, float]] = {
        "sharpe": {},
        "return_pct": {},
        "win_rate": {},
        "n_windows": {},
    }
    for sid in body.ids[:5]:
        canonical = _resolve_strategy(sid)
        if canonical is None:
            continue
        meta = get_strategy_metadata(canonical)
        cfg = _strategy_config.get(canonical, StrategyToggle(name=canonical, enabled=True))
        summary = _wf_summary(canonical, registry.get(canonical, {}))
        strategies.append({
            "id": sid,
            "name": canonical.replace("_", " ").title(),
            "description": meta.get("description", ""),
            "category": meta.get("category", ""),
            "asset_classes": meta.get("asset_classes", []),
            "timeframes": meta.get("timeframes", []),
            "enabled": cfg.enabled,
        })
        metrics["sharpe"][sid] = summary["avg_oos_sharpe"]
        metrics["return_pct"][sid] = summary["total_oos_return"]
        metrics["win_rate"][sid] = summary["win_rate_pct"]
        metrics["n_windows"][sid] = float(summary["n_windows"])
    if len(strategies) < 2:
        raise HTTPException(status_code=404, detail="Fewer than two known strategies in request")
    return {"strategies": strategies, "metrics": metrics}


@router.get("/backtest-results")
async def get_backtest_results():
    """Read live backtest results from the repository artifact.

    The artifact is generated, not shipped: on a checkout that has never run
    the backtest campaign it is absent. Absence is reported as unavailable with
    the path that was checked, never as an empty successful measurement.
    """
    results_path = _BACKTEST_RESULTS_PATH
    if not results_path.is_file():
        return {
            "strategies": [],
            "summary": {},
            "available": False,
            "path": str(results_path),
            "note": "backtest artifact not present; no campaign has written it in this checkout",
        }

    with open(results_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    strategies = []
    for line in content.split("\n"):
        if not line.startswith("|") or line.startswith("|--") or line.startswith("| Strategy"):
            continue
        parts = [p.strip() for p in line.split("|")[1:-1]]
        if len(parts) < 10:
            continue
        try:
            strategies.append({
                "name": parts[0].strip(),
                "btc_return": float(parts[1].replace("%", "")),
                "btc_sharpe": float(parts[2]),
                "btc_wr": float(parts[3].replace("%", "")),
                "btc_trades": int(parts[5]),
                "eur_return": float(parts[6].replace("%", "")),
                "eur_sharpe": float(parts[7]),
                "verdict": parts[9].replace("\u2705", "").replace("\u274c", "").replace("\u26a0\ufe0f", "").replace("\u23ed\ufe0f", "").strip(),
            })
        except (ValueError, IndexError):
            continue
    
    keep = sum(1 for s in strategies if s["verdict"] == "KEEP")
    eliminate = sum(1 for s in strategies if s["verdict"] == "ELIMINATE")
    marginal = sum(1 for s in strategies if s["verdict"] == "MARGINAL")
    
    return {
        "strategies": strategies,
        "summary": {"total": len(strategies), "keep": keep, "eliminate": eliminate, "marginal": marginal},
        "available": True,
        "path": str(results_path),
    }


@router.get("/selector/strategies")
async def get_selected_strategies(regime: str = "ranging", top_n: int = 3):
    """Get top N strategies for a given market regime.

    Ranked by real per-strategy regime compatibility. When no strategy clears
    the compatibility floor for the requested regime the response says so
    explicitly rather than implying the selector itself is broken.
    """
    if not _HAS_SELECTOR:
        return {
            "regime": regime,
            "selected": [],
            "note": "regime selector module unavailable",
        }
    available = list_strategies()
    top_n = max(1, min(int(top_n), len(available)))
    ranked = RegimeStrategyFilter().filter_strategies(available, regime)
    selected = [{"name": n, "score": s} for n, s in ranked[:top_n]]
    response = {
        "regime": regime,
        "selected": selected,
        "compatible_count": len(ranked),
        "strategies_considered": len(available),
    }
    if not selected:
        response["note"] = f"no strategy is compatible with regime {regime!r}"
    return response


@router.get("/toggles")
async def get_all_toggles():
    """Get all strategy toggle states."""
    return {
        name: {
            "enabled": cfg.enabled,
            "params": cfg.params or {},
        }
        for name, cfg in _strategy_config.items()
    }


# Registered last: this catch-all would otherwise shadow every literal route
# declared below it. FastAPI matches in declaration order, so `/toggles` and
# `/selector/strategies` returned 404 "Strategy 'toggles' not found".
@router.get("/{name}")
async def get_strategy_detail(name: str):
    """Get detailed info about a specific strategy."""
    valid = list_strategies()
    if name not in valid:
        raise HTTPException(status_code=404, detail=f"Strategy '{name}' not found")
    meta = get_strategy_metadata(name)
    config = _strategy_config.get(name, StrategyToggle(name=name, enabled=True))
    strategy = create_strategy(name)
    return {
        "name": name,
        "description": meta.get("description", ""),
        "category": meta.get("category", ""),
        "asset_classes": meta.get("asset_classes", []),
        "timeframes": meta.get("timeframes", []),
        "enabled": config.enabled,
        "warmup_period": strategy.warmup_period(),
        "required_columns": strategy.required_columns(),
        "params": strategy.params,
    }



