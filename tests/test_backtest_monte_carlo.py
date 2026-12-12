"""Monte Carlo summary contract for completed backtests."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from quant_nanggroe.api.routes import backtest as backtest_routes
from quant_nanggroe.api.routes.backtest import _monte_carlo_summary


def _trades(pnls: list[float]) -> list[SimpleNamespace]:
    return [SimpleNamespace(pnl=p) for p in pnls]


def test_too_few_priced_trades_is_not_measured() -> None:
    summary = _monte_carlo_summary(_trades([10.0] * 29), 100_000.0)

    assert summary.status == "NOT_MEASURED"
    assert summary.trade_count == 29
    assert summary.num_simulations == 0
    assert summary.mean_return is None
    assert summary.p5_return is None
    assert summary.p95_return is None


def test_unpriced_trades_are_not_counted_as_zero() -> None:
    rows = _trades([10.0] * 10) + [{"exit_price": None}, SimpleNamespace(pnl=None)]

    summary = _monte_carlo_summary(rows, 100_000.0)

    assert summary.status == "NOT_MEASURED"
    assert summary.trade_count == 10


def test_measured_distribution_is_seeded_and_ordered() -> None:
    pnls = [120.0 if i % 2 == 0 else -80.0 for i in range(100)]

    first = _monte_carlo_summary(_trades(pnls), 100_000.0)
    second = _monte_carlo_summary(_trades(pnls), 100_000.0)

    assert first.status == "MEASURED"
    assert first.num_simulations == 1000
    assert first.trade_count == 100
    assert first.random_seed == 42
    assert first.p5_return is not None
    assert first.median_return is not None
    assert first.p95_return is not None
    assert first.p5_return <= first.median_return <= first.p95_return
    assert 0.0 <= (first.probability_of_loss or 0.0) <= 1.0
    assert first.model_dump() == second.model_dump()


def test_zero_initial_capital_refuses() -> None:
    summary = _monte_carlo_summary(_trades([10.0] * 100), 0.0)

    assert summary.status == "NOT_MEASURED"
    assert summary.reason == "initial capital must be positive"
    assert summary.mean_return is None


def test_result_route_returns_measured_block(monkeypatch) -> None:
    run_id = "test-mc-route"
    measured = _monte_carlo_summary(_trades([12.0, -4.0] * 25), 100_000.0).model_dump()
    monkeypatch.setitem(
        backtest_routes._backtests,
        run_id,
        {
            "id": run_id,
            "status": "COMPLETED",
            "symbol": "EURUSD",
            "strategy": "unit",
            "monte_carlo": measured,
        },
    )

    response = asyncio.run(backtest_routes.get_backtest_result(run_id))

    assert response.monte_carlo is not None
    assert response.monte_carlo.status == "MEASURED"
    assert response.monte_carlo.trade_count == 50
    assert response.monte_carlo.random_seed == 42
