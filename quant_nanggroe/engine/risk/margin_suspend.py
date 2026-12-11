"""Margin failure suspension for strategies.

Independent implementation of standard margin failure suspension pattern.
When a strategy receives a margin rejection, it is suspended for a configurable
cooldown period to prevent hammering the broker with orders that will fail.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from threading import RLock
from typing import Dict, Optional


@dataclass(frozen=True)
class MarginRejection:
    """Record of a margin rejection event for a strategy."""
    strategy_id: str
    timestamp: float
    cooldown_seconds: float

    @property
    def expiry_time(self) -> float:
        """Absolute timestamp when the suspension expires."""
        return self.timestamp + self.cooldown_seconds

    def is_expired(self, now: Optional[float] = None) -> bool:
        """Check if the cooldown period has expired."""
        if now is None:
            now = time.time()
        return now >= self.expiry_time

    def remaining_seconds(self, now: Optional[float] = None) -> float:
        """Seconds remaining in the suspension period."""
        if now is None:
            now = time.time()
        remaining = self.expiry_time - now
        return max(0.0, remaining)


class SuspensionRegistry:
    """Thread-safe registry tracking strategy suspensions due to margin failures."""

    def __init__(self) -> None:
        self._rejections: Dict[str, MarginRejection] = {}
        self._lock = RLock()

    def record_margin_rejection(
        self, strategy_id: str, cooldown_seconds: float = 300.0
    ) -> None:
        """Record a margin rejection for a strategy, initiating suspension.

        Args:
            strategy_id: Unique identifier for the strategy.
            cooldown_seconds: Duration of suspension in seconds (default 300s = 5 minutes).
        """
        if cooldown_seconds <= 0:
            raise ValueError("cooldown_seconds must be positive")
        rejection = MarginRejection(
            strategy_id=strategy_id,
            timestamp=time.time(),
            cooldown_seconds=cooldown_seconds,
        )
        with self._lock:
            self._rejections[strategy_id] = rejection

    def is_suspended(self, strategy_id: str) -> bool:
        """Check if a strategy is currently suspended due to margin failure.

        Args:
            strategy_id: Unique identifier for the strategy.

        Returns:
            True if the strategy is suspended, False otherwise.
        """
        with self._lock:
            rejection = self._rejections.get(strategy_id)
            if rejection is None:
                return False
            if rejection.is_expired():
                # Clean up expired rejection
                del self._rejections[strategy_id]
                return False
            return True

    def get_suspension_remaining(self, strategy_id: str) -> float:
        """Get seconds remaining in the suspension period.

        Args:
            strategy_id: Unique identifier for the strategy.

        Returns:
            Seconds remaining (0.0 if not suspended or expired).
        """
        with self._lock:
            rejection = self._rejections.get(strategy_id)
            if rejection is None:
                return 0.0
            if rejection.is_expired():
                del self._rejections[strategy_id]
                return 0.0
            return rejection.remaining_seconds()

    def clear_suspension(self, strategy_id: str) -> None:
        """Clear suspension for a strategy (for testing or manual override).

        Args:
            strategy_id: Unique identifier for the strategy.
        """
        with self._lock:
            self._rejections.pop(strategy_id, None)

    def get_all_suspended(self) -> Dict[str, float]:
        """Get all currently suspended strategies with their remaining seconds.

        Returns:
            Dictionary mapping strategy_id to remaining suspension seconds.
        """
        with self._lock:
            now = time.time()
            result = {}
            expired = []
            for strategy_id, rejection in self._rejections.items():
                if rejection.is_expired(now):
                    expired.append(strategy_id)
                else:
                    result[strategy_id] = rejection.remaining_seconds(now)
            for sid in expired:
                del self._rejections[sid]
            return result


# Global registry instance for convenience
_global_registry: Optional[SuspensionRegistry] = None
_registry_lock = RLock()


def get_suspension_registry() -> SuspensionRegistry:
    """Get or create the global suspension registry."""
    global _global_registry
    with _registry_lock:
        if _global_registry is None:
            _global_registry = SuspensionRegistry()
        return _global_registry


def check_strategy_admission(strategy_id: str) -> tuple[bool, str]:
    """Check if a strategy is allowed to trade (not suspended due to margin failure).

    Args:
        strategy_id: Unique identifier for the strategy.

    Returns:
        Tuple of (allowed: bool, reason: str).
        - (False, "strategy suspended due to margin failure, Xs remaining") if suspended
        - (True, "") if not suspended
    """
    registry = get_suspension_registry()
    if registry.is_suspended(strategy_id):
        remaining = registry.get_suspension_remaining(strategy_id)
        return False, f"strategy suspended due to margin failure, {remaining:.0f}s remaining"
    return True, ""


__all__ = [
    "MarginRejection",
    "SuspensionRegistry",
    "get_suspension_registry",
    "check_strategy_admission",
]