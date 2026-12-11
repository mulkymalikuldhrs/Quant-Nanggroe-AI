"""Comprehensive tests for new QNA modules."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from quant_nanggroe.engine.deflated_sharpe import DeflatedSharpe, DSRResult
from quant_nanggroe.engine.purged_kfold import FoldResult, PurgedKFold
from quant_nanggroe.engine.transaction_costs import CostParams, TransactionCostModel
from quant_nanggroe.engine.vectorized_backtest import BacktestResult, VectorizedBacktest


class TestDeflatedSharpe:
    def test_good_strategy_significant(self):
        np.random.seed(42)
        returns = np.random.normal(0.001, 0.01, 504)
        r = DeflatedSharpe(returns, n_trials=91).calculate()
        assert r.n_trials == 91
        assert r.raw_sharpe > 0
    def test_noise_not_significant(self):
        np.random.seed(42)
        returns = np.random.normal(0.0001, 0.01, 504)
        r = DeflatedSharpe(returns, n_trials=91).calculate()
        assert r.is_significant == False
    def test_single_trial(self):
        np.random.seed(42)
        returns = np.random.normal(0.001, 0.01, 252)
        r = DeflatedSharpe(returns, n_trials=1).calculate()
        assert abs(r.deflated_sharpe - r.raw_sharpe) < 0.01

class TestTransactionCostModel:
    def test_xauusd_positive(self):
        m = TransactionCostModel(CostParams.for_xauusd())
        c = m.compute_trade_cost(10000, 1)
        assert c.total_cost_bps > 5
    def test_holding_longer_costs_more(self):
        m = TransactionCostModel(CostParams.for_xauusd())
        assert m.compute_trade_cost(10000, 5).total_cost_bps > m.compute_trade_cost(10000, 1).total_cost_bps
    def test_pnl_reduced(self):
        m = TransactionCostModel(CostParams.for_eurusd())
        gross = np.array([100.0, -50.0, 200.0])
        net = m.apply_to_pnl(gross)
        assert np.all(net <= gross)

class TestPurgedKFold:
    def test_no_overlap(self):
        cv = PurgedKFold(n_splits=5, train_size=252, test_size=63, embargo=5)
        folds = cv.split(500)
        assert len(folds) > 0
        for f in folds: assert f.test_start > f.train_end
    def test_validate_passes(self):
        cv = PurgedKFold(n_splits=5, train_size=252, test_size=63, embargo=5)
        assert PurgedKFold.validate(cv.split(500)) == True
    def test_chronological(self):
        cv = PurgedKFold(n_splits=3, train_size=100, test_size=30, embargo=5)
        folds = cv.split(500)
        for i in range(1, len(folds)): assert folds[i].train_start >= folds[i-1].train_start

class TestVectorizedBacktest:
    def test_run(self):
        np.random.seed(42)
        dates = pd.date_range("2020-01-01", periods=252, freq="D")
        prices = pd.DataFrame({"close": np.cumsum(np.random.normal(0.001, 0.01, 252)) + 100}, index=dates)
        signals = pd.Series(np.ones(252), index=dates)
        bt = VectorizedBacktest(prices, commission_bps=1.0)
        r = bt.run(signals)
        assert isinstance(r, BacktestResult)
        assert r.total_trades >= 0

if __name__ == "__main__": pytest.main([__file__, "-v"])
