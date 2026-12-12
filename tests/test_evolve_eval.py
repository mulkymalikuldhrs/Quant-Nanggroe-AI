"""
Tests for D12: generator-based evolve/eval lockstep.
"""

import pytest

from quant_nanggroe.hedge_fund.evolve_eval import (
    Candidate,
    Evaluation,
    EvaluationCollector,
    EvolutionRunner,
    EvolveEvalLockstep,
    ExhaustedError,
    MismatchError,
    SimpleEvolveEval,
    StrategyCandidate,
    StrategyEvaluation,
    StrategyEvolver,
)


class TestEvolveEvalLockstep:
    """Test the base EvolveEvalLockstep invariants."""

    def test_yields_one_candidate_per_eval(self):
        """Invariant: generator yields exactly one candidate per eval request."""
        candidates = [1, 2, 3]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)
        collector = EvaluationCollector()

        evaluations = collector.run(lockstep)

        assert len(collector.candidates) == 3
        assert len(evaluations) == 3
        assert len(collector.candidates) == len(evaluations)

    def test_exhausts_cleanly(self):
        """Invariant: generator exhausts cleanly."""
        candidates = [1, 2]
        lockstep = SimpleEvolveEval(candidates, max_candidates=2)

        gen = lockstep.evolve()
        candidate1 = next(gen)
        eval1 = Evaluation(candidate_id=candidate1.id, score=1.0)
        candidate2 = gen.send(eval1)
        eval2 = Evaluation(candidate_id=candidate2.id, score=2.0)

        with pytest.raises(StopIteration):
            gen.send(eval2)

    def test_mismatched_candidate_id_raises(self):
        """Mismatched candidate_id raises MismatchError."""
        candidates = [1]
        lockstep = SimpleEvolveEval(candidates, max_candidates=1)

        gen = lockstep.evolve()
        candidate = next(gen)

        # Send evaluation with wrong candidate_id
        wrong_eval = Evaluation(candidate_id="wrong_id", score=1.0)

        with pytest.raises(MismatchError):
            gen.send(wrong_eval)

    def test_none_evaluation_raises(self):
        """None evaluation raises MismatchError."""
        candidates = [1]
        lockstep = SimpleEvolveEval(candidates, max_candidates=1)

        gen = lockstep.evolve()
        candidate = next(gen)

        with pytest.raises(MismatchError):
            gen.send(None)


class TestSimpleEvolveEval:
    """Test SimpleEvolveEval."""

    def test_generates_exact_number_of_candidates(self):
        candidates = [1, 2, 3, 4, 5]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)
        collector = EvaluationCollector()

        evaluations = collector.run(lockstep)

        assert len(collector.candidates) == 3
        assert [c.data for c in collector.candidates] == [1, 2, 3]

    def test_no_max_candidates_generates_all(self):
        candidates = [1, 2, 3]
        lockstep = SimpleEvolveEval(candidates)  # No max
        collector = EvaluationCollector()

        evaluations = collector.run(lockstep)

        assert len(collector.candidates) == 3

    def test_candidate_ids_are_unique(self):
        candidates = [1, 2, 3]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)
        collector = EvaluationCollector()

        collector.run(lockstep)

        ids = [c.id for c in collector.candidates]
        assert len(ids) == len(set(ids))


class TestEvolutionRunner:
    """Test EvolutionRunner with custom evaluator."""

    def test_runner_collects_results(self):
        def evaluator(candidate):
            return Evaluation(candidate_id=candidate.id, score=candidate.data * 2)

        candidates = [1, 2, 3]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)
        runner = EvolutionRunner(lockstep, evaluator)

        results = runner.run()

        assert len(results) == 3
        for candidate, evaluation in results:
            assert evaluation.candidate_id == candidate.id
            assert evaluation.score == candidate.data * 2

    def test_runner_verifies_invariant(self):
        """Runner verifies the lockstep invariant."""
        def evaluator(candidate):
            return Evaluation(candidate_id=candidate.id, score=1.0)

        candidates = [1, 2]
        lockstep = SimpleEvolveEval(candidates, max_candidates=2)
        runner = EvolutionRunner(lockstep, evaluator)

        results = runner.run()
        assert len(results) == 2


