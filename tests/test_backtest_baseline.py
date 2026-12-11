"""The baseline harness must reject a peeking signal, not just report one."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.backtest.baseline import (
    BaselineSpec,
    causality_mismatches,
    peeking_targets,
    probe_indices,
    run_campaign,
    sma_targets,
    split_bounds,
)


def _walk(n: int = 300, seed: int = 7) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=idx)


def test_sma_targets_are_causal_under_truncation():
    close = _walk()
    probes = probe_indices(len(close))
    misses = causality_mismatches(lambda s: sma_targets(s, 5, 20), close, probes)
    assert misses == [], misses


def test_peeking_control_is_detected():
    close = _walk()
    misses = causality_mismatches(peeking_targets, close, probe_indices(len(close)))
    assert misses, "a next-bar signal passed the leakage check"


def test_campaign_refuses_a_blind_negative_control(monkeypatch):
    close = _walk(200)
    spec = BaselineSpec(fast=5, slow=20)
    monkeypatch.setattr(
        "quant_nanggroe.engine.backtest.baseline.peeking_targets",
        lambda s: pd.Series(0.0, index=s.index),
    )
    with pytest.raises(AssertionError, match="negative control"):
        run_campaign(close, spec)


def test_campaign_passes_control_and_reports_all_periods():
    close = _walk(300)
    out = run_campaign(close, BaselineSpec(fast=5, slow=20))
    assert out["leakage_check"]["verdict"] == "PASS"
    assert out["leakage_check"]["negative_control_mismatches"] > 0
    assert [p["period"] for p in out["periods"]] == [
        "in_sample",
        "validation",
        "out_of_sample",
    ]
    assert sum(p["bars"] for p in out["periods"]) == len(close)


def test_splits_must_be_contiguous_and_complete():
    with pytest.raises(ValueError):
        split_bounds(100, (("a", 0.0, 0.5), ("b", 0.6, 1.0)))
    with pytest.raises(ValueError):
        split_bounds(100, (("a", 0.0, 0.5),))
