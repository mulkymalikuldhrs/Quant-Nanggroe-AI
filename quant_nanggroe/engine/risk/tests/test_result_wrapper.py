"""Tests for Result wrapper and aggregate_risk invariants."""

from __future__ import annotations

import numpy as np
import pytest

from quant_nanggroe.engine.risk.result_wrapper import (
    Result,
    aggregate_risk,
    aggregate_var_contributions,
    combine_results,
)


class TestResult:
    """Tests for Result value object."""
    
    def test_creation_with_value_only(self):
        """Can create Result with just a value."""
        r = Result(42.0)
        assert r.value == 42.0
        assert r.info == {}
    
    def test_creation_with_info(self):
        """Can create Result with value and info."""
        r = Result(3.14, {"method": "test", "iterations": 10})
        assert r.value == 3.14
        assert r.info["method"] == "test"
        assert r.info["iterations"] == 10
    
    def test_unpacking(self):
        """Result supports unpacking: value, info = result."""
        r = Result(1.5, {"key": "val"})
        value, info = r
        assert value == 1.5
        assert info == {"key": "val"}
    
    def test_item_access(self):
        """Result supports result['key'] access to info."""
        r = Result(0.0, {"sharpe": 1.5, "vol": 0.2})
        assert r["sharpe"] == 1.5
        assert r["vol"] == 0.2
    
    def test_get_method(self):
        """Result.get(key, default) works."""
        r = Result(0.0, {"a": 1})
        assert r.get("a") == 1
        assert r.get("missing", "default") == "default"
        assert r.get("missing") is None
    
    def test_with_info(self):
        """with_info returns new Result with merged info."""
        r = Result(1.0, {"original": True})
        r2 = r.with_info(new_key="value", original=False)
        
        assert r2.value == 1.0
        assert r2.info["original"] is False  # Overridden
        assert r2.info["new_key"] == "value"
        # Original unchanged
        assert r.info["original"] is True
    
    def test_map(self):
        """map applies function to value, preserves info."""
        r = Result(4, {"source": "test"})
        r2 = r.map(lambda x: x * 2)
        
        assert r2.value == 8
        assert r2.info == {"source": "test"}
    
    def test_frozen_dataclass(self):
        """Result is immutable (frozen dataclass)."""
        r = Result(1.0, {"a": 1})
        with pytest.raises(Exception):  # FrozenInstanceError
            r.value = 2.0
        with pytest.raises(Exception):
            r.info = {}


class TestAggregateRisk:
    """Tests for aggregate_risk."""
    
    def test_max_method_conservative(self):
        """Max method returns maximum component (conservative for VaR)."""
        risks = [0.02, 0.05, 0.01, 0.03]
        result = aggregate_risk(risks, method="max")
        
        assert result.value == 0.05
        assert result.info["method"] == "max"
        assert result.info["conservative"] is True
        assert result.info["n_positions"] == 4
    
    def test_max_greater_equal_all_components(self):
        """Invariant: max result >= every individual component."""
        risks = [0.02, 0.05, 0.01, 0.03]
        result = aggregate_risk(risks, method="max")
        
        for r in risks:
            assert result.value >= r - 1e-10, f"Max {result.value} < component {r}"
    
    def test_sum_method(self):
        """Sum method returns sum of components."""
        risks = [0.02, 0.05, 0.01, 0.03]
        result = aggregate_risk(risks, method="sum")
        
        assert result.value == 0.11
        assert result.info["conservative"] is False
        assert "NOT conservative" in result.info["warning"]
    
    def test_weighted_sum_method(self):
        """Weighted sum method works with weights."""
        risks = [0.02, 0.05, 0.01]
        weights = [0.5, 0.3, 0.2]
        result = aggregate_risk(risks, method="weighted_sum", weights=weights)
        
        expected = 0.5*0.02 + 0.3*0.05 + 0.2*0.01
        assert abs(result.value - expected) < 1e-10
        assert result.info["conservative"] is False
    
    def test_weighted_sum_requires_weights(self):
        """Weighted sum requires weights parameter."""
        with pytest.raises(ValueError, match="weights required"):
            aggregate_risk([0.01, 0.02], method="weighted_sum")
    
    def test_weighted_sum_weights_length_mismatch(self):
        """Weighted sum validates weights length."""
        with pytest.raises(ValueError, match="length must match"):
            aggregate_risk([0.01, 0.02], method="weighted_sum", weights=[0.5])
    
    def test_rms_method(self):
        """RMS method computes root mean square."""
        risks = [0.03, 0.04]  # RMS = sqrt((0.0009 + 0.0016)/2) = sqrt(0.00125) ≈ 0.03536
        result = aggregate_risk(risks, method="rms")
        
        expected = np.sqrt((0.03**2 + 0.04**2) / 2)
        assert abs(result.value - expected) < 1e-10
        assert result.info["conservative"] is False
        assert "independence" in result.info["warning"]
    
    def test_unknown_method_raises(self):
        """Unknown method raises ValueError."""
        with pytest.raises(ValueError, match="Unknown method"):
            aggregate_risk([0.01], method="unknown")
    
    def test_empty_input(self):
        """Empty input returns zero with info."""
        result = aggregate_risk([], method="max")
        
        assert result.value == 0.0
        assert result.info["n_positions"] == 0
        assert result.info["components"] == []
    
    def test_info_contains_components(self):
        """Info dict contains original components."""
        risks = [0.01, 0.02, 0.03]
        result = aggregate_risk(risks, method="max")
        
        assert result.info["components"] == risks
        assert result.info["n_positions"] == 3


