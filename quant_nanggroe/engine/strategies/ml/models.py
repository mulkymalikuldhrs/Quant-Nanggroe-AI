"""ML model implementations for QNA.

Includes:
- XGBoost return regression model
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.ml.model_interface import BaseMLModel, ModelArtifact

try:
    from xgboost import XGBRegressor  # type: ignore

    _HAS_XGBOOST = True
except Exception:  # pragma: no cover - optional dependency
    _HAS_XGBOOST = False

logger = logging.getLogger(__name__)


class XGBoostReturnModel(BaseMLModel):
    """Return-prediction model using XGBoost."""

    def __init__(self, model_path: Optional[Path] = None, metadata_path: Optional[Path] = None):
        super().__init__(model_path=model_path, metadata_path=metadata_path)
        self.params: Dict[str, Any] = {}
        if _HAS_XGBOOST:
            self.model = XGBRegressor()
        else:
            try:
                from sklearn.linear_model import Ridge  # type: ignore

                self.model = Ridge()
                logger.info("XGBoost unavailable; Ridge fallback active")
            except Exception as exc:  # pragma: no cover
                raise RuntimeError("ML model requires xgboost or scikit-learn") from exc

    def fit(self, X, y, **kwargs) -> None:
        X_df = self._to_frame(X)
        y_s = pd.Series(y, index=X_df.index)
        self.model.fit(X_df, y_s, **kwargs)
        self.feature_names = [str(c) for c in X_df.columns]

    def predict(self, X, **kwargs) -> np.ndarray:
        X_df = self._to_frame(X)
        return np.asarray(self.model.predict(X_df, **kwargs))

    def save(self, path: Optional[Path] = None) -> Path:
        path = Path(path or self.model_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if _HAS_XGBOOST:
            self.model.save_model(str(path))
        else:
            try:
                import joblib  # type: ignore

                joblib.dump(self.model, path)
            except Exception as exc:
                raise RuntimeError("Cannot save ML model without joblib") from exc
        self.model_path = path
        meta_path = self.metadata_path or path.with_suffix(".meta.json")
        meta_path.write_text(
            json.dumps(
                {
                    "trained_at": datetime.now().isoformat(),
                    "feature_names": self.feature_names,
                    "params": self.params,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        self.metadata_path = meta_path
        return path

    def load(self, artifact: ModelArtifact) -> None:
        super().load(artifact)
        if _HAS_XGBOOST:
            self.model.load_model(str(artifact.model_path))
        else:
            try:
                import joblib  # type: ignore

                self.model = joblib.load(artifact.model_path)
            except Exception as exc:
                raise RuntimeError("Cannot load ML model without joblib") from exc

    def _to_frame(self, X) -> pd.DataFrame:
        if isinstance(X, pd.DataFrame):
            return X
        return pd.DataFrame(X)
