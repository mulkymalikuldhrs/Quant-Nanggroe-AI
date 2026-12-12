"""F-07: portfolio optimization is an optional extra, not a silent import."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.portfolio import optimizer


def test_missing_extra_raises_instead_of_returning_weights(monkeypatch):
    monkeypatch.setattr(optimizer, "_PYPFOPT_AVAILABLE", False)
    prices = pd.DataFrame({"A": np.linspace(100, 110, 40), "B": np.linspace(50, 55, 40)})
    with pytest.raises(optimizer.OptimizationError, match="pypfopt is not installed"):
        optimizer.optimize_portfolio(prices)


def test_insufficient_input_is_refused(monkeypatch):
    monkeypatch.setattr(optimizer, "_PYPFOPT_AVAILABLE", True)
    prices = pd.DataFrame({"A": np.linspace(100, 110, 40)})
    with pytest.raises(optimizer.OptimizationError, match="At least 2 assets"):
        optimizer.optimize_portfolio(prices)