class TestAggregateVaRContributions:
    """Tests for aggregate_var_contributions."""
    
    def test_no_correlation_perfect_conservative(self):
        """Without correlation, assumes perfect correlation (sum)."""
        vars_ = [0.02, 0.03, 0.01]
        result = aggregate_var_contributions(vars_)
        
        assert np.isclose(result.value, 0.06)
        assert result.info["method"] == "var_perfect_correlation"
        assert result.info["conservative"] is True
        assert "perfect correlation" in result.info["rationale"]
    
    def test_with_correlation_matrix(self):
        """With correlation matrix, computes proper portfolio VaR."""
        vars_ = [0.02, 0.03]
        # Perfect negative correlation -> VaR = |0.02 - 0.03| = 0.01
        corr = np.array([[1.0, -1.0], [-1.0, 1.0]])
        result = aggregate_var_contributions(vars_, correlation_matrix=corr)
        
        assert abs(result.value - 0.01) < 1e-10
        assert result.info["method"] == "var_with_correlation"
        assert result.info["conservative"] is False
    
    def test_correlation_matrix_dimension_check(self):
        """Correlation matrix must match number of positions."""
        vars_ = [0.01, 0.02, 0.03]
        corr = np.eye(2)  # Wrong size
        with pytest.raises(ValueError, match="must be 3x3"):
            aggregate_var_contributions(vars_, correlation_matrix=corr)
    
    def test_empty_input(self):
        """Empty input returns zero."""
        result = aggregate_var_contributions([])
        assert result.value == 0.0
        assert result.info["n_positions"] == 0


class TestCombineResults:
    """Tests for combine_results."""
    
    def test_combines_values_with_aggregator(self):
        """Combines Result values using aggregator function."""
        r1 = Result(10.0, {"source": "a"})
        r2 = Result(20.0, {"source": "b"})
        r3 = Result(30.0, {"source": "c"})
        
        result = combine_results([r1, r2, r3], aggregator=sum)
        
        assert result.value == 60.0
        assert result.info["n_results"] == 3
        assert result.info["component_values"] == [10.0, 20.0, 30.0]
    
    def test_merges_info(self):
        """Merges info from all results with prefixed keys."""
        r1 = Result(1.0, {"sharpe": 1.5})
        r2 = Result(2.0, {"vol": 0.2})
        
        result = combine_results([r1, r2], aggregator=max)
        
        assert result.info["result_0_sharpe"] == 1.5
        assert result.info["result_1_vol"] == 0.2
    
    def test_empty_input(self):
        """Empty input returns zero."""
        result = combine_results([], aggregator=sum)
        assert result.value == 0.0
        assert result.info["n_results"] == 0


# ── Negative case demonstrations ──────────────────────────────────────────────

def test_aggregate_risk_max_conservative_violation():
    """Demonstration: if we used sum instead of max for VaR, it would NOT be conservative."""
    # VaR contributions from 3 positions
    vars_ = [0.02, 0.03, 0.04]
    
    # Conservative (max) - our default
    max_result = aggregate_risk(vars_, method="max")
    assert max_result.value == 0.04
    assert max_result.info["conservative"] is True
    
    # NON-conservative (sum) - what NOT to do for VaR
    sum_result = aggregate_risk(vars_, method="sum")
    assert sum_result.value == 0.09
    assert sum_result.info["conservative"] is False
    assert "NOT conservative" in sum_result.info["warning"]
    
    # The violation: sum > max, but sum is NOT a valid VaR bound
    # (VaR is not subadditive)
    assert sum_result.value > max_result.value


def test_result_immutability_violation():
    """Demonstration: Result is frozen, cannot mutate."""
    r = Result(1.0, {"a": 1})
    
    # This would fail (frozen dataclass)
    # r.value = 2.0  # Raises FrozenInstanceError
    # r.info = {}    # Raises FrozenInstanceError
    
    # Instead, use with_info or map to create new instances
    r2 = r.with_info(b=2)
    assert r2.value == 1.0
    assert r2.info == {"a": 1, "b": 2}
    # Original unchanged
    assert r.info == {"a": 1}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])