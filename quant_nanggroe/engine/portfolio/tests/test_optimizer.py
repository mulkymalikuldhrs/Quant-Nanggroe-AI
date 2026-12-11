"""Tests for ``quant_nanggroe.engine.portfolio.optimizer``."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

# ── Helpers ──────────────────────────────────────────────────────────────────


def _price_frame() -> pd.DataFrame:
    np.random.seed(0)
    dates = pd.date_range("2024-01-01", periods=60, freq="B")
    prices = pd.DataFrame(
        {
            "AAA": 100 + np.cumsum(np.random.randn(60)),
            "BBB": 200 + np.cumsum(np.random.randn(60)),
            "CCC": 300 + np.cumsum(np.random.randn(60)),
        },
        index=dates,
    )
    return prices


# ── Contract tests for thin wrapper ─────────────────────────────────────────


def test_optimize_portfolio_ef_returns_weights():
    pytest.importorskip("pypfopt")
    from quant_nanggroe.engine.portfolio import optimizer as opt_module

    result = opt_module.optimize_portfolio(_price_frame(), target_return=0.05, method="ef")
    assert isinstance(result, dict)
    weights = result["weights"]
    assert len(weights) == 3
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_optimize_portfolio_requires_pypfopt(monkeypatch):
    from quant_nanggroe.engine.portfolio import optimizer as opt_module

    monkeypatch.setattr(opt_module, "_PYPFOPT_AVAILABLE", False)
    with pytest.raises(opt_module.OptimizationError):
        opt_module.optimize_portfolio(_price_frame(), method="hrp")


def test_optimize_portfolio_rejects_small_input():
    from quant_nanggroe.engine.portfolio import optimizer as opt_module

    with pytest.raises(opt_module.OptimizationError):
        opt_module.optimize_portfolio(pd.DataFrame({"AAA": [1, 2]}), method="hrp")


def test_optimize_portfolio_ef_requires_target_return():
    from quant_nanggroe.engine.portfolio import optimizer as opt_module

    with pytest.raises(opt_module.OptimizationError):
        opt_module.optimize_portfolio(_price_frame(), method="ef")
