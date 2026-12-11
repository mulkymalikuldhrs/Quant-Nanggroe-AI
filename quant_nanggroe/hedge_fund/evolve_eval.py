"""
Independent implementation of generator-based evolve/eval lockstep.

Based on published algorithm descriptions from RD-Agent (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

logger = logging.getLogger(__name__)

TCandidate = TypeVar("TCandidate")
TEvaluation = TypeVar("TEvaluation")


class EvolveEvalError(Exception):
    """Base exception for evolve/eval errors."""
    pass


class ExhaustedError(EvolveEvalError):
    """Raised when generator is exhausted unexpectedly."""
    pass


class MismatchError(EvolveEvalError):
    """Raised when evolve/eval protocol is violated."""
    pass


@dataclass
class Candidate(Generic[TCandidate]):
    """A candidate strategy/solution to evaluate."""
    id: str
    data: TCandidate
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Evaluation(Generic[TEvaluation]):
    """Evaluation result for a candidate."""
    candidate_id: str
    score: float
    metrics: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


class EvolveEvalLockstep(Generic[TCandidate, TEvaluation]):
    """Generator-based evolve/eval lockstep.

    Invariant: the generator yields exactly one candidate per eval request
    and exhausts cleanly.

    Protocol:
    1. Call evolve() to get a generator
    2. For each evaluation request, call next() on generator to get a candidate
    3. Evaluate the candidate
    4. Send evaluation result back via generator.send()
    5. Repeat until generator is exhausted
    """

    def __init__(self, max_candidates: int | None = None):
        self.max_candidates = max_candidates
        self._candidates_generated = 0
        self._evaluations_received = 0
        self._closed = False

    def evolve(self) -> Generator[Candidate[TCandidate], Evaluation[TEvaluation], None]:
        """Generator that yields candidates and receives evaluations.

        Yields:
            Candidate: The next candidate to evaluate

        Receives (via send):
            Evaluation: The evaluation result for the yielded candidate

        Returns:
            None when exhausted
        """
        self._candidates_generated = 0
        self._evaluations_received = 0
        self._closed = False

        while self.max_candidates is None or self._candidates_generated < self.max_candidates:
            candidate = self._generate_candidate()
            if candidate is None:
                # No more candidates
                break

            self._candidates_generated += 1
            logger.debug("Yielding candidate %d: %s", self._candidates_generated, candidate.id)

            # Yield candidate and wait for evaluation
            evaluation = yield candidate

            if evaluation is None:
                raise MismatchError("Evaluation cannot be None")

            if evaluation.candidate_id != candidate.id:
                raise MismatchError(
                    f"Evaluation candidate_id '{evaluation.candidate_id}' "
                    f"doesn't match yielded candidate '{candidate.id}'"
                )

            self._evaluations_received += 1
            self._process_evaluation(candidate, evaluation)

        self._closed = True
        logger.debug("Generator exhausted after %d candidates", self._candidates_generated)
        return

    def _generate_candidate(self) -> Candidate[TCandidate] | None:
        """Generate the next candidate. Override in subclass."""
        return None

    def _process_evaluation(self, candidate: Candidate[TCandidate], evaluation: Evaluation[TEvaluation]) -> None:
        """Process an evaluation result. Override in subclass."""
        pass


class SimpleEvolveEval(EvolveEvalLockstep[TCandidate, TEvaluation]):
    """Simple implementation with a candidate factory and evaluator."""

    def __init__(
        self,
        candidate_factory: Iterator[TCandidate] | list[TCandidate],
        max_candidates: int | None = None
    ):
        super().__init__(max_candidates)
        self._factory = iter(candidate_factory) if not isinstance(candidate_factory, Iterator) else candidate_factory
        self._candidate_id = 0

    def _generate_candidate(self) -> Candidate[TCandidate] | None:
        try:
            data = next(self._factory)
            self._candidate_id += 1
            return Candidate(id=f"cand_{self._candidate_id}", data=data)
        except StopIteration:
            return None


class EvaluationCollector:
    """Collects evaluations from an evolve/eval lockstep."""

    def __init__(self):
        self.evaluations: list[Evaluation] = []
        self.candidates: list[Candidate] = []

    def run(self, lockstep: EvolveEvalLockstep) -> list[Evaluation]:
        """Run the full evolve/eval cycle.

        Invariant: exactly one candidate per eval request, exhausts cleanly.
        """
        gen = lockstep.evolve()

        try:
            # Prime the generator
            candidate = next(gen)
            while candidate is not None:
                self.candidates.append(candidate)

                # Simulate evaluation (in real use, this would be actual evaluation)
                evaluation = self._evaluate(candidate)
                self.evaluations.append(evaluation)

                # Send evaluation back
                try:
                    candidate = gen.send(evaluation)
                except StopIteration:
                    break
        except StopIteration:
            pass

        # Verify invariant
        assert len(self.candidates) == len(self.evaluations), (
            f"Mismatch: {len(self.candidates)} candidates vs {len(self.evaluations)} evaluations"
        )

        return self.evaluations

    def _evaluate(self, candidate: Candidate) -> Evaluation:
        """Override to provide actual evaluation."""
        return Evaluation(candidate_id=candidate.id, score=0.0)


class EvolutionRunner(Generic[TCandidate, TEvaluation]):
    """High-level runner for evolve/eval with custom evaluation function."""

    def __init__(
        self,
        lockstep: EvolveEvalLockstep[TCandidate, TEvaluation],
        evaluator: callable
    ):
        self.lockstep = lockstep
        self.evaluator = evaluator
        self.results: list[tuple[Candidate, Evaluation]] = []

    def run(self) -> list[tuple[Candidate, Evaluation]]:
        """Run the evolution loop.

        Invariant: generator yields exactly one candidate per eval request and exhausts cleanly.
        """
        gen = self.lockstep.evolve()
        self.results = []

        try:
            candidate = next(gen)
            while candidate is not None:
                # Evaluate
                evaluation = self.evaluator(candidate)

                self.results.append((candidate, evaluation))

                # Send back
                try:
                    candidate = gen.send(evaluation)
                except StopIteration:
                    break
        except StopIteration:
            pass

        # Verify invariant
        if self.lockstep._candidates_generated != self.lockstep._evaluations_received:
            raise MismatchError(
                f"Lockstep invariant violated: "
                f"{self.lockstep._candidates_generated} candidates generated "
                f"but {self.lockstep._evaluations_received} evaluations received"
            )

        return self.results


# ──────────────────────────────────────────────────────────────────────
# Strategy-specific implementation for hedge fund
# ──────────────────────────────────────────────────────────────────────

@dataclass
class StrategyCandidate:
    """A strategy candidate for evolution."""
    name: str
    parameters: dict[str, Any]
    code: str | None = None


@dataclass
class StrategyEvaluation:
    """Evaluation of a strategy."""
    candidate_id: str
    sharpe: float
    max_drawdown: float
    total_return: float
    n_trades: int
    metadata: dict[str, Any] = field(default_factory=dict)


class StrategyEvolver(EvolveEvalLockstep[StrategyCandidate, StrategyEvaluation]):
    """Evolve/eval for trading strategies."""

    def __init__(
        self,
        param_space: dict[str, list[Any]],
        max_candidates: int = 100
    ):
        super().__init__(max_candidates)
        self.param_space = param_space
        self._param_names = list(param_space.keys())
        self._param_values = list(param_space.values())
        self._index = 0

    def _generate_candidate(self) -> Candidate[StrategyCandidate] | None:
        if self._index >= self.max_candidates:
            return None

        # Cartesian product grid search
        import itertools
        combos = list(itertools.product(*self._param_values))
        if self._index >= len(combos):
            return None

        combo = combos[self._index]
        params = dict(zip(self._param_names, combo))

        self._index += 1
        return Candidate(
            id=f"strat_{self._index}",
            data=StrategyCandidate(
                name=f"Strategy_{self._index}",
                parameters=params
            )
        )

    def _process_evaluation(
        self,
        candidate: Candidate[StrategyCandidate],
        evaluation: Evaluation[StrategyEvaluation]
    ) -> None:
        logger.info(
            "Strategy %s evaluated: Sharpe=%.2f, DD=%.2f%%, Return=%.2f%%",
            candidate.id,
            evaluation.metrics.get("sharpe", 0),
            evaluation.metrics.get("max_drawdown", 0) * 100,
            evaluation.metrics.get("total_return", 0) * 100
        )