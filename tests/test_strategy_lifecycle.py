"""Admission lifecycle states for the strategy registry.

The defect this file pins: lifecycle state was a free-form mutation. A caller
could write any string, or move a strategy backwards, and the only guard was an
"ARCHIVED is absorbing" early return. These tests hold the registry to an
explicit state enum and transition table, with evidence gates on promotion and
an atomic ledger: a rejected transition must leave the file byte-identical.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from quant_nanggroe.engine.strategies import registry as registry_mod
from quant_nanggroe.engine.strategies.base import Strategy
from quant_nanggroe.engine.strategies.registry import (
    ALLOWED_TRANSITIONS,
    GateEvidence,
    InvalidLifecycleTransition,
    LifecycleEvidenceRejected,
    LifecycleRegistryError,
    LifecycleStage,
    StrategyLifecycleRegistry,
    StrategyRegistry,
    UnknownLifecycleStage,
)

CANDIDATE = LifecycleStage.CANDIDATE
PAPER = LifecycleStage.PAPER
LIVE = LifecycleStage.LIVE
RETIRED = LifecycleStage.RETIRED


# ── Fixtures / helpers ──────────────────────────────────────────────────────

@pytest.fixture
def ledger(tmp_path: Path) -> StrategyLifecycleRegistry:
    """An isolated ledger; no real paper_state file is touched."""
    return StrategyLifecycleRegistry(tmp_path / "paper_state" / "strategy_registry.json")


def _evidence(gate: str = "paper", passed: bool = True, **overrides) -> GateEvidence:
    payload = {
        "gate": gate,
        "passed": passed,
        "reviewed_by": "risk-committee",
        "source": "walk_forward:alpha",
        "metrics": {"oos_profit_factor": 1.42, "oos_trades": 240},
    }
    payload.update(overrides)
    return GateEvidence(**payload)


def _advance(ledger: StrategyLifecycleRegistry, name: str, target: LifecycleStage) -> None:
    """Walk the legal path until ``name`` sits at ``target``."""
    ledger.admit(name, reason="submitted for admission")
    if target is CANDIDATE:
        return
    ledger.transition(name, PAPER, reason="paper window passed", evidence=_evidence("paper"))
    if target is PAPER:
        return
    ledger.transition(name, LIVE, reason="OOS gate passed", evidence=_evidence("live"))
    if target is LIVE:
        return
    ledger.transition(name, RETIRED, reason="edge decayed after 2 tuning rounds")


def _bytes(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _assert_rejected_unchanged(
    ledger: StrategyLifecycleRegistry,
    name: str,
    before: bytes | None,
    stage_before: LifecycleStage | None,
    error: type[BaseException],
    **transition_kwargs,
) -> None:
    with pytest.raises(error):
        ledger.transition(name, **transition_kwargs)
    assert _bytes(ledger.path) == before, "a rejected transition rewrote the ledger"
    assert ledger.stage(name) is stage_before, "a rejected transition moved the state"
    assert not list(ledger.path.parent.glob("*.tmp")), "a rejected transition left a temp file"


# ── Legal path ─────────────────────────────────────────────────────────────

class TestLegalPath:
    def test_candidate_to_paper_to_live_to_retired(self, ledger):
        _advance(ledger, "alpha", RETIRED)

        assert ledger.stage("alpha") is RETIRED
        # The record survives a fresh process (new object, same file).
        assert StrategyLifecycleRegistry(ledger.path).stage("alpha") is RETIRED

    def test_each_step_is_auditable(self, ledger):
        _advance(ledger, "alpha", RETIRED)

        data = json.loads(ledger.path.read_text(encoding="utf-8"))
        entry = data["strategies"]["alpha"]
        assert [row["to"] for row in entry["history"]] == [
            "candidate", "paper", "live", "retired",
        ]
        assert all(row["reason"] for row in entry["history"])
        live_row = next(row for row in entry["history"] if row["to"] == "live")
        assert live_row["gate"] == "live"
        assert live_row["reviewed_by"] == "risk-committee"
        assert live_row["metrics"]["oos_trades"] == 240

    def test_retirement_needs_only_a_reason(self, ledger):
        """Closing a failed strategy must not need positive gate evidence."""
        _advance(ledger, "alpha", LIVE)

        ledger.transition("alpha", RETIRED, reason="failed after 2 tuning rounds")

        assert ledger.stage("alpha") is RETIRED

    def test_ledger_exposes_the_transition_table(self):
        assert ALLOWED_TRANSITIONS[CANDIDATE] == frozenset({PAPER, RETIRED})
        assert ALLOWED_TRANSITIONS[PAPER] == frozenset({LIVE, CANDIDATE, RETIRED})
        assert ALLOWED_TRANSITIONS[LIVE] == frozenset({PAPER, RETIRED})
        assert ALLOWED_TRANSITIONS[RETIRED] == frozenset()


# ── Illegal transitions ────────────────────────────────────────────────────

class TestIllegalTransitions:
    @pytest.mark.parametrize(
        "source,target",
        [
            (RETIRED, LIVE),
            (RETIRED, PAPER),
            (RETIRED, CANDIDATE),
            (LIVE, CANDIDATE),
            (CANDIDATE, LIVE),
            (CANDIDATE, CANDIDATE),
            (PAPER, PAPER),
            (LIVE, LIVE),
        ],
    )
    def test_unlisted_transition_is_rejected_byte_identically(self, ledger, source, target):
        name = "alpha"
        _advance(ledger, name, source)
        before = _bytes(ledger.path)
        stage_before = ledger.stage(name)

        _assert_rejected_unchanged(
            ledger,
            name,
            before,
            stage_before,
            InvalidLifecycleTransition,
            new_stage=target,
            reason="attempted move",
            evidence=_evidence("live" if target is LIVE else "review"),
        )

    @pytest.mark.parametrize("source", [CANDIDATE, PAPER, RETIRED])
    def test_any_state_to_live_with_a_failing_gate_is_rejected(self, ledger, source):
        """No state reaches LIVE on evidence whose gate did not pass.

        CANDIDATE and RETIRED never reach LIVE because the table forbids the
        edge outright; PAPER is the only legal edge and its failing gate is
        refused by the evidence check.
        """
        name = "alpha"
        _advance(ledger, name, source)
        before = _bytes(ledger.path)
        stage_before = ledger.stage(name)
        failing = GateEvidence(
            gate="live",
            passed=False,
            reviewed_by="risk-committee",
            source="walk_forward:alpha",
            metrics={"oos_profit_factor": 0.91, "oos_trades": 240},
        )

        _assert_rejected_unchanged(
            ledger,
            name,
            before,
            stage_before,
            LifecycleRegistryError,
            new_stage=LIVE,
            reason="promote on failing gate",
            evidence=failing,
        )

    def test_unknown_state_string_is_rejected(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        for bogus in ("LIVE", "production", 7, None):
            _assert_rejected_unchanged(
                ledger,
                name,
                before,
                PAPER,
                UnknownLifecycleStage,
                new_stage=bogus,
                reason="bogus state",
                evidence=_evidence("live"),
            )


# ── Evidence gates ─────────────────────────────────────────────────────────

class TestEvidenceGates:
    def test_missing_evidence_blocks_promotion(self, ledger):
        name = "alpha"
        ledger.admit(name, reason="submitted")
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, CANDIDATE, LifecycleEvidenceRejected,
            new_stage=PAPER, reason="promote without evidence",
        )

    def test_missing_evidence_blocks_live_promotion(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleEvidenceRejected,
            new_stage=LIVE, reason="promote without evidence",
        )

    def test_failing_gate_blocks_live_promotion(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleEvidenceRejected,
            new_stage=LIVE,
            reason="promote on failing gate",
            evidence=_evidence("live", passed=False),
        )

    def test_paper_evidence_cannot_cross_the_live_gate(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleEvidenceRejected,
            new_stage=LIVE,
            reason="paper evidence used for live",
            evidence=_evidence("paper"),
        )

    def test_evidence_without_measurements_is_not_evidence(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleEvidenceRejected,
            new_stage=LIVE,
            reason="empty metrics",
            evidence=_evidence("live", metrics={}),
        )

    def test_plain_dict_is_not_a_gate_evidence_object(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleEvidenceRejected,
            new_stage=LIVE,
            reason="dict instead of GateEvidence",
            evidence={"gate": "live", "passed": True},
        )

    def test_transition_requires_a_reason(self, ledger):
        name = "alpha"
        _advance(ledger, name, PAPER)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, PAPER, LifecycleRegistryError,
            new_stage=LIVE, reason="   ", evidence=_evidence("live"),
        )

    def test_demotion_from_live_requires_review_evidence(self, ledger):
        """Leaving LIVE is a reviewed act, not an unreviewed rollback."""
        name = "alpha"
        _advance(ledger, name, LIVE)
        before = _bytes(ledger.path)

        _assert_rejected_unchanged(
            ledger, name, before, LIVE, LifecycleEvidenceRejected,
            new_stage=PAPER, reason="demote without review",
        )

        ledger.transition(
            name, PAPER, reason="demoted after drift review", evidence=_evidence("review")
        )
        assert ledger.stage(name) is PAPER


# ── Admission / corrupt ledger ─────────────────────────────────────────────

class TestAdmissionAndCorruption:
    def test_transition_for_unadmitted_strategy_is_rejected(self, ledger):
        with pytest.raises(LifecycleRegistryError):
            ledger.transition("ghost", PAPER, reason="promote", evidence=_evidence("paper"))
        assert ledger.stage("ghost") is None

    def test_admission_is_one_shot(self, ledger):
        ledger.admit("alpha", reason="first")
        before = _bytes(ledger.path)
        with pytest.raises(LifecycleRegistryError):
            ledger.admit("alpha", reason="second")
        assert _bytes(ledger.path) == before
        assert ledger.stage("alpha") is CANDIDATE

    def test_unknown_persisted_state_fails_closed(self, ledger):
        ledger.path.parent.mkdir(parents=True, exist_ok=True)
        ledger.path.write_text(
            json.dumps({
                "version": 1,
                "strategies": {"alpha": {"stage": "LIVE", "history": []}},
            }),
            encoding="utf-8",
        )
        before = _bytes(ledger.path)

        with pytest.raises(UnknownLifecycleStage):
            ledger.stage("alpha")
        with pytest.raises(UnknownLifecycleStage):
            ledger.transition("alpha", PAPER, reason="x", evidence=_evidence("review"))
        assert _bytes(ledger.path) == before, "a corrupt ledger must never be rewritten"

    def test_malformed_registry_fails_closed(self, ledger):
        ledger.path.parent.mkdir(parents=True, exist_ok=True)
        ledger.path.write_text("{not json", encoding="utf-8")
        before = _bytes(ledger.path)

        with pytest.raises(LifecycleRegistryError):
            ledger.admit("alpha", reason="new")
        assert _bytes(ledger.path) == before

    def test_writes_are_atomic_and_leave_no_temp_files(self, ledger):
        _advance(ledger, "alpha", PAPER)
        assert ledger.path.exists()
        assert not list(ledger.path.parent.glob("*.tmp"))


# ── Registry wiring: RETIRED cannot be instantiated ────────────────────────

class TestRetiredIsTerminal:
    def test_retired_strategy_is_neither_viable_nor_instantiable(
        self, ledger, tmp_path, monkeypatch
    ):
        class _Dummy(Strategy):
            name = "dummy-lifecycle"

            def generate_signal(self, data, **kwargs):  # pragma: no cover - not called
                return None

        monkeypatch.setattr(registry_mod, "_registry", {_Dummy.name: _Dummy})
        monkeypatch.setattr(registry_mod, "strategy_lifecycle_registry", ledger)
        monkeypatch.setattr(registry_mod, "_EVOLVED_DEFAULTS_PATH", tmp_path / "evolved.json")

        _advance(ledger, _Dummy.name, LIVE)
        assert _Dummy.name in StrategyRegistry.viable_strategies()
        assert isinstance(StrategyRegistry.create(_Dummy.name), _Dummy)

        ledger.transition(_Dummy.name, RETIRED, reason="terminal")

        assert StrategyRegistry.viable_strategies() == []
        assert StrategyRegistry.create(_Dummy.name) is None
        assert StrategyRegistry.create_all() == {}
