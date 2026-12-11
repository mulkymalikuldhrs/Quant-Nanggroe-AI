"""Profile Mapper — Map trading profiles to risk parameters.

Trading profiles: scalp (M15), day (H1), swing (D1), position (W1).
Maps profile to SL/TP multipliers, risk per trade, max hold time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class TradingProfileConfig:
    """Risk configuration for a trading profile."""
    name: str
    timeframe: str
    sl_atr_multiplier: float
    tp_atr_multiplier: float
    risk_per_trade_pct: float
    max_hold_hours: int
    max_daily_trades: int
    min_confidence: float


# Default profile configurations
PROFILE_CONFIGS: Dict[str, TradingProfileConfig] = {
    "scalp": TradingProfileConfig(
        name="scalp",
        timeframe="M15",
        sl_atr_multiplier=1.0,
        tp_atr_multiplier=2.0,
        risk_per_trade_pct=0.003,  # 0.3%
        max_hold_hours=4,
        max_daily_trades=10,
        min_confidence=0.65,
    ),
    "day": TradingProfileConfig(
        name="day",
        timeframe="H1",
        sl_atr_multiplier=1.5,
        tp_atr_multiplier=3.0,
        risk_per_trade_pct=0.005,  # 0.5%
        max_hold_hours=24,
        max_daily_trades=5,
        min_confidence=0.60,
    ),
    "swing": TradingProfileConfig(
        name="swing",
        timeframe="D1",
        sl_atr_multiplier=2.0,
        tp_atr_multiplier=4.0,
        risk_per_trade_pct=0.008,  # 0.8%
        max_hold_hours=168,  # 1 week
        max_daily_trades=3,
        min_confidence=0.55,
    ),
    "position": TradingProfileConfig(
        name="position",
        timeframe="W1",
        sl_atr_multiplier=3.0,
        tp_atr_multiplier=6.0,
        risk_per_trade_pct=0.01,  # 1.0%
        max_hold_hours=720,  # 1 month
        max_daily_trades=1,
        min_confidence=0.50,
    ),
}


def get_profile_config(profile_name: str) -> Optional[TradingProfileConfig]:
    """Get profile configuration by name."""
    return PROFILE_CONFIGS.get(profile_name.lower())


def get_sl_tp_from_profile(
    profile_name: str,
    atr: float,
    entry_price: float,
    direction: str,
) -> tuple[Optional[float], Optional[float]]:
    """Calculate SL/TP from profile and ATR.

    Returns:
        (stop_loss, take_profit) or (None, None) if profile not found
    """
    config = get_profile_config(profile_name)
    if not config or atr <= 0:
        return None, None

    sl_dist = config.sl_atr_multiplier * atr
    tp_dist = config.tp_atr_multiplier * atr

    if direction == "long":
        stop_loss = entry_price - sl_dist
        take_profit = entry_price + tp_dist
    else:
        stop_loss = entry_price + sl_dist
        take_profit = entry_price - tp_dist

    return stop_loss, take_profit


def get_risk_per_trade(profile_name: str) -> float:
    """Get risk per trade percentage for profile."""
    config = get_profile_config(profile_name)
    return config.risk_per_trade_pct if config else 0.005


def get_max_hold_hours(profile_name: str) -> int:
    """Get max hold hours for profile."""
    config = get_profile_config(profile_name)
    return config.max_hold_hours if config else 24


def get_profile_for_timeframe(timeframe: str) -> str:
    """Map timeframe to profile name."""
    mapping = {
        "M1": "scalp",
        "M5": "scalp",
        "M15": "scalp",
        "M30": "day",
        "H1": "day",
        "H4": "day",
        "D1": "swing",
        "W1": "position",
    }
    return mapping.get(timeframe.upper(), "day")


def validate_profile_config(config: TradingProfileConfig) -> tuple[bool, str]:
    """Validate a profile configuration."""
    if config.sl_atr_multiplier <= 0:
        return False, "sl_atr_multiplier must be positive"
    if config.tp_atr_multiplier <= config.sl_atr_multiplier:
        return False, "tp_atr_multiplier must be > sl_atr_multiplier"
    if not (0 < config.risk_per_trade_pct <= 0.05):
        return False, "risk_per_trade_pct must be 0-5%"
    if config.max_hold_hours <= 0:
        return False, "max_hold_hours must be positive"
    return True, "OK"