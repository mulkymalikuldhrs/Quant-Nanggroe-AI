"""
Tests for D9: Model ABC contract (fit/predict with shapes and dtype expectations).
"""

import numpy as np
import pytest

from quant_nanggroe.engine.model_abc import (
    LinearModel,
    MeanModel,
    ModelABC,
    ModelInfo,
    ModelNotFittedError,
    SupervisedModelABC,
)


class TestModelNotFittedError:
    """Test that predict before fit raises named error."""

    def test_predict_before_fit_raises_named_error(self):
        """Invariant: calling predict before fit raises ModelNotFittedError."""
        model = LinearModel()
        X = np.array([[1.0], [2.0], [3.0]], dtype=np.float32)

        with pytest.raises(ModelNotFittedError) as exc_info:
            model.predict(X)

        assert "LinearModel" in str(exc_info.value)
        assert "fitted" in str(exc_info.value).lower()

    def test_predict_before_fit_with_different_models(self):
        """Test with different model types."""
        for model_class in [LinearModel, MeanModel]:
            model = model_class()
            X = np.array([[1.0], [2.0]], dtype=np.float32)
            with pytest.raises(ModelNotFittedError):
                model.predict(X)


class TestModelABCContract:
    """Test Model ABC contract invariants."""

    def test_fit_returns_self(self):
        """fit() should return self for chaining."""
        model = LinearModel()
        X = np.array([[1.0], [2.0], [3.0]], dtype=np.float32)
        y = np.array([2.0, 4.0, 6.0], dtype=np.float32)

        result = model.fit(X, y)
        assert result is model

    def test_is_fitted_property(self):
        """is_fitted reflects fit state."""
        model = LinearModel()
        assert not model.is_fitted

        X = np.array([[1.0], [2.0]], dtype=np.float32)
        y = np.array([2.0, 4.0], dtype=np.float32)
        model.fit(X, y)
        assert model.is_fitted

    def test_info_updated_after_fit(self):
        """ModelInfo updated after fit."""
        model = LinearModel()
        X = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
        y = np.array([5.0, 7.0], dtype=np.float32)

        assert not model.info.fitted
        assert model.info.n_features is None

        model.fit(X, y)

        assert model.info.fitted
        assert model.info.n_features == 2
        assert model.info.n_samples == 2
        assert model.info.target_dtype == "float32"


class TestShapeValidation:
    """Test shape and dtype validation."""

    def test_fit_validates_2d_features(self):
        """fit() rejects 1D features array."""
        model = LinearModel()
        X = np.array([1.0, 2.0, 3.0], dtype=np.float32)  # 1D
        y = np.array([2.0, 4.0, 6.0], dtype=np.float32)

        with pytest.raises(ValueError) as exc_info:
            model.fit(X, y)
        assert "2D" in str(exc_info.value)

    def test_fit_validates_target_shape(self):
        """fit() rejects mismatched sample counts."""
        model = LinearModel()
        X = np.array([[1.0], [2.0]], dtype=np.float32)  # 2 samples
        y = np.array([2.0, 4.0, 6.0], dtype=np.float32)  # 3 samples

        with pytest.raises(ValueError) as exc_info:
            model.fit(X, y)
        assert "samples" in str(exc_info.value).lower()

    def test_predict_validates_2d_features(self):
        """predict() rejects 1D features array."""
        model = LinearModel()
        X_train = np.array([[1.0], [2.0]], dtype=np.float32)
        y_train = np.array([2.0, 4.0], dtype=np.float32)
        model.fit(X_train, y_train)

        X_test = np.array([1.0, 2.0], dtype=np.float32)  # 1D
        with pytest.raises(ValueError) as exc_info:
            model.predict(X_test)
        assert "2D" in str(exc_info.value)

    def test_predict_validates_feature_count(self):
        """predict() rejects wrong number of features."""
        model = LinearModel()
        X_train = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)  # 2 features
        y_train = np.array([5.0, 7.0], dtype=np.float32)
        model.fit(X_train, y_train)

        X_test = np.array([[1.0], [2.0]], dtype=np.float32)  # 1 feature
        with pytest.raises(ValueError) as exc_info:
            model.predict(X_test)
        assert "features" in str(exc_info.value).lower()


class TestDtypeHandling:
    """Test dtype conversion and validation."""

    def test_fit_converts_dtype(self):
        """fit() converts input to expected dtype."""
        model = LinearModel(expected_dtype=np.float32)
        X = np.array([[1.0], [2.0]], dtype=np.float64)
        y = np.array([2.0, 4.0], dtype=np.float64)

        model.fit(X, y)
        # Should have converted internally
        assert model.info.target_dtype == "float32"

    def test_predict_converts_dtype(self):
        """predict() converts input to expected dtype."""
        model = LinearModel(expected_dtype=np.float32)
        X_train = np.array([[1.0], [2.0]], dtype=np.float32)
        y_train = np.array([2.0, 4.0], dtype=np.float32)
        model.fit(X_train, y_train)

        X_test = np.array([[3.0]], dtype=np.float64)
        preds = model.predict(X_test)
        assert preds.dtype == np.float32


class TestConcreteModels:
    """Test concrete model implementations."""

    def test_linear_model_fits_and_predicts(self):
        model = LinearModel()
        X = np.array([[1.0], [2.0], [3.0]], dtype=np.float32)
        y = np.array([2.0, 4.0, 6.0], dtype=np.float32)  # y = 2x

        model.fit(X, y)
        preds = model.predict(np.array([[4.0], [5.0]], dtype=np.float32))

        # Should be close to [8.0, 10.0]
        assert np.allclose(preds, [8.0, 10.0], atol=0.1)

    def test_mean_model_predicts_mean(self):
        model = MeanModel()
        X = np.array([[1.0], [2.0], [3.0]], dtype=np.float32)
        y = np.array([10.0, 20.0, 30.0], dtype=np.float32)

        model.fit(X, y)
        preds = model.predict(np.array([[1.0], [2.0]], dtype=np.float32))

        assert np.allclose(preds, 20.0)  # Mean of [10, 20, 30]

    def test_get_set_params(self):
        model = LinearModel(fit_intercept=False)
        params = model.get_params()
        assert "fit_intercept" in params
        assert params["fit_intercept"] is False

        model.set_params(fit_intercept=True)
        assert model.fit_intercept is True


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_predict_before_fit_fails(self):
        """If predict doesn't check fitted state, this test would pass incorrectly."""
        model = LinearModel()
        X = np.array([[1.0]], dtype=np.float32)

        # This MUST raise ModelNotFittedError
        with pytest.raises(ModelNotFittedError):
            model.predict(X)

    def test_shape_validation_on_predict(self):
        """If predict doesn't validate feature count, this test would pass incorrectly."""
        model = LinearModel()
        X_train = np.array([[1.0, 2.0]], dtype=np.float32)
        y_train = np.array([5.0], dtype=np.float32)
        model.fit(X_train, y_train)

        # Wrong number of features - MUST raise
        X_test = np.array([[1.0]], dtype=np.float32)
        with pytest.raises(ValueError):
            model.predict(X_test)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])