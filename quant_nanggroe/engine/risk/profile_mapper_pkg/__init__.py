"""ProfileMapper for Hermes trading profile management.

Maps trading profiles to risk parameters essential for Hermes autonomy.
Core trading profile configuration.
"""
from __future__ import annotations

from .. import profile_mapper
from ..profile_mapper import (
    get_max_hold_hours,
    get_profile_config,
    get_profile_for_timeframe,
    get_risk_per_trade,
    get_sl_tp_from_profile,
    validate_profile_config,
)

__all__ = [
    "get_profile_config",
    "get_sl_tp_from_profile",
    "get_risk_per_trade",
    "get_max_hold_hours",
    "get_profile_for_timeframe",
    "validate_profile_config",
]
