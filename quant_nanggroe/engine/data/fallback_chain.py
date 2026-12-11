"""Data fallback chain with circuit breaker support.

Tries providers in priority order. Skips providers whose circuit
breaker is open. Tracks per-provider success/failure stats.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Dict, List, Optional

from quant_nanggroe.engine.data.provider_interface import (
    DataCategory,
    DataRequest,
    DataResponse,
    QNAProviderBase,
)


class _ProviderState:
    """Per-provider breaker state (open flag, backoff deadline, timeouts)."""
    __slots__ = ("failures", "consecutive_timeouts", "blacklisted",
                 "is_open", "open_until")

    def __init__(self) -> None:
        self.failures = 0
        self.consecutive_timeouts = 0
        self.blacklisted = False
        self.is_open = False
        self.open_until: Optional[float] = None


class CircuitBreaker:
    """Per-provider circuit breaker with auto-reset and timeout blacklist.

    Backward compatible: ``can_try / record_failure / record_success /
    status`` keep their historical semantics; the new kwargs only add
    exponential backoff, timeout blacklisting, and introspection.
    """

    def __init__(self, max_failures: int = 3, reset_seconds: int = 30,
                 backoff_factor: float = 2.0,
                 max_consecutive_timeouts: int = 3) -> None:
        self._max_failures = max_failures
        self._reset_seconds = reset_seconds
        self._backoff_factor = backoff_factor
        self._max_consecutive_timeouts = max_consecutive_timeouts
        self._states: Dict[str, _ProviderState] = defaultdict(_ProviderState)
        self._lock = threading.Lock()

    def _get_state(self, provider_name: str) -> _ProviderState:
        return self._states[provider_name]

    def _recheck_locked(self, provider_name: str) -> _ProviderState:
        st = self._states[provider_name]
        if st.is_open and st.open_until is not None and time.time() >= st.open_until:
            st.is_open = False  # half-open: allow one probe, success closes
        return st

    def can_try(self, provider_name: str) -> bool:
        with self._lock:
            st = self._recheck_locked(provider_name)
            if st.blacklisted:
                return False
            return not st.is_open

    def record_failure(self, provider_name: str, is_timeout: bool = False) -> None:
        with self._lock:
            st = self._states[provider_name]
            st.failures += 1
            if is_timeout:
                st.consecutive_timeouts += 1
                if st.consecutive_timeouts >= self._max_consecutive_timeouts:
                    st.blacklisted = True
            if st.failures >= self._max_failures and not st.is_open:
                st.is_open = True
                overshoot = st.failures - self._max_failures
                st.open_until = time.time() + self._reset_seconds * (self._backoff_factor ** overshoot)

    def record_success(self, provider_name: str) -> None:
        with self._lock:
            st = self._states[provider_name]
            st.failures = 0
            st.consecutive_timeouts = 0
            st.is_open = False
            st.open_until = None

    def reset_provider(self, provider_name: str) -> None:
        with self._lock:
            self._states[provider_name] = _ProviderState()

    def is_available(self, provider_name: str) -> bool:
        return self.can_try(provider_name)

    def get_blacklist(self) -> List[str]:
        with self._lock:
            return [name for name, st in self._states.items() if st.blacklisted]

    def status(self, provider_name: str) -> Dict:
        with self._lock:
            st = self._recheck_locked(provider_name)
        return {
            "state": "open" if st.is_open else "closed",
            "failures": st.failures,
            "is_open": st.is_open,
            "open_until": st.open_until,
            "blacklisted": st.blacklisted,
        }


class DataFallbackChain:
    """Try providers in order. Fall through on failure. Skip open circuits."""

    def __init__(self, providers: List[QNAProviderBase]) -> None:
        self.providers = providers
        self.circuit_breaker = CircuitBreaker()
        self._stats: Dict[str, Dict] = defaultdict(
            lambda: {"success": 0, "failure": 0, "skip": 0}
        )
        self._lock = threading.Lock()

    def fetch(self, request: DataRequest) -> DataResponse:
        for provider in self.providers:
            if not self.circuit_breaker.can_try(provider.name):
                with self._lock:
                    self._stats[provider.name]["skip"] += 1
                continue
            try:
                resp = provider.fetch(request)
                self.circuit_breaker.record_success(provider.name)
                with self._lock:
                    self._stats[provider.name]["success"] += 1
                resp.provider = provider.name
                return resp
            except Exception:
                self.circuit_breaker.record_failure(provider.name)
                with self._lock:
                    self._stats[provider.name]["failure"] += 1

        raise RuntimeError("All providers failed")

    def get_stats(self) -> Dict[str, Dict]:
        return dict(self._stats)

    def _record_success(self, provider_name: str) -> None:
        self.circuit_breaker.record_success(provider_name)
        with self._lock:
            self._stats[provider_name]["success"] += 1

    def _record_failure(self, provider_name: str) -> None:
        self.circuit_breaker.record_failure(provider_name)
        with self._lock:
            self._stats[provider_name]["failure"] += 1

    def _health(self, provider_name: str) -> float:
        with self._lock:
            s = dict(self._stats.get(provider_name, {"success": 0, "failure": 0}))
        total = s["success"] + s["failure"]
        if total <= 0:
            return 0.0
        return s["success"] / total

    def get_health_scores(self) -> Dict[str, float]:
        """Success rate per provider (untried scores 0.0)."""
        return {p.name: self._health(p.name) for p in self.providers}

    def get_circuit_status(self) -> Dict[str, Dict]:
        """Breaker status per provider."""
        return {p.name: self.circuit_breaker.status(p.name) for p in self.providers}

    def _rank_providers(self) -> List[QNAProviderBase]:
        """Providers ordered by health (best first, stable for ties)."""
        return sorted(self.providers, key=lambda p: self._health(p.name), reverse=True)


_registry_instance = None


def create_default_chain(
    registry=None,
    category: Optional[DataCategory] = None,
) -> DataFallbackChain:
    if registry is None:
        from quant_nanggroe.engine.data.provider_registry import ProviderRegistry
        global _registry_instance
        if _registry_instance is None:
            _registry_instance = ProviderRegistry()
        registry = _registry_instance

    providers = registry.get_by_category(category) if category is not None else []
    if not providers:
        providers = list(registry._providers.values())

    return DataFallbackChain(providers)
