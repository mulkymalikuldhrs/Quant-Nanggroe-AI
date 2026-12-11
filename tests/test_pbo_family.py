"""F-06: CSCV PBO over a strategy family, and fail-closed when it cannot split."""

from __future__ import annotations

import numpy as np
import pytest

from quant_nanggroe.engine.backtest.pbo import compute_pbo
from scripts.build_oos_evidence_v2 import pbo_across_strategies


def _payload(trades: list[tuple[int, int, float]]) -> dict:
    return {
        "trade_list": [
            {"entry_bar": entry, "exit_bar": exit_, "net_pnl": pnl}
            for entry, exit_, pnl in trades
        ]
    }


def test_family_pbo_is_measured_over_strategy_columns() -> None:
    # 48 bars, 8 blocks; one column wins in-sample and also wins out-of-sample.
    good = [(i, i + 1, 0.01) for i in range(0, 48, 2)]
    bad_a = [(i, i + 1, -0.01) for i in range(1, 48, 2)]
    bad_b = [(i, i + 1, -0.005) for i in range(1, 48, 2)]

    result = pbo_across_strategies(
        {"good": _payload(good), "bad_a": _payload(bad_a), "bad_b": _payload(bad_b)}
    )

    assert result["status"] == "MEASURED"
    assert result["n_configs"] == 3
    assert 0.0 <= result["pbo"] <= 1.0
    # A clean winner must not be classified as overfit.
    assert result["pbo"] < 0.5


def test_family_pbo_is_not_measured_when_a_strategy_has_no_trades() -> None:
    result = pbo_across_strategies(
        {"good": _payload([(0, 1, 0.01)]), "empty": _payload([])}
    )

    assert result["status"] == "NOT_MEASURED"
    assert "no OOS trades" in result["reason"]
    assert "pbo" not in result


def test_pbo_rejects_a_single_configuration() -> None:
    with pytest.raises(ValueError, match="at least two configurations"):
        compute_pbo(np.zeros((64, 1)))


def test_pbo_rejects_non_finite_returns() -> None:
    matrix = np.zeros((64, 2))
    matrix[3, 1] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        compute_pbo(matrix)