class TestStrategyEvolver:
    """Test StrategyEvolver for hedge fund."""

    def test_generates_strategy_candidates(self):
        param_space = {
            "lookback": [10, 20, 30],
            "threshold": [0.5, 1.0],
        }
        evolver = StrategyEvolver(param_space, max_candidates=4)
        collector = EvaluationCollector()

        evaluations = collector.run(evolver)

        assert len(collector.candidates) == 4
        for candidate in collector.candidates:
            assert isinstance(candidate.data, StrategyCandidate)
            assert "lookback" in candidate.data.parameters
            assert "threshold" in candidate.data.parameters

    def test_candidate_parameters_from_space(self):
        param_space = {"param1": ["a", "b"], "param2": [1, 2]}
        evolver = StrategyEvolver(param_space, max_candidates=4)
        collector = EvaluationCollector()

        collector.run(evolver)

        params_set = set()
        for candidate in collector.candidates:
            params_set.add((candidate.data.parameters["param1"], candidate.data.parameters["param2"]))

        # Should have 4 combinations from grid
        assert len(params_set) == 4


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_exactly_one_candidate_per_eval(self):
        """The lockstep refuses to hand out candidate N+1 before eval N arrives.

        A bare ``next()`` resumes the generator with ``None``, which the module
        docstring defines as a protocol violation. Asserting the raise is the
        positive form of "exactly one outstanding candidate per evaluation":
        the only way to obtain the next candidate is to send the previous one's
        evaluation, so a caller cannot get two candidates into flight.
        """
        candidates = [1, 2, 3]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)

        gen = lockstep.evolve()
        candidate1 = next(gen)
        assert candidate1.data == 1

        # Resuming without an evaluation is the documented violation. A
        # generator that raises is closed (PEP 342), so this generator is now
        # spent -- the violation is terminal, which is why the happy path below
        # needs a fresh one.
        with pytest.raises(MismatchError, match="Evaluation cannot be None"):
            next(gen)
        with pytest.raises(StopIteration):
            next(gen)

        # Sending the evaluation is what advances the protocol.
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)
        gen = lockstep.evolve()
        candidate1 = next(gen)
        candidate2 = gen.send(Evaluation(candidate_id=candidate1.id, score=1.0))
        assert candidate2.data == 2
        assert lockstep._evaluations_received == 1

    def test_generator_exhausts_after_max_candidates(self):
        """The generator stops at max_candidates even when more are available.

        ``send()`` returns the NEXT candidate, so after the third yield the
        generator has emitted exactly ``max_candidates`` and the following
        resume must exhaust rather than emit a fourth.
        """
        candidates = [1, 2, 3, 4, 5]
        lockstep = SimpleEvolveEval(candidates, max_candidates=3)

        gen = lockstep.evolve()
        c1 = next(gen)
        c2 = gen.send(Evaluation(candidate_id=c1.id, score=1.0))
        c3 = gen.send(Evaluation(candidate_id=c2.id, score=1.0))
        assert (c1.data, c2.data, c3.data) == (1, 2, 3)

        # Third evaluation closes the loop; nothing may follow it.
        with pytest.raises(StopIteration):
            gen.send(Evaluation(candidate_id=c3.id, score=1.0))

        assert lockstep._candidates_generated == 3
        assert lockstep._closed is True

    def test_evaluation_candidate_id_matches(self):
        """If evaluation candidate_id doesn't match, invariant violated."""
        candidates = [1]
        lockstep = SimpleEvolveEval(candidates, max_candidates=1)

        gen = lockstep.evolve()
        candidate = next(gen)

        # Try to send mismatched evaluation
        with pytest.raises(MismatchError):
            gen.send(Evaluation(candidate_id="different_id", score=1.0))


if __name__ == "__main__":
    pytest.main([__file__, "-v"])