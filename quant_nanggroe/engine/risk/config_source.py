"""Engine-side risk configuration loader for risk_config.

This module provides the engine-side equivalent of api/routes/risk_config.get_effective_config
without importing from the API layer. It is used by engine modules to avoid upward imports
that violate api → services → agents/engine → exchange → data direction.

The public API mirrors get_effective_config: takes symbol, strategy, regime and returns
the effective config dict with the same layering semantics (global → perSymbol → perStrategy →
perRegime).

All validation and layering logic is identical to api/routes/risk_config.py.
"""
import json
import logging
import math
from pathlib import Path
from typing import Any, Dict

from quant_nanggroe.config.settings import get_settings
from quant_nanggroe.engine.risk.constants import _CONSTITUTIONAL_CEILINGS

logger = logging.getLogger(__name__)

# Reuse the same defaults and validation logic as the API route
# NOTE: This module is NOT allowed to import api/routes/risk_config to avoid circular imports
# and upward import violations.

_DEFAULTS: Dict[str, Any] = {
    "version": 1,
    "maxDailyLoss": 0.01,
    "maxWeeklyLoss": 0.03,
    "maxDrawdown": 0.10,
    "maxDailyTrades": 5,
    "maxPositionSize": 0.10,
    "maxPositionSizePct": 0.10,
    "maxRiskPerTrade": 0.005,
    "maxCorrelatedPositions": 3,
    "minRiskReward": 1.5,
    "tradingBudgetPct": 0.05,
    "hardStopAtrMultiplier": 2.0,
    "maxAssetDailyLossPct": 0.05,
    "perSymbol": {},
    "perStrategy": {},
    "perRegime": {},
}

_LIMITS = {
    "maxRiskPerTrade": (0.001, 0.02),
    "maxPositionSize": (0.05, 0.50),
    "maxPositionSizePct": (0.05, 0.50),
    "maxDailyLoss": (0.005, 0.05),
    "maxDailyTrades": (1, 20),
    "maxWeeklyLoss": (0.01, 0.10),
    "maxDrawdown": (0.05, 0.30),
    "maxLeverage": (1.0, 10.0),
    "minCommitteeConfidence": (0.05, 0.65),
    "minRiskReward": (0.1, 10.0),
    "maxCorrelatedPositions": (1, 10),
    "maxTotalConcentration": (0.1, 1.0),
    "tradingBudgetPct": (0.001, 0.1),
    "hardStopAtrMultiplier": (1.0, 5.0),
    "maxAssetDailyLossPct": (0.001, 0.1),
}

_OVERRIDES = {"maxDailyLoss", "maxWeeklyLoss", "maxDrawdown", "maxDailyTrades",
              "maxPositionSizePct", "maxRiskPerTrade", "maxCorrelatedPositions",
              "maxTotalConcentration", "minRiskReward", "tradingBudgetPct",
              "hardStopAtrMultiplier", "maxAssetDailyLossPct"}

_KNOWN_TOP_KEYS = _DEFAULTS.keys() | {"perSymbol", "perStrategy", "perRegime", "version"}
_KNOWN_REGIMES = {"trending", "ranging", "volatile", "breakout", "mean_reversion"}


def _normalize_symbol(symbol: str) -> str:
    """Normalize symbol for case-insensitive matching."""
    return symbol.strip().upper()


def _coerce_override_value(key: str, raw: Any) -> float:
    """Coerce a raw override value to float, applying constitutional ceiling."""
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        raise ValueError(f"{key}={raw!r} is not a number")
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"{key}={raw!r} is not finite")
    if val < 0:
        raise ValueError(f"{key}={raw!r} is negative — a limit cannot be negative")
    ceiling = _CONSTITUTIONAL_CEILINGS.get(key)
    if ceiling is not None and val > ceiling:
        raise ValueError(
            f"{key}={raw!r} exceeds the constitutional ceiling {ceiling} — "
            f"this limit cannot be widened past the ceiling"
        )
    return val


def _load() -> Dict[str, Any]:
    """Load + validate + default-fill risk config. Fail-closed: corrupt file → defaults."""
    cfg_path = Path(__file__).resolve().parents[3] / "config" / "risk_config.json"
    if not cfg_path.exists():
        return dict(_DEFAULTS)
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        logger.warning("risk_config parse failed: %s — falling back to defaults", e)
        return dict(_DEFAULTS)
    if not isinstance(data, dict):
        logger.warning("risk_config root is not a dict — falling back to defaults")
        return dict(_DEFAULTS)

    out: Dict[str, Any] = {}
    for k, v in data.items():
        if k in _DEFAULTS:
            try:
                out[k] = _coerce_override_value(k, v)
            except ValueError as e:
                logger.warning("risk_config: %s", e)
        elif k in ("perSymbol", "perStrategy", "perRegime"):
            out[k] = v
        elif k == "version":
            out[k] = v
        else:
            logger.warning("risk_config: unknown top-level key %r — ignored", k)

    # Fill missing keys from defaults
    for k, v in _DEFAULTS.items():
        out.setdefault(k, v)

    # Validate every override value in nested dicts
    for section in ("perSymbol", "perStrategy", "perRegime"):
        section_data = out.get(section)
        if not isinstance(section_data, dict):
            continue
        for _sym, overrides in section_data.items():
            if not isinstance(overrides, dict):
                continue
            for rk, rv in overrides.items():
                if rk in _OVERRIDES:
                    try:
                        overrides[rk] = _coerce_override_value(rk, rv)
                    except ValueError as e:
                        logger.warning("risk_config: %s", e)

    return out


def load_effective_risk_config(symbol: str | None = None, strategy: str | None = None, regime: str | None = None) -> Dict[str, Any]:
    """Effective config for a specific symbol/strategy/regime (global + overrides).

    Matching is case-insensitive for perStrategy/perRegime keys (A-G10);
    perSymbol matching goes through _normalize_symbol (already case-insensitive).
    Layering (last wins): global → perSymbol → perStrategy → perRegime.
    """
    base = _load()
    out = {k: v for k, v in base.items() if k not in ("perSymbol", "perStrategy", "perRegime", "version")}
    if symbol:
        if isinstance(base.get("perSymbol"), dict):
            norm = _normalize_symbol(symbol)
            for k, overrides in base["perSymbol"].items():
                if _normalize_symbol(k) == norm and isinstance(overrides, dict):
                    for rk, rv in overrides.items():
                        if rk in _OVERRIDES:
                            out[rk] = float(rv)
    if strategy and isinstance(base.get("perStrategy"), dict):
        lowered = {str(k).lower(): v for k, v in base["perStrategy"].items()}
        hit = lowered.get(strategy.lower())
        if isinstance(hit, dict):
            for rk, rv in hit.items():
                if rk in _OVERRIDES:
                    out[rk] = float(rv)
    if regime and isinstance(base.get("perRegime"), dict):
        lowered = {str(k).lower(): v for k, v in base["perRegime"].items()}
        hit = lowered.get(regime.lower())
        if isinstance(hit, dict):
            for rk, rv in hit.items():
                if rk in _OVERRIDES:
                    out[rk] = float(rv)
    return out