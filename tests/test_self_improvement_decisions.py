"""Tests for the persisted cadence + decision log (T2b.5).

These tests drive real decisions through the SelfImprovementOrchestrator and
assert that the JSONL log is written with the actual decision that was made.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from quant_nanggroe.engine.agentic.self_improvement import (
    ARCHIVE,
    DEFAULT_MAX_TUNE_ATTEMPTS,
    INSUFFICIENT_DATA,
    KEEP,
    KILL,
    TUNE,
    SelfImprovementOrchestrator,
    StrategyDecision,
    _atomic_append_jsonl,
    load_cadence_epoch,
    log_decision,
    persist_cadence_epoch,
    read_decisions,
)
from quant_nanggroe.types.engine import StrategyStatus

# ── Fakes ───────────────────────────────────────────────────────────────────

@dataclass
class _Attempt:
    accepted: bool
    baseline_value: float
    mutated_value: float
    reason: str = "out-of-sample win"


class _Evolver:
    """Stands in for StrategyEvolver's validation gate."""
    def __init__(self, accept: bool, baseline: float = 0.01, mutated: float = 0.02):
        self._accept = accept
        self._baseline = baseline
        self._mutated = mutated

    def evaluate(self, name: str, baseline_params: dict, mutated_params: dict) -> _Attempt:
        return _Attempt(accepted=self._accept, baseline_value=self._baseline, mutated_value=self._mutated)

    def propose_mutation(self, name: str, baseline_params: dict) -> dict:
        return {**baseline_params, "lookback": baseline_params.get("lookback", 20) + 5}


class _Lifecycle:
    """A lifecycle manager writing to tmp so no real state file is touched."""
    def __init__(self, tmp_path: Path):
        self.strategies: dict[str, StrategyStatus] = {}
        self._archive_called: list[str] = []
        self._kill_called: list[tuple[str, bool]] = []  # (name, attributable)

    def mark_killed(self, name: str, reason: str, attributable: bool = True) -> None:
        if not attributable:
            return
        self.strategies[name] = StrategyStatus.KILLED
        self._kill_called.append((name, attributable))

    def archive(self, name: str, reason: str) -> None:
        self._archive_called.append(name)
        self.strategies[name] = StrategyStatus.KILLED  # archive is terminal

    @property
    def archived(self) -> list[str]:
        return self._archive_called


def _card(verdict: str, n: int = 30, expectancy: float = 0.01, attributable: bool = True) -> dict:
    """A scorecard body WITHOUT a strategy name — the caller supplies it."""
    return {"verdict": verdict, "n_trades": n, "expectancy": expectancy, "attributable": attributable}


def _named(name: str, verdict: str, n: int = 30, expectancy: float = 0.01, attributable: bool = True) -> dict:
    return {"strategy": name, "verdict": verdict, "n_trades": n, "expectancy": expectancy, "attributable": attributable}


def _orch(lifecycle, cards, evolver=None, param_getter=None, param_applier=None, state_path=None, decision_log_path=None, **kw):
    def scorecard_fn():
        return cards
    return SelfImprovementOrchestrator(
        scorecard_fn=scorecard_fn,
        lifecycle=lifecycle,
        evolver=evolver,
        param_getter=param_getter,
        param_applier=param_applier,
        state_path=state_path,
        decision_log_path=decision_log_path,
        **kw,
    )


def _read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").strip().split("\n")
    return [json.loads(line) for line in lines if line.strip()]


# ── Test log_decision function directly ─────────────────────────────────────

def test_log_decision_writes_jsonl(tmp_path):
    log_path = tmp_path / "decisions.jsonl"
    log_decision(
        log_path,
        strategy="test_strat",
        decision=KEEP,
        verdict="PROVEN_GOOD",
        reason="test reason",
        n_trades=10,
        expectancy=0.02,
        tune_attempts=0,
    )
    records = _read_log(log_path)
    assert len(records) == 1
    r = records[0]
    assert r["strategy"] == "test_strat"
    assert r["decision"] == KEEP
    assert r["verdict"] == "PROVEN_GOOD"
    assert r["reason"] == "test reason"
    assert r["n_trades"] == 10
    assert r["expectancy"] == 0.02
    assert r["tune_attempts"] == 0
    assert "timestamp" in r


def test_log_decision_appends_not_overwrites(tmp_path):
    log_path = tmp_path / "decisions.jsonl"
    log_decision(log_path, strategy="s1", decision=KEEP, verdict="PROVEN_GOOD", reason="r1", n_trades=10, expectancy=0.01, tune_attempts=0)
    log_decision(log_path, strategy="s2", decision=KILL, verdict="NEGATIVE_EDGE", reason="r2", n_trades=20, expectancy=-0.01, tune_attempts=1)
    records = _read_log(log_path)
    assert len(records) == 2
    assert records[0]["strategy"] == "s1"
    assert records[1]["strategy"] == "s2"


