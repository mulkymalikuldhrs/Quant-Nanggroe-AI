"""Tests for ``quant_nanggroe.engine.agentic`` RD-Agent adapters.

Covers the QNA-owned RD-Agent loop (``RDAgentLoop``), the factor
translation adapter (``RDAgentFactorAdapter``), and the config
feature flag. ``rdagent`` is not installed in CI, so the lazy-import
fail-closed paths are the exercised behavior.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.agentic.rdagent_conf import RDAgentConfig
from quant_nanggroe.engine.agentic.rdagent_loop import (
    FactorCandidate,
    LoopStepResult,
    RDAgentLoop,
    RDAgentLoopError,
)
from quant_nanggroe.engine.factors.rdagent_factor_adapter import (
    QNAFactorCandidate,
    RDAgentFactorAdapter,
    RDAgentFactorAdapterError,
    RDAgentProposal,
)


def test_rdagent_config_disabled_by_default():
    cfg = RDAgentConfig()
    assert cfg.enabled is False
    assert cfg.scen == "quant"


def test_rdagent_config_from_env_respects_flag(monkeypatch):
    monkeypatch.setenv("QNA_RDAGENT_ENABLED", "1")
    cfg = RDAgentConfig.from_env()
    assert cfg.enabled is True


def test_require_rdagent_raises_typed_error_when_unavailable():
    from quant_nanggroe.engine.agentic import rdagent_loop
    with pytest.raises(RDAgentLoopError):
        rdagent_loop.require_rdagent()


def test_loop_propose_fails_closed_when_rdagent_missing():
    loop = RDAgentLoop(RDAgentConfig(enabled=False))
    result = loop.propose()
    assert isinstance(result, LoopStepResult)
    assert result.ok is False
    assert result.stage == "propose"
    assert result.output is None
    assert "rdagent unavailable" in result.reasoning


def test_loop_experiment_fails_closed_when_rdagent_missing():
    loop = RDAgentLoop(RDAgentConfig(enabled=False))
    result = loop.experiment(
        candidates=[FactorCandidate(name="f1", expression="close/100")]
    )
    assert isinstance(result, LoopStepResult)
    assert result.ok is False
    assert result.stage == "experiment"


def test_loop_learn_fails_closed_when_rdagent_missing():
    loop = RDAgentLoop(RDAgentConfig(enabled=False))
    result = loop.learn(results=[{"pnl": 1.0}])
    assert isinstance(result, LoopStepResult)
    assert result.ok is False
    assert result.stage == "learn"


def test_factor_candidate_validate_rejects_empty():
    with pytest.raises(ValueError):
        FactorCandidate(name="", expression="1").validate()
    with pytest.raises(ValueError):
        FactorCandidate(name="f", expression="").validate()


def test_factor_adapter_to_proposal_translates_qna_candidate():
    adapter = RDAgentFactorAdapter()
    candidate = QNAFactorCandidate(
        name="momentum",
        expression="close.pct_change(20)",
        parameters={"window": 20},
    )
    proposal = adapter.to_proposal(candidate)
    assert isinstance(proposal, RDAgentProposal)
    assert proposal.factor_name == "momentum"
    assert proposal.factor_expression == "close.pct_change(20)"
    assert proposal.parameters == {"window": 20}


def test_factor_adapter_to_experiment_input():
    adapter = RDAgentFactorAdapter()
    candidate = QNAFactorCandidate(name="vol", expression="std(close, 10)")
    payload = adapter.to_experiment_input(candidate)
    assert payload["factor_name"] == "vol"
    assert payload["factor_expression"] == "std(close, 10)"


def test_factor_adapter_from_proposal_round_trips():
    adapter = RDAgentFactorAdapter()
    proposal = RDAgentProposal(
        hypothesis="Factor vol captures risk.",
        factor_name="vol",
        factor_expression="std(close, 10)",
        parameters={"window": 10},
    )
    candidate = adapter.from_proposal(proposal)
    assert isinstance(candidate, QNAFactorCandidate)
    assert candidate.name == "vol"
    assert candidate.expression == "std(close, 10)"


def test_factor_adapter_rejects_invalid_candidate():
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.to_proposal(QNAFactorCandidate(name="", expression="1"))


def test_factor_adapter_rejects_none_proposal():
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_proposal(None)


def test_factor_adapter_require_rdagent_raises_typed_error():
    from quant_nanggroe.engine.factors import rdagent_factor_adapter
    with pytest.raises(RDAgentFactorAdapterError):
        rdagent_factor_adapter.require_rdagent()


def test_factor_adapter_submit_to_rdagent_fails_closed():
    adapter = RDAgentFactorAdapter()
    candidate = QNAFactorCandidate(name="m", expression="close/100")
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.submit_to_rdagent(candidate)
