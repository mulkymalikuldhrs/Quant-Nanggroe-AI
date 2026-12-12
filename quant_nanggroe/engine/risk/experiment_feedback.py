"""ExperimentFeedback: immutable decision object for walk-forward verdicts.

Records accept/reject/retry decisions with reason and metrics.

Invariant: Cannot be constructed without a reason.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional


class Decision(Enum):
    """Walk-forward experiment decision."""
    ACCEPT = "accept"
    REJECT = "reject"
    RETRY = "retry"


@dataclass(frozen=True)
class ExperimentFeedback:
    """Immutable decision object for walk-forward experiment verdict.
    
    Attributes:
        decision: ACCEPT, REJECT, or RETRY
        reason: Human-readable reason for the decision (REQUIRED, non-empty)
        metrics: Dictionary of quantitative metrics supporting the decision
        timestamp: When the decision was made (ISO format string)
        experiment_id: Optional identifier for the experiment
        fold: Optional fold number for cross-validation
        metadata: Additional arbitrary metadata
        
    Invariant: Cannot be constructed without a non-empty reason.
    """
    decision: Decision
    reason: str
    metrics: Dict[str, float] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    experiment_id: Optional[str] = None
    fold: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        # Validate reason is non-empty
        if not self.reason or not self.reason.strip():
            raise ValueError("reason is required and must be non-empty")
        
        # Validate decision is a Decision enum
        if not isinstance(self.decision, Decision):
            raise TypeError(f"decision must be Decision enum, got {type(self.decision)}")
        
        # Validate metrics values are numeric
        for k, v in self.metrics.items():
            if not isinstance(v, (int, float)):
                raise TypeError(f"metric '{k}' must be numeric, got {type(v)}")
    
    @property
    def is_accept(self) -> bool:
        """True if decision is ACCEPT."""
        return self.decision == Decision.ACCEPT
    
    @property
    def is_reject(self) -> bool:
        """True if decision is REJECT."""
        return self.decision == Decision.REJECT
    
    @property
    def is_retry(self) -> bool:
        """True if decision is RETRY."""
        return self.decision == Decision.RETRY
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "decision": self.decision.value,
            "reason": self.reason,
            "metrics": self.metrics,
            "timestamp": self.timestamp,
            "experiment_id": self.experiment_id,
            "fold": self.fold,
            "metadata": self.metadata,
        }
    
    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), indent=2)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ExperimentFeedback':
        """Deserialize from dictionary."""
        return cls(
            decision=Decision(data["decision"]),
            reason=data["reason"],
            metrics=data.get("metrics", {}),
            timestamp=data.get("timestamp", datetime.utcnow().isoformat() + "Z"),
            experiment_id=data.get("experiment_id"),
            fold=data.get("fold"),
            metadata=data.get("metadata", {}),
        )
    
    @classmethod
    def from_json(cls, json_str: str) -> 'ExperimentFeedback':
        """Deserialize from JSON string."""
        return cls.from_dict(json.loads(json_str))
    
    def with_metrics(self, **metrics) -> 'ExperimentFeedback':
        """Return new feedback with additional metrics."""
        new_metrics = {**self.metrics, **metrics}
        return ExperimentFeedback(
            decision=self.decision,
            reason=self.reason,
            metrics=new_metrics,
            timestamp=self.timestamp,
            experiment_id=self.experiment_id,
            fold=self.fold,
            metadata=self.metadata,
        )
    
    def with_metadata(self, **metadata) -> 'ExperimentFeedback':
        """Return new feedback with additional metadata."""
        new_metadata = {**self.metadata, **metadata}
        return ExperimentFeedback(
            decision=self.decision,
            reason=self.reason,
            metrics=self.metrics,
            timestamp=self.timestamp,
            experiment_id=self.experiment_id,
            fold=self.fold,
            metadata=new_metadata,
        )


def create_feedback(
    decision: Decision,
    reason: str,
    **metrics,
) -> ExperimentFeedback:
    """Factory function for creating ExperimentFeedback.
    
    Args:
        decision: ACCEPT, REJECT, or RETRY
        reason: Required reason string
        **metrics: Keyword arguments for metrics
        
    Returns:
        ExperimentFeedback instance
        
    Raises:
        ValueError: If reason is empty
    """
    return ExperimentFeedback(decision=decision, reason=reason, metrics=metrics)


__all__ = [
    "Decision",
    "ExperimentFeedback",
    "create_feedback",
]