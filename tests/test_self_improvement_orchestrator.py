"""Tests for the weekly KEEP/TUNE/KILL/ARCHIVE self-improvement gate.

Each test pins a decision that could destroy real capital if it fired wrongly.
The ones that matter most are the refusal cases: a strategy with no trades, a
tuning validation that could not run, and a mutation that was validated but
could not be written. In all three the gate must NOT claim it acted.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from quant_nanggroe.engine.agentic.self_improvement import (
    ARCHIVE,
    INSUFFICIENT_DATA,
    KEEP,
    KILL,
    TUNE,
    SelfImprovementOrchestrator,
)
from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
from quant_nanggroe.types.engine import StrategyStatus

# ── Fakes ───────────────────────────────────────────────────────────────────

@dataclass
class _Attempt:
    accepted: bool
    baseline_value: float = 0.10
    mutated_value: float = 0.20
    reason: str = "out-of-sample win"


class _Evolver:
    """Stands in for StrategyEvolver's validation gate."""
    def __init__(self, accepted: bool = True):
        self._accepted = accepted
        self.calls: list[tuple[str, dict, dict]] = []

    def evaluate(self, name, baseline, mutated):
        self.calls.append((name, baseline, mutated))
        return _Attempt(accepted=self._accepted)

    def propose_mutation(self, name, baseline):
        return {**baseline, "lookback": baseline.get("lookback", 20) + 5}


def _card(verdict: str, n: int = 30, expectancy: float = 0.01) -> dict:
    """A scorecard body WITHOUT a strategy name — the caller supplies it."""
    return {"verdict": verdict, "n_trades": n, "expectancy": expectancy}


def _named(name: str, verdict: str, n: int = 30, expectancy: float = 0.01) -> dict:
    return {"strategy": name, "verdict": verdict, "n_trades": n,
            "expectancy": expectancy}


