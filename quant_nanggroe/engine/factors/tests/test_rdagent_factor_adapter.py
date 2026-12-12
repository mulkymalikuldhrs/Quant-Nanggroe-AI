"""Tests for ``quant_nanggroe.engine.factors.rdagent_factor_adapter``.

The test environment has no ``rdagent`` package installed, which
lets these tests exercise the fail-closed paths deterministically.
"""

from __future__ import annotations

import sys
import types

import pytest

from quant_nanggroe.engine.factors.rdagent_factor_adapter import (
    QNAFactorCandidate,
    RDAgentFactorAdapter,
    RDAgentFactorAdapterError,
    RDAgentProposal,
    require_rdagent,
)


def _install_fake_rdagent(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    fake = types.ModuleType("rdagent")
    fake.__version__ = "0.0.0-test"
    monkeypatch.setitem(sys.modules, "rdagent", fake)
    return fake


def _valid_candidate() -> QNAFactorCandidate:
    return QNAFactorCandidate(
        name="mom_20_60",
        expression="ts_mean(close, 20) / ts_mean(close, 60) - 1",
        parameters={"window": 20},
    )


def test_valid_factor_translation_to_proposal() -> None:
    adapter = RDAgentFactorAdapter()
    proposal = adapter.to_proposal(_valid_candidate())
    assert isinstance(proposal, RDAgentProposal)
    assert proposal.factor_name == "mom_20_60"
    assert proposal.factor_expression == (
        "ts_mean(close, 20) / ts_mean(close, 60) - 1"
    )
    assert proposal.parameters == {"window": 20}
    assert proposal.hypothesis


def test_valid_factor_translation_to_experiment_input() -> None:
    adapter = RDAgentFactorAdapter()
    experiment_input = adapter.to_experiment_input(_valid_candidate())
    assert experiment_input["factor_name"] == "mom_20_60"
    assert "factor_expression" in experiment_input
    assert experiment_input["parameters"] == {"window": 20}


def test_round_trip_proposal_back_to_candidate() -> None:
    adapter = RDAgentFactorAdapter()
    proposal = adapter.to_proposal(_valid_candidate())
    candidate = adapter.from_proposal(proposal)
    assert candidate.name == "mom_20_60"
    assert candidate.expression == proposal.factor_expression
    assert candidate.parameters == {"window": 20}


def test_round_trip_experiment_output_back_to_candidate() -> None:
    adapter = RDAgentFactorAdapter()
    experiment_input = adapter.to_experiment_input(_valid_candidate())
    candidate = adapter.from_experiment_output(experiment_input)
    assert candidate.name == "mom_20_60"
    assert candidate.parameters == {"window": 20}


def test_invalid_factor_fails_closed_on_to_proposal() -> None:
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.to_proposal(QNAFactorCandidate(name="", expression="close"))
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.to_proposal(QNAFactorCandidate(name="ok", expression="  "))


def test_invalid_factor_fails_closed_on_experiment_input() -> None:
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.to_experiment_input(
            QNAFactorCandidate(name="", expression="close")
        )


def test_empty_factor_fails_closed() -> None:
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.to_proposal(QNAFactorCandidate(name="", expression=""))


def test_empty_batch_fails_closed() -> None:
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.translate_batch([])


def test_invalid_proposal_fails_closed_on_reverse_translation() -> None:
    adapter = RDAgentFactorAdapter()
    bad = RDAgentProposal(
        hypothesis="x", factor_name="", factor_expression="close"
    )
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_proposal(bad)
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_proposal(None)


def test_invalid_experiment_output_fails_closed() -> None:
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_experiment_output({})
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_experiment_output({"factor_name": "x"})
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.from_experiment_output("not-a-dict")


def test_missing_rdagent_fails_closed(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError) as excinfo:
        adapter.submit_to_rdagent(_valid_candidate())
    assert "unavailable" in str(excinfo.value)
    with pytest.raises(RDAgentFactorAdapterError):
        require_rdagent()


def test_submit_to_rdagent_with_fake_package(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    adapter = RDAgentFactorAdapter()
    receipt = adapter.submit_to_rdagent(_valid_candidate())
    assert receipt["submitted"] is True
    assert receipt["factor_name"] == "mom_20_60"
    assert receipt["rdagent_version"] == "0.0.0-test"


def test_invalid_candidate_fails_closed_before_rdagent_call(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    adapter = RDAgentFactorAdapter()
    with pytest.raises(RDAgentFactorAdapterError):
        adapter.submit_to_rdagent(
            QNAFactorCandidate(name="", expression="close")
        )
