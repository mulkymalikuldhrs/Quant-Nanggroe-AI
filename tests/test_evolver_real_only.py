"""The evolution gate accepts only real, out-of-sample evidence.

`StrategyEvolver` promotes mutated parameters into the registry. If that
decision can be made on a mock backtest, the promotion is fabricated: the
metrics are whatever the test scripted rather than what the market produced.

Two guarantees are pinned here:

* a mock/double passed as ``backtest_fn`` is refused (``ValueError``), and
* the default path is the real walk-forward backtest, failing closed (a
  rejected attempt) when it cannot produce metrics — never a silent fixture.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from quant_nanggroe.engine.strategies import registry as reg
from quant_nanggroe.engine.strategies.strategy_evolver import EvolveConfig, StrategyEvolver


@pytest.fixture()
def evolver(tmp_path: Path, monkeypatch) -> StrategyEvolver:
    cfg = EvolveConfig(history_path=str(tmp_path / "history.json"), min_improvement_pct=5.0)
    ev = StrategyEvolver(cfg)
    # Never write the repo's evolved-defaults file from a test.
    monkeypatch.setattr(reg.StrategyRegistry, "update_params",
                        classmethod(lambda cls, name, params, **kwargs: None))
    return ev


def test_magicmock_backtest_is_rejected(evolver):
    mock = MagicMock(return_value={"sharpe": 9.9, "n_obs": 500})
    with pytest.raises(ValueError, match="mock backtest rejected"):
        evolver.evaluate("adx", {"a": 1}, {"a": 2}, backtest_fn=mock)
    mock.assert_not_called()


def test_mock_specced_as_function_is_rejected(evolver):
    mock = MagicMock(spec=lambda *a, **k: {})
    with pytest.raises(ValueError, match="mock backtest rejected"):
        evolver.evaluate("adx", {}, {}, backtest_fn=mock)


def test_default_path_is_real_and_fails_closed(evolver, monkeypatch):
    monkeypatch.setattr(evolver, "_real_backtest", lambda name, params: None)
    attempt = evolver.evaluate("adx", {"a": 1}, {"a": 2})
    assert attempt.accepted is False
    assert "REAL BACKTEST FAILED" in attempt.reason


def test_mutated_backtest_failure_is_rejected(evolver):
    calls = {"n": 0}

    def fn(name, params):
        calls["n"] += 1
        return {"sharpe": 1.0, "n_obs": 500} if calls["n"] == 1 else None

    attempt = evolver.evaluate("adx", {}, {}, backtest_fn=fn)
    assert attempt.accepted is False
    assert "MUTATED BACKTEST FAILED" in attempt.reason


def test_real_improvement_is_accepted_with_oos_shape(evolver):
    def fn(name, params):
        return {"sharpe": 1.0 if params.get("a") == 1 else 1.5,
                "n_obs": 500, "oos_skew": 0.0, "oos_kurtosis": 3.0}

    attempt = evolver.evaluate("adx", {"a": 1}, {"a": 2}, backtest_fn=fn)
    assert attempt.accepted is True, attempt.reason
    assert attempt.baseline_value == 1.0 and attempt.mutated_value == 1.5
    history = json.loads(Path(evolver.config.history_path).read_text())
    assert history[-1]["accepted"] is True


def test_no_improvement_is_rejected(evolver):
    def fn(name, params):
        return {"sharpe": 1.0, "n_obs": 500}

    attempt = evolver.evaluate("adx", {}, {}, backtest_fn=fn)
    assert attempt.accepted is False


def test_real_backtest_reports_oos_fields():
    """The real path must emit the OOS fields the DSR gate consumes."""
    import inspect

    src = inspect.getsource(StrategyEvolver._real_backtest)
    for field in ('"n_obs"', '"oos_skew"', '"oos_kurtosis"', "avg_oos_sharpe"):
        assert field in src, field
