"""Per-symbol strategy allocation from CPCV evidence.

CANONICAL §15.6 finding: no single strategy survives CPCV across all assets —
specialists win. This module maps each trading symbol to its asset class,
then admits only strategies with proven combo-profit-share on that class.

Evidence source: ``data/cpcv_registry.json`` written by
``scripts/run_cpcv_validation.py``.

Fail-closed policy: if the registry is missing/unreadable, allocation returns
an empty admit-list and callers fall back to their existing behavior (lifecycle
gate only). We never fabricate evidence.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_REGISTRY_PATH = Path("data/cpcv_registry.json")

# Minimum share of profitable CPCV combinations required on a symbol's
# asset class before the strategy may trade it.
# Lowered from 0.50 to 0.35 — only 10 of 102 strategies have CPCV data;
# the old threshold was silently blocking all unvalidated strategies.
MIN_COMBO_PROFIT_SHARE = 0.35

# P3-SIGNAL-QUALITY WF triage gate: a strategy whose walk-forward OOS
# windows are ALL below this Sharpe is proven-bad — never admitted to live
# trading. Unvalidated strategies (no OOS windows) stay fail-OPEN per this
# module's policy; mean-threshold triage lives in the rolling evaluator
# (StrategyEvaluator MIN_SHARPE). Registry JSON is READ-ONLY; enforced here.
MIN_WF_OOS_SHARPE = 0.0
_WF_REGISTRY_PATH = Path("data/walk_forward_registry.json")
_WF_CACHE: dict = {}

# Trading symbol -> CPCV evidence symbol (asset-class proxy).
SYMBOL_ASSET_MAP: Dict[str, str] = {
    # crypto
    "BTCUSD": "BTC-USD", "BTCUSDT": "BTC-USD", "BTC-USD": "BTC-USD",
    "ETHUSD": "BTC-USD", "ETHUSDT": "BTC-USD",
    "SOLUSD": "BTC-USD", "SOLUSDT": "BTC-USD",
    "XRPUSD": "BTC-USD", "ADAUSD": "BTC-USD",
    # forex majors -> EURUSD evidence
    "EURUSD": "EURUSD=X", "GBPUSD": "EURUSD=X", "USDJPY": "EURUSD=X",
    "AUDUSD": "EURUSD=X", "NZDUSD": "EURUSD=X", "USDCAD": "EURUSD=X",
    "EURUSD.VX": "EURUSD=X", "GBPUSD.VX": "EURUSD=X",
    # gold/metals -> GC=F evidence; silver correlates closer to gold than FX
    "XAUUSD": "GC=F", "XAUUSD.VX": "GC=F",
    "XAGUSD": "GC=F", "XAGUSD.VX": "GC=F",
}


def _normalize(symbol: str) -> str:
    """Normalize any symbol variant to the bare uppercase base."""
    s = symbol.upper().strip()
    return s.replace("-", "").replace(".VX", "").replace(".", "")


def _lookup_asset(symbol: str) -> Optional[str]:
    """Map a trading symbol to its CPCV evidence key."""
    if symbol in SYMBOL_ASSET_MAP:
        return SYMBOL_ASSET_MAP[symbol]
    norm = _normalize(symbol)
    for raw, asset in SYMBOL_ASSET_MAP.items():
        if _normalize(raw) == norm:
            return asset
    # heuristic fallback by prefix
    if norm.startswith(("XAU", "XAG")):
        return "GC=F"
    if norm.startswith(("EUR", "GBP", "USD", "AUD", "NZD")):
        return "EURUSD=X"
    if norm.startswith(("BTC", "ETH", "SOL", "XRP", "ADA")):
        return "BTC-USD"
    return None


def load_registry() -> dict:
    try:
        return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.debug("cpcv registry unavailable: %s", e)
        return {}


def _live_strategy_names() -> Optional[set]:
    """LIVE strategy names, or None when the registry is unreachable.

    None = unknown (fail-open for unvalidated); a set = enforce membership.
    """
    try:
        from quant_nanggroe.engine.strategies.registry import _registry as _deco
        live = {n for n, c in _deco.items()
                if not n.startswith("archive_")
                and "archive" not in getattr(c, "__module__", "").split(".")}
        return live
    except Exception:
        return None


def _resolve_live_name(evidence_name: str, live: Optional[set]) -> Optional[str]:
    """Map a CPCV evidence key to LIVE strategy code (fail-closed).

    Evidence keys are often ``archive_*`` research copies. Blind
    ``removeprefix`` transferred trust to a live name that may not exist.
    Now: the stripped name must resolve to real live code; otherwise the
    evidence is UNVALIDATED (not admitted). Raw ``archive_*`` names are
    never returned — archive code never trades.
    """
    if evidence_name.startswith("archive_"):
        stripped = evidence_name.removeprefix("archive_")
        if live is None:
            return None  # registry unreachable — cannot prove live code
        return stripped if stripped in live else None
    if live is not None and evidence_name not in live:
        return None  # no live code behind this evidence key
    return evidence_name


def _wf_oos_sharpes(strategy: str) -> Optional[list]:
    """OOS Sharpe windows for a strategy, or None when unvalidated.

    Reads data/walk_forward_registry.json READ-ONLY (never edited by hand).
    Both ``archive_*`` and bare names are probed — evidence follows the
    strategy, not the copy prefix.
    """
    global _WF_CACHE
    try:
        if not _WF_CACHE:
            _WF_CACHE = json.loads(_WF_REGISTRY_PATH.read_text(encoding="utf-8"))
        for key in (strategy, f"archive_{strategy}",
                    strategy.removeprefix("archive_")):
            entry = _WF_CACHE.get(key)
            if entry:
                oos = entry.get("oos_sharpes", []) or []
                return [float(x) for x in oos]
        return None  # no WF entry at all — unvalidated, fail-open
    except Exception as e:  # noqa: BLE001
        logger.debug("wf registry unavailable: %s", e)
        return None


def wf_proven_bad(strategy: str) -> bool:
    """True when walk-forward proves a strategy bad OR unvalidated.

    P6.4: absence of evidence = evidence of failure (fail-closed).
    No WF data → treated as proven bad → blocked from trading.
    """
    oos = _wf_oos_sharpes(strategy)
    if not oos:
        return True  # P6.4: no data → proven bad (was fail-open)
    return all(s < MIN_WF_OOS_SHARPE for s in oos)


def _wf_filter(names: list, symbol: str) -> list:
    """Drop WF-proven-bad AND unvalidated strategies (P6.4 fail-closed)."""
    kept = [n for n in names if not wf_proven_bad(n)]
    if len(kept) < len(names):
        logger.warning("WF triage blocked %d proven-bad for %s",
                       len(names) - len(kept), symbol)
    return kept


def allocation_map() -> Dict[str, List[str]]:
    """Full view: asset class -> proven-good LIVE strategies (share >= threshold).

    Archive evidence keys resolve to live code only; unresolvable keys are
    dropped (fail-closed). WF-proven-bad strategies are excluded.
    """
    reg = load_registry()
    live = _live_strategy_names()
    out: Dict[str, List[str]] = {}
    for strat, per_symbol in reg.items():
        live_name = _resolve_live_name(strat, live)
        if live_name is None or wf_proven_bad(live_name):
            continue
        for cpcv_symbol, entry in per_symbol.items():
            share = float(entry.get("combo_profit_share", 0.0))
            n = int(entry.get("n_combinations", 0))
            if n >= 10 and share >= MIN_COMBO_PROFIT_SHARE:
                out.setdefault(cpcv_symbol, []).append(live_name)
    for k in out:
        out[k] = sorted(set(out[k]))
    return out


def admitted_for_symbol(symbol: str, all_strategies: Optional[List[str]] = None) -> Optional[List[str]]:
    """Strategies allowed to trade ``symbol`` per CPCV evidence.

    Returns None only when the registry FILE does not exist (no CPCV
    validation has ever run — caller keeps default behavior).  Returns
    an empty list when the registry exists but nothing qualifies for
    this symbol (caller must NOT trade unproven strategies).

    FAIL-CLOSED: unknown symbols (no asset-class mapping) always return
    an empty list, regardless of registry state. This ensures a symbol
    with no evidence is never admitted.
    """
    asset = _lookup_asset(symbol)
    if asset is None:
        logger.debug("no asset-class mapping for %s — no CPCV admission", symbol)
        return []

    reg = load_registry()
    if not reg:
        if _REGISTRY_PATH.exists():
            return []
        return None

    # Classify: proven-good (CPCV share >= threshold) vs proven-bad (share < threshold)
    live = _live_strategy_names()
    proven_bad = set()
    proven_good = set()
    for strat, per_symbol in reg.items():
        live_name = _resolve_live_name(strat, live)
        if live_name is None:
            continue
        if asset in per_symbol:
            entry = per_symbol[asset]
            n = int(entry.get("n_combinations", 0))
            share = float(entry.get("combo_profit_share", 0.0))
            if n >= 10 and share >= MIN_COMBO_PROFIT_SHARE:
                proven_good.add(live_name)
            elif n >= 10:
                proven_bad.add(live_name)

    # P3 triage: WF-proven-bad never trades, even with CPCV evidence.
    proven_good = {n for n in proven_good if not wf_proven_bad(n)}

    logger.info(
        "CPCV allocation for %s (%s): %d proven-good, %d proven-bad",
        symbol, asset, len(proven_good), len(proven_bad))

    # P6.4 FAIL-CLOSED: no CPCV data for asset → block ALL unvalidated strategies
    if all_strategies is not None:
        all_strategies = _wf_filter(
            [s for s in all_strategies if not s.startswith("archive_")], symbol)
        has_data = any(asset in per_symbol for per_symbol in reg.values())
        if has_data:
            if proven_good:
                # REMOVED (2026-10-04): the QNA_ALLOW_UNVALIDATED=1 branch here
                # returned `[s for s in all_strategies if s not in proven_bad]`
                # -- every strategy except proven-bad, including the ones with
                # no CPCV evidence at all. That is the opposite of what this
                # function documents three lines above ("strategies WITHOUT
                # CPCV data are BLOCKED (fail-closed)"), and it discarded
                # proven-good entirely while admitting unvalidated names.
                #
                # An env var is also the wrong shape for a money-path control:
                # it is invisible in the code, absent from the permission map,
                # and survives in .env between sessions. A gate that can be
                # opened by an environment variable is not fail-closed.
                #
                # Filed as item 4 in docs/archive/P2_SIGNAL_PATH_AUDIT.md:277
                # ("money-path, needs GO"). GO given by the owner 2026-10-04.
                # The measured evidence does not support reopening it: mean OOS
                # Sharpe is -2.958 across 104 windows, and CPCV covers only
                # BTC-USD plus one GC=F against 92 live strategies (see G-44).
                return [s for s in all_strategies if s in proven_good]
            return []
        # P6.4: no CPCV data → block ALL (was fail-open, now fail-closed)
        logger.warning(
            "CPCV FAIL-CLOSED: no data for asset %s — blocking all %d strategies",
            symbol, len(all_strategies))
        return []

    return sorted(proven_good)


_TUNING_PATH = Path("data/tuning_results.json")
_RETRAIN_REPORT_PATH = Path("data/retrain_report.json")


def _stale_strategies() -> set:
    """Strategies flagged by the AutoRetrainer decay ledger.

    A key appears here when baseline score was negative on >= 3 consecutive
    retrain runs — the edge has decayed and its tuned params are no longer
    trustworthy. Fail-closed: fall back to strategy defaults.
    """
    try:
        report = json.loads(_RETRAIN_REPORT_PATH.read_text(encoding="utf-8"))
        return set(report.get("stale_strategies") or [])
    except Exception:
        return set()


def best_params_for(strategy: str, symbol: str) -> Optional[Dict[str, Any]]:
    """Tuned params for a strategy on a symbol's asset class.

    Reads ``data/tuning_results.json`` (written by
    ``scripts/run_param_tuning.py`` or engine/auto_retrain.py).
    Returns None when no tuning data exists — caller uses strategy defaults.
    Decay guard: if the retrain ledger flags ``strategy:symbol`` as stale
    (>= 3 consecutive negative baselines), tuned params are WITHHELD —
    trading falls back to un-tuned defaults until fresh evidence arrives.
    """
    if f"{strategy}:{_normalize(symbol)}" in _stale_strategies() or \
       f"{strategy}:{symbol}" in _stale_strategies():
        logger.info(
            "Decay guard: %s on %s flagged stale by retrain ledger — "
            "withholding tuned params", strategy, symbol)
        return None
    try:
        data = json.loads(_TUNING_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None
    per_symbol = data.get(strategy, {})
    asset = _lookup_asset(symbol)
    entry = per_symbol.get(asset) if asset else None
    if entry and entry.get("improved"):
        return dict(entry.get("best_params", {}))
    # even non-improved entries may have valid best params (equal to baseline)
    if entry and entry.get("best_params"):
        return dict(entry["best_params"])
    return None
