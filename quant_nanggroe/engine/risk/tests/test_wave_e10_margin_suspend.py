"""Tests for margin failure suspension (Wave E10)."""

from __future__ import annotations

import time

import pytest

from quant_nanggroe.engine.risk.margin_suspend import (
    MarginRejection,
    SuspensionRegistry,
    check_strategy_admission,
    get_suspension_registry,
)


class TestMarginRejection:
    """Tests for the MarginRejection dataclass."""

    def test_expiry_time(self) -> None:
        """Test expiry_time property calculation."""
        now = time.time()
        rejection = MarginRejection(
            strategy_id="test_strat",
            timestamp=now,
            cooldown_seconds=300.0,
        )
        assert rejection.expiry_time == now + 300.0

    def test_is_expired_false_initially(self) -> None:
        """Test is_expired returns False immediately after creation."""
        rejection = MarginRejection(
            strategy_id="test_strat",
            timestamp=time.time(),
            cooldown_seconds=300.0,
        )
        assert rejection.is_expired() is False

    def test_is_expired_true_after_cooldown(self) -> None:
        """Test is_expired returns True after cooldown period."""
        past = time.time() - 400.0
        rejection = MarginRejection(
            strategy_id="test_strat",
            timestamp=past,
            cooldown_seconds=300.0,
        )
        assert rejection.is_expired() is True

    def test_remaining_seconds(self) -> None:
        """Test remaining_seconds calculation."""
        now = time.time()
        rejection = MarginRejection(
            strategy_id="test_strat",
            timestamp=now,
            cooldown_seconds=300.0,
        )
        remaining = rejection.remaining_seconds(now)
        assert 299 <= remaining <= 300

    def test_remaining_zero_when_expired(self) -> None:
        """Test remaining_seconds returns 0 when expired."""
        past = time.time() - 400.0
        rejection = MarginRejection(
            strategy_id="test_strat",
            timestamp=past,
            cooldown_seconds=300.0,
        )
        assert rejection.remaining_seconds() == 0.0


