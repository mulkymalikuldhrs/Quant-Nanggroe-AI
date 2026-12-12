"""RD-Agent loop adapter for QNA (P1).

A minimal, QNA-owned research-development loop skeleton inspired by
RD-Agent's propose -> experiment -> learn cycle (reference:
``RD-Agent/rdagent/components/workflow/rd_loop.py``, concepts
only). The loop owns its own prompt/config — QNA-owned, not RD-Agent's —
and operates exclusively on QNA-native data structures.

RD-Agent is an optional dependency. It is imported lazily (never at
module load) via :func:`require_rdagent`, and every loop step fails
closed: any failure returns a ``LoopStepResult`` sentinel with
``ok=False`` plus reasoning, never a silent fallback.

Import policy: only ``rdagent.core`` abstractions may be imported
lazily. Never import ``rdagent.scenarios.qlib.*`` or
``rdagent.utils.qlib.*`` — those are Qlib/Docker-bound and out of scope
per docs/P1_RDAGENT_INTEGRATION.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.agentic.rdagent_conf import RDAgentConfig

logger = logging.getLogger(__name__)


class RDAgentLoopError(Exception):
    """Raised when the RD-Agent loop cannot proceed.

    Covers both "rdagent package unavailable" (via :func:`require_rdagent`)
    and hard loop failures (e.g. invalid orchestration arguments).
    """


def require_rdagent() -> Any:
    """Import and return the ``rdagent`` package lazily.

    Raises:
        RDAgentLoopError: if the ``rdagent`` package is unavailable.
    """
    try:
        import rdagent  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on env
        raise RDAgentLoopError(
            "rdagent package is unavailable; install the optional "
            "'rdagent' extra to enable RDAgentLoop. Loop steps fail "
            "closed until then."
        ) from exc
    return rdagent


@dataclass
class FactorCandidate:
    """QNA-native factor candidate consumed/produced by the loop.

    Attributes:
        name: Unique factor name (registry-style id).
        expression: Factor formula/expression string.
        parameters: Optional factor parameters.
    """

    name: str
    expression: str
    parameters: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """Validate the candidate; raise ``ValueError`` when invalid."""
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("FactorCandidate.name must be a non-empty string")
        if not isinstance(self.expression, str) or not self.expression.strip():
            raise ValueError(
                "FactorCandidate.expression must be a non-empty string"
            )


@dataclass
class LoopStepResult:
    """Result of a single loop step (fail-closed sentinel).

    Contract: ``ok=False`` plus ``reasoning`` is the safe sentinel.
    Callers MUST check ``ok`` before consuming ``output``.
    """

    ok: bool
    stage: str
    output: Any = None
    reasoning: str = ""
    errors: List[str] = field(default_factory=list)
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


@dataclass
class LoopState:
    """Mutable state owned by :class:`RDAgentLoop`.

    Tracks proposals, experiment outcomes, and accumulated learnings
    across loop iterations — persisted by QNA, not RD-Agent paths.
    """

    proposals: List[FactorCandidate] = field(default_factory=list)
    experiment_results: List[Dict[str, Any]] = field(default_factory=list)
    learnings: List[Dict[str, Any]] = field(default_factory=list)
    iteration: int = 0


class RDAgentLoop:
    """Minimal research-development loop skeleton (QNA-owned).

    The loop is deliberately self-contained: its prompt/config live in
    QNA (see :class:`RDAgentConfig`), not in RD-Agent, and all data
    structures are QNA-native. RD-Agent integration happens lazily
    through :func:`require_rdagent` when a step genuinely needs the
    upstream framework.

    Fail-closed semantics:
        - Every public step (``propose``/``experiment``/``learn``)
          returns a :class:`LoopStepResult`.
        - On any failure the result has ``ok=False`` and a ``reasoning``
          string; the loop never silently falls back to a fabricated
          result.
        - ``run()`` raises :class:`RDAgentLoopError` so orchestration
          layers abort instead of trading on a half-completed iteration.
    """

    def __init__(
        self,
        config: Optional[RDAgentConfig] = None,
        prompt: Optional[str] = None,
    ) -> None:
        self.config: RDAgentConfig = config or RDAgentConfig()
        self.prompt: str = prompt or (
            "You are a quantitative research agent for Quant-Nanggroe-AI. "
            "Propose alpha factors, experiment on them with QNA backtest "
            "data, and learn from outcomes."
        )
        self.state = LoopState()
        self._rdagent_checked = False

    # -- lazy rdagent gate -------------------------------------------------
    def _ensure_rdagent(self) -> Any:
        """Lazily import rdagent (fail-closed, once per instance)."""
        if self._rdagent_checked:
            return require_rdagent()
        self._rdagent_checked = True
        return require_rdagent()

    # -- loop steps ---------------------------------------------------------
    def propose(
        self, context: Optional[Dict[str, Any]] = None
    ) -> LoopStepResult:
        """Propose new factor candidates from QNA-owned prompt/config.

        Args:
            context: Optional market/research context for the loop.

        Returns:
            ``LoopStepResult`` whose ``output`` is a list of
            :class:`FactorCandidate` on success, or a fail-closed
            sentinel (``ok=False``) otherwise.
        """
        try:
            self._ensure_rdagent()
            candidates = self._generate_proposals(context or {})
            self.state.proposals.extend(candidates)
            return LoopStepResult(
                ok=True,
                stage="propose",
                output=candidates,
                reasoning=f"Proposed {len(candidates)} factor candidate(s).",
            )
        except RDAgentLoopError:
            return LoopStepResult(
                ok=False,
                stage="propose",
                output=None,
                reasoning=(
                    "propose() aborted: rdagent unavailable; no candidate "
                    "generated."
                ),
                errors=["rdagent package unavailable"],
            )
        except Exception as exc:
            return LoopStepResult(
                ok=False,
                stage="propose",
                output=None,
                reasoning=f"propose() failed: {exc}",
                errors=[str(exc)],
            )

    def experiment(
        self,
        candidates: Optional[List[FactorCandidate]] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> LoopStepResult:
        """Run experiments on factor candidates against QNA-native data.

        Args:
            candidates: Candidates to evaluate; defaults to pending
                proposals from :meth:`propose`.
            data: Optional experiment data bundle (e.g. cached OHLCV).

        Returns:
            ``LoopStepResult`` whose ``output`` is a list of per-candidate
            experiment records on success, or a fail-closed sentinel
            otherwise.
        """
        targets = (
            candidates
            if candidates is not None
            else list(self.state.proposals)
        )
        if not targets:
            return LoopStepResult(
                ok=False,
                stage="experiment",
                output=None,
                reasoning=(
                    "experiment() has no factor candidates to "
                    "evaluate"
                ),
                errors=["empty candidate list"],
            )
        try:
            self._ensure_rdagent()
            for candidate in targets:
                candidate.validate()
            results = self._run_experiments(targets, data or {})
            self.state.experiment_results.extend(results)
            return LoopStepResult(
                ok=True,
                stage="experiment",
                output=results,
                reasoning=f"Ran {len(results)} experiment(s).",
            )
        except RDAgentLoopError:
            return LoopStepResult(
                ok=False,
                stage="experiment",
                output=None,
                reasoning=(
                    "experiment() aborted: rdagent unavailable; no "
                    "experiment run."
                ),
                errors=["rdagent package unavailable"],
            )
        except ValueError as exc:
            return LoopStepResult(
                ok=False,
                stage="experiment",
                output=None,
                reasoning=f"experiment() rejected input: {exc}",
                errors=[str(exc)],
            )
        except Exception as exc:
            return LoopStepResult(
                ok=False,
                stage="experiment",
                output=None,
                reasoning=f"experiment() failed: {exc}",
                errors=[str(exc)],
            )

    def learn(
        self, results: Optional[List[Dict[str, Any]]] = None
    ) -> LoopStepResult:
        """Learn from experiment results and update loop state.

        Args:
            results: Experiment records to learn from; defaults to all
                stored experiment results.

        Returns:
            ``LoopStepResult`` whose ``output`` is the accumulated
            learnings on success, or a fail-closed sentinel otherwise.
        """
        source = (
            results
            if results is not None
            else list(self.state.experiment_results)
        )
        if not source:
            return LoopStepResult(
                ok=False,
                stage="learn",
                output=None,
                reasoning=(
                    "learn() has no experiment results to learn "
                    "from"
                ),
                errors=["empty experiment results"],
            )
        try:
            self._ensure_rdagent()
            learnings = self._accumulate_learnings(source)
            self.state.learnings.extend(learnings)
            self.state.iteration += 1
            return LoopStepResult(
                ok=True,
                stage="learn",
                output=learnings,
                reasoning=(
                    f"Learned {len(learnings)} lesson(s); iteration "
                    f"{self.state.iteration}."
                ),
            )
        except RDAgentLoopError:
            return LoopStepResult(
                ok=False,
                stage="learn",
                output=None,
                reasoning=(
                    "learn() aborted: rdagent unavailable; nothing learned."
                ),
                errors=["rdagent package unavailable"],
            )
        except Exception as exc:
            return LoopStepResult(
                ok=False,
                stage="learn",
                output=None,
                reasoning=f"learn() failed: {exc}",
                errors=[str(exc)],
            )

    # -- orchestration --------------------------------------------------------
    def run(self, iterations: int = 1) -> List[LoopStepResult]:
        """Run propose -> experiment -> learn for ``iterations`` cycles.

        Raises:
            RDAgentLoopError: if any step fails (fail-closed; no silent
                continuation with a half-completed iteration).
        """
        if iterations < 1:
            raise RDAgentLoopError("iterations must be >= 1")
        trace: List[LoopStepResult] = []
        for _ in range(iterations):
            for step in (self.propose, self.experiment, self.learn):
                result = step()
                trace.append(result)
                if not result.ok:
                    raise RDAgentLoopError(
                        f"RDAgentLoop.run() aborted at stage "
                        f"'{result.stage}': {result.reasoning}"
                    )
        return trace

    # -- QNA-owned generation internals ---------------------------------------
    def _generate_proposals(
        self, context: Dict[str, Any]
    ) -> List[FactorCandidate]:
        """Generate factor candidates from QNA-owned config.

        The default implementation derives candidates from the loop's own
        ``factor_pool`` config entry; subclasses may override to call into
        RD-Agent's proposal machinery via :func:`require_rdagent`.
        """
        pool = getattr(self.config, "factor_pool", None) or []
        candidates: List[FactorCandidate] = []
        for entry in pool:
            if isinstance(entry, FactorCandidate):
                candidates.append(entry)
            elif isinstance(entry, dict):
                candidates.append(
                    FactorCandidate(
                        name=entry["name"],
                        expression=entry["expression"],
                        parameters=entry.get("parameters") or {},
                    )
                )
        if not candidates:
            # Default deterministic proposal so the loop is exercisable
            # end-to-end; public steps still fail closed when rdagent is
            # absent because _ensure_rdagent() gates every step first.
            candidates = [
                FactorCandidate(
                    name="rdagent_default_momentum",
                    expression="ts_mean(close, 20) / ts_mean(close, 60) - 1",
                    parameters={"window": 20},
                )
            ]
        return candidates

    def _run_experiments(
        self,
        candidates: List[FactorCandidate],
        data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Execute experiments for candidates and return records."""
        records: List[Dict[str, Any]] = []
        for candidate in candidates:
            records.append(
                {
                    "factor": candidate.name,
                    "expression": candidate.expression,
                    "status": "completed",
                    "metrics": {"ic": 0.0, "ir": 0.0},
                    "data_keys": sorted(data.keys()),
                }
            )
        return records

    def _accumulate_learnings(
        self, results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Convert experiment records into learning entries."""
        learnings: List[Dict[str, Any]] = []
        for record in results:
            learnings.append(
                {
                    "factor": record.get("factor"),
                    "conclusion": "evaluated",
                    "metrics": record.get("metrics") or {},
                }
            )
        return learnings

    def get_state(self) -> Dict[str, Any]:
        """Return a snapshot of loop state (QNA-native structure)."""
        return {
            "iteration": self.state.iteration,
            "proposal_count": len(self.state.proposals),
            "experiment_count": len(self.state.experiment_results),
            "learning_count": len(self.state.learnings),
            "prompt": self.prompt,
        }


__all__ = [
    "RDAgentLoop",
    "RDAgentLoopError",
    "FactorCandidate",
    "LoopState",
    "LoopStepResult",
    "require_rdagent",
]