def test_log_decision_fail_closed_on_unwritable(tmp_path):
    import sys
    if sys.platform == "win32":
        pytest.skip("chmod-based read-only test not reliable on Windows")
    log_path = tmp_path / "readonly" / "decisions.jsonl"
    # Make parent dir read-only
    log_path.parent.mkdir()
    log_path.parent.chmod(0o555)
    try:
        with pytest.raises(PermissionError):
            log_decision(log_path, strategy="s1", decision=KEEP, verdict="PROVEN_GOOD", reason="r", n_trades=10, expectancy=0.01, tune_attempts=0)
    finally:
        log_path.parent.chmod(0o755)


def test_atomic_append_jsonl_crash_safe(tmp_path):
    log_path = tmp_path / "decisions.jsonl"
    _atomic_append_jsonl(log_path, {"a": 1})
    _atomic_append_jsonl(log_path, {"b": 2})
    records = _read_log(log_path)
    assert len(records) == 2
    assert records[0] == {"a": 1}
    assert records[1] == {"b": 2}


def test_read_decisions_returns_last_n_and_skips_corrupt(tmp_path):
    log_path = tmp_path / "decisions.jsonl"
    for i in range(5):
        _atomic_append_jsonl(log_path, {"i": i})
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write("{not json}\n")
    _atomic_append_jsonl(log_path, {"i": 5})
    records = read_decisions(log_path, limit=2)
    assert [r["i"] for r in records] == [4, 5]


def test_cadence_epoch_survives_restart(tmp_path):
    path = tmp_path / "cadence.json"
    assert load_cadence_epoch(path) == 0.0
    persist_cadence_epoch(1700000000.0, path)
    assert load_cadence_epoch(path) == 1700000000.0


def test_cadence_state_malformed_is_never_reviewed(tmp_path):
    path = tmp_path / "cadence.json"
    path.write_text("{broken", encoding="utf-8")
    assert load_cadence_epoch(path) == 0.0


def test_pipeline_loads_persisted_cadence(monkeypatch, tmp_path):
    from quant_nanggroe.engine.agentic import autonomous as autonomous_mod
    from quant_nanggroe.engine.agentic import self_improvement as si

    path = tmp_path / "cadence.json"
    persist_cadence_epoch(1700000000.0, path)
    monkeypatch.setattr(si, "load_cadence_epoch", lambda: load_cadence_epoch(path))
    pipeline = autonomous_mod.AutonomousPipeline()
    assert pipeline._last_self_improvement == 1700000000.0


# ── The four decisions ──────────────────────────────────────────────────────

