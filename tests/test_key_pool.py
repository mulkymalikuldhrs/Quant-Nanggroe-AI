"""
Tests for key-pool rotation with stale-while-revalidate cache.

Invariant: A failing key is skipped for its cooldown and the pool never returns
a key currently in cooldown.
"""

import time

import pytest

from quant_nanggroe.hedge_fund.tools.key_pool import KeyPool, KeyState


def test_key_pool_initialization():
    """Test key pool initializes with provided keys."""
    pool = KeyPool(keys=["key1", "key2", "key3"], fetch_fn=lambda k: f"value-{k}")
    stats = pool.get_stats()
    assert stats["total_keys"] == 3
    assert stats["available_keys"] == 3
    assert stats["keys_in_cooldown"] == 0


def test_key_pool_requires_at_least_one_key():
    """Test key pool raises on empty key list."""
    with pytest.raises(ValueError, match="at least one key"):
        KeyPool(keys=[], fetch_fn=lambda k: k)


def test_key_pool_rotates_through_keys():
    """Test pool rotates through available keys."""
    call_order = []
    pool = KeyPool(
        keys=["key1", "key2", "key3"],
        fetch_fn=lambda k: call_order.append(k) or f"value-{k}",
        cache_ttl_seconds=0.0,
        stale_while_revalidate_seconds=0.0,
    )

    # Make several calls - should rotate through keys
    for _ in range(6):
        pool.get("test-cache")

    # Each key should have been called twice (round-robin)
    assert call_order.count("key1") == 2
    assert call_order.count("key2") == 2
    assert call_order.count("key3") == 2


def test_key_pool_skips_failed_key_for_cooldown():
    """Invariant: failing key is skipped for its cooldown period."""
    fail_key = "key2"
    call_count = {"key1": 0, "key2": 0, "key3": 0}

    def fetch_fn(key):
        call_count[key] += 1
        if key == fail_key:
            raise RuntimeError("Simulated failure")
        return f"value-{key}"

    pool = KeyPool(
        keys=["key1", "key2", "key3"],
        fetch_fn=fetch_fn,
        cooldown_seconds=1.0,
        cache_ttl_seconds=0.0,
        stale_while_revalidate_seconds=0.0,
    )

    # First call (key1) succeeds
    pool.get("call-1")

    # Second call (key2) fails and goes to cooldown
    with pytest.raises(RuntimeError):
        pool.get("call-2")

    # Next calls should skip key2 (in cooldown)
    # Rotation continues from key3
    pool.get("call-3")  # key3 - success
    pool.get("call-4")  # key1 - success (key2 still in cooldown)

    # key2 should not have been called again during cooldown
    assert call_count["key2"] == 1


def _failing_key_pool(fail_key: str, cooldown: float, keys=("key1", "key2", "key3")):
    """A pool whose ``fail_key`` raises and whose other keys succeed.

    The pool rotates on every call, so a two-key pool would answer with the
    failing key on the second call before it had ever failed; a third key
    absorbs that rotation and makes the cooldown observable.
    """
    def fetch_fn(key):
        if key == fail_key:
            raise RuntimeError(f"{key} unavailable")
        return key

    return KeyPool(
        keys=list(keys),
        fetch_fn=fetch_fn,
        cooldown_seconds=cooldown,
        # No cache: every call is a real fetch, so rotation stays observable.
        cache_ttl_seconds=0.0,
        stale_while_revalidate_seconds=0.0,
    )


def test_key_pool_never_returns_key_in_cooldown():
    """Invariant: pool never returns a key currently in cooldown."""
    pool = _failing_key_pool("key2", cooldown=10.0)

    # Drive every key into a real fetch: key2 raises and enters cooldown.
    for i in range(6):
        try:
            pool.get(f"cache-{i}")
        except RuntimeError:
            pass

    stats = pool.get_stats()
    assert stats["keys_in_cooldown"] == 1
    key2 = next(k for k in stats["key_details"] if k["key"].startswith("key2"))
    assert key2["available"] is False

    # Every later call is served by a key that is not in cooldown.
    for i in range(5):
        assert pool.get(f"after-{i}") != "key2"


def test_key_pool_respects_cooldown_expiration():
    """Test key becomes available again after cooldown expires."""
    pool = _failing_key_pool("key2", cooldown=0.1)

    for i in range(6):
        try:
            pool.get(f"cache-{i}")
        except RuntimeError:
            pass
    assert pool.get_stats()["keys_in_cooldown"] == 1

    # Wait for cooldown to expire
    time.sleep(0.15)

    stats = pool.get_stats()
    key2 = next(k for k in stats["key_details"] if k["key"].startswith("key2"))
    assert key2["available"] is True


def test_key_pool_cache_fresh_value():
    """Test fresh cache values are returned immediately."""
    fetch_count = 0

    def fetch_fn(key):
        nonlocal fetch_count
        fetch_count += 1
        return f"value-{key}-{fetch_count}"

    pool = KeyPool(
        keys=["key1"],
        fetch_fn=fetch_fn,
        cache_ttl_seconds=10.0,
    )

    # First call fetches
    result1 = pool.get("cache-key")
    assert fetch_count == 1

    # Second call within TTL returns cached value
    result2 = pool.get("cache-key")
    assert fetch_count == 1
    assert result1 == result2


