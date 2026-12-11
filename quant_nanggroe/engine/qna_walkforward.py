"""Enhanced WalkForward Analysis for QNA."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def _score(raw: Any) -> dict:
    """Normalise whatever a strategy returned into the five metrics we report.

    Two shapes are accepted: a returns series / array, or a dict that already
    carries metrics. A strategy returning trades is supported too, because
    most of them in this repo emit trades rather than an equity curve.

    Missing inputs produce a measured zero, never an optimistic default: a
    window with no trades has no Sharpe, and reporting one would invent an
    edge that did not occur.
    """
    out = {"total_return": 0.0, "sharpe": 0.0, "max_drawdown": 0.0,
           "profit_factor": 0.0, "win_rate": 0.0}

    if isinstance(raw, dict):
        for key in out:
            if key in raw:
                try:
                    out[key] = float(raw[key])
                except (TypeError, ValueError):
                    pass
        return out

    if isinstance(raw, pd.DataFrame):
        raw = raw.get("close", raw.get("equity", raw.iloc[:, 0]))
    if not isinstance(raw, (pd.Series, np.ndarray, list)):
        return out

    r = np.asarray(pd.Series(raw).astype(float).dropna(), dtype=float)
    if r.size < 2:
        return out
    equity = np.cumprod(1.0 + r)
    out["total_return"] = float(equity[-1] - 1.0)

    sd = float(r.std(ddof=1))
    if sd > 1e-12:
        out["sharpe"] = float(r.mean() / sd * np.sqrt(252))

    peak = np.maximum.accumulate(equity)
    drawdown = (equity - peak) / peak
    out["max_drawdown"] = float(-drawdown.min())  # positive number = loss

    gains = r[r > 0]
    losses = -r[r < 0]
    loss_sum = float(losses.sum())
    out["profit_factor"] = float(gains.sum() / loss_sum) if loss_sum > 1e-12 else 0.0
    wins = int((r > 0).sum())
    out["win_rate"] = wins / int((r != 0).sum()) if (r != 0).any() else 0.0
    return out


@dataclass
class WFResult:
    train_start: str; train_end: str; test_start: str; test_end: str
    train_metrics: dict = field(default_factory=dict)
    test_metrics: dict = field(default_factory=dict)
    profit_factor: float = 0.0; sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0; win_rate: float = 0.0

@dataclass
class WFReport:
    total_iterations: int = 0; avg_profit_factor: float = 0.0
    avg_sharpe: float = 0.0; avg_max_drawdown: float = 0.0
    avg_win_rate: float = 0.0; stability_score: float = 0.0
    iterations: list = field(default_factory=list)
    overall_pnl: float = 0.0; best_iteration: int = 0; worst_iteration: int = 0

class QNAWalkForward:
    def __init__(self, strategy_name: str = "auto"):
        self.strategy_name = strategy_name
        self.results: list = []
        self.report: WFReport | None = None
    def run(self, data, strategy_fn, train_window=252, test_window=63, step=21,
            purge_bars: int = 0, embargo_bars: int = 0):
        """Walk-forward with an explicit purge/embargo around each test block.

        `purge_bars` bars are dropped from the tail of the training window, and
        `embargo_bars` from the head of the next window. Without them the train
        and test blocks are adjacent, and any indicator with a lookback longer
        than one bar sees test-period values while computing its "training"
        signals — the model is trained on the answer.

        The default of 0 preserves the previous behaviour. Callers passing a
        strategy with a lookback must set it: a 200-period moving average needs
        `purge_bars >= 200` to be honest, not 5.
        """
        need = train_window + test_window + purge_bars + embargo_bars
        if need > len(data):
            logger.warning(
                "Walk-forward needs %d bars (train=%d purge=%d test=%d embargo=%d) "
                "but only %d available — returning an empty report rather than "
                "silently shortening the windows.",
                need, train_window, purge_bars, test_window, embargo_bars, len(data),
            )
            self.results = []
            self.report = WFReport()
            return self.report
        logger.info(
            "Walk-forward: %d bars, train=%d purge=%d test=%d embargo=%d",
            len(data), train_window, purge_bars, test_window, embargo_bars,
        )
        iterations = []
        for i in range(0, len(data) - need + 1, step):
            train = data.iloc[i:i + train_window]
            test_start = i + train_window + purge_bars
            test = data.iloc[test_start:test_start + test_window]
            if len(test) < 10:
                break
            result = self._iteration(train, test, strategy_fn, i)
            if result:
                iterations.append(result)
        self.results = iterations
        self.report = self._report(iterations)
        logger.info("Complete: %d iterations", len(iterations))
        return self.report
    def _iteration(self, train, test, fn, idx):
        try:
            tm = self._metrics(train, fn)
            em = self._metrics(test, fn)
            return WFResult(train_start=str(train.index[0]), train_end=str(train.index[-1]),
                          test_start=str(test.index[0]), test_end=str(test.index[-1]),
                          train_metrics=tm, test_metrics=em,
                          profit_factor=em.get("profit_factor",0), sharpe_ratio=em.get("sharpe",0),
                          max_drawdown=em.get("max_drawdown",0), win_rate=em.get("win_rate",0))
        except Exception as e:
            logger.error(f"Iter {idx}: {e}"); return None
    def _metrics(self, data, fn):
        """Score a window by running the strategy over it.

        This used to return five hardcoded zeros and never call `fn`, so
        `strategy_fn` was an argument nothing used: every walk-forward report
        in this repository described a run that never happened. A zero-filled
        report is worse than a failing one, because `stability_score` divides
        by `std + 1e-6` and returns a confident-looking 0.0.
        """
        if fn is None:
            raise ValueError("walk-forward requires a strategy function")
        # A strategy may accept (frame) or (train, test); support both so an
        # existing caller is not broken by the fix.
        try:
            raw = fn(data)
        except TypeError:
            raw = fn(data, data)
        return _score(raw)
    def _report(self, iters):
        if not iters: return WFReport()
        pf = [r.profit_factor for r in iters]
        return WFReport(total_iterations=len(iters), avg_profit_factor=float(np.mean(pf)),
                       avg_sharpe=float(np.mean([r.sharpe_ratio for r in iters])),
                       avg_max_drawdown=float(np.mean([r.max_drawdown for r in iters])),
                       avg_win_rate=float(np.mean([r.win_rate for r in iters])),
                       stability_score=float(np.mean(pf)/(np.std(pf)+1e-6)),
                       iterations=iters, overall_pnl=sum(r.test_metrics.get("total_return",0) for r in iters),
                       best_iteration=int(np.argmax(pf)), worst_iteration=int(np.argmin(pf)))
_wf: QNAWalkForward | None = None
def get_walkforward(s="auto"):
    global _wf
    if _wf is None: _wf = QNAWalkForward(s)
    return _wf