class TestDecisions:
    def test_good_strategy_is_kept_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        orch = _orch(lifecycle, [_named("good", "PROVEN_GOOD", n=30, expectancy=0.02)], decision_log_path=log_path)
        result = orch.run_review()

        assert result.counts["kept"] == 1
        assert result.reviewed[0].decision == KEEP

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "good"
        assert r["decision"] == KEEP
        assert r["verdict"] == "PROVEN_GOOD"
        assert "Positive edge retained" in r["reason"]
        assert r["n_trades"] == 30

    def test_marginal_strategy_tunes_and_logs(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        evolver = _Evolver(accept=True, baseline=0.01, mutated=0.025)
        orch = _orch(
            lifecycle,
            [_named("marginal", "MARGINAL_POSITIVE", n=30, expectancy=0.005)],
            evolver=evolver,
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
            decision_log_path=log_path,
        )
        result = orch.run_review()

        assert result.counts["tuned"] == 1
        assert result.reviewed[0].decision == TUNE
        assert result.reviewed[0].promoted is True

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "marginal"
        assert r["decision"] == TUNE
        assert r["verdict"] == "MARGINAL_POSITIVE"
        assert r["promoted"] is True
        assert "0.0100 -> 0.0250" in r["reason"] or "0.0100 -> 0.025" in r["reason"]

    def test_failed_tune_is_killed_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        evolver = _Evolver(accept=False, baseline=0.01, mutated=0.005)
        orch = _orch(
            lifecycle,
            [_named("drifting", "NEUTRAL", n=30, expectancy=0.0)],
            evolver=evolver,
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
            decision_log_path=log_path,
        )
        result = orch.run_review()

        # Failed tune -> KILL
        assert result.counts["killed"] == 1
        assert result.reviewed[0].decision == KILL
        assert result.reviewed[0].promoted is False

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "drifting"
        assert r["decision"] == KILL
        assert r["verdict"] == "NEUTRAL"
        assert r["promoted"] is False
        assert "did not beat baseline" in r["reason"]

    def test_negative_edge_first_time_killed_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        orch = _orch(lifecycle, [_named("bad", "NEGATIVE_EDGE", n=30, expectancy=-0.02)], decision_log_path=log_path)
        result = orch.run_review()

        assert result.counts["killed"] == 1
        assert result.reviewed[0].decision == KILL

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "bad"
        assert r["decision"] == KILL
        assert r["verdict"] == "NEGATIVE_EDGE"
        assert "Negative edge over 30 trades" in r["reason"]

    def test_negative_edge_after_max_tunes_is_archived_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        # Pre-populate tune attempts to max
        state_path = tmp_path / "si_state.json"
        state_path.write_text(json.dumps({"tune_attempts": {"dead": DEFAULT_MAX_TUNE_ATTEMPTS}, "max_tune_attempts": DEFAULT_MAX_TUNE_ATTEMPTS, "updated": 0}))
        orch = _orch(lifecycle, [_named("dead", "NEGATIVE_EDGE", n=30, expectancy=-0.02)], state_path=state_path, decision_log_path=log_path)
        result = orch.run_review()

        assert result.counts["archived"] == 1
        assert result.reviewed[0].decision == ARCHIVE

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "dead"
        assert r["decision"] == ARCHIVE
        assert r["verdict"] == "NEGATIVE_EDGE"
        assert "retired" in r["reason"].lower()

    def test_insufficient_data_is_skipped_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        orch = _orch(lifecycle, [_named("quiet", "PROVEN_GOOD", n=0, expectancy=0.05)], decision_log_path=log_path)
        result = orch.run_review()

        assert result.counts["skipped"] == 1
        assert result.reviewed[0].decision == INSUFFICIENT_DATA

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "quiet"
        assert r["decision"] == INSUFFICIENT_DATA
        assert "not enough evidence" in r["reason"]

    def test_unattributable_evidence_is_insufficient_and_logged(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        orch = _orch(lifecycle, [_named("ghost", "NEGATIVE_EDGE", n=30, expectancy=-0.02, attributable=False)], decision_log_path=log_path)
        result = orch.run_review()

        assert result.counts["skipped"] == 1
        assert result.reviewed[0].decision == INSUFFICIENT_DATA

        records = _read_log(log_path)
        assert len(records) == 1
        r = records[0]
        assert r["strategy"] == "ghost"
        assert r["decision"] == INSUFFICIENT_DATA
        assert "attributable" in r["reason"].lower()


# ── Negative control: no decision when no review happens ───────────────────

class TestNegativeControls:
    def test_no_scorecard_fn_produces_no_log(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        orch = SelfImprovementOrchestrator(scorecard_fn=None, lifecycle=lifecycle, decision_log_path=log_path)
        result = orch.run_review()

        assert result.reviewed == []
        assert not log_path.exists()

    def test_no_lifecycle_produces_no_log(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        def scorecard_fn():
            return [_named("test", "PROVEN_GOOD", n=30)]
        orch = SelfImprovementOrchestrator(scorecard_fn=scorecard_fn, lifecycle=None, decision_log_path=log_path)
        result = orch.run_review()

        assert result.reviewed == []
        assert not log_path.exists()

    def test_empty_scorecard_produces_no_log(self, tmp_path):
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        def scorecard_fn():
            return []
        orch = SelfImprovementOrchestrator(scorecard_fn=scorecard_fn, lifecycle=lifecycle, decision_log_path=log_path)
        result = orch.run_review()

        assert result.reviewed == []
        assert not log_path.exists()

    def test_log_not_written_when_no_decision_made(self, tmp_path):
        """When scorecard returns no strategies, no log file should be created."""
        lifecycle = _Lifecycle(tmp_path)
        log_path = tmp_path / "decisions.jsonl"
        def scorecard_fn():
            return {}
        orch = SelfImprovementOrchestrator(scorecard_fn=scorecard_fn, lifecycle=lifecycle, decision_log_path=log_path)
        result = orch.run_review()

        assert result.reviewed == []
        # Log file should not exist because no decisions were made
        assert not log_path.exists()


# ── Persistence across restarts ────────────────────────────────────────────

class TestPersistence:
    def test_tune_attempts_persist_across_orchestrator_instances(self, tmp_path):
        state_path = tmp_path / "si_state.json"
        log_path = tmp_path / "decisions.jsonl"

        lifecycle1 = _Lifecycle(tmp_path)
        evolver = _Evolver(accept=False)
        orch1 = _orch(
            lifecycle1,
            [_named("persist", "NEUTRAL", n=30)],
            evolver=evolver,
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
            state_path=state_path,
            decision_log_path=log_path,
        )
        orch1.run_review()

        # New orchestrator, same state file
        lifecycle2 = _Lifecycle(tmp_path)
        orch2 = _orch(
            lifecycle2,
            [_named("persist", "NEUTRAL", n=30)],
            evolver=evolver,
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
            state_path=state_path,
            decision_log_path=log_path,
        )
        result2 = orch2.run_review()
        # Second failed tune should be attempt 2 (after first run stored 1)
        assert result2.reviewed[0].tune_attempts == 2

        records = _read_log(log_path)
        assert len(records) == 2
        assert records[0]["tune_attempts"] == 1
        assert records[1]["tune_attempts"] == 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))