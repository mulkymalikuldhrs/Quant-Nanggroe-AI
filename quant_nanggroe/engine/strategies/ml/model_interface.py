"""ML-augmented strategy base and model interface for QNA."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ModelArtifact:
    model_path: Path
    metadata_path: Path
    trained_at: Optional[datetime] = None
    pair: Optional[str] = None
    feature_names: List[str] = field(default_factory=list)


class BaseMLModel(ABC):
    """Minimal FreqAI-inspired ML interface.

    Subclasses implement fit/predict only; lifecycle is handled by the
    ML-augmented strategy runner.
    """

    def __init__(self, model_path: Optional[Path] = None, metadata_path: Optional[Path] = None):
        self.model_path = Path(model_path) if model_path else None
        self.metadata_path = Path(metadata_path) if metadata_path else None
        self.trained_at: Optional[datetime] = None
        self.feature_names: List[str] = []

    @abstractmethod
    def fit(self, X, y, **kwargs) -> None:
        pass

    @abstractmethod
    def predict(self, X, **kwargs) -> Any:
        pass

    def load(self, artifact: ModelArtifact) -> None:
        self.model_path = artifact.model_path
        self.metadata_path = artifact.metadata_path
        self.trained_at = artifact.trained_at
        self.feature_names = list(artifact.feature_names or [])

    def build_artifact(self) -> ModelArtifact:
        if not self.model_path:
            raise ValueError("model_path is not set; cannot build artifact")
        return ModelArtifact(
            model_path=self.model_path,
            metadata_path=self.metadata_path or self.model_path.with_suffix(".meta.json"),
            trained_at=self.trained_at,
            feature_names=self.feature_names,
        )