def test_key_pool_stale_while_revalidate():
    """Test stale-while-revalidate serves stale data while refreshing."""
    fetch_count = 0

    def fetch_fn(key):
        nonlocal fetch_count
        fetch_count += 1
        return f"value-{fetch_count}"

    pool = KeyPool(
        keys=["key1"],
        fetch_fn=fetch_fn,
        cache_ttl_seconds=0.1,  # Short TTL
        stale_while_revalidate_seconds=1.0,  # Long SWR window
    )

    # First call
    result1 = pool.get("cache-key")
    assert fetch_count == 1

    # Wait for fresh TTL to expire but within SWR window
    time.sleep(0.15)

    # Should return stale value (fetch_count still 1 for this call)
    result2 = pool.get("cache-key")
    assert result2 == result1  # Same stale value
    # Background refresh would increment fetch_count, but we don't test that here


def test_key_pool_expired_cache_triggers_fresh_fetch():
    """Test expired cache (beyond SWR) triggers fresh fetch."""
    fetch_count = 0

    def fetch_fn(key):
        nonlocal fetch_count
        fetch_count += 1
        return f"value-{fetch_count}"

    pool = KeyPool(
        keys=["key1"],
        fetch_fn=fetch_fn,
        cache_ttl_seconds=0.1,
        stale_while_revalidate_seconds=0.1,
    )

    result1 = pool.get("cache-key")
    assert fetch_count == 1

    # Wait for both TTL and SWR to expire
    time.sleep(0.25)

    # Should fetch fresh
    result2 = pool.get("cache-key")
    assert fetch_count == 2
    assert result2 != result1


def test_key_pool_fallback_to_stale_cache_when_all_keys_in_cooldown():
    """Test pool serves stale cache when all keys are in cooldown."""
    # Use a single pool with a working fetch to prime the cache
    pool = KeyPool(
        keys=["key1", "key2"],
        fetch_fn=lambda k: f"value-{k}",
        cooldown_seconds=10.0,
        cache_ttl_seconds=10.0,
        stale_while_revalidate_seconds=10.0,
    )

    # Prime the cache with a successful fetch
    result = pool.get("primed-cache-key")
    assert result == "value-key1"

    # Now replace fetch_fn with always-failing function
    def failing_fetch(key):
        raise RuntimeError("All fail")

    pool._fetch_fn = failing_fetch

    # Exhaust all keys' cooldowns by calling get with unique cache keys
    # Each call will fail (since fetch_fn fails) and put the key in cooldown
    # key1 fails
    with pytest.raises(RuntimeError):
        pool.get("exhaust-1")
    # key2 fails
    with pytest.raises(RuntimeError):
        pool.get("exhaust-2")

    # Now all keys are in cooldown. The primed cache should still be served.
    stale_result = pool.get("primed-cache-key")
    assert stale_result == "value-key1", "Should serve stale cached value when all keys cooling"


def test_key_pool_reset_key():
    """Test manual key reset clears cooldown."""
    pool = _failing_key_pool("key2", cooldown=10.0, keys=("key1", "key2"))

    # Drive a real fetch through every key so key2 fails and enters cooldown.
    for i in range(6):
        try:
            pool.get(f"cache-{i}")
        except RuntimeError:
            pass
    assert pool.get_stats()["keys_in_cooldown"] == 1

    # Reset key2
    assert pool.reset_key("key2") is True
    assert pool.get_stats()["keys_in_cooldown"] == 0


def test_key_pool_reset_nonexistent_key():
    """Test reset_key returns False for unknown key."""
    pool = KeyPool(keys=["key1"], fetch_fn=lambda k: k)
    assert pool.reset_key("unknown") is False


def test_key_pool_consecutive_failures_extend_cooldown():
    """Test exponential backoff on consecutive failures.

    A key in cooldown is never handed out, so the only way to fail the SAME key
    again is to clear its cooldown explicitly (``reset_key``) -- which is what
    an operator retry after a transient outage looks like. Each consecutive
    failure must therefore lengthen the cooldown: cooldown * 2**(N-1), capped at
    ``max_consecutive_failures``.
    """
    pool = KeyPool(
        keys=["key1"],
        fetch_fn=lambda k: (_ for _ in ()).throw(RuntimeError("fail")),
        cooldown_seconds=1.0,
        max_consecutive_failures=3,
        cache_ttl_seconds=0.0,
        stale_while_revalidate_seconds=0.0,
    )

    expected = []
    for failures in range(1, 4):
        with pytest.raises(RuntimeError):
            pool.get(f"cache-{failures}")
        expected.append(pool._cooldown_seconds * (2 ** min(failures - 1, 2)))
        if failures < 3:
            # Clear ONLY the cooldown: consecutive_failures must survive, that
            # is what makes the next failure a *consecutive* one.
            pool._keys[0].cooldown_until = 0

    stats = pool.get_stats()
    detail = stats["key_details"][0]
    assert detail["consecutive_failures"] == 3
    # 1.0, 2.0, 4.0 -> the last failure sets the longest cooldown.
    assert expected == [1.0, 2.0, 4.0]
    assert detail["cooldown_remaining"] >= expected[-1]


def test_key_pool_stats_tracking():
    """Test pool statistics are tracked correctly."""
    pool = KeyPool(
        keys=["key1", "key2"],
        fetch_fn=lambda k: k,
    )

    pool.get("cache1")  # key1 success
    pool.get("cache1")  # key2 success

    stats = pool.get_stats()
    assert stats["total_keys"] == 2
    assert stats["available_keys"] == 2

    key1_detail = next(k for k in stats["key_details"] if k["key"].startswith("key1"))
    assert key1_detail["total_calls"] == 1
    assert key1_detail["total_failures"] == 0
    assert key1_detail["consecutive_failures"] == 0