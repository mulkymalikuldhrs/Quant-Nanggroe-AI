"""Risk constants with environment-driven configuration.

All tunable parameters read from QNA_RISK_* environment variables.
Each parameter has a documented [min, max] range. Out-of-range values are
clamped with a warning logged.

This file is the SINGLE SOURCE OF TRUTH for all risk constants.
All risk modules MUST import constants from here:
    from quant_nanggroe.engine.risk.constants import MAX_DAILY_LOSS

TIER 1 — FIXED POLICY CEILING (constitutional):
    The four loss/risk ceilings (MAX_RISK_PER_TRADE, MAX_DAILY_LOSS,
    MAX_WEEKLY_LOSS, MAX_DRAWDOWN_PCT). Their ceiling is the `le` bound on
    the matching Settings field, and it is applied to the runtime reload as
    well as to the setting object. An operator or a config file may TIGHTEN
    these; nothing but a `.env` change to the Settings field may LOOSEN them.

TIER 2 — OPERATOR-TUNABLE RUNTIME CONFIGURATION (live-editable, NOT
    constitutional). Exposure and throughput dials: MAX_POSITION_SIZE_PCT,
    MAX_LEVERAGE, MAX_DAILY_TRADES. They use _get_env_float/_get_env_int with
    their own [min, max] ranges.

TIER 3 — MODULE CONSTANTS, not live-editable at all (quality gates,
    per-asset budgets, sector and concentration caps below this block).
"""

import logging
import math
import os
from typing import Final

logger = logging.getLogger(__name__)

# Settings-backed constitutional limits (env-configurable, agent-proof)
from quant_nanggroe.config.settings import Settings, get_settings

_settings = get_settings()

# ─── Constitutional Risk Limits ─────────────────────────────────────────────
# NOTE: the tier/scaling factor is deliberately NOT applied here — demo trades
# already benefit from play money and relaxed strategy rules, but the TIER 1
# hard limits must remain absolute. Tier meanings are in the module docstring.


def _settings_upper_bound(field_name: str, fallback: float) -> float:
    """Read the `le` ceiling off a Settings field, as a fraction.

    Reading it from the field instead of restating it is the point: a
    duplicated number is a second source of truth that silently drifts from
    the one `CANONICAL.md` §3 cites. Fail-closed — if the bound cannot be
    read, fall back to the field's CURRENT value, which still permits
    tightening and can never widen a limit past what the owner approved.
    """
    ceiling: float | None = None
    try:
        meta = getattr(Settings, "model_fields", {}).get(field_name)
        for constraint in getattr(meta, "metadata", ()) or ():
            value = getattr(constraint, "le", None)
            if value is not None:
                ceiling = float(value) / 100.0
                break
    except Exception:  # noqa: BLE001 — an unreadable bound must not open a hole
        ceiling = None
    return fallback if ceiling is None else ceiling


_CONSTITUTIONAL_CEILINGS: dict[str, float] = {
    "maxRiskPerTrade": _settings_upper_bound(
        "risk_max_per_trade", _settings.risk_max_per_trade / 100),
    "maxDailyLoss": _settings_upper_bound(
        "risk_max_daily_loss", _settings.risk_max_daily_loss / 100),
    "maxWeeklyLoss": _settings_upper_bound(
        "risk_max_weekly_loss", _settings.risk_max_weekly_loss / 100),
    "maxDrawdown": _settings_upper_bound(
        "risk_max_drawdown", _settings.risk_max_drawdown / 100),
}


# Map config camelCase key -> Settings snake_case field (for _settings_upper_bound internal use)
_CONFIG_TO_SETTINGS_KEY: dict[str, str] = {
    "maxRiskPerTrade": "risk_max_per_trade",
    "maxDailyLoss": "risk_max_daily_loss",
    "maxWeeklyLoss": "risk_max_weekly_loss",
    "maxDrawdown": "risk_max_drawdown",
}



# ─── Env-driven risk parameters (E1) ──────────────────────────────────────

