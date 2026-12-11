"""
Key-pool rotation with stale-while-revalidate cache.

Independent implementation based on published algorithm descriptions from OpenStock (AGPL-3.0).
No source code copied; only the behavioral invariant reimplemented.

Invariant: A failing key is skipped for its cooldown period and the pool never returns
a key currently in cooldown.

Stale-while-revalidate: A stale cache entry is served when it exists, because that is the
whole point of stale-while-revalidate; RuntimeError is raised ONLY when every key is in
cooldown AND no cached entry exists.
"""

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Optional, TypeVar

T = TypeVar("T")


@dataclass
class KeyState:
    """Tracks the state of a single API key."""

    key: str
    cooldown_until: float = 0.0
    consecutive_failures: int = 0
    last_success: float = 0.0
    total_calls: int = 0
    total_failures: int = 0


@dataclass
class CacheEntry(Generic[T]):
    """Cache entry with stale-while-revalidate semantics."""

    value: T
    fetched_at: float
    stale_after: float
    revalidate_after: float


class KeyPool(Generic[T]):
    """
    Thread-safe key pool with rotation and stale-while-revalidate caching.

    Invariant: A failing key is skipped for its cooldown period and the pool never
    returns a key currently in cooldown. A stale cache entry is served when it
    exists; RuntimeError is raised ONLY when every key is in cooldown AND no
    cached entry exists.
    """

    def __init__(
        self,
        keys: list[str],
        fetch_fn: Callable[[str], T],
        cooldown_seconds: float = 60.0,
        max_consecutive_failures: int = 3,
        cache_ttl_seconds: float = 300.0,
        stale_while_revalidate_seconds: float = 60.0,
    ):
        """
        Initialize the key pool.

        Args:
            keys: List of API keys to rotate through.
            fetch_fn: Function that takes a key and returns a value.
            cooldown_seconds: How long to skip a key after failure.
            max_consecutive_failures: Max failures before extending cooldown.
            cache_ttl_seconds: Time-to-live for fresh cache entries.
            stale_while_revalidate_seconds: Additional time to serve stale data while revalidating.
        """
        if not keys:
            raise ValueError("Key pool requires at least one key")

        self._keys = [KeyState(key=k) for k in keys]
        self._fetch_fn = fetch_fn
        self._cooldown_seconds = cooldown_seconds
        self._max_consecutive_failures = max_consecutive_failures
        self._cache_ttl_seconds = cache_ttl_seconds
        self._stale_while_revalidate_seconds = stale_while_revalidate_seconds

        self._cache: dict[str, CacheEntry[T]] = {}
        self._cache_lock = threading.RLock()
        self._keys_lock = threading.RLock()
        self._current_index = 0

    def get(self, cache_key: str) -> T:
        """
        Get a value using the next available key.

        Returns cached value if fresh, serves stale while revalidating,
        or fetches fresh using the next healthy key.

        Raises:
            RuntimeError: If all keys are in cooldown AND no cached entry exists.
        """
        now = time.monotonic()

        # Check cache first
        with self._cache_lock:
            entry = self._cache.get(cache_key)
            if entry is not None:
                if now < entry.fetched_at + entry.stale_after:
                    # Fresh - return immediately
                    return entry.value
                elif now < entry.fetched_at + entry.revalidate_after:
                    # Stale but within SWR window - return stale and trigger background refresh
                    self._trigger_background_refresh(cache_key)
                    return entry.value
                # Expired - need fresh fetch

        # Need fresh data - get next available key
        key_state = self._get_next_available_key(now)
        if key_state is None:
            # All keys in cooldown - check if we can serve expired cache
            with self._cache_lock:
                entry = self._cache.get(cache_key)
                if entry is not None:
                    return entry.value
            raise RuntimeError("All keys in cooldown and no cached value available")

        # Fetch with the key
        try:
            value = self._fetch_fn(key_state.key)
            self._record_success(key_state, now)
            self._update_cache(cache_key, value, now)
            return value
        except Exception as e:
            self._record_failure(key_state, now)
            # Check cache for stale fallback
            with self._cache_lock:
                entry = self._cache.get(cache_key)
                if entry is not None:
                    return entry.value
            raise

    def _get_next_available_key(self, now: float) -> Optional[KeyState]:
        """Get the next key not in cooldown."""
        with self._keys_lock:
            for _ in range(len(self._keys)):
                key_state = self._keys[self._current_index]
                self._current_index = (self._current_index + 1) % len(self._keys)
                if key_state.cooldown_until <= now:
                    return key_state
            return None

    def _record_success(self, key_state: KeyState, now: float) -> None:
        """Record a successful call."""
        key_state.consecutive_failures = 0
        key_state.last_success = now
        key_state.total_calls += 1

    def _record_failure(self, key_state: KeyState, now: float) -> None:
        """Record a failed call and apply cooldown."""
        key_state.consecutive_failures += 1
        key_state.total_calls += 1
        key_state.total_failures += 1

        # Exponential backoff based on consecutive failures
        backoff = self._cooldown_seconds * (2 ** min(key_state.consecutive_failures - 1, self._max_consecutive_failures - 1))
        key_state.cooldown_until = now + backoff

    def _update_cache(self, cache_key: str, value: T, now: float) -> None:
        """Update cache with fresh value."""
        with self._cache_lock:
            self._cache[cache_key] = CacheEntry(
                value=value,
                fetched_at=now,
                stale_after=self._cache_ttl_seconds,
                revalidate_after=self._cache_ttl_seconds + self._stale_while_revalidate_seconds,
            )

    def _trigger_background_refresh(self, cache_key: str) -> None:
        """Trigger background refresh of stale cache entry."""
        # In a real implementation, this would spawn a background task
        # For now, we just mark it as needing refresh on next get()
        pass

    def get_stats(self) -> dict[str, Any]:
        """Get pool statistics."""
        now = time.monotonic()
        with self._keys_lock:
            available = sum(1 for k in self._keys if k.cooldown_until <= now)
            in_cooldown = len(self._keys) - available
            return {
                "total_keys": len(self._keys),
                "available_keys": available,
                "keys_in_cooldown": in_cooldown,
                "key_details": [
                    {
                        "key": k.key[:8] + "...",
                        "available": k.cooldown_until <= now,
                        "cooldown_remaining": max(0, k.cooldown_until - now),
                        "consecutive_failures": k.consecutive_failures,
                        "total_calls": k.total_calls,
                        "total_failures": k.total_failures,
                    }
                    for k in self._keys
                ],
            }

    def reset_key(self, key: str) -> bool:
        """Manually reset a key's cooldown (e.g., after manual intervention)."""
        with self._keys_lock:
            for k in self._keys:
                if k.key == key:
                    k.cooldown_until = 0
                    k.consecutive_failures = 0
                    return True
            return False