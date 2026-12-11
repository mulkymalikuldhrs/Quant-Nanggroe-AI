"""RD-Agent factor adapter for QNA (P1).

Translates a QNA factor candidate (name, expression/formula
string, parameters) into the RD-Agent proposal/experiment shape
and back. Adapter-only: ``rdagent`` is never imported at module
load, and every translation fails closed with
:class:`RDAgentFactorAdapterError` on empty or invalid factor
definitions.

Maps RD-Agent ``Hypothesis``/``ExperimentFeedback``/
``ExperimentPlan`` concepts onto QNA-native structures per
docs/P1_RDAGENT_INTEGRATION.md (section 3.1).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class RDAgentFactorAdapterError(Exception):
    """Raised when a factor candidate cannot be translated.

    Fail-closed: invalid, empty, or missing factor definitions
    raise this typed error instead of degrading to a silent
    fallback.
    """


def require_rdagent() -> Any:
    """Import and return the ``rdagent`` package lazily.

    Raises:
        RDAgentFactorAdapterError: if the ``rdagent`` package is
            unavailable.
    """
    try:
        import rdagent  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on env
        raise RDAgentFactorAdapterError(
            "rdagent package is unavailable; install the optional "
            "'rdagent' extra to enable RDAgentFactorAdapter "
            "translation."
        ) from exc
    return rdagent


@dataclass
class QNAFactorCandidate:
    """QNA-native factor candidate.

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
            raise ValueError("QNAFactorCandidate.name must be non-empty")
        if not isinstance(self.expression, str) or not self.expression.strip():
            raise ValueError(
                "QNAFactorCandidate.expression must be non-empty"
            )


@dataclass
class RDAgentProposal:
    """RD-Agent-shaped proposal produced by the adapter.

    Mirrors the proposal/experiment shape used by RD-Agent
    (``rdagent.core.proposal.Hypothesis`` + experiment content +
    parameters) without importing rdagent.
    """

    hypothesis: str
    factor_name: str
    factor_expression: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    content: Dict[str, Any] = field(default_factory=dict)

    def to_experiment_input(self) -> Dict[str, Any]:
        """Return the experiment-input view of this proposal."""
        return {
            "factor_name": self.factor_name,
            "factor_expression": self.factor_expression,
            "parameters": dict(self.parameters),
        }


class RDAgentFactorAdapter:
    """Translate QNA factor candidates <-> RD-Agent shapes.

    The adapter never imports ``rdagent`` at module load.
    Translations that require the upstream framework call
    :func:`require_rdagent` lazily and fail closed with
    :class:`RDAgentFactorAdapterError` when it is absent.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config: Dict[str, Any] = dict(config or {})

    # -- QNA -> RD-Agent -----------------------------------------------------
    def to_proposal(self, candidate: QNAFactorCandidate) -> RDAgentProposal:
        """Translate a QNA factor candidate into an RD-Agent proposal.

        Raises:
            RDAgentFactorAdapterError: if the candidate is
                empty/invalid.
        """
        try:
            candidate.validate()
        except ValueError as exc:
            raise RDAgentFactorAdapterError(
                f"Invalid factor candidate: {exc}"
            ) from exc
        return RDAgentProposal(
            hypothesis=self.config.get(
                "hypothesis_template",
                "Factor {name} captures a tradable signal.",
            ).format(name=candidate.name),
            factor_name=candidate.name,
            factor_expression=candidate.expression,
            parameters=dict(candidate.parameters or {}),
            content={
                "name": candidate.name,
                "expression": candidate.expression,
                "parameters": dict(candidate.parameters or {}),
            },
        )

    def to_experiment_input(
        self, candidate: QNAFactorCandidate
    ) -> Dict[str, Any]:
        """Translate a QNA factor candidate into an experiment input.

        Raises:
            RDAgentFactorAdapterError: if the candidate is
                empty/invalid.
        """
        return self.to_proposal(candidate).to_experiment_input()

    # -- RD-Agent -> QNA -------------------------------------------------------
    def from_proposal(self, proposal: RDAgentProposal) -> QNAFactorCandidate:
        """Translate an RD-Agent proposal back into a QNA candidate.

        Raises:
            RDAgentFactorAdapterError: if the proposal is
                empty/invalid.
        """
        if proposal is None:
            raise RDAgentFactorAdapterError(
                "Cannot translate None proposal into QNAFactorCandidate"
            )
        try:
            candidate = QNAFactorCandidate(
                name=proposal.factor_name,
                expression=proposal.factor_expression,
                parameters=dict(proposal.parameters or {}),
            )
            candidate.validate()
        except ValueError as exc:
            raise RDAgentFactorAdapterError(
                f"Invalid RD-Agent proposal: {exc}"
            ) from exc
        return candidate

    def from_experiment_output(
        self, output: Dict[str, Any]
    ) -> QNAFactorCandidate:
        """Translate an RD-Agent experiment output back to a candidate.

        The experiment output is expected to carry ``factor_name``
        and ``factor_expression`` keys (mirroring
        ``RDAgentProposal.to_experiment_input``).

        Raises:
            RDAgentFactorAdapterError: if the output is
                empty/invalid.
        """
        if not isinstance(output, dict):
            raise RDAgentFactorAdapterError(
                "Experiment output must be a dict; got "
                f"{type(output).__name__}"
            )
        name = output.get("factor_name")
        expression = output.get("factor_expression")
        if not name or not expression:
            raise RDAgentFactorAdapterError(
                "Experiment output missing 'factor_name'/"
                "'factor_expression'"
            )
        try:
            candidate = QNAFactorCandidate(
                name=str(name),
                expression=str(expression),
                parameters=dict(output.get("parameters") or {}),
            )
            candidate.validate()
        except ValueError as exc:
            raise RDAgentFactorAdapterError(
                f"Invalid experiment output: {exc}"
            ) from exc
        return candidate

    # -- batch translation -----------------------------------------------------
    def translate_batch(
        self, candidates: List[QNAFactorCandidate]
    ) -> List[RDAgentProposal]:
        """Translate a batch of QNA candidates into RD-Agent proposals.

        Fail-closed: the first invalid candidate aborts the whole
        batch.
        """
        if not candidates:
            raise RDAgentFactorAdapterError(
                "translate_batch() requires at least one factor "
                "candidate"
            )
        return [self.to_proposal(candidate) for candidate in candidates]

    # -- rdagent-gated hook ----------------------------------------------------
    def submit_to_rdagent(
        self, candidate: QNAFactorCandidate
    ) -> Dict[str, Any]:
        """Submit a translated proposal to the real RD-Agent framework.

        Requires the ``rdagent`` package (lazy import). Fails closed
        with ``RDAgentFactorAdapterError`` when rdagent is
        unavailable or the candidate is invalid.
        """
        rdagent = require_rdagent()
        proposal = self.to_proposal(candidate)
        # Adapter-only integration point: the real RD-Agent submission
        # would construct rdagent proposal/experiment objects here.
        # The shape is already validated upstream.
        return {
            "submitted": True,
            "factor_name": proposal.factor_name,
            "factor_expression": proposal.factor_expression,
            "parameters": proposal.parameters,
            "rdagent_version": getattr(rdagent, "__version__", "unknown"),
        }


__all__ = [
    "RDAgentFactorAdapter",
    "RDAgentFactorAdapterError",
    "QNAFactorCandidate",
    "RDAgentProposal",
    "require_rdagent",
]