def _get_env_float(name: str, default: float, min_val: float, max_val: float) -> float:
    """Read float from environment with min/max clamping and warning."""
    env_val = os.environ.get(name)
    if env_val is None:
        return default
    try:
        val = float(env_val)
    except ValueError:
        logger.warning(f"{name}={env_val!r} is not a valid float, using default {default}")
        return default

    if val < min_val or val > max_val:
        clamped = max(min_val, min(max_val, val))
        logger.warning(
            f"{name}={val} outside allowed range [{min_val}, {max_val}], "
            f"clamped to {clamped}"
        )
        return clamped
    return val


def _get_env_int(name: str, default: int, min_val: int, max_val: int) -> int:
    """Read int from environment with min/max clamping and warning."""
    env_val = os.environ.get(name)
    if env_val is None:
        return default
    try:
        val = int(env_val)
    except ValueError:
        logger.warning(f"{name}={env_val!r} is not a valid int, using default {default}")
        return default

    if val < min_val or val > max_val:
        clamped = max(min_val, min(max_val, val))
        logger.warning(
            f"{name}={val} outside allowed range [{min_val}, {max_val}], "
            f"clamped to {clamped}"
        )
        return clamped
    return val


def _get_env_float_tier1(name: str, settings_field: str, min_val: float) -> float:
    """Read TIER-1 float from environment with ceiling from Settings `le` bound.

    The ceiling is the constitutional limit. Env var may only TIGHTEN.
    """
    # Map settings_field (snake_case) to config key (camelCase) for ceiling lookup
    settings_to_config = {
        "risk_max_per_trade": "maxRiskPerTrade",
        "risk_max_daily_loss": "maxDailyLoss",
        "risk_max_weekly_loss": "maxWeeklyLoss",
        "risk_max_drawdown": "maxDrawdown",
    }
    config_key = settings_to_config.get(settings_field)
    ceiling = _CONSTITUTIONAL_CEILINGS.get(config_key) if config_key else None
    default = _settings.__dict__.get(settings_field, 0) / 100.0 if hasattr(_settings, settings_field) else ceiling
    if default is None or default <= 0:
        default = ceiling if ceiling else min_val

    env_val = os.environ.get(name)
    if env_val is None:
        return default
    try:
        val = float(env_val)
    except ValueError:
        logger.warning(f"{name}={env_val!r} is not a valid float, using default {default}")
        return default

    # TIER-1: clamp to ceiling (cannot widen), warn if tightened
    if ceiling is not None and val > ceiling:
        logger.warning(
            f"{name}={val} exceeds constitutional ceiling {ceiling}; "
            f"clamped to {ceiling} (TIER-1 limits may only be tightened, never widened)"
        )
        return ceiling
    if val < min_val:
        logger.warning(
            f"{name}={val} below minimum {min_val}, clamped to {min_val}"
        )
        return min_val
    return val


# TIER-1: Constitutional limits (ceiling from Settings `le` bound)
# Maximum capital risked per single trade as fraction of equity [0.001, ceiling]
MAX_PER_TRADE: float = _get_env_float_tier1(
    "QNA_RISK_MAX_PER_TRADE", "risk_max_per_trade", 0.001
)

# Maximum daily loss as fraction of equity [0.005, ceiling]
MAX_DAILY_LOSS: float = _get_env_float_tier1(
    "QNA_RISK_MAX_DAILY_LOSS", "risk_max_daily_loss", 0.005
)

# Maximum weekly loss as fraction of equity [0.01, ceiling]
MAX_WEEKLY_LOSS: float = _get_env_float_tier1(
    "QNA_RISK_MAX_WEEKLY_LOSS", "risk_max_weekly_loss", 0.01
)

# Maximum drawdown as fraction of equity [0.05, ceiling]
MAX_DRAWDOWN: float = _get_env_float_tier1(
    "QNA_RISK_MAX_DRAWDOWN", "risk_max_drawdown", 0.05
)

# TIER-2: Operator-tunable runtime configuration
# Maximum position size as fraction of equity [0.01, 1.0]
MAX_POSITION_SIZE_PCT: float = _get_env_float(
    "QNA_RISK_MAX_POSITION_SIZE_PCT", 0.10, 0.01, 1.0
)

