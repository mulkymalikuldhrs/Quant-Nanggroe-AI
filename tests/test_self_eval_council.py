"""Tests for Self-Eval Council (6 roles)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from scripts.self_eval_council import (
    ROLES,
    AgentUnavailable,
    aggregate_verdicts,
    load_evidence,
    parse_agent_json,
    prompt_hash,
    role_prompt,
    run_role,
    write_artifacts,
)


class TestSelfEvalCouncil:
    """Test the 6-role self-eval council driver."""

    def test_role_count(self):
        """Exactly 6 roles defined."""
        assert len(ROLES) == 6
        role_ids = [r[0] for r in ROLES]
        assert role_ids == [
            "risk_officer",
            "performance_analyst",
            "regime_specialist",
            "execution_auditor",
            "data_integrity_guard",
            "governance_reviewer",
        ]

    def test_prompt_hash_deterministic(self):
        """Same role+prompt produces same hash."""
        h1 = prompt_hash("risk_officer", "test prompt")
        h2 = prompt_hash("risk_officer", "test prompt")
        assert h1 == h2
        assert len(h1) == 16  # truncated SHA256

    def test_role_prompt_structure(self):
        """Prompt contains role name and focus."""
        prompt = role_prompt("risk_officer", "Risk Officer", "Portfolio risk")
        assert "Risk Officer" in prompt
        assert "Portfolio risk" in prompt
        assert "JSON only" in prompt

    def test_run_role_dry_run_returns_structure(self):
        """Dry-run role returns expected keys with simulated flag."""
        evidence = {"self_eval_state": {"available": False}}
        result = run_role("risk_officer", "Risk Officer", "Portfolio risk", evidence, dry_run=True)
        
        assert result["role"] == "risk_officer"
        assert result["role_name"] == "Risk Officer"
        assert "prompt_hash" in result
        assert result["verdict"] in ("ok", "concern", "critical", "insufficient_data")
        assert "reasoning" in result
        assert "evidence_read" in result
        assert "confidence" in result
        assert result["simulated"] is True
        assert 0.0 <= result["confidence"] <= 1.0

    def test_run_role_dry_run_insufficient_data_when_no_evidence(self):
        """No available evidence -> insufficient_data verdict."""
        evidence = {"self_eval_state": {"available": False, "error": "missing"}}
        result = run_role("risk_officer", "Risk Officer", "Portfolio risk", evidence, dry_run=True)
        
        assert result["verdict"] == "insufficient_data"
        assert result["confidence"] == 0.0

    def test_run_role_dry_run_with_evidence(self):
        """Available evidence -> insufficient_data but with evidence_read."""
        evidence = {"self_eval_state": {"available": True}, "paper_trades": {"available": True}}
        result = run_role("risk_officer", "Risk Officer", "Portfolio risk", evidence, dry_run=True)
        
        assert result["verdict"] == "insufficient_data"
        assert len(result["evidence_read"]) == 2
        assert result["confidence"] > 0.0

    def test_aggregate_verdicts_all_ok(self):
        """All ok -> overall ok."""
        roles = [
            {"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True}
            for i in range(6)
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "ok"
        assert agg["counts"]["ok"] == 6
        assert agg["all_simulated"] is True

    def test_aggregate_verdicts_one_critical(self):
        """One critical -> overall critical."""
        roles = [
            {"role": "r0", "verdict": "critical", "confidence": 0.9, "simulated": True},
            *[{"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True} for i in range(1, 6)],
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "critical"
        assert agg["counts"]["critical"] == 1

    def test_aggregate_verdicts_concern(self):
        """Concerns without critical -> overall concern."""
        roles = [
            {"role": "r0", "verdict": "concern", "confidence": 0.7, "simulated": True},
            *[{"role": f"r{i}", "verdict": "ok", "confidence": 0.8, "simulated": True} for i in range(1, 6)],
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "concern"

    def test_aggregate_verdicts_insufficient_data(self):
        """Mixed insufficient_data -> overall insufficient_data."""
        roles = [
            {"role": "r0", "verdict": "insufficient_data", "confidence": 0.0, "simulated": True},
            {"role": "r1", "verdict": "ok", "confidence": 0.8, "simulated": True},
        ]
        agg = aggregate_verdicts(roles)
        assert agg["overall_verdict"] == "insufficient_data"

    def test_write_artifacts_creates_json_and_md(self):
        """Artifacts written to output directory."""
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "council"
            evidence = {"self_eval_state": {"available": True}}
            roles = [
                {"role": "risk_officer", "role_name": "Risk Officer", "prompt_hash": "abc123",
                 "verdict": "ok", "reasoning": "test", "evidence_read": ["self_eval_state"],
                 "confidence": 0.8, "simulated": True}
            ]
            council_result = {"roles": roles, "aggregate": aggregate_verdicts(roles)}
            
            json_path, md_path = write_artifacts(out_dir, council_result, evidence)
            
            assert json_path.exists()
            assert md_path.exists()
            
            # Validate JSON structure
            data = json.loads(json_path.read_text())
            assert data["council_type"] == "self_eval_weekly"
            assert data["roles_count"] == 6
            assert len(data["roles"]) == 1
            assert "aggregate" in data
            
            # Validate Markdown
            md = md_path.read_text()
            assert "Self-Eval Council" in md
            assert "Risk Officer" in md
            assert "SIMULATED" in md

    def test_load_evidence_returns_dict(self):
        """load_evidence returns dict with expected keys."""
        evidence = load_evidence()
        assert isinstance(evidence, dict)
        assert "self_eval_state" in evidence
        assert "self_eval_payload" in evidence
        assert "strategy_stats" in evidence
        assert "paper_trades" in evidence
        assert "walk_forward" in evidence
        assert "readiness" in evidence

    def test_role_prompt_embeds_evidence(self):
        """Evidence appears in the prompt instead of a dangling reference."""
        prompt = role_prompt(
            "risk_officer",
            "Risk Officer",
            "drawdown",
            {"self_eval": {"state": "insufficient_data"}},
        )
        assert '"state": "insufficient_data"' in prompt
        assert "do not invent values" in prompt

    def test_parse_agent_json_accepts_prose_wrapper(self):
        """A JSON object surrounded by prose is still parsed."""
        parsed = parse_agent_json(
            'Here is my verdict:\n{"verdict":"concern","reasoning":"x","evidence_read":["a"],"confidence":1.7}\nDone.',
            "risk_officer",
        )
        assert parsed["verdict"] == "concern"
        assert parsed["confidence"] == 1.0
        assert parsed["role"] == "risk_officer"

    def test_parse_agent_json_rejects_unknown_verdict(self):
        with pytest.raises(ValueError):
            parse_agent_json('{"verdict":"maybe","confidence":0.5}', "risk_officer")

    def test_run_role_live_uses_runner_output(self):
        """A live role returns the agent verdict, not a simulated one."""
        calls = []

        def runner(prompt):
            calls.append(prompt)
            return '{"verdict":"ok","reasoning":"evidence complete","evidence_read":["self_eval"],"confidence":0.7}'

        result = run_role(
            "risk_officer", "Risk Officer", "drawdown", {"self_eval": {"available": True}}, False, runner
        )
        assert result["verdict"] == "ok"
        assert result["simulated"] is False
        assert result["evidence_read"] == ["self_eval"]
        assert calls and "self_eval" in calls[0]

    def test_run_role_live_failure_blocks(self):
        """Missing agent runtime yields insufficient_data, never a pass."""
        def runner(prompt):
            raise AgentUnavailable("hermes not found on PATH")

        result = run_role(
            "risk_officer", "Risk Officer", "drawdown", {"self_eval": {"available": True}}, False, runner
        )
        assert result["verdict"] == "insufficient_data"
        assert result["simulated"] is False
        assert result["confidence"] == 0.0
        assert "AgentUnavailable" in result["error"] or "hermes" in result["error"]

    def test_aggregate_missing_verdict_is_block(self):
        """An absent verdict must not aggregate as a pass."""
        agg = aggregate_verdicts([{"role": "r0", "confidence": 0.0}])
        assert agg["overall_verdict"] == "insufficient_data"

    def test_run_agent_wraps_invalid_provider_config(self, monkeypatch):
        """A rejected base-URL scheme is an unavailable agent, not a crash."""
        from quant_nanggroe.llm import provider_settings
        from scripts.self_eval_council import run_agent

        def boom():
            raise ValueError("base_url must start with http:// or https://")

        monkeypatch.setattr(provider_settings, "resolve", boom)
        with pytest.raises(AgentUnavailable, match="provider config invalid"):
            run_agent("prompt")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])