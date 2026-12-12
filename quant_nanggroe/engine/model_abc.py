"""
Independent implementation of Model ABC contract (fit/predict with shapes and dtype expectations).

Based on published algorithm descriptions from qlib (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

import numpy as np

logger = logging.getLogger(__name__)

TFeatures = TypeVar("TFeatures")
TTarget = TypeVar("TTarget")
TPrediction = TypeVar("TPrediction")


class ModelNotFittedError(Exception):
    """Raised when predict is called before fit.

    Invariant: calling predict before fit raises this named error.
    """

    def __init__(self, model_name: str = "Model"):
        super().__init__(f"{model_name} must be fitted before calling predict. Call fit() first.")


@dataclass
class ModelInfo:
    """Metadata about a fitted model."""
    name: str
    fitted: bool = False
    n_features: int | None = None
    feature_names: list[str] | None = None
    n_samples: int | None = None
    target_dtype: str | None = None
    prediction_dtype: str | None = None
    extra: dict[str, Any] | None = None


class ModelABC(ABC, Generic[TFeatures, TTarget, TPrediction]):
    """Abstract base class for models with fit/predict contract.

    Invariants:
    - Calling predict before fit raises ModelNotFittedError
    - fit/predict validate shapes and dtypes
    """

    def __init__(self, name: str | None = None):
        self.name = name or self.__class__.__name__
        self._fitted = False
        self._info = ModelInfo(name=self.name)

    @property
    def is_fitted(self) -> bool:
        """Whether the model has been fitted."""
        return self._fitted

    @property
    def info(self) -> ModelInfo:
        """Get model metadata."""
        return self._info

    @abstractmethod
    def fit(self, X: TFeatures, y: TTarget, **kwargs: Any) -> "ModelABC":
        """Fit the model.

        Args:
            X: Features array-like of shape (n_samples, n_features)
            y: Target array-like of shape (n_samples,) or (n_samples, n_targets)
            **kwargs: Additional fitting parameters

        Returns:
            self (for method chaining)
        """
        pass

    @abstractmethod
    def predict(self, X: TFeatures, **kwargs: Any) -> TPrediction:
        """Predict using the fitted model.

        Args:
            X: Features array-like of shape (n_samples, n_features)
            **kwargs: Additional prediction parameters

        Returns:
            Predictions array-like of shape (n_samples,) or (n_samples, n_targets)

        Raises:
            ModelNotFittedError: If called before fit()
        """
        pass

    def _validate_fitted(self) -> None:
        """Validate that the model is fitted. Raises ModelNotFittedError if not."""
        if not self._fitted:
            raise ModelNotFittedError(self.name)

    def _validate_input_shape(self, X: np.ndarray, expected_features: int | None = None) -> None:
        """Validate input array shape."""
        if X.ndim != 2:
            raise ValueError(f"Expected 2D array, got {X.ndim}D array with shape {X.shape}")
        if expected_features is not None and X.shape[1] != expected_features:
            raise ValueError(
                f"Expected {expected_features} features, got {X.shape[1]}"
            )

    def _validate_target_shape(self, y: np.ndarray, n_samples: int | None = None) -> None:
        """Validate target array shape."""
        if y.ndim not in (1, 2):
            raise ValueError(f"Expected 1D or 2D target array, got {y.ndim}D with shape {y.shape}")
        if n_samples is not None and y.shape[0] != n_samples:
            raise ValueError(f"Target has {y.shape[0]} samples, expected {n_samples}")

    def _set_fitted_info(
        self,
        n_features: int,
        feature_names: list[str] | None = None,
        n_samples: int | None = None,
        target_dtype: np.dtype | None = None,
        prediction_dtype: np.dtype | None = None,
        **extra: Any
    ) -> None:
        """Update fitted model metadata."""
        self._fitted = True
        self._info.fitted = True
        self._info.n_features = n_features
        self._info.feature_names = feature_names
        self._info.n_samples = n_samples
        self._info.target_dtype = str(target_dtype) if target_dtype is not None else None
        self._info.prediction_dtype = str(prediction_dtype) if prediction_dtype is not None else None
        self._info.extra = extra or None

    def get_params(self, deep: bool = True) -> dict[str, Any]:
        """Get model parameters (sklearn-style introspection over __init__ signature)."""
        import inspect
        sig = inspect.signature(self.__init__)
        params = {}
        for name, param in sig.parameters.items():
            if name == "self":
                continue
            if hasattr(self, name):
                params[name] = getattr(self, name)
        return params

    def set_params(self, **params: Any) -> "ModelABC":
        """Set model parameters (sklearn-style)."""
        for key, value in params.items():
            if hasattr(self, key):
                setattr(self, key, value)
        return self


class SupervisedModelABC(ModelABC[np.ndarray, np.ndarray, np.ndarray]):
    """Base class for supervised models with numpy arrays.

    Enforces shape and dtype validation.
    """

    def __init__(self, name: str | None = None, *, expected_dtype: np.dtype = np.float32):
        super().__init__(name)
        self.expected_dtype = expected_dtype

    def fit(self, X: np.ndarray, y: np.ndarray, **kwargs: Any) -> "SupervisedModelABC":
        """Fit with validation."""
        X = self._ensure_array(X, "X")
        y = self._ensure_array(y, "y")

        self._validate_input_shape(X)
        self._validate_target_shape(y, X.shape[0])

        # Store expected feature count for predict validation
        self._n_features = X.shape[1]

        # Actual fitting done by subclass
        self._do_fit(X, y, **kwargs)

        self._set_fitted_info(
            n_features=X.shape[1],
            n_samples=X.shape[0],
            target_dtype=y.dtype,
            prediction_dtype=self.expected_dtype,
        )
        return self

    def predict(self, X: np.ndarray, **kwargs: Any) -> np.ndarray:
        """Predict with validation."""
        self._validate_fitted()
        X = self._ensure_array(X, "X")
        self._validate_input_shape(X, self._n_features)
        return self._do_predict(X, **kwargs)

    def _ensure_array(self, arr: Any, name: str) -> np.ndarray:
        """Convert to numpy array with expected dtype."""
        if not isinstance(arr, np.ndarray):
            arr = np.asarray(arr)
        if arr.dtype != self.expected_dtype:
            logger.debug("Converting %s from %s to %s", name, arr.dtype, self.expected_dtype)
            arr = arr.astype(self.expected_dtype)
        return arr

    @abstractmethod
    def _do_fit(self, X: np.ndarray, y: np.ndarray, **kwargs: Any) -> None:
        """Subclass implementation of fit."""
        pass

    @abstractmethod
    def _do_predict(self, X: np.ndarray, **kwargs: Any) -> np.ndarray:
        """Subclass implementation of predict."""
        pass


# ──────────────────────────────────────────────────────────────────────
# Concrete example implementations
# ──────────────────────────────────────────────────────────────────────

class LinearModel(SupervisedModelABC):
    """Simple linear regression for testing."""

    def __init__(self, *, fit_intercept: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.fit_intercept = fit_intercept
        self.coef_: np.ndarray | None = None
        self.intercept_: float | None = None

    def _do_fit(self, X: np.ndarray, y: np.ndarray, **kwargs: Any) -> None:
        if self.fit_intercept:
            X_ = np.column_stack([np.ones(X.shape[0]), X])
        else:
            X_ = X
        # Normal equation: (X^T X)^-1 X^T y
        self.coef_ = np.linalg.lstsq(X_, y, rcond=None)[0]
        if self.fit_intercept:
            self.intercept_ = self.coef_[0]
            self.coef_ = self.coef_[1:]

    def _do_predict(self, X: np.ndarray, **kwargs: Any) -> np.ndarray:
        if self.fit_intercept and self.intercept_ is not None:
            return (X @ self.coef_ + self.intercept_).astype(self.expected_dtype)
        return (X @ self.coef_).astype(self.expected_dtype)


class MeanModel(SupervisedModelABC):
    """Predicts the mean of training targets."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mean_: float | None = None

    def _do_fit(self, X: np.ndarray, y: np.ndarray, **kwargs: Any) -> None:
        self.mean_ = float(np.mean(y))

    def _do_predict(self, X: np.ndarray, **kwargs: Any) -> np.ndarray:
        return np.full(X.shape[0], self.mean_, dtype=self.expected_dtype)