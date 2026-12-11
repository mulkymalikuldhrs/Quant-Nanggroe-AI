"""Tests for ``quant_nanggroe.engine.agentic.rdagent_loop``.

The test environment has no ``rdagent`` package installed, which
lets these tests exercise the fail-closed paths deterministically.
"""

from __future__ import annotations

import sys
import types

import pytest

from quant_nanggroe.engine.agentic.rdagent_loop import (
    FactorCandidate,
    LoopStepResult,
    RDAgentLoop,
    RDAgentLoopError,
    require_rdagent,
)


def _install_fake_rdagent(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    """Install a fake ``rdagent`` package so lazy imports succeed."""
    fake = types.ModuleType("rdagent")
    fake.__version__ = "0.0.0-test"
    monkeypatch.setitem(sys.modules, "rdagent", fake)
    return fake


def test_require_rdagent_raises_when_unavailable(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    with pytest.raises(RDAgentLoopError) as excinfo:
        require_rdagent()
    assert "unavailable" in str(excinfo.value)


def test_require_rdagent_returns_package_when_available(monkeypatch) -> None:
    fake = _install_fake_rdagent(monkeypatch)
    assert require_rdagent() is fake


def test_propose_fails_closed_without_rdagent(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    loop = RDAgentLoop()
    result = loop.propose()
    assert isinstance(result, LoopStepResult)
    assert result.ok is False
    assert result.stage == "propose"
    assert result.output is None
    assert "rdagent unavailable" in result.reasoning


def test_experiment_fails_closed_without_rdagent(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    loop = RDAgentLoop()
    # Seed a pending proposal so the empty-input guard passes
    # and the rdagent gate is the failure point under test.
    loop.state.proposals.append(
        FactorCandidate(name="f", expression="close / open")
    )
    result = loop.experiment()
    assert result.ok is False
    assert result.stage == "experiment"
    assert result.output is None
    assert "rdagent unavailable" in result.reasoning


def test_learn_fails_closed_without_rdagent(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    loop = RDAgentLoop()
    # Seed a stored experiment result so the empty-input guard
    # passes and the rdagent gate is the failure point under test.
    loop.state.experiment_results.append({"factor": "f", "metrics": {}})
    result = loop.learn()
    assert result.ok is False
    assert result.stage == "learn"
    assert result.output is None
    assert "rdagent unavailable" in result.reasoning


def test_experiment_fails_closed_on_empty_candidates(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    # No candidates passed and no pending proposals: experiment() cannot
    # proceed. The step must fail closed (ok=False) rather than fabricate
    # a result.
    result = loop.experiment(candidates=[])
    assert result.ok is False
    assert result.stage == "experiment"


def test_learn_fails_closed_on_empty_results(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    # No results passed and no stored experiment results: learn() cannot
    # proceed. The step must fail closed (ok=False).
    result = loop.learn(results=[])
    assert result.ok is False
    assert result.stage == "learn"


def test_experiment_fails_closed_on_invalid_candidate(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    bad = FactorCandidate(name="", expression="close / open")
    result = loop.experiment(candidates=[bad])
    assert result.ok is False
    assert "rejected input" in result.reasoning


def test_propose_experiment_learn_sequence(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    loop.config.factor_pool = [
        {
            "name": "mom_20_60",
            "expression": "ts_mean(close, 20) / ts_mean(close, 60) - 1",
        }
    ]
    propose_result = loop.propose()
    assert propose_result.ok is True
    candidates = propose_result.output
    assert isinstance(candidates, list) and len(candidates) == 1
    assert candidates[0].name == "mom_20_60"

    experiment_result = loop.experiment(candidates=candidates)
    assert experiment_result.ok is True
    records = experiment_result.output
    assert records[0]["factor"] == "mom_20_60"

    learn_result = loop.learn(results=records)
    assert learn_result.ok is True
    assert loop.state.iteration == 1


def test_run_raises_when_step_fails(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "rdagent", None)
    loop = RDAgentLoop()
    with pytest.raises(RDAgentLoopError) as excinfo:
        loop.run(iterations=1)
    assert "aborted at stage 'propose'" in str(excinfo.value)


def test_run_completes_full_cycle(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    # Seed the QNA-owned factor pool so propose() generates candidates
    # for the experiment/learn stages.
    loop.config.factor_pool = [
        {"name": "default_factor", "expression": "close / open"}
    ]
    trace = loop.run(iterations=1)
    assert [step.stage for step in trace] == [
        "propose",
        "experiment",
        "learn",
    ]
    assert all(step.ok for step in trace)
    assert loop.get_state()["iteration"] == 1


def test_run_rejects_invalid_iterations(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop()
    with pytest.raises(RDAgentLoopError):
        loop.run(iterations=0)


def test_factor_candidate_validation() -> None:
    with pytest.raises(ValueError):
        FactorCandidate(name="", expression="close").validate()
    with pytest.raises(ValueError):
        FactorCandidate(name="ok", expression="").validate()
    FactorCandidate(name="ok", expression="close / open").validate()


def test_loop_state_snapshot(monkeypatch) -> None:
    _install_fake_rdagent(monkeypatch)
    loop = RDAgentLoop(prompt="custom prompt")
    assert loop.prompt == "custom prompt"
    snapshot = loop.get_state()
    assert snapshot["iteration"] == 0
    assert snapshot["prompt"] == "custom prompt"