class TestSuspensionRegistry:
    """Tests for the SuspensionRegistry class."""

    def test_record_and_check_suspended(self) -> None:
        """Test recording a rejection suspends the strategy."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=300.0)
        assert registry.is_suspended("strat_1") is True

    def test_not_suspended_before_rejection(self) -> None:
        """Test strategy not suspended before any rejection."""
        registry = SuspensionRegistry()
        assert registry.is_suspended("unknown_strat") is False

    def test_cooldown_expiry_allows_strategy_again(self) -> None:
        """Test strategy is allowed again after cooldown expires."""
        registry = SuspensionRegistry()
        # Record with a very short cooldown for testing
        registry.record_margin_rejection("strat_1", cooldown_seconds=0.01)
        assert registry.is_suspended("strat_1") is True
        time.sleep(0.02)  # Wait for cooldown to expire
        assert registry.is_suspended("strat_1") is False

    def test_get_suspension_remaining(self) -> None:
        """Test getting remaining suspension time."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=300.0)
        remaining = registry.get_suspension_remaining("strat_1")
        assert 299 <= remaining <= 300

    def test_get_suspension_remaining_zero_when_not_suspended(self) -> None:
        """Test remaining is 0 for non-suspended strategy."""
        registry = SuspensionRegistry()
        assert registry.get_suspension_remaining("strat_1") == 0.0

    def test_get_suspension_remaining_zero_after_expiry(self) -> None:
        """Test remaining is 0 after cooldown expires."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=0.01)
        time.sleep(0.02)
        assert registry.get_suspension_remaining("strat_1") == 0.0

    def test_clear_suspension(self) -> None:
        """Test manual clearing of suspension."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=300.0)
        assert registry.is_suspended("strat_1") is True
        registry.clear_suspension("strat_1")
        assert registry.is_suspended("strat_1") is False

    def test_clear_suspension_nonexistent(self) -> None:
        """Test clearing non-existent suspension doesn't raise."""
        registry = SuspensionRegistry()
        registry.clear_suspension("nonexistent")  # Should not raise

    def test_invalid_cooldown_raises(self) -> None:
        """Test that non-positive cooldown raises ValueError."""
        registry = SuspensionRegistry()
        with pytest.raises(ValueError):
            registry.record_margin_rejection("strat_1", cooldown_seconds=0)
        with pytest.raises(ValueError):
            registry.record_margin_rejection("strat_1", cooldown_seconds=-1)

    def test_multiple_strategies_independent(self) -> None:
        """Test multiple strategies suspended independently."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=300.0)
        registry.record_margin_rejection("strat_2", cooldown_seconds=300.0)
        assert registry.is_suspended("strat_1") is True
        assert registry.is_suspended("strat_2") is True
        registry.clear_suspension("strat_1")
        assert registry.is_suspended("strat_1") is False
        assert registry.is_suspended("strat_2") is True

    def test_get_all_suspended(self) -> None:
        """Test getting all suspended strategies."""
        registry = SuspensionRegistry()
        registry.record_margin_rejection("strat_1", cooldown_seconds=300.0)
        registry.record_margin_rejection("strat_2", cooldown_seconds=0.01)
        time.sleep(0.02)  # Let strat_2 expire
        suspended = registry.get_all_suspended()
        assert "strat_1" in suspended
        assert "strat_2" not in suspended
        assert suspended["strat_1"] > 0


class TestCheckStrategyAdmission:
    """Tests for the check_strategy_admission function."""

    def test_allowed_when_not_suspended(self) -> None:
        """Test admission returns (True, '') when not suspended."""
        registry = get_suspension_registry()
        registry.clear_suspension("clean_strat")
        allowed, reason = check_strategy_admission("clean_strat")
        assert allowed is True
        assert reason == ""

    def test_denied_when_suspended(self) -> None:
        """Test admission returns (False, reason) when suspended."""
        registry = get_suspension_registry()
        registry.clear_suspension("blocked_strat")
        registry.record_margin_rejection("blocked_strat", cooldown_seconds=300.0)
        allowed, reason = check_strategy_admission("blocked_strat")
        assert allowed is False
        assert "strategy suspended due to margin failure" in reason
        assert "s remaining" in reason

    def test_allowed_after_cooldown_expiry(self) -> None:
        """Test admission allowed after cooldown expires."""
        registry = get_suspension_registry()
        registry.clear_suspension("recover_strat")
        registry.record_margin_rejection("recover_strat", cooldown_seconds=0.01)
        time.sleep(0.02)
        allowed, reason = check_strategy_admission("recover_strat")
        assert allowed is True
        assert reason == ""

    def test_admission_check_visibility(self) -> None:
        """Test admission check shows remaining time in reason."""
        registry = get_suspension_registry()
        registry.clear_suspension("visible_strat")
        registry.record_margin_rejection("visible_strat", cooldown_seconds=300.0)
        allowed, reason = check_strategy_admission("visible_strat")
        assert allowed is False
        # Reason should contain remaining seconds
        assert "s remaining" in reason
        # Should be roughly 300 seconds
        import re
        match = re.search(r"(\d+)s remaining", reason)
        assert match is not None
        remaining = int(match.group(1))
        assert 295 <= remaining <= 305


class TestGlobalRegistry:
    """Tests for the global registry functions."""

    def test_get_suspension_registry_returns_same_instance(self) -> None:
        """Test get_suspension_registry returns singleton."""
        reg1 = get_suspension_registry()
        reg2 = get_suspension_registry()
        assert reg1 is reg2

    def test_global_registry_persists_across_calls(self) -> None:
        """Test global registry state persists."""
        registry = get_suspension_registry()
        registry.clear_suspension("persist_strat")
        registry.record_margin_rejection("persist_strat", cooldown_seconds=300.0)
        # Get registry again
        registry2 = get_suspension_registry()
        assert registry2.is_suspended("persist_strat") is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])