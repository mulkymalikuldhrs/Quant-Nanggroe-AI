"""Tests for Monthly Council (50 roles)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from scripts.monthly_council import (
    MONTHLY_ROLES,
    aggregate_verdicts,
    load_evidence,
    prompt_hash,
    role_prompt,
    run_role,
    write_artifacts,
)


class TestMonthlyCouncil:
    """Test the 50-role monthly council driver."""

    def test_role_count(self):
        """Exactly 50 roles defined."""
        assert len(MONTHLY_ROLES) == 50

    def test_role_categories_present(self):
        """All 8 categories represented."""
        role_ids = [r[0] for r in MONTHLY_ROLES]
        
        # Core Strategy (8)
        assert "strategy_architect" in role_ids
        assert "alpha_researcher" in role_ids
        assert "regime_classifier" in role_ids
        assert "position_sizer" in role_ids
        assert "risk_budget_allocator" in role_ids
        assert "correlation_monitor" in role_ids
        assert "drawdown_controller" in role_ids
        assert "tail_risk_analyst" in role_ids
        
        # Execution & Microstructure (7)
        assert "execution_quality_auditor" in role_ids
        assert "market_impact_modeler" in role_ids
        assert "liquidity_analyst" in role_ids
        assert "timing_optimizer" in role_ids
        assert "venue_analyst" in role_ids
        assert "fee_optimizer" in role_ids
        assert "counterparty_risk_officer" in role_ids
        
        # Data & Infrastructure (6)
        assert "data_quality_guardian" in role_ids
        assert "lookahead_auditor" in role_ids
        assert "infrastructure_reliability_engineer" in role_ids
        assert "model_registry_curator" in role_ids
        assert "feature_store_steward" in role_ids
        assert "pipeline_observability_lead" in role_ids
        
        # Research & Development (7)
        assert "research_methodologist" in role_ids
        assert "walk_forward_validator" in role_ids
        assert "overfitting_detector" in role_ids
        assert "hyperparameter_governor" in role_ids
        assert "ensemble_architect" in role_ids
        assert "alternative_data_curator" in role_ids
        assert "backtest_realism_engineer" in role_ids
        
        # Governance & Compliance (6)
        assert "constitution_guardian" in role_ids
        assert "audit_trail_keeper" in role_ids
        assert "regulatory_liaison" in role_ids
        assert "model_risk_officer" in role_ids
        assert "operational_risk_manager" in role_ids
        assert "ethics_compliance_officer" in role_ids
        
        # Portfolio & Capital (6)
        assert "capital_allocator" in role_ids
        assert "factor_neutrality_engineer" in role_ids
        assert "benchmark_analyst" in role_ids
        assert "tax_efficiency_optimizer" in role_ids
        assert "liquidity_manager" in role_ids
        assert "performance_attribution_lead" in role_ids
        
        # Technology & Innovation (5)
        assert "ml_platform_architect" in role_ids
        assert "quant_library_maintainer" in role_ids
        assert "cloud_cost_optimizer" in role_ids
        assert "security_architect" in role_ids
        assert "innovation_scout" in role_ids
        
        # Meta & Synthesis (5)
        assert "council_chair" in role_ids
        assert "devils_advocate" in role_ids
        assert "institutional_memory_keeper" in role_ids
        assert "strategic_planner" in role_ids
        assert "external_review_coordinator" in role_ids

    def test_prompt_hash_deterministic(self):
        """Same role+prompt produces same hash."""
        h1 = prompt_hash("strategy_architect", "test prompt")
        h2 = prompt_hash("strategy_architect", "test prompt")
        assert h1 == h2
        assert len(h1) == 16

    def test_role_prompt_structure(self):
        """Prompt contains role name and focus."""
        prompt = role_prompt("strategy_architect", "Strategy Architect", "Strategy design")
        assert "Strategy Architect" in prompt
        assert "Strategy design" in prompt
        assert "Monthly Council Role" in prompt
        assert "JSON only" in prompt

    def test_run_role_dry_run_returns_structure(self):
        """Dry-run role returns expected keys with simulated flag."""
        evidence = {"self_eval_state": {"available": False}}
        result = run_role("strategy_architect", "Strategy Architect", "Strategy design", evidence, dry_run=True)
        
        assert result["role"] == "strategy_architect"
        assert result["role_name"] == "Strategy Architect"
        assert "prompt_hash" in result
        assert result["verdict"] in ("ok", "concern", "critical", "insufficient_data")
        assert "reasoning" in result
        assert "evidence_read" in result
        assert "confidence" in result
        assert "recommendations" in result
        assert result["simulated"] is True
        assert 0.0 <= result["confidence"] <= 1.0

    def test_run_role_dry_run_insufficient_data_when_no_evidence(self):
        """No available evidence -> insufficient_data verdict."""
        evidence = {"self_eval_state": {"available": False, "error": "missing"}}
        result = run_role("strategy_architect", "Strategy Architect", "Strategy design", evidence, dry_run=True)
        
        assert result["verdict"] == "insufficient_data"
        assert result["confidence"] == 0.0
        assert result["recommendations"] == []

    def test_run_role_dry_run_with_evidence(self):
        """Available evidence -> insufficient_data but with evidence_read."""
        evidence = {"self_eval_state": {"available": True}, "walk_forward": {"available": True}}
        result = run_role("strategy_architect", "Strategy Architect", "Strategy design", evidence, dry_run=True)
        
        assert result["verdict"] == "insufficient_data"
        assert len(result["evidence_read"]) == 2
        assert result["confidence"] > 0.0
        assert len(result["recommendations"]) > 0

    def test_aggregate_verdicts_all_ok(self):
        """All ok -> overall ok."""
        roles = [
            {"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": []}
            for i in range(50)
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "ok"
        assert agg["counts"]["ok"] == 50
        assert agg["all_simulated"] is True

    def test_aggregate_verdicts_critical_threshold(self):
        """More than 2 critical -> overall critical."""
        roles = [
            {"role": "r0", "verdict": "critical", "confidence": 0.9, "simulated": True, "recommendations": []},
            {"role": "r1", "verdict": "critical", "confidence": 0.9, "simulated": True, "recommendations": []},
            {"role": "r2", "verdict": "critical", "confidence": 0.9, "simulated": True, "recommendations": []},
            *[{"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": []} for i in range(3, 50)],
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "critical"
        assert agg["counts"]["critical"] == 3

    def test_aggregate_verdicts_concern_threshold(self):
        """Critical or >5 concerns -> overall concern."""
        roles = [
            *[{"role": f"r{i}", "verdict": "concern", "confidence": 0.7, "simulated": True, "recommendations": []} for i in range(6)],
            *[{"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": []} for i in range(6, 50)],
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "concern"
        assert agg["counts"]["concern"] == 6

    def test_aggregate_verdicts_weighted_score(self):
        """Weighted score calculated correctly."""
        roles = [
            {"role": "r0", "verdict": "ok", "confidence": 1.0, "simulated": True, "recommendations": []},
            {"role": "r1", "verdict": "concern", "confidence": 1.0, "simulated": True, "recommendations": []},
            {"role": "r2", "verdict": "critical", "confidence": 1.0, "simulated": True, "recommendations": []},
        ]
        agg = aggregate_verdicts(roles)
        # ok=+1, concern=-1, critical=-2, all weight 1.0 -> (-2)/3 = -0.666...
        assert abs(agg["weighted_score"] - (-2/3)) < 0.01

    def test_aggregate_verdicts_top_recommendations(self):
        """Top recommendations aggregated by frequency."""
        roles = [
            {"role": "r0", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": ["Review A", "Review B"]},
            {"role": "r1", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": ["Review A", "Review C"]},
            {"role": "r2", "verdict": "ok", "confidence": 0.8, "simulated": True, "recommendations": ["Review A"]},
        ]
        agg = aggregate_verdicts(roles)
        assert "Review A" in agg["top_recommendations"]
        assert agg["top_recommendations"][0] == "Review A"

    def test_write_artifacts_creates_json_and_md(self):
        """Artifacts written to output directory."""
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "council"
            evidence = {"self_eval_state": {"available": True}}
            roles = [
                {"role": "strategy_architect", "role_name": "Strategy Architect", "prompt_hash": "abc123",
                 "verdict": "ok", "reasoning": "test", "evidence_read": ["self_eval_state"],
                 "confidence": 0.8, "recommendations": ["Review A"], "simulated": True}
            ]
            council_result = {"roles": roles, "aggregate": aggregate_verdicts(roles)}
            
            json_path, md_path = write_artifacts(out_dir, council_result, evidence)
            
            assert json_path.exists()
            assert md_path.exists()
            
            # Validate JSON structure
            data = json.loads(json_path.read_text())
            assert data["council_type"] == "monthly_50_agent"
            assert data["roles_count"] == 50
            assert len(data["roles"]) == 1
            assert "aggregate" in data
            
            # Validate Markdown
            md = md_path.read_text()
            assert "Monthly Council" in md
            assert "Strategy Architect" in md
            assert "SIMULATED" in md
            assert "Core Strategy" in md
            # Only one role passed, so only Core Strategy category appears

    def test_load_evidence_returns_dict(self):
        """load_evidence returns dict with expected keys."""
        evidence = load_evidence()
        assert isinstance(evidence, dict)
        assert "self_eval_state" in evidence
        assert "self_eval_payload" in evidence
        assert "self_improvement" in evidence
        assert "walk_forward" in evidence
        assert "strategy_eval_db" in evidence
        assert "readiness" in evidence
        assert "vote_chamber_config" in evidence
        assert "paper_trades" in evidence
        assert "agentic_db" in evidence


if __name__ == "__main__":
    pytest.main([__file__, "-v"])