"""Tests for ExperimentFeedback invariants."""

from __future__ import annotations

import json

import pytest

from quant_nanggroe.engine.risk.experiment_feedback import (
    Decision,
    ExperimentFeedback,
    create_feedback,
)


class TestExperimentFeedback:
    """Tests for ExperimentFeedback."""
    
    def test_create_with_all_fields(self):
        """Can create with all fields."""
        fb = ExperimentFeedback(
            decision=Decision.ACCEPT,
            reason="Strategy passed all criteria",
            metrics={"sharpe": 1.5, "max_dd": 0.08},
            experiment_id="exp_001",
            fold=3,
            metadata={"note": "manual review"}
        )
        
        assert fb.decision == Decision.ACCEPT
        assert fb.reason == "Strategy passed all criteria"
        assert fb.metrics["sharpe"] == 1.5
        assert fb.experiment_id == "exp_001"
        assert fb.fold == 3
        assert fb.metadata["note"] == "manual review"
    
    def test_create_minimal(self):
        """Can create with only required fields."""
        fb = ExperimentFeedback(
            decision=Decision.REJECT,
            reason="Failed risk threshold"
        )
        
        assert fb.decision == Decision.REJECT
        assert fb.reason == "Failed risk threshold"
        assert fb.metrics == {}
        assert fb.experiment_id is None
        assert fb.fold is None
        assert fb.metadata == {}
    
    def test_reason_required_non_empty(self):
        """REQUIRED: reason must be non-empty."""
        with pytest.raises(ValueError, match="reason is required"):
            ExperimentFeedback(decision=Decision.ACCEPT, reason="")
        
        with pytest.raises(ValueError, match="reason is required"):
            ExperimentFeedback(decision=Decision.ACCEPT, reason="   ")
        
        with pytest.raises(ValueError, match="reason is required"):
            ExperimentFeedback(decision=Decision.ACCEPT, reason=None)  # type: ignore
    
    def test_decision_must_be_enum(self):
        """Decision must be Decision enum."""
        with pytest.raises(TypeError, match="decision must be Decision enum"):
            ExperimentFeedback(decision="accept", reason="test")  # type: ignore
        
        with pytest.raises(TypeError, match="decision must be Decision enum"):
            ExperimentFeedback(decision=1, reason="test")  # type: ignore
    
    def test_metrics_must_be_numeric(self):
        """Metrics values must be numeric."""
        with pytest.raises(TypeError, match="must be numeric"):
            ExperimentFeedback(
                decision=Decision.ACCEPT,
                reason="test",
                metrics={"sharpe": "high"}  # type: ignore
            )
        
        with pytest.raises(TypeError, match="must be numeric"):
            ExperimentFeedback(
                decision=Decision.ACCEPT,
                reason="test",
                metrics={"count": [1, 2, 3]}  # type: ignore
            )
    
    def test_valid_metrics_types(self):
        """Int and float metrics are accepted."""
        fb = ExperimentFeedback(
            decision=Decision.ACCEPT,
            reason="test",
            metrics={"int_metric": 42, "float_metric": 1.5, "zero": 0}
        )
        assert fb.metrics["int_metric"] == 42
        assert fb.metrics["float_metric"] == 1.5
        assert fb.metrics["zero"] == 0
    
    def test_is_accept_property(self):
        """is_accept property works."""
        assert ExperimentFeedback(Decision.ACCEPT, "test").is_accept
        assert not ExperimentFeedback(Decision.REJECT, "test").is_accept
        assert not ExperimentFeedback(Decision.RETRY, "test").is_accept
    
    def test_is_reject_property(self):
        """is_reject property works."""
        assert ExperimentFeedback(Decision.REJECT, "test").is_reject
        assert not ExperimentFeedback(Decision.ACCEPT, "test").is_reject
        assert not ExperimentFeedback(Decision.RETRY, "test").is_reject
    
    def test_is_retry_property(self):
        """is_retry property works."""
        assert ExperimentFeedback(Decision.RETRY, "test").is_retry
        assert not ExperimentFeedback(Decision.ACCEPT, "test").is_retry
        assert not ExperimentFeedback(Decision.REJECT, "test").is_retry
    
    def test_to_dict(self):
        """to_dict serializes correctly."""
        fb = ExperimentFeedback(
            decision=Decision.ACCEPT,
            reason="Good sharpe",
            metrics={"sharpe": 1.5},
            experiment_id="exp_1",
            fold=2,
        )
        
        d = fb.to_dict()
        
        assert d["decision"] == "accept"
        assert d["reason"] == "Good sharpe"
        assert d["metrics"]["sharpe"] == 1.5
        assert d["experiment_id"] == "exp_1"
        assert d["fold"] == 2
        assert "timestamp" in d
    
    def test_to_json(self):
        """to_json produces valid JSON."""
        fb = ExperimentFeedback(
            decision=Decision.REJECT,
            reason="High drawdown",
            metrics={"max_dd": 0.15}
        )
        
        json_str = fb.to_json()
        parsed = json.loads(json_str)
        
        assert parsed["decision"] == "reject"
        assert parsed["reason"] == "High drawdown"
        assert parsed["metrics"]["max_dd"] == 0.15
    
    def test_from_dict(self):
        """from_dict deserializes correctly."""
        data = {
            "decision": "retry",
            "reason": "Need more data",
            "metrics": {"n_samples": 100},
            "timestamp": "2024-01-01T00:00:00Z",
            "experiment_id": "exp_2",
            "fold": 1,
            "metadata": {"source": "auto"},
        }
        
        fb = ExperimentFeedback.from_dict(data)
        
        assert fb.decision == Decision.RETRY
        assert fb.reason == "Need more data"
        assert fb.metrics["n_samples"] == 100
        assert fb.experiment_id == "exp_2"
        assert fb.fold == 1
        assert fb.metadata["source"] == "auto"
    
    def test_from_json(self):
        """from_json deserializes correctly."""
        json_str = json.dumps({
            "decision": "accept",
            "reason": "All green",
            "metrics": {"pf": 1.5},
        })
        
        fb = ExperimentFeedback.from_json(json_str)
        
        assert fb.decision == Decision.ACCEPT
        assert fb.reason == "All green"
        assert fb.metrics["pf"] == 1.5
    
    def test_with_metrics(self):
        """with_metrics returns new instance with merged metrics."""
        fb1 = ExperimentFeedback(Decision.ACCEPT, "test", metrics={"a": 1})
        fb2 = fb1.with_metrics(b=2, c=3)
        
        assert fb2.metrics == {"a": 1, "b": 2, "c": 3}
        # Original unchanged
        assert fb1.metrics == {"a": 1}
        assert fb1 is not fb2
    
    def test_with_metadata(self):
        """with_metadata returns new instance with merged metadata."""
        fb1 = ExperimentFeedback(Decision.ACCEPT, "test", metadata={"x": 1})
        fb2 = fb1.with_metadata(y=2)
        
        assert fb2.metadata == {"x": 1, "y": 2}
        assert fb1.metadata == {"x": 1}
    
    def test_frozen_immutable(self):
        """ExperimentFeedback is immutable (frozen dataclass)."""
        fb = ExperimentFeedback(Decision.ACCEPT, "test")
        
        with pytest.raises(Exception):  # FrozenInstanceError
            fb.decision = Decision.REJECT
        
        with pytest.raises(Exception):
            fb.reason = "changed"
    
    def test_timestamp_auto_generated(self):
        """Timestamp is auto-generated if not provided."""
        fb = ExperimentFeedback(Decision.ACCEPT, "test")
        assert fb.timestamp.endswith("Z")
        assert "T" in fb.timestamp  # ISO format