# Maximum leverage allowed [1, 20]
MAX_LEVERAGE: float = _get_env_float(
    "QNA_RISK_MAX_LEVERAGE", 3.0, 1.0, 20.0
)

# Maximum number of trades per day [1, 1000]
MAX_DAILY_TRADES: int = _get_env_int(
    "QNA_RISK_MAX_DAILY_TRADES", 5, 1, 1000
)


# ─── Live reload from config/risk_config.json (UI editable, entire QNA follows) ──
def _parse_limit(raw: object, name: str) -> float:
    """Parse a config value into a usable limit, or raise.

    A limit that cannot be compared against a real loss is worse than no
    limit: `float("nan")` is truthy, so it survives `or 0.0` and any check
    of the form `loss >= abs(limit)` is silently False forever — the daily
    kill switch would then never fire while the operator believed it armed.
    So this refuses rather than falls back: raising lets the caller abandon
    the WHOLE file, which is what keeps a limit set coherent.

    A TIER 1 limit is additionally capped at its fixed-policy ceiling. This is
    the bound that `settings.py`'s `le` states but never enforced on the file:
    without it, a hand-edited `risk_config.json` could move a constitutional
    limit past the value the owner approved, which is the G-15 defect.
    """
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError(f"{name}={raw!r} is not a number") from None
    if not math.isfinite(value):
        raise ValueError(f"{name}={raw!r} is not finite (NaN or infinity)")
    if value < 0:
        raise ValueError(f"{name}={raw!r} is negative; a limit cannot be < 0")
    # Constitutional ceiling: TIER 1 keys are capped here. A TIER 1 key that
    # resolves to no ceiling is a reject (fail closed) -- otherwise a rename
    # would silently unhook the clamp, which is the G-15 defect. TIER 2 keys
    # (position size, leverage, trade count) have no constitutional ceiling by
    # design and fall through to their schema bounds.
    ceiling = _CONSTITUTIONAL_CEILINGS.get(name)
    if ceiling is None and name in _CONFIG_TO_SETTINGS_KEY:
        raise ValueError(
            f"{name} is a constitutional limit with no ceiling; "
            f"cannot apply without one. Ceilings: {list(_CONSTITUTIONAL_CEILINGS)}"
        )
    if ceiling is not None and value > ceiling:
        raise ValueError(
            f"{name}={raw!r} exceeds its fixed policy ceiling {ceiling}; "
            f"a constitutional limit may be tightened at runtime, never widened. "
            f"Widen it in the Settings field, which is the owner's decision."
        )
    return value


