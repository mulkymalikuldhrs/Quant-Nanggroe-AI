"""Tests for PricingContext invariants."""

from __future__ import annotations

from datetime import date

import pytest

from quant_nanggroe.engine.pricing_context import (
    PricingContext,
    PricingParameters,
    get_pricing_context,
    reset_pricing_context,
    set_default_pricing_context,
)


class TestPricingParameters:
    """Tests for PricingParameters dataclass."""
    
    def test_default_values(self):
        """Default parameters have expected values."""
        p = PricingParameters()
        assert p.risk_free_rate == 0.0
        assert p.day_count == "ACT/365"
        assert p.valuation_date is None
        assert p.extras == {}
    
    def test_custom_values(self):
        """Can set custom parameter values."""
        p = PricingParameters(
            risk_free_rate=0.05,
            day_count="30/360",
            valuation_date=date(2024, 1, 15),
            extras={"custom": "value"}
        )
        assert p.risk_free_rate == 0.05
        assert p.day_count == "30/360"
        assert p.valuation_date == date(2024, 1, 15)
        assert p.extras["custom"] == "value"
    
    def test_copy(self):
        """Copy creates independent instance."""
        p1 = PricingParameters(risk_free_rate=0.05, extras={"a": 1})
        p2 = p1.copy()
        
        assert p2.risk_free_rate == 0.05
        assert p2.extras == {"a": 1}
        
        # Mutations don't affect original
        p2.risk_free_rate = 0.03
        p2.extras["a"] = 2
        assert p1.risk_free_rate == 0.05
        assert p1.extras == {"a": 1}
    
    def test_with_updates(self):
        """with_updates creates new instance with modifications."""
        p1 = PricingParameters(risk_free_rate=0.05, day_count="ACT/365")
        p2 = p1.with_updates(risk_free_rate=0.03, day_count="30/360", new_param="test")
        
        assert p2.risk_free_rate == 0.03
        assert p2.day_count == "30/360"
        assert p2.extras["new_param"] == "test"
        # Original unchanged
        assert p1.risk_free_rate == 0.05
        assert p1.day_count == "ACT/365"


class TestPricingContext:
    """Tests for PricingContext context manager."""
    
    def setup_method(self):
        """Reset context before each test."""
        reset_pricing_context()
    
    def teardown_method(self):
        """Reset context after each test."""
        reset_pricing_context()
    
    def test_basic_context(self):
        """Basic context manager sets and restores parameters."""
        # Default context
        default = get_pricing_context()
        assert default.risk_free_rate == 0.0
        
        with PricingContext(risk_free_rate=0.05) as ctx:
            assert ctx.risk_free_rate == 0.05
            assert get_pricing_context().risk_free_rate == 0.05
        
        # Restored to default
        assert get_pricing_context().risk_free_rate == 0.0
    
    def test_nested_contexts_restore_outer(self):
        """Nested contexts restore the outer one exactly."""
        with PricingContext(risk_free_rate=0.05, day_count="ACT/360") as outer:
            assert outer.risk_free_rate == 0.05
            assert outer.day_count == "ACT/360"
            
            with PricingContext(risk_free_rate=0.03) as inner:
                assert inner.risk_free_rate == 0.03
                # Inherits day_count from outer
                assert inner.day_count == "ACT/360"
                assert get_pricing_context().risk_free_rate == 0.03
            
            # Back to outer
            assert get_pricing_context().risk_free_rate == 0.05
            assert get_pricing_context().day_count == "ACT/360"
        
        # Back to default
        assert get_pricing_context().risk_free_rate == 0.0
    
    def test_exception_restores_context(self):
        """Context is restored even when exception occurs."""
        with pytest.raises(ValueError, match="test exception"):
            with PricingContext(risk_free_rate=0.05):
                assert get_pricing_context().risk_free_rate == 0.05
                raise ValueError("test exception")
        
        # After exception, context should be restored to default
        assert get_pricing_context().risk_free_rate == 0.0
    
    def test_exception_restores_nested_context(self):
        """Exception in inner context restores outer context."""
        with PricingContext(risk_free_rate=0.05) as outer:
            try:
                with PricingContext(risk_free_rate=0.03):
                    raise ValueError("inner exception")
            except ValueError:
                pass
            
            # Outer restored after inner exception
            assert get_pricing_context().risk_free_rate == 0.05
    
    def test_multiple_parameters(self):
        """Can set multiple parameters at once."""
        val_date = date(2024, 6, 15)
        
        with PricingContext(
            risk_free_rate=0.04,
            day_count="30/360",
            valuation_date=val_date,
            custom_param="test"
        ) as ctx:
            assert ctx.risk_free_rate == 0.04
            assert ctx.day_count == "30/360"
            assert ctx.valuation_date == val_date
            assert ctx.extras["custom_param"] == "test"
    
    def test_partial_updates(self):
        """Unspecified parameters inherit from outer context."""
        with PricingContext(risk_free_rate=0.05, day_count="ACT/360"):
            with PricingContext(risk_free_rate=0.03) as ctx:
                # risk_free_rate updated, day_count inherited
                assert ctx.risk_free_rate == 0.03
                assert ctx.day_count == "ACT/360"
    
    def test_none_values_no_change(self):
        """Passing None doesn't override outer value."""
        with PricingContext(risk_free_rate=0.05):
            with PricingContext(risk_free_rate=None) as ctx:
                # None means "don't change"
                assert ctx.risk_free_rate == 0.05
    
    def test_extras_merged(self):
        """Extras are merged with outer context."""
        with PricingContext(extra1="outer"):
            with PricingContext(extra2="inner") as ctx:
                assert ctx.extras["extra1"] == "outer"
                assert ctx.extras["extra2"] == "inner"
            
            # Outer unchanged
            assert get_pricing_context().extras == {"extra1": "outer"}
    
    def test_concurrent_threads_independent(self):
        """Different threads have independent context stacks."""
        import threading
        import time
        
        results = {}
        
        def thread_worker(thread_id, rate):
            with PricingContext(risk_free_rate=rate):
                time.sleep(0.01)  # Ensure interleaving
                results[thread_id] = get_pricing_context().risk_free_rate
        
        t1 = threading.Thread(target=thread_worker, args=(1, 0.05))
        t2 = threading.Thread(target=thread_worker, args=(2, 0.03))
        
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        
        assert results[1] == 0.05
        assert results[2] == 0.03
        
        # Main thread still default
        assert get_pricing_context().risk_free_rate == 0.0