class TestCreateFeedbackFactory:
    """Tests for create_feedback factory function."""
    
    def test_factory_creates_feedback(self):
        """Factory creates ExperimentFeedback."""
        fb = create_feedback(Decision.ACCEPT, "Passed", sharpe=1.5, dd=0.05)
        
        assert fb.decision == Decision.ACCEPT
        assert fb.reason == "Passed"
        assert fb.metrics["sharpe"] == 1.5
        assert fb.metrics["dd"] == 0.05
    
    def test_factory_requires_reason(self):
        """Factory requires non-empty reason."""
        with pytest.raises(ValueError, match="reason is required"):
            create_feedback(Decision.ACCEPT, "")
    
    def test_factory_passes_metrics(self):
        """Factory passes kwargs as metrics."""
        fb = create_feedback(Decision.RETRY, "Borderline", pf=1.2, trades=50)
        
        assert fb.metrics["pf"] == 1.2
        assert fb.metrics["trades"] == 50


# ── Negative case demonstrations ──────────────────────────────────────────────

def test_reason_required_invariant_violation():
    """Demonstration: cannot construct without reason."""
    # This is the INVARIANT - it MUST fail
    try:
        ExperimentFeedback(decision=Decision.ACCEPT, reason="")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "reason is required" in str(e)
    
    # Also fails for whitespace-only
    try:
        ExperimentFeedback(decision=Decision.ACCEPT, reason="   ")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "reason is required" in str(e)
    
    # NEGATIVE CASE: If we allowed empty reason, we'd lose auditability
    # fb = ExperimentFeedback(Decision.ACCEPT, "")  # BAD: no reason recorded


def test_immutability_violation():
    """Demonstration: feedback is immutable."""
    fb = ExperimentFeedback(Decision.ACCEPT, "Good", metrics={"sharpe": 1.5})
    
    # These would fail (frozen dataclass)
    # fb.decision = Decision.REJECT
    # fb.reason = "Bad"
    # fb.metrics["sharpe"] = 2.0
    
    # Instead, create new instances
    fb2 = fb.with_metrics(sharpe=2.0)
    assert fb2.metrics["sharpe"] == 2.0
    assert fb.metrics["sharpe"] == 1.5  # Original unchanged


if __name__ == "__main__":
    pytest.main([__file__, "-v"])