def _reload_from_risk_config() -> None:
    try:
        import json
        from pathlib import Path
        p = Path(__file__).resolve().parents[2].parent / "config" / "risk_config.json"
        # also try worktree config
        alt = Path(__file__).resolve().parents[3] / "config" / "risk_config.json"
        for cand in (Path("config/risk_config.json"), p, alt):
            if not cand.exists():
                continue
            data = json.loads(cand.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("risk_config.json must contain an object")
            # Validate EVERY key before committing ANY of them. Applying
            # them one at a time let a malformed later key leave earlier keys
            # already committed — a torn limit set, where a sane per-trade
            # risk and a 999x leverage coexist. All-or-nothing: one bad key
            # means none are applied, so the book keeps a limit set that was
            # valid as a whole.
            staged: dict[str, float] = {}
            for key in _KEY_MAP:
                if key in data:
                    staged[_KEY_MAP[key]] = _parse_limit(data[key], key)
            for name, value in staged.items():
                globals()[name] = (
                    int(value) if name == "MAX_DAILY_TRADES" else value
                )
            # A3+A4: re-derive kill-switch thresholds from live max-daily/weekly/drawdown
            # with a fixed 80% early-warning buffer (Final was removed; see below).
            globals()["KILL_SWITCH_DAILY_PNL"] = -0.8 * float(globals()["MAX_DAILY_LOSS"])
            globals()["KILL_SWITCH_WEEKLY_PNL"] = -0.8 * float(globals()["MAX_WEEKLY_LOSS"])
            globals()["KILL_SWITCH_DRAWDOWN_PCT"] = 0.8 * float(globals()["MAX_DRAWDOWN"])
            break
    except Exception as exc:  # noqa: BLE001 — a bad config must be loud, not silent
        logger.error(
            "risk_config reload REJECTED (%s) — the whole file was ignored and "
            "the previous limits remain in force. If limits were just changed "
            "in the UI, they are NOT being applied.",
            exc,
        )


# config key -> module global. MAX_DAILY_TRADES is an int; the rest are floats.
_KEY_MAP = {
    "maxRiskPerTrade": "MAX_PER_TRADE",
    "maxPositionSize": "MAX_POSITION_SIZE_PCT",
    "maxLeverage": "MAX_LEVERAGE",
    "maxDailyLoss": "MAX_DAILY_LOSS",
    "maxDailyTrades": "MAX_DAILY_TRADES",
    "maxWeeklyLoss": "MAX_WEEKLY_LOSS",
    "maxDrawdown": "MAX_DRAWDOWN",
}

_reload_from_risk_config()
# expose reload for RiskManager hot-reload
def reload_risk_constants() -> None:
    _reload_from_risk_config()

# Quality Gates
MIN_RISK_REWARD: Final[float] = 2.0             # Minimum 1:2 R:R ratio
CONFIDENCE_THRESHOLD: Final[float] = 0.65        # Below this, trigger council debate
MAX_CORRELATED_POSITIONS: Final[int] = 3         # Max correlated positions

# ─── Per-Asset Risk Budgets (P1-26)
MAX_ASSET_DAILY_LOSS_PCT: Final[float] = 0.01   # 1% max daily loss per asset
HARD_STOP_ATR_MULTIPLIER: Final[float] = 3.0    # Hard stop is 3x ATR from entry (wider than trailing 2.5x)

# ─── Concentration Limits (P1-32)
MAX_TOTAL_CONCENTRATION: Final[float] = 0.80    # Max 80% of portfolio in positions total

# ─── Cost-Aware Budget (P1-32)
TRADING_BUDGET_PCT: Final[float] = 0.001        # 0.1% of initial capital allocated for fees/slippage

# ─── Sector Exposure Limits ────────────────────────────────────────────────
MAX_SECTOR_EXPOSURE_PCT: Final[float] = 0.30    # Max 30% of portfolio in any single sector (constitutional default)

SECTOR_MAP: dict[str, str] = {
    "EURUSD": "fx", "GBPUSD": "fx", "USDJPY": "fx", "AUDUSD": "fx", "USDCAD": "fx",
    "NZDUSD": "fx", "USDCHF": "fx", "EURGBP": "fx", "EURJPY": "fx", "GBPJPY": "fx",
    "XAUUSD": "metals", "XAGUSD": "metals",
    "US30": "indices", "US100": "indices", "SPX500": "indices", "GER40": "indices",
    "BTCUSD": "crypto", "ETHUSD": "crypto",
    "USOIL": "energy", "UKOIL": "energy", "NGAS": "energy",
}
SECTOR_DEFAULT: str = "other"

# ─── MT5 Symbol Mapping ──────────────────────────────────────────
# MT5 uses different symbol names than our internal format.
# This map ensures correct price lookups, SL/TP placement, and PnL calculation.
# Keys are internal symbols, values are MT5 terminal symbol names.
MT5_SYMBOL_MAP: dict[str, str] = {
    "EURUSD": "EURUSD", "GBPUSD": "GBPUSD", "USDJPY": "USDJPY",
    "AUDUSD": "AUDUSD", "USDCAD": "USDCAD", "NZDUSD": "NZDUSD",
    "USDCHF": "USDCHF", "EURGBP": "EURGBP", "EURJPY": "EURJPY",
    "GBPJPY": "GBPJPY", "XAUUSD": "XAUUSD", "XAGUSD": "XAGUSD",
    "US30": "US30", "US100": "US100", "SPX500": "SPX500", "GER40": "GER40",
    "BTCUSD": "BTCUSD", "ETHUSD": "ETHUSD",
    "USOIL": "USOIL", "UKOIL": "UKOIL", "NGAS": "NGAS",
}
MT5_SYMBOL_DEFAULT: str = ""

# ─── Kill Switch Thresholds (early warning BEFORE hard limits) ──────────────
# Kill switch triggers BEFORE the constitutional hard limits are hit,
# providing an early warning buffer. This prevents the system from
# riding losses all the way to the hard limit.
#
# Logic: If MAX_DAILY_LOSS = 2%, then KILL_SWITCH triggers at 1.6% loss,
# giving the system a 0.4% buffer before hitting the absolute constitutional limit.
#
# A3+A4 (v8.0.23): these are derived from the live-editable MAX_DAILY_LOSS /
# MAX_WEEKLY_LOSS / MAX_DRAWDOWN at module load and via
# `reload_risk_constants()`. The fixed 80% buffer remains a constitutional floor
# — only the underlying max changes.
KILL_SWITCH_DAILY_PNL: float = -0.8 * MAX_DAILY_LOSS
KILL_SWITCH_WEEKLY_PNL: float = -0.8 * MAX_WEEKLY_LOSS
KILL_SWITCH_DRAWDOWN_PCT: float = 0.8 * MAX_DRAWDOWN

# ─── Live Engine Constants ──────────────────────────────────
# These are the single source of truth for live_engine.py.
# Import from here instead of hardcoding values inline.

ASSET_ALLOCATIONS: Final[dict[str, float]] = {
    "EURUSD": 0.15, "GBPUSD": 0.15, "USDJPY": 0.10,
    "AUDUSD": 0.10, "USDCAD": 0.10, "NZDUSD": 0.05,
    "USDCHF": 0.05, "EURGBP": 0.05, "EURJPY": 0.05,
    "GBPJPY": 0.05, "XAUUSD": 0.05, "XAGUSD": 0.03,
    "US30": 0.02, "US100": 0.02, "SPX500": 0.02,
    "GER40": 0.01, "BTCUSD": 0.01, "ETHUSD": 0.01,
    "USOIL": 0.01, "UKOIL": 0.01, "NGAS": 0.01,
}

TP_TARGETS: Final[dict[str, float]] = {
    "EURUSD": 0.008, "GBPUSD": 0.010, "USDJPY": 0.008,
    "AUDUSD": 0.008, "USDCAD": 0.008, "NZDUSD": 0.008,
    "USDCHF": 0.008, "EURGBP": 0.008, "EURJPY": 0.010,
    "GBPJPY": 0.012, "XAUUSD": 0.015, "XAGUSD": 0.020,
    "US30": 0.010, "US100": 0.010, "SPX500": 0.008,
    "GER40": 0.010, "BTCUSD": 0.030, "ETHUSD": 0.030,
    "USOIL": 0.020, "UKOIL": 0.020, "NGAS": 0.025,
}

TRAILING_STOP_PCT: Final[float] = 0.03
REBALANCE_THRESHOLD: Final[float] = 0.05
MAX_POSITIONS_TOTAL: Final[int] = 3
HEARTBEAT_INTERVAL: Final[int] = 10
CLEANUP_INTERVAL: Final[int] = 10
REPORT_INTERVAL: Final[int] = 5
DCC_UPDATE_INTERVAL: Final[int] = 10
STARTING_CAPITAL: Final[float] = 10000.0


# ─── Backward Compatibility Aliases ────────────────────────────────────────
# These maintain compatibility with any existing code using the old names
RISK_PER_TRADE = MAX_PER_TRADE
MAX_DAILY_LOSS_PCT = MAX_DAILY_LOSS
MAX_WEEKLY_LOSS_PCT = MAX_WEEKLY_LOSS
MAX_DRAWDOWN_PCT = MAX_DRAWDOWN
MAX_POSITION_SIZE = MAX_POSITION_SIZE_PCT
MAX_LEVERAGE_ALLOWED = MAX_LEVERAGE
DAILY_TRADE_LIMIT = MAX_DAILY_TRADES

# Aliases used by checks.py and other existing modules
MAX_RISK_PER_TRADE = MAX_PER_TRADE


# ─── Convenience: All constants as a dict ──────────────────────────────────
def get_all_constants() -> dict:
    """Return all risk constants as a dictionary."""
    return {
        "MAX_PER_TRADE": MAX_PER_TRADE,
        "MAX_POSITION_SIZE_PCT": MAX_POSITION_SIZE_PCT,
        "MAX_LEVERAGE": MAX_LEVERAGE,
        "MAX_DAILY_LOSS": MAX_DAILY_LOSS,
        "MAX_WEEKLY_LOSS": MAX_WEEKLY_LOSS,
        "MAX_DRAWDOWN": MAX_DRAWDOWN,
        "MAX_DAILY_TRADES": MAX_DAILY_TRADES,
        # Backward compatibility
        "RISK_PER_TRADE": RISK_PER_TRADE,
        "MAX_DAILY_LOSS_PCT": MAX_DAILY_LOSS_PCT,
        "MAX_WEEKLY_LOSS_PCT": MAX_WEEKLY_LOSS_PCT,
        "MAX_DRAWDOWN_PCT": MAX_DRAWDOWN_PCT,
        "MAX_POSITION_SIZE": MAX_POSITION_SIZE,
        "MAX_LEVERAGE_ALLOWED": MAX_LEVERAGE_ALLOWED,
        "DAILY_TRADE_LIMIT": DAILY_TRADE_LIMIT,
        "MAX_RISK_PER_TRADE": MAX_RISK_PER_TRADE,
    }


# ─── Parameter metadata for validation/UI ──────────────────────────────────
# TIER-1: ceiling comes from Settings `le` bound, min is hard floor
# TIER-2/3: min/max from _get_env_float/_get_env_int
PARAM_SPECS = {
    "MAX_PER_TRADE": {"env": "QNA_RISK_MAX_PER_TRADE", "type": "float", "tier": 1, "min": 0.001, "ceiling_field": "risk_max_per_trade"},
    "MAX_POSITION_SIZE_PCT": {"env": "QNA_RISK_MAX_POSITION_SIZE_PCT", "type": "float", "tier": 2, "min": 0.01, "max": 1.0, "default": 0.10},
    "MAX_LEVERAGE": {"env": "QNA_RISK_MAX_LEVERAGE", "type": "float", "tier": 2, "min": 1.0, "max": 20.0, "default": 3.0},
    "MAX_DAILY_LOSS": {"env": "QNA_RISK_MAX_DAILY_LOSS", "type": "float", "tier": 1, "min": 0.005, "ceiling_field": "risk_max_daily_loss"},
    "MAX_WEEKLY_LOSS": {"env": "QNA_RISK_MAX_WEEKLY_LOSS", "type": "float", "tier": 1, "min": 0.01, "ceiling_field": "risk_max_weekly_loss"},
    "MAX_DRAWDOWN": {"env": "QNA_RISK_MAX_DRAWDOWN", "type": "float", "tier": 1, "min": 0.05, "ceiling_field": "risk_max_drawdown"},
    "MAX_DAILY_TRADES": {"env": "QNA_RISK_MAX_DAILY_TRADES", "type": "int", "tier": 2, "min": 1, "max": 1000, "default": 5},
}


def validate_constants() -> list[str]:
    """Validate all constants are within their allowed ranges.
    
    Returns:
        List of warning messages (empty if all valid).
    """
    warnings = []
    for name, spec in PARAM_SPECS.items():
        val = globals()[name]
        if spec["type"] == "float":
            if val < spec["min"]:
                warnings.append(f"{name}={val} below minimum {spec['min']}")
            # TIER-1: ceiling from Settings
            if spec.get("tier") == 1 and "ceiling_field" in spec:
                ceiling = _CONSTITUTIONAL_CEILINGS.get(spec["ceiling_field"])
                if ceiling is not None and val > ceiling:
                    warnings.append(f"{name}={val} exceeds constitutional ceiling {ceiling}")
            # TIER-2/3: max from spec
            if spec.get("tier") in (2, 3) and "max" in spec:
                if val > spec["max"]:
                    warnings.append(f"{name}={val} exceeds maximum {spec['max']}")
        else:
            if val < spec["min"]:
                warnings.append(f"{name}={val} below minimum {spec['min']}")
            if "max" in spec and val > spec["max"]:
                warnings.append(f"{name}={val} exceeds maximum {spec['max']}")
    return warnings