class TestDefaultContext:
    """Tests for default context management."""
    
    def setup_method(self):
        reset_pricing_context()
    
    def teardown_method(self):
        reset_pricing_context()
    
    def test_set_default(self):
        """set_default_pricing_context sets base context."""
        default = PricingParameters(risk_free_rate=0.02, day_count="30/360")
        set_default_pricing_context(default)
        
        ctx = get_pricing_context()
        assert ctx.risk_free_rate == 0.02
        assert ctx.day_count == "30/360"
    
    def test_reset_clears_stack(self):
        """reset_pricing_context clears to default."""
        with PricingContext(risk_free_rate=0.05):
            pass
        
        reset_pricing_context()
        
        ctx = get_pricing_context()
        assert ctx.risk_free_rate == 0.0
        assert ctx.day_count == "ACT/365"
    
    def test_set_default_when_stack_not_empty(self):
        """set_default replaces bottom when stack not empty."""
        with PricingContext(risk_free_rate=0.05):
            default = PricingParameters(risk_free_rate=0.01)
            set_default_pricing_context(default)
            
            # Current context unchanged
            assert get_pricing_context().risk_free_rate == 0.05
        
        # After exit, new default applies
        assert get_pricing_context().risk_free_rate == 0.01


# ── Negative case demonstrations ──────────────────────────────────────────────

def test_nested_context_restoration_violation():
    """Demonstration: if context weren't properly restored, nested would fail."""
    # This test shows what the CORRECT behavior is
    # If there were a bug where we didn't pop the stack on exit:
    
    reset_pricing_context()
    
    with PricingContext(risk_free_rate=0.05) as outer:
        outer_rate = get_pricing_context().risk_free_rate
        assert outer_rate == 0.05
        
        with PricingContext(risk_free_rate=0.03) as inner:
            inner_rate = get_pricing_context().risk_free_rate
            assert inner_rate == 0.03
        
        # After inner exits, should be back to outer
        after_inner = get_pricing_context().risk_free_rate
        assert after_inner == 0.05, f"Expected 0.05, got {after_inner}"
    
    # After outer exits, should be back to default
    after_outer = get_pricing_context().risk_free_rate
    assert after_outer == 0.0, f"Expected 0.0, got {after_outer}"
    
    # NEGATIVE CASE: If stack weren't properly managed
    # after_inner would be 0.03 (leaked inner context)
    # after_outer would be 0.05 (leaked outer context)


def test_exception_restoration_violation():
    """Demonstration: if exception didn't restore, context would leak."""
    reset_pricing_context()
    
    try:
        with PricingContext(risk_free_rate=0.05):
            raise ValueError("test")
    except ValueError:
        pass
    
    # Context MUST be restored even after exception
    assert get_pricing_context().risk_free_rate == 0.0
    
    # NEGATIVE CASE: Without finally block, rate would be 0.05


if __name__ == "__main__":
    pytest.main([__file__, "-v"])