@pytest.fixture
def lifecycle(tmp_path, monkeypatch):
    """A lifecycle manager writing to tmp so no real state file is touched."""
    import quant_nanggroe.engine.strategy_lifecycle as mod

    state = tmp_path / "strategy_lifecycle.json"
    monkeypatch.setattr(mod, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(mod, "_STATE_FILE", state)
    mgr = StrategyLifecycleManager()
    mgr._test_dir = tmp_path          # where this instance's state files live
    return mgr


def _orch(lifecycle, cards, evolver=None, **kw):
    return SelfImprovementOrchestrator(
        scorecard_fn=lambda: {c["strategy"]: c for c in cards},
        lifecycle=lifecycle,
        evolver=evolver,
        state_path=str(Path(kw.pop("state_path", "unused"))),
        **kw,
    )


# ── Archive is a real, terminal state ───────────────────────────────────────

class TestArchive:
    def test_archive_is_a_state_that_exists(self, lifecycle):
        """'disable and archive' had no representation before this."""
        lifecycle.register_strategy("doomed")
        lifecycle.archive("doomed", "retired after tuning failed")

        assert lifecycle.strategies["doomed"].state is StrategyStatus.ARCHIVED
        assert "doomed" in lifecycle.get_archived()
        assert "doomed" not in lifecycle.get_active_strategies()

    def test_archive_is_terminal(self, lifecycle):
        """A later positive reading must not silently un-retire a strategy."""
        lifecycle.register_strategy("doomed")
        lifecycle.archive("doomed", "retired")

        # Recovery logic only promotes from HIBERNATING; verify ARCHIVED cannot
        # be walked back by the manager's own evaluation path.
        s = lifecycle.strategies["doomed"]
        s.expectancy = 5.0
        s.max_drawdown = 0.0
        lifecycle._evaluate_lifecycle("doomed")

        assert lifecycle.strategies["doomed"].state is StrategyStatus.ARCHIVED

    def test_archive_records_why(self, lifecycle):
        lifecycle.register_strategy("doomed")
        lifecycle.archive("doomed", "retired after 2 failed tunes")

        history = lifecycle.strategies["doomed"].state_history
        assert history[-1]["state"] == "ARCHIVED"
        assert "2 failed tunes" in history[-1]["reason"]

    def test_archive_is_idempotent(self, lifecycle):
        lifecycle.register_strategy("doomed")
        lifecycle.archive("doomed", "first")
        lifecycle.archive("doomed", "second")

        archives = [
            h for h in lifecycle.strategies["doomed"].state_history
            if h["state"] == "ARCHIVED"
        ]
        assert len(archives) == 1


# ── The four decisions ──────────────────────────────────────────────────────

class TestDecisions:
    def test_good_strategy_is_kept(self, lifecycle):
        orch = _orch(lifecycle, [_named("good", "PROVEN_GOOD")])
        result = orch.run_review()

        assert result.kept == ["good"]
        assert result.killed == [] and result.archived == []

    def test_untuned_negative_edge_is_disabled_not_archived(self, lifecycle):
        """First failure disables. Archiving immediately would destroy the
        chance to fix a drifting strategy."""
        orch = _orch(lifecycle, [_named("bad", "NEGATIVE_EDGE")])
        result = orch.run_review()

        assert result.killed == ["bad"]
        assert result.archived == []
        assert lifecycle.strategies["bad"].state is StrategyStatus.KILLED

    def test_a_failed_tune_disables_the_strategy(self, lifecycle):
        """A mutation that lost out of sample is evidence AGAINST these
        parameters. Leaving the strategy ACTIVE would keep trading the set
        that was just proven not to work."""
        orch = _orch(
            lifecycle,
            [_named("drifting", "MARGINAL_POSITIVE")],
            evolver=_Evolver(accepted=False),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
        )
        result = orch.run_review()

        assert result.reviewed[0].promoted is False
        assert lifecycle.strategies["drifting"].state is StrategyStatus.KILLED
        assert lifecycle.get_active_strategies() == []

    def test_positive_but_weak_strategy_goes_to_tune_not_keep(self, lifecycle):
        orch = _orch(
            lifecycle,
            [_named("drifting", "MARGINAL_POSITIVE")],
            evolver=_Evolver(),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
        )
        result = orch.run_review()

        assert result.tuned == ["drifting"]
        assert result.kept == [], "a tuned strategy is not 'kept' — it was re-fitted"
        assert result.reviewed[0].promoted is True

    def test_no_data_is_not_a_verdict(self, lifecycle):
        """Killing on zero trades deletes good strategies during quiet weeks."""
        orch = _orch(lifecycle, [_named("quiet", "PROVEN_GOOD", n=0)])
        result = orch.run_review()

        assert result.skipped == ["quiet"]
        assert result.killed == [] and result.archived == [] and result.tuned == []
        assert result.reviewed[0].decision == INSUFFICIENT_DATA


# ── Retirement requires surviving tuning ────────────────────────────────────

class TestRetirement:
    def test_repeated_negative_edge_after_tuning_archives(self, lifecycle):
        """The whole point: failed tunes must accumulate into retirement."""
        applied = []
        orch = _orch(
            lifecycle,
            [_named("hopeless", "NEGATIVE_EDGE")],
            state_path=lifecycle._test_dir / "si.json",
            evolver=_Evolver(accepted=False),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: applied.append(p),
            max_tune_attempts=2,
        )
        # MARGINAL first: tuning is attempted and fails (attempt 1)
        orch._scorecard_fn = lambda: {
            "hopeless": _named("hopeless", "MARGINAL_POSITIVE")
        }
        orch.run_review()
        assert orch.attempts_for("hopeless") == 1
        assert lifecycle.strategies["hopeless"].state is StrategyStatus.KILLED

        # Then NEGATIVE_EDGE with attempt count below the cap → still kill
        orch._scorecard_fn = lambda: {
            "hopeless": _named("hopeless", "NEGATIVE_EDGE")
        }
        r2 = orch.run_review()
        assert r2.killed == ["hopeless"], "one attempt is not enough to retire"
        assert r2.archived == []

        # Second failed tune pushes attempts to 2; the next negative reading
        # is beyond the cap and retires the strategy for good.
        orch._scorecard_fn = lambda: {
            "hopeless": _named("hopeless", "MARGINAL_POSITIVE")
        }
        orch.run_review()
        assert orch.attempts_for("hopeless") == 2

        orch._scorecard_fn = lambda: {
            "hopeless": _named("hopeless", "NEGATIVE_EDGE")
        }
        r4 = orch.run_review()
        assert r4.archived == ["hopeless"]
        assert lifecycle.strategies["hopeless"].state is StrategyStatus.ARCHIVED

    def test_attempt_count_survives_a_restart(self, tmp_path):
        """Losing the counter on restart means a strategy is retried forever
        and can never reach retirement."""
        state = tmp_path / "si.json"
        first = SelfImprovementOrchestrator(
            scorecard_fn=lambda: {}, lifecycle=object(),
            state_path=str(state), max_tune_attempts=2,
        )
        first._tune_attempts["drifter"] = 2
        first._persist_state()

        revived = SelfImprovementOrchestrator(
            scorecard_fn=lambda: {}, lifecycle=object(), state_path=str(state),
        )
        assert revived.attempts_for("drifter") == 2

    def test_a_successful_tune_reactivates_a_killed_strategy(self, lifecycle):
        """A promotion is a state change, not just a parameter write.

        The failed tune below leaves the strategy KILLED. When a later
        mutation beats the baseline, the review reports promoted=True — if the
        lifecycle stayed KILLED, that report would lie about live exposure.
        """
        orch = _orch(
            lifecycle,
            [_named("recovering", "MARGINAL_POSITIVE")],
            state_path=lifecycle._test_dir / "si.json",
            evolver=_Evolver(accepted=False),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
        )
        orch.run_review()
        assert lifecycle.strategies["recovering"].state is StrategyStatus.KILLED

        orch._evolver = _Evolver(accepted=True)
        result = orch.run_review()

        assert result.reviewed[0].promoted is True
        assert lifecycle.strategies["recovering"].state is StrategyStatus.ACTIVE
        assert "recovering" in lifecycle.get_active_strategies()

    def test_archive_is_not_revived_by_a_successful_tune(self, lifecycle):
        """ARCHIVED is absorbing; a later win must not resurrect the record."""
        orch = _orch(
            lifecycle,
            [_named("retired", "MARGINAL_POSITIVE")],
            state_path=lifecycle._test_dir / "si.json",
            evolver=_Evolver(accepted=True),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
        )
        lifecycle.register_strategy("retired")
        lifecycle.archive("retired", "retired earlier")

        orch.run_review()

        assert lifecycle.strategies["retired"].state is StrategyStatus.ARCHIVED

    def test_a_successful_tune_clears_the_retirement_counter(self, tmp_path, lifecycle):
        orch = _orch(
            lifecycle,
            [_named("recovered", "MARGINAL_POSITIVE")],
            state_path=tmp_path / "si.json",
            evolver=_Evolver(accepted=True),
            param_getter=lambda n: {"lookback": 20},
            param_applier=lambda n, p: None,
        )
        orch._tune_attempts["recovered"] = 2
        result = orch.run_review()

        assert orch.attempts_for("recovered") == 0
        assert result.reviewed[0].promoted is True



# ── Evidence must be attributable before it can act ─────────────────────────

class TestAttribution:
    def test_unattributable_evidence_never_disables(self, lifecycle):
        """The scorecard itself reports attributable=False when most rows
        carry a legacy default magic. Acting on that split would disable a
        strategy on trades that may belong to any other — live, 95% of rows
        were unattributable and the review still killed two strategies."""
        orch = _orch(
            lifecycle,
            [{**_named("ghost", "NEGATIVE_EDGE"), "attributable": False}],
        )
        result = orch.run_review()

        assert result.killed == [] and result.archived == []
        assert result.skipped == ["ghost"]
        assert "not attributable" in result.reviewed[0].reason.lower()

    def test_attributable_evidence_still_acts(self, lifecycle):
        """The refusal must not become a blanket no-op."""
        orch = _orch(
            lifecycle,
            [{**_named("real", "NEGATIVE_EDGE"), "attributable": True}],
        )
        result = orch.run_review()

        assert result.killed == ["real"]
        assert lifecycle.strategies["real"].state is StrategyStatus.KILLED


# ── The gate must not claim work it did not do ──────────────────────────────

class TestRefusals:
    def test_a_caller_that_states_nothing_is_refused(self, lifecycle):
        """StrategyEvaluator.review_all calls mark_killed(name, reason) with no
        attribution argument at all. A default of True let that kill straight
        through — the guard existed and did nothing, which is how 14 of the 16
        disabled strategies were disabled. An unstated basis is not an
        established one."""
        lifecycle.mark_killed("evaluator_target", "evaluator: Sharpe -5.02 < 0.5")

        assert lifecycle.strategies["evaluator_target"].state is StrategyStatus.ACTIVE

    def test_an_explicitly_attributable_kill_still_proceeds(self, lifecycle):
        """The refusal must not become a blanket no-op."""
        lifecycle.mark_killed("proven_bad", "n=50 negative edge", attributable=True)

        assert lifecycle.strategies["proven_bad"].state is StrategyStatus.KILLED

    def test_no_evolver_means_no_tune(self, lifecycle):
        """Reporting 'tuned' with no mutation would show attention paid while
        the parameters stayed exactly as they were."""
        orch = _orch(
            lifecycle,
            [_named("drifting", "MARGINAL_POSITIVE")],
            evolver=None,
            param_getter=lambda n: {"lookback": 20},
        )
        result = orch.run_review()

        assert result.tuned == []
        assert result.skipped == ["drifting"]
        assert "evolver" in result.reviewed[0].reason.lower()

    def test_no_mutator_is_refused_not_faked(self, lifecycle):
        class _NoMutate(_Evolver):
            def propose_mutation(self, name, baseline):
                raise RuntimeError("no mutator")

        orch = _orch(
            lifecycle,
            [_named("drifting", "MARGINAL_POSITIVE")],
            evolver=_NoMutate(),
            param_getter=lambda n: {"lookback": 20},
        )
        result = orch.run_review()

        assert result.reviewed[0].promoted is False
        assert orch.attempts_for("drifting") == 0, (
            "a failed mutation proposal is not a failed tuning attempt"
        )

    def test_a_validated_mutation_that_cannot_be_written_is_not_a_promotion(
        self, lifecycle
    ):
        """The evolver said yes; the write failed. Reporting a promotion would
        leave the rejected parameters in place under a 'tuned' label."""
        def _boom(name, params):
            raise OSError("disk full")

        orch = _orch(
            lifecycle,
            [_named("drifting", "MARGINAL_POSITIVE")],
            evolver=_Evolver(accepted=True),
            param_getter=lambda n: {"lookback": 20},
            param_applier=_boom,
        )
        result = orch.run_review()

        assert result.reviewed[0].promoted is False
        assert result.killed == ["drifting"]
        assert lifecycle.get_active_strategies() == [], (
            "a strategy that could not be promoted must not stay in service"
        )
        assert lifecycle.strategies["drifting"].state is StrategyStatus.KILLED

    def test_a_failing_scorecard_is_not_a_clean_review(self, lifecycle):
        """An exception must not read as 'everything is fine'."""
        def _boom():
            raise RuntimeError("journal unreadable")

        orch = SelfImprovementOrchestrator(
            scorecard_fn=_boom, lifecycle=lifecycle,
            state_path=str(lifecycle._test_dir / "si.json"),
        )
        result = orch.run_review()

        assert result.reviewed == []
        assert result.counts["reviewed"] == 0

    def test_missing_collaborators_produce_no_decisions(self):
        """A wired-but-empty orchestrator must not report a clean review."""
        for orch in (
            SelfImprovementOrchestrator(scorecard_fn=None, lifecycle=None),
            SelfImprovementOrchestrator(scorecard_fn=lambda: {}, lifecycle=None),
            SelfImprovementOrchestrator(scorecard_fn=lambda: {}, lifecycle=object()),
        ):
            assert orch.run_review().reviewed == []


# ── Scorecard shapes ────────────────────────────────────────────────────────

class TestScorecardShapes:
    def test_a_mapping_of_cards_is_accepted(self, lifecycle):
        orch = _orch(lifecycle, [_named("good", "PROVEN_GOOD")])
        assert orch.run_review().kept == ["good"]

    def test_the_bulk_envelope_is_unwrapped(self, lifecycle):
        """compute_all_strategies() answers with {"strategies": ...,
        "attribution": ..., "portfolio": ...}. Reading the top level as the
        mapping produced decisions about 'attribution' and 'portfolio' — two
        fake strategies that have no scorecard at all."""
        def _envelope():
            return {
                "strategies": {
                    "good": _named("good", "PROVEN_GOOD"),
                    "bad": _named("bad", "NEGATIVE_EDGE"),
                },
                "attribution": {"attributable": False, "measured_rows": 0},
                "portfolio": {"proven_good": 1, "negative_edge": 1},
            }

        orch = SelfImprovementOrchestrator(
            scorecard_fn=_envelope, lifecycle=lifecycle,
            state_path=str(lifecycle._test_dir / "si.json"),
        )
        result = orch.run_review()

        assert result.counts["reviewed"] == 2, "envelope keys are not strategies"
        assert result.kept == ["good"] and result.killed == ["bad"]

    def test_a_single_card_is_accepted(self, lifecycle):
        orch = SelfImprovementOrchestrator(
            scorecard_fn=lambda: _named("solo", "PROVEN_GOOD"),
            lifecycle=lifecycle,
            state_path=str(lifecycle._test_dir / "si.json"),
        )
        assert orch.run_review().kept == ["solo"]

    def test_a_list_of_cards_is_accepted(self, lifecycle):
        orch = SelfImprovementOrchestrator(
            scorecard_fn=lambda: [_named("a", "PROVEN_GOOD")],
            lifecycle=lifecycle,
            state_path=str(lifecycle._test_dir / "si.json"),
        )
        assert orch.run_review().kept == ["a"]

    def test_a_malformed_scorecard_decides_nothing(self, lifecycle):
        orch = SelfImprovementOrchestrator(
            scorecard_fn=lambda: "not a scorecard",
            lifecycle=lifecycle,
            state_path=str(lifecycle._test_dir / "si.json"),
        )
        assert orch.run_review().reviewed == []


# ── KILL and TUNE stay distinct in the report ───────────────────────────────

class TestReporting:
    def test_counts_reflect_the_decisions(self, lifecycle):
        cards = [
            _named("keepme", "PROVEN_GOOD"),
            _named("killme", "NEGATIVE_EDGE"),
            _named("quiet", "PROVEN_GOOD", n=0),
        ]
        result = _orch(lifecycle, cards).run_review()

        assert result.counts == {
            "reviewed": 3, "kept": 1, "tuned": 0,
            "killed": 1, "archived": 0, "skipped": 1,
        }

    def test_every_decision_is_serialisable(self, lifecycle):
        result = _orch(lifecycle, [_named("good", "PROVEN_GOOD")]).run_review()
        assert result.to_dict()["decisions"][0]["decision"] == KEEP


def test_archive_requires_a_reason(lifecycle):
    """An archive with no reason is an unexplained deletion."""
    import inspect

    sig = inspect.signature(lifecycle.archive)
    assert list(sig.parameters) == ["name", "reason"]
    assert sig.parameters["reason"].default is inspect.Parameter.empty