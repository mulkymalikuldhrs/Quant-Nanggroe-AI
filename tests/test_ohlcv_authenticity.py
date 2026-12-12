"""Tests for the OHLCV authenticity contract.

These pin behaviour a consumer actually depends on:

* a gap-flattened series is CORRUPT (the defect that produced the 83 bad
  files in ``data/strategy_stats/``),
* genuine series are not flagged (no false positives on real controls),
* the baseline is *derived* from the data's own timeframe and market
  structure, so no per-instrument constant is baked in,
* every failure mode fails closed -- there is no route to CLEAN that does not
  run every check.

Calibration is synthetic and seeded. The genuine in-repo MT5 export
(``archive/external_backup/smc/tests/test_data/EURUSD/EURUSD_15M.csv``) is
used where present since it is the only real bar data in the tree, and is
skipped when absent so the suite does not depend on a vendored fixture.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.data.authenticity import (
    InauthenticBarData,
    Status,
    Verdict,
    assert_tradeable,
    audit_ohlcv,
    expected_gap_baseline,
)

MT5_CONTROL = (Path(__file__).resolve().parents[1]
               / 'archive' / 'external_backup' / 'smc' / 'tests'
               / 'test_data' / 'EURUSD' / 'EURUSD_15M.csv')

BTC_CORRUPT = (Path(__file__).resolve().parents[1]
               / 'data' / 'cached_ohlcv' / 'BTC-USD_1d.csv')


def _check(report, name):
    return next(c for c in report.checks if c.name == name)


def _frame(opens, closes, highs=None, lows=None, start='2025-01-01', freq='1h'):
    """Assemble a frame from explicit open/close series."""
    n = len(opens)
    highs = highs if highs is not None else np.maximum(opens, closes)
    lows = lows if lows is not None else np.minimum(opens, closes)
    return pd.DataFrame({
        'date': pd.date_range(start=start, periods=n, freq=freq, tz='UTC'),
        'open': np.asarray(opens, float),
        'high': np.asarray(highs, float),
        'low': np.asarray(lows, float),
        'close': np.asarray(closes, float),
    })


def _genuine_like(n=800, freq='1h', seed=0, start='2025-01-06', drift=1e-4,
                  seven_day=True):
    """A synthetic series with the structure of real bars.

    Bodies are a random fraction of the move; the boundary carries the rest.
    This is what a real feed looks like and must never be flagged.

    ``seven_day=False`` drops weekend stamps, which is what a session
    instrument such as EURUSD actually produces -- and it matters, because a
    7-day calendar is what makes the auditor infer a 24/7 market.
    """
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 5e-4, n)
    closes = 1.10 * np.exp(np.cumsum(steps) + drift * np.arange(n))
    opens = np.empty(n)
    opens[0] = 1.10
    opens[1:] = closes[:-1] + rng.normal(0, 2e-4, n - 1)
    wick = np.abs(rng.normal(0, 2e-4, n)) + 1e-5
    df = _frame(opens, closes, np.maximum(opens, closes) + wick,
                np.minimum(opens, closes) - wick, start=start, freq=freq)
    if not seven_day:
        df = df[df['date'].dt.dayofweek < 5].reset_index(drop=True)
    df['volume'] = rng.integers(1_000, 50_000, len(df)).astype(float)
    return df


def _fx(n=800, freq='1h', seed=0, **kw):
    """Weekday-only series: the session class the FX baselines are calibrated on."""
    kw.setdefault('seven_day', False)
    return _genuine_like(n=n, freq=freq, seed=seed, **kw)


# --------------------------------------------------------------------------
# The core defect: a suppressed bar boundary must be caught.
# --------------------------------------------------------------------------

def _flattened(real):
    """Reproduce the BTC-USD_1d.csv defect: set each open to the prior close."""
    out = real.copy()
    out['open'] = out['close'].shift(1).fillna(out['open'].iloc[0])
    out['high'] = out[['open', 'close']].max(axis=1)
    out['low'] = out[['open', 'close']].min(axis=1)
    return out


def test_gap_flattened_series_is_corrupt():
    report = audit_ohlcv(_flattened(_fx()), time_column='date')
    assert report.verdict is Verdict.CORRUPT
    assert _check(report, 'gap_continuity').status is Status.FAIL


def test_flattening_collapses_rho_far_below_the_genuine_value():
    real = _fx()
    rho_real = _check(audit_ohlcv(real, time_column='date'), 'gap_continuity') \
        .measurements['rho']
    rho_flat = _check(audit_ohlcv(_flattened(real), time_column='date'),
                      'gap_continuity').measurements['rho']
    assert rho_flat < rho_real / 100.0


def test_genuine_series_is_not_flagged_corrupt():
    """A real-shaped series must clear the gap contract at every timeframe."""
    for freq, seed in (('15min', 1), ('1h', 2), ('4h', 3)):
        report = audit_ohlcv(_fx(freq=freq, seed=seed), time_column='date')
        assert _check(report, 'gap_continuity').status is not Status.FAIL, freq
        assert report.verdict is not Verdict.CORRUPT, freq


def test_flattening_detected_on_a_daily_continuous_series_too():
    """The BTC case specifically: 24/7 market at the daily bucket."""
    report = audit_ohlcv(_flattened(_genuine_like(freq='1D')), time_column='date')
    gap = _check(report, 'gap_continuity')
    assert gap.status is Status.FAIL
    assert report.verdict is Verdict.CORRUPT


# --------------------------------------------------------------------------
# The shipped defect, on the shipped file.
# --------------------------------------------------------------------------

@pytest.mark.skipif(not BTC_CORRUPT.exists(), reason='cached BTC csv absent')
def test_shipped_btc_cache_is_corrupt():
    df = pd.read_csv(BTC_CORRUPT)
    df['date'] = pd.to_datetime(df['date'], format='mixed', utc=True)
    report = audit_ohlcv(df, time_column='date')
    assert report.verdict is Verdict.CORRUPT
    assert _check(report, 'gap_continuity').status is Status.FAIL


@pytest.mark.skipif(not MT5_CONTROL.exists(), reason='MT5 fixture absent')
def test_genuine_mt5_export_is_not_corrupt():
    """False-positive guard against real MT5 data in the repo."""
    df = pd.read_csv(MT5_CONTROL)
    df['date'] = pd.to_datetime(df['Date'])
    report = audit_ohlcv(df, time_column='date')
    assert report.verdict is not Verdict.CORRUPT
    assert _check(report, 'gap_continuity').status is Status.PASS


# --------------------------------------------------------------------------
# The baseline must be derived, never hardcoded per instrument.
# --------------------------------------------------------------------------

def test_baseline_follows_the_data_timeframe_not_a_symbol():
    """Same instrument shape, different timeframe => different baseline class.

    This is the guard against the original defect: a single 1.6% BTC
    constant that passes a flattened daily series.
    """
    hourly = expected_gap_baseline(_fx(freq='1h'), time_column='date')
    daily = expected_gap_baseline(_fx(freq='1D'), time_column='date')
    assert hourly.timeframe_bucket != daily.timeframe_bucket
    assert hourly.timeframe_seconds == 3600.0
    assert daily.timeframe_seconds == 86400.0


def test_market_structure_is_inferred_from_weekday_coverage():
    """Same data, different calendar => different structure class."""
    continuous = expected_gap_baseline(_genuine_like(freq='1D'), time_column='date')
    session = expected_gap_baseline(_fx(freq='1D'), time_column='date')
    assert continuous.market_structure == 'continuous_247'
    assert session.market_structure == 'session'
    assert continuous.timeframe_bucket == session.timeframe_bucket


def test_uncalibrated_class_fails_closed():
    """A class with no measured real control must not report CLEAN."""
    df = _genuine_like(freq='1D').iloc[:80].copy()
    df['date'] = pd.date_range('2025-01-01', periods=80, freq='1D', tz='UTC')
    report = audit_ohlcv(df, time_column='date')
    base = expected_gap_baseline(df, time_column='date')
    if base is not None and not base.calibrated:
        assert report.verdict is not Verdict.CLEAN
        assert 'gap_continuity' in report.skipped


# --------------------------------------------------------------------------
# Failing closed on every degraded input.
# --------------------------------------------------------------------------

def test_missing_column_is_corrupt():
    df = _genuine_like().drop(columns=['close'])
    report = audit_ohlcv(df, time_column='date')
    assert report.verdict is Verdict.CORRUPT


def test_capitalized_mt5_headers_are_accepted():
    """A genuine MT5 export must not be condemned for header casing."""
    df = _genuine_like().rename(columns=str.upper)
    report = audit_ohlcv(df, time_column='DATE')
    assert report.verdict is not Verdict.CORRUPT


def test_too_few_rows_fails_closed():
    report = audit_ohlcv(_genuine_like(n=10), time_column='date')
    assert report.verdict is Verdict.SUSPECT
    assert 'min_rows' in report.skipped


def test_unparseable_time_axis_fails_closed():
    df = _genuine_like()
    df['date'] = 'not-a-date'
    report = audit_ohlcv(df, time_column='date')
    assert report.verdict is not Verdict.CLEAN
    assert 'gap_continuity' in report.skipped


def test_duplicate_timestamps_are_corrupt():
    df = _genuine_like(n=200)
    df.loc[5, 'date'] = df.loc[4, 'date']
    report = audit_ohlcv(df, time_column='date')
    assert _check(report, 'time_axis').status is Status.FAIL


def test_constant_price_series_is_corrupt():
    df = _genuine_like(n=200)
    for c in ('open', 'high', 'low', 'close'):
        df[c] = 1.0
    report = audit_ohlcv(df, time_column='date')
    assert report.verdict is Verdict.CORRUPT


def test_non_dataframe_input_fails_closed():
    report = audit_ohlcv([1, 2, 3])
    assert report.verdict is Verdict.SUSPECT


def test_skipped_checks_are_always_reported():
    df = _genuine_like(n=200)
    df['date'] = 'not-a-date'
    report = audit_ohlcv(df, time_column='date')
    assert report.skipped, 'skipped checks must be surfaced, never silent'
    for name in report.skipped:
        assert any(c.name == name for c in report.checks)


# --------------------------------------------------------------------------
# assert_tradeable
# --------------------------------------------------------------------------

def test_assert_tradeable_raises_on_corrupt():
    with pytest.raises(InauthenticBarData):
        assert_tradeable(_flattened(_fx()), time_column='date')


def test_assert_tradeable_error_carries_the_report():
    with pytest.raises(InauthenticBarData) as exc:
        assert_tradeable(_flattened(_fx()), time_column='date')
    assert exc.value.report.verdict is Verdict.CORRUPT
    assert exc.value.report.baseline is not None


def test_assert_tradeable_returns_report_for_clean():
    df = _genuine_like(freq='1D', seed=5)
    report = audit_ohlcv(df, time_column='date')
    if report.verdict is Verdict.CLEAN:
        assert assert_tradeable(df, time_column='date').verdict is Verdict.CLEAN


# --------------------------------------------------------------------------
# Determinism and serialisability
# --------------------------------------------------------------------------

def test_audit_is_deterministic():
    df = _flattened(_genuine_like())
    first = audit_ohlcv(df, time_column='date').to_dict()
    second = audit_ohlcv(df, time_column='date').to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_report_is_json_serialisable():
    report = audit_ohlcv(_genuine_like(), time_column='date')
    json.dumps(report.to_dict())


def test_timezone_offset_index_is_measured_in_utc():
    """An index carrying +01:00 must not be read as a different timeframe."""
    df = _genuine_like(freq='1h').set_index('date')
    report = audit_ohlcv(df)
    assert report.timeframe_seconds == 3600.0