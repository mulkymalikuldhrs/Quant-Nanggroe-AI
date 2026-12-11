"""OHLCV authenticity audit — the data-integrity gate for cached market data.

Why this exists
---------------
``data/cached_ohlcv/BTC-USD_1d.csv`` carries real BTC closes (r=0.999991
against yfinance, 730/730 dates aligned) but with overnight gaps suppressed.
The 83 files in ``data/strategy_stats/`` and ``data/walk_forward_registry.json``
were derived from it, so every metric they record is wrong while looking
entirely healthy. Nothing downstream can detect that: OHLC invariants hold,
the calendar is perfect, the price levels are real.

The discriminator
-----------------
The check that survives is the ratio of movement *across* the bar boundary to
movement *within* the bar::

    rho = mean(|open[i] - close[i-1]|) / mean(|close[i] - open[i]|)

In a genuine series the within-bar body strictly dominates the inter-bar
boundary, so ``rho`` is small. A pipeline that sets each open to the previous
close drives the numerator toward zero and ``rho`` collapses — BTC-USD_1d.csv
sits at 8.7e-06 against 5.1e-03 for real BTC daily, five orders of magnitude
away, and no per-file constant catches that.

Two properties make ``rho`` the right instrument here:

* It is **dimensionless**. No tick size, no price scale, no symbol list. It
  does not care that BTC quotes to the cent and EURUSD to five decimals.
* It is **derived from the data's own inferred timeframe and market
  structure**, not hardcoded per instrument. A single constant would be wrong
  by construction: real EURUSD M15 measures 0.036 while real EURUSD 1h
  measures 0.205 and real EURUSD daily measures 78.8.

Deliberately *not* used as a discriminator
------------------------------------------
``P(open == prior_close)`` on its own. It looks like the obvious signal and it
is a trap: real EURUSD M15 hits 56.4% and the genuine MT5 export hits
50.1%, so any fixed threshold that flags the flattened BTC file also condemns
real intraday FX. It is kept only as a class-banded corroborating check.

What this module does *not* decide
----------------------------------
A series can be a faithful random-walk simulation with textbook-clean
structure and still be worthless. ``data/eurusd_m15_mt5.csv`` is exactly
that: perfect OHLC invariants, correct weekend calendar, plausible spread
cycle, yet its bar-to-bar log-return correlation against real EURUSD is
+0.022920 (z=0.858, n=1406) where genuine data gives +0.999066
(z=26.919, n=729). Detecting that requires an external reference series,
which would make this validator non-deterministic.
So the gap-continuity contract lives here, and reference-series comparison
belongs to the audit scripts that already hold a control.

Fails closed
------------
A missing column, an unparseable index, a too-short frame, or a
(timeframe, market structure) pair with no calibration all yield SUSPECT and
name the check that did not run. The only route to CLEAN is every check
actually executing and passing. There is no silent truncation and no silent
skip: skipped checks are reported.

Determinism: no RNG, no network, no wall-clock, no filesystem access.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

__all__ = [
    'Verdict',
    'Status',
    'CheckResult',
    'GapBaseline',
    'AuthenticityReport',
    'expected_gap_baseline',
    'audit_ohlcv',
    'assert_tradeable',
]

OHLC = ('open', 'high', 'low', 'close')
MIN_ROWS = 60

# Strict OHLC violations above this fraction are treated as corruption;
# at or below it they are recorded as a vendor artifact and only downgrade
# the verdict to SUSPECT. Derived from measurement, not taste: genuine Yahoo
# daily FX reaches 3.31% (24/725 EURUSD), intraday Yahoo and a genuine MT5
# export reach 0.00%.
INVARIANT_CORRUPT_RATE = 0.05


class Verdict(str, Enum):
    """Overall authenticity verdict. Str-valued so it serialises to JSON."""

    CLEAN = 'CLEAN'
    SUSPECT = 'SUSPECT'
    CORRUPT = 'CORRUPT'


class Status(str, Enum):
    """Per-check outcome."""

    PASS = 'PASS'
    FAIL = 'FAIL'
    SKIPPED = 'SKIPPED'


@dataclass(frozen=True)
class CheckResult:
    """One named check and its outcome."""

    name: str
    status: Status
    detail: str
    severity: Verdict = Verdict.SUSPECT
    measurements: Dict[str, Any] = field(default_factory=dict)

    @property
    def worst(self) -> Verdict:
        if self.status is Status.SKIPPED:
            return Verdict.SUSPECT
        if self.status is Status.FAIL:
            return self.severity
        return Verdict.CLEAN

    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'status': self.status.value,
            'detail': self.detail,
            'severity': self.severity.value,
            'measurements': self.measurements,
        }


@dataclass(frozen=True)
class GapBaseline:
    """Expected gap-continuity envelope for one (timeframe, structure) class.

    Every bound below is anchored to a real series measured in this repo or
    from Yahoo, then widened by a documented margin. ``basis`` names the
    control so the number can be re-derived rather than trusted.
    """

    timeframe_bucket: str
    market_structure: str
    timeframe_seconds: float
    rho_floor: float
    rho_ceiling: float
    zero_gap_low: float
    zero_gap_high: float
    calibrated: bool
    basis: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            'timeframe_bucket': self.timeframe_bucket,
            'market_structure': self.market_structure,
            'timeframe_seconds': self.timeframe_seconds,
            'rho_floor': self.rho_floor,
            'rho_ceiling': self.rho_ceiling,
            'zero_gap_low': self.zero_gap_low,
            'zero_gap_high': self.zero_gap_high,
            'calibrated': self.calibrated,
            'basis': self.basis,
        }


@dataclass(frozen=True)
class AuthenticityReport:
    """Result of :func:`audit_ohlcv`."""

    verdict: Verdict
    rows: int
    timeframe_seconds: Optional[float]
    timeframe_bucket: Optional[str]
    market_structure: Optional[str]
    baseline: Optional[GapBaseline]
    checks: Tuple[CheckResult, ...]
    skipped: Tuple[str, ...]

    @property
    def is_tradeable(self) -> bool:
        return self.verdict is Verdict.CLEAN

    def failures(self) -> Tuple[CheckResult, ...]:
        return tuple(c for c in self.checks if c.status is Status.FAIL)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'verdict': self.verdict.value,
            'rows': self.rows,
            'timeframe_seconds': self.timeframe_seconds,
            'timeframe_bucket': self.timeframe_bucket,
            'market_structure': self.market_structure,
            'baseline': self.baseline.to_dict() if self.baseline else None,
            'checks': [c.to_dict() for c in self.checks],
            'skipped': list(self.skipped),
        }


# --------------------------------------------------------------------------
# Baseline table. Keys are (timeframe_bucket, market_structure).
# Uncalibrated combinations are present with calibrated=False so the caller
# gets an explicit SKIPPED and a SUSPECT verdict rather than a silent pass.
# --------------------------------------------------------------------------

_BASELINES: Dict[Tuple[str, str], GapBaseline] = {
    ('intraday_tight', 'session'): GapBaseline(
        'intraday_tight', 'session', 0.0, 0.005, 5.0, 0.20, 0.85, True,
        'genuine MT5 EURUSD_15M.csv (archive/external_backup/smc/tests/'
        'test_data/EURUSD/, 24424 bars) rho=0.036077 '
        'zero_gap=50.09%; genuine Yahoo EURUSD M15 (5592 bars) rho=0.332268 '
        'zero_gap=56.39%. Floor set 7x below the lowest genuine value, '
        'ceiling 15x above the highest.'),
    ('intraday_tight', 'continuous_247'): GapBaseline(
        'intraday_tight', 'continuous_247', 0.0, 0.005, 5.0, 0.20, 0.85, False,
        'no continuous-market intraday control available in-repo; envelope '
        'borrowed from the session intraday class and NOT independently '
        'calibrated, so the check reports SKIPPED.'),
    ('intraday_hour', 'session'): GapBaseline(
        'intraday_hour', 'session', 0.0, 0.02, 5.0, 0.15, 0.85, True,
        'genuine Yahoo EURUSD 1h (17240 bars) rho=0.205133 '
        'zero_gap=41.35%. Floor 10x below, ceiling 24x above.'),
    ('intraday_hour', 'continuous_247'): GapBaseline(
        'intraday_hour', 'continuous_247', 0.0, 0.02, 5.0, 0.15, 0.85, False,
        'no continuous-market hourly control available in-repo; not '
        'independently calibrated, so the check reports SKIPPED.'),
    ('intraday_day', 'session'): GapBaseline(
        'intraday_day', 'session', 0.0, 0.01, 5.0, 0.05, 0.60, False,
        'no 2h-23h control measured; not independently calibrated, so the '
        'check reports SKIPPED.'),
    ('intraday_day', 'continuous_247'): GapBaseline(
        'intraday_day', 'continuous_247', 0.0, 0.01, 5.0, 0.05, 0.60, False,
        'no continuous 2h-23h control measured; not independently calibrated, '
        'so the check reports SKIPPED.'),
    ('daily_or_longer', 'session'): GapBaseline(
        'daily_or_longer', 'session', 0.0, 0.01, 1e9, 0.0, 0.15, True,
        'genuine Yahoo EURUSD 1d (725 bars) rho=78.774628 zero_gap=0.28%. '
        'Daily session bars have a huge rho because open rarely equals the '
        'prior close, so in practice the floor is what binds; the upper bound '
        'is still enforced -- rho above 1e9 fails at SUSPECT severity -- but '
        'it sits so far above any real series that it cannot separate one '
        'from another. Both daily entries share rho_ceiling=1e9, so rho_floor '
        'is the only field that distinguishes them: 0.0005 for '
        'continuous_247 vs 0.01 for session, i.e. 20x stricter for session.'),
    ('daily_or_longer', 'continuous_247'): GapBaseline(
        'daily_or_longer', 'continuous_247', 0.0, 0.0005, 1e9, 0.0, 0.15, True,
        'genuine Yahoo BTC-USD 1d (730 bars) rho=0.005137 zero_gap=1.37%. '
        'Floor 10x below the genuine value; the flattened BTC-USD_1d.csv '
        'sits at rho=8.7e-06, which is 57x below this floor and 590x below '
        'the genuine measurement.'),
}


# --------------------------------------------------------------------------
# Frame extraction
# --------------------------------------------------------------------------


def _resolve_ohlc_columns(df: pd.DataFrame) -> Dict[str, Optional[str]]:
    """Map canonical names to the frame's actual column labels.

    Case-insensitive on purpose: MetaTrader text exports the repo's own
    control fixture uses (``EURUSD_15M.csv``) carry ``Open/High/Low/Close``,
    and a genuine MT5 export must not be reported as corrupt merely for its
    header casing. Returns None for any canonical field with no match.
    """
    lookup = {str(c).strip().lower(): c for c in df.columns}
    return {canon: lookup.get(canon) for canon in OHLC}


def _resolve_time_column(df: pd.DataFrame, time_column: Optional[str]) -> Optional[str]:
    if time_column is not None:
        return time_column if time_column in df.columns else None
    for cand in ('date', 'Date', 'datetime', 'Datetime', 'timestamp', 'time'):
        if cand in df.columns:
            return cand
    if isinstance(df.index, pd.DatetimeIndex):
        return None  # index already carries time
    return None


def _to_datetime_index(
    df: pd.DataFrame, time_column: Optional[str]
) -> Tuple[Optional[pd.DatetimeIndex], str]:
    """Return a tz-naive, sorted DatetimeIndex plus a reason on failure."""
    if time_column is None:
        if not isinstance(df.index, pd.DatetimeIndex):
            return None, 'no datetime index and no recognisable time column'
        idx = df.index
    else:
        raw = df[time_column]
        try:
            idx = pd.DatetimeIndex(pd.to_datetime(raw, format='mixed', utc=True))
        except Exception as exc:  # pragma: no cover - defensive
            return None, f'could not parse {time_column!r} as datetimes: {exc}'
    if getattr(idx, 'tz', None) is not None:
        idx = idx.tz_convert('UTC').tz_localize(None)
    # pandas 3.x may hand back datetime64[us] or [s], whose .asi8 is *not*
    # nanoseconds. Normalising to ns here means every downstream consumer
    # divides by 1e9 correctly. Without this a daily series reports a median
    # interval of 86.4s, is misclassified as intraday_tight, and lands in an
    # uncalibrated class where gap_continuity is skipped -- silently passing
    # the very file this module exists to catch.
    return pd.DatetimeIndex(idx).as_unit('ns'), ''


def _timeframe_bucket(secs: Optional[float]) -> Optional[str]:
    if secs is None or not np.isfinite(secs) or secs <= 0:
        return None
    if secs <= 300:
        return 'intraday_tight'
    if secs <= 3600:
        return 'intraday_hour'
    if secs < 86400:
        return 'intraday_day'
    return 'daily_or_longer'


def _infer_market_structure(ts: pd.DatetimeIndex) -> str:
    """Data-derived only: a 24/7 instrument covers all seven weekdays.

    No symbol list, no per-instrument table. EURUSD covers five weekdays
    (session); BTC covers seven (continuous_247).
    """
    if len(ts) == 0:
        return 'unknown'
    return 'continuous_247' if len(set(ts.dayofweek)) == 7 else 'session'


def _median_interval_seconds(ts: pd.DatetimeIndex) -> Optional[float]:
    if len(ts) < 3:
        return None
    diffs = np.diff(ts.asi8) / 1e9
    diffs = diffs[diffs > 0]
    if diffs.size == 0:
        return None
    return float(np.median(diffs))


def expected_gap_baseline(
    df: pd.DataFrame, time_column: Optional[str] = None
) -> Optional[GapBaseline]:
    """Baseline for ``df``'s own (timeframe, market structure) class.

    Returns ``None`` when the time axis cannot be resolved. The returned
    object carries ``calibrated=False`` for classes with no measured real
    control, which callers must treat as a skip.
    """
    col = _resolve_time_column(df, time_column)
    ts, _ = _to_datetime_index(df, col)
    if ts is None:
        return None
    secs = _median_interval_seconds(ts)
    bucket = _timeframe_bucket(secs)
    structure = _infer_market_structure(ts)
    if bucket is None:
        return None
    base = _BASELINES.get((bucket, structure))
    if base is None:
        return GapBaseline(bucket, structure, float(secs), 0.0, 0.0, 0.0, 0.0,
                           False, f'no envelope defined for {bucket}/{structure}')
    return GapBaseline(bucket, structure, float(secs), base.rho_floor,
                       base.rho_ceiling, base.zero_gap_low, base.zero_gap_high,
                       base.calibrated, base.basis)


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def _skip(name: str, detail: str, measurements: Optional[Dict[str, Any]] = None
          ) -> CheckResult:
    return CheckResult(name, Status.SKIPPED, detail, Verdict.SUSPECT,
                       measurements or {})


def _check_ohlc_invariants(o, h, l, c) -> CheckResult:
    """Strict OHLC consistency, with severity scaled by the violation rate.

    Genuine vendor data violates these invariants: Yahoo's daily FX bars
    carry Open==Close with a High/Low drawn from another session on 24/725
    EURUSD bars (3.31%) and 17/725 GBPUSD bars (2.35%). Intraday Yahoo and a
    genuine MT5 export violate them 0 times. A hard CORRUPT verdict at any
    non-zero count therefore condemns real data, so the split is drawn at 5%,
    above the worst genuine rate measured.
    """
    hi_bad = int(np.sum(h < np.maximum(o, c)))
    lo_bad = int(np.sum(l > np.minimum(o, c)))
    cross_bad = int(np.sum(h < l))
    nonpos = int(np.sum(np.minimum(o, c) <= 0))
    total = hi_bad + lo_bad + cross_bad + nonpos
    n = int(o.size)
    frac = total / n if n else 1.0
    m = {'high_below_max_oc': hi_bad, 'low_above_min_oc': lo_bad,
         'high_below_low': cross_bad, 'nonpositive_price': nonpos,
         'violations': total, 'rows': n, 'violation_rate': frac}
    if not total:
        return CheckResult('ohlc_invariants', Status.PASS,
                           'all bars satisfy high>=max(o,c), low<=min(o,c), '
                           'high>=low', Verdict.SUSPECT, m)
    detail = (f'{total} inconsistent bar(s) of {n} ({frac*100:.3f}%): '
              f'high<max(o,c)={hi_bad}, low>min(o,c)={lo_bad}, '
              f'high<low={cross_bad}, nonpositive={nonpos}')
    if nonpos or cross_bad or frac > INVARIANT_CORRUPT_RATE:
        return CheckResult('ohlc_invariants', Status.FAIL, detail,
                           Verdict.CORRUPT, m)
    return CheckResult(
        'ohlc_invariants', Status.FAIL,
        detail + f' - within the {INVARIANT_CORRUPT_RATE*100:.0f}% vendor '
                  f'artifact band observed in genuine Yahoo daily FX, so not '
                  f'corruption on its own',
        Verdict.SUSPECT, m)



def _check_degenerate(o, h, l, c) -> CheckResult:
    allv = np.concatenate([o, h, l, c])
    uniq = int(np.unique(allv).size)
    span = float(allv.max() - allv.min())
    m = {'distinct_ohlc_values': uniq, 'price_span': span,
         'distinct_ratio': uniq / allv.size}
    if span <= 0.0:
        return CheckResult('non_degenerate_levels', Status.FAIL,
                           'price never changes across the whole frame (span=0)',
                           Verdict.CORRUPT, m)
    if uniq < 5:
        return CheckResult('non_degenerate_levels', Status.FAIL,
                           f'only {uniq} distinct price level(s) in the frame',
                           Verdict.CORRUPT, m)
    return CheckResult('non_degenerate_levels', Status.PASS,
                       f'{uniq} distinct levels, span={span:.6g}', Verdict.SUSPECT, m)


def _check_time_axis(ts: pd.DatetimeIndex) -> CheckResult:
    if len(ts) < 2:
        return _skip('time_axis', 'fewer than 2 timestamps')
    dupes = int(len(ts) - len(np.unique(ts.asi8)))
    monotonic = bool(pd.DatetimeIndex(ts).is_monotonic_increasing)
    m = {'duplicates': dupes, 'monotonic_increasing': monotonic,
         'first': str(ts[0]), 'last': str(ts[-1])}
    if dupes:
        return CheckResult('time_axis', Status.FAIL,
                           f'{dupes} duplicated timestamp(s)', Verdict.CORRUPT, m)
    if not monotonic:
        return CheckResult('time_axis', Status.FAIL,
                           'timestamps are not monotonically increasing',
                           Verdict.CORRUPT, m)
    return CheckResult('time_axis', Status.PASS,
                       'strictly increasing, no duplicates', Verdict.SUSPECT, m)


def _check_interval_structure(ts: pd.DatetimeIndex, structure: str) -> CheckResult:
    """Duplicate/spacing continuity. Irregular spacing is normal for session
    instruments (overnight and weekend holes) so only continuous markets get
    the spacing check; the rest report PASS with the reason recorded."""
    if len(ts) < 3:
        return _skip('interval_structure', 'fewer than 3 timestamps')
    diffs = np.diff(ts.asi8) / 1e9
    diffs = diffs[diffs > 0]
    if diffs.size == 0:
        return _skip('interval_structure', 'no positive intervals')
    med = float(np.median(diffs))
    m = {'median_interval_s': med, 'max_interval_s': float(diffs.max()),
         'min_interval_s': float(diffs.min())}
    if structure != 'continuous_247':
        m['checked'] = False
        return CheckResult('interval_structure', Status.PASS,
                           'session instrument: irregular spacing expected, '
                           'spacing check not applicable', Verdict.SUSPECT, m)
    gapped = diffs[diffs > med * 1.5]
    m['checked'] = True
    m['irregular_gap_count'] = int(gapped.size)
    if gapped.size == 0:
        return CheckResult('interval_structure', Status.PASS,
                           f'continuous market, spacing uniform at {med:g}s',
                           Verdict.SUSPECT, m)
    return CheckResult('interval_structure', Status.FAIL,
                       f'{gapped.size} hole(s) in a 24/7 series '
                       f'(median {med:g}s, max {diffs.max():g}s) - an '
                       f'always-open market has no holes',
                       Verdict.CORRUPT, m)


def _gap_measurements(o, c) -> Dict[str, Any]:
    """The two quantities the continuity contract is built on."""
    within = np.abs(c - o)
    across = np.abs(o[1:] - c[:-1])
    mw = float(within.mean()) if within.size else 0.0
    ma = float(across.mean()) if across.size else 0.0
    zero_across = float(np.mean(o[1:] == c[:-1])) if across.size else 0.0
    zero_within = float(np.mean(c == o)) if within.size else 0.0
    return {
        'within_mean': mw,
        'across_mean': ma,
        'rho': (ma / mw) if mw > 0 else float('inf'),
        'zero_gap_rate': zero_across,
        'zero_body_rate': zero_within,
        'median_within': float(np.median(within)) if within.size else 0.0,
        'median_across': float(np.median(across)) if across.size else 0.0,
        'min_nonzero_across': float(across[across > 0].min()) if np.any(across > 0) else 0.0,
        'min_nonzero_within': float(within[within > 0].min()) if np.any(within > 0) else 0.0,
    }


def _check_gap_continuity(o, c, base: Optional[GapBaseline]) -> CheckResult:
    """The core check. ``rho`` collapsed toward zero means the inter-bar
    boundary was suppressed - the exact defect in BTC-USD_1d.csv."""
    if len(o) < 3:
        return _skip('gap_continuity', 'fewer than 3 bars')
    m = _gap_measurements(o, c)
    if base is None:
        return _skip('gap_continuity',
                     'no baseline could be resolved for this time axis', m)
    m['baseline'] = base.to_dict()
    if not base.calibrated:
        return _skip('gap_continuity',
                     f'{base.timeframe_bucket}/{base.market_structure} has no '
                     f'measured real control; refusing to pass an uncalibrated '
                     f'class', m)
    rho = m['rho']
    if rho < base.rho_floor:
        return CheckResult(
            'gap_continuity', Status.FAIL,
            f'rho={rho:.6g} is below the {base.timeframe_bucket}/'
            f'{base.market_structure} floor {base.rho_floor:.6g} - the '
            f'inter-bar boundary has been suppressed (mean |open[i]-'
            f'close[i-1]|={m["across_mean"]:.6g} vs mean |close[i]-open[i]|='
            f'{m["within_mean"]:.6g})',
            Verdict.CORRUPT, m)
    if rho > base.rho_ceiling:
        return CheckResult(
            'gap_continuity', Status.FAIL,
            f'rho={rho:.6g} exceeds the ceiling {base.rho_ceiling:.6g} - bar '
            f'bodies are anomalously small relative to the boundary, which is '
            f'not a property of any calibrated class',
            Verdict.SUSPECT, m)
    return CheckResult('gap_continuity', Status.PASS,
                       f'rho={rho:.6g} within [{base.rho_floor:.6g}, '
                       f'{base.rho_ceiling:.6g}] for '
                       f'{base.timeframe_bucket}/{base.market_structure}',
                       Verdict.SUSPECT, m)


def _check_zero_gap_rate(o, c, base: Optional[GapBaseline]) -> CheckResult:
    """Corroborating only, and deliberately banded per class.

    A fixed threshold here is the known trap: real EURUSD M15 reaches 56.4%
    and the genuine MT5 export 50.1%, so any constant that catches the
    flattened BTC file also condemns real intraday FX.
    """
    if len(o) < 3:
        return _skip('zero_gap_rate', 'fewer than 3 bars')
    zg = float(np.mean(o[1:] == c[:-1]))
    m = {'zero_gap_rate': zg}
    if base is None:
        return _skip('zero_gap_rate', 'no baseline resolved', m)
    if not base.calibrated:
        return _skip('zero_gap_rate', 'class not calibrated', m)
    m['band'] = [base.zero_gap_low, base.zero_gap_high]
    if base.zero_gap_low <= zg <= base.zero_gap_high:
        return CheckResult('zero_gap_rate', Status.PASS,
                           f'P(open==prior_close)={zg*100:.3f}% within '
                           f'[{base.zero_gap_low*100:.1f}%, '
                           f'{base.zero_gap_high*100:.1f}%]', Verdict.SUSPECT, m)
    if zg > base.zero_gap_high:
        return CheckResult(
            'zero_gap_rate', Status.FAIL,
            f'P(open==prior_close)={zg*100:.3f}% exceeds the '
            f'{base.market_structure} ceiling {base.zero_gap_high*100:.1f}% - '
            f'the boundary is saturated, not merely sparse',
            Verdict.CORRUPT, m)
    return CheckResult(
        'zero_gap_rate', Status.FAIL,
        f'P(open==prior_close)={zg*100:.3f}% is below the floor '
        f'{base.zero_gap_low*100:.1f}% for a real {base.market_structure} '
        f'series at this timeframe',
        Verdict.SUSPECT, m)


def _check_volume(df: pd.DataFrame, base: Optional[GapBaseline]) -> CheckResult:
    """Volume is reported, not policed.

    A constant column is normal for Yahoo-sourced FX (confirmed zero on every
    bar of the live control), and a populated-but-wrong column cannot be
    detected without an external reference. So this never returns FAIL: a
    constant column is SUSPECT and named as unmeasurable, and a varying
    column is left for the reference-series audit.
    """
    col = next((c for c in ('volume', 'Volume', 'tick_volume', 'Tickvol')
                if c in df.columns), None)
    if col is None:
        return _skip('volume', 'no volume column present', {'column': None})
    v = pd.to_numeric(df[col], errors='coerce').dropna().to_numpy(dtype=float)
    if v.size < 3:
        return _skip('volume', f'{col!r} has fewer than 3 usable values', {'column': col})
    distinct = int(np.unique(v).size)
    m = {'column': col, 'count': int(v.size), 'distinct': distinct,
         'min': float(v.min()), 'median': float(np.median(v)),
         'max': float(v.max()), 'mean': float(v.mean())}
    if np.all(v == v[0]):
        m['usable'] = False
        return CheckResult('volume', Status.FAIL,
                           f'{col!r} is constant at {v[0]:g} - carries no '
                           f'information (normal for Yahoo FX, but then the '
                           f'signal is unmeasurable rather than real)',
                           Verdict.SUSPECT, m)
    m['usable'] = True
    return CheckResult('volume', Status.PASS,
                       f'{col!r} varies ({distinct} distinct values)', 
                       Verdict.SUSPECT, m)


def _check_price_grid(o, h, l, c) -> CheckResult:
    """Report grid alignment; never fail on it.

    A float64 representation error makes a clean 5-decimal value look
    off-grid by ~1e-11. Both the genuine MT5 export and the candidate show the
    identical 1.455e-11 residual, so this measurement cannot separate them
    and is therefore recorded as information only.
    """
    vals = np.concatenate([o, h, l, c])
    vals = vals[np.isfinite(vals)]
    if vals.size == 0:
        return _skip('price_grid', 'no usable OHLC values')
    res = np.abs(vals * 1e5 - np.round(vals * 1e5))
    m = {'max_grid_residual': float(res.max()),
         'frac_off_grid': float(np.mean(res > 1e-6))}
    return CheckResult('price_grid', Status.PASS,
                       f'max 1e-5-grid residual {res.max():.3e} '
                       f'({m["frac_off_grid"]*100:.3f}% off-grid) - recorded, '
                       f'not a defect: float64 rounding gives the same '
                       f'residual on genuine MT5 text', Verdict.SUSPECT, m)


def audit_ohlcv(
    df: pd.DataFrame,
    time_column: Optional[str] = None,
    asset_class: Optional[str] = None,
) -> AuthenticityReport:
    """Audit ``df`` for gap-continuity integrity. Fails closed.

    ``asset_class`` is accepted for provenance and recorded, but the
    measurement is inferred from the data itself: market structure comes from
    the weekday coverage of the index, and the timeframe from the median
    inter-bar interval. No per-symbol or per-instrument constant is consulted,
    which is precisely the defect that let a hardcoded 1.6% BTC threshold pass
    a flattened series.

    Returns SUSPECT (never CLEAN) when any check is skipped, when a check
    fails at non-CORRUPT severity, or when the class is uncalibrated.
    """
    if not isinstance(df, pd.DataFrame):
        return AuthenticityReport(
            Verdict.SUSPECT, 0, None, None, None, None,
            (CheckResult('input', Status.SKIPPED,
                         f'expected a DataFrame, got {type(df).__name__}',
                         Verdict.SUSPECT, {}),),
            ('input',))

    rows = int(len(df))
    checks: List[CheckResult] = []

    ohlc_cols = _resolve_ohlc_columns(df)
    missing = [c for c in OHLC if ohlc_cols[c] is None]
    if missing:
        for c in missing:
            checks.append(CheckResult(
                f'columns.{c}', Status.FAIL,
                f'required OHLC column {c!r} is absent (present: '
                f'{sorted(str(x) for x in df.columns)})', Verdict.CORRUPT, {}))
        return AuthenticityReport(
            Verdict.CORRUPT, rows, None, None, None, None, tuple(checks),
            tuple(f'columns.{c}' for c in missing))

    if rows < MIN_ROWS:
        return AuthenticityReport(
            Verdict.SUSPECT, rows, None, None, None, None,
            (CheckResult('min_rows', Status.FAIL,
                         f'{rows} rows is below the {MIN_ROWS} required for a '
                         f'meaningful gap-continuity measurement',
                         Verdict.SUSPECT, {'rows': rows, 'minimum': MIN_ROWS}),),
            ('min_rows',))

    o = pd.to_numeric(df[ohlc_cols['open']], errors='coerce').to_numpy(dtype=float)
    h = pd.to_numeric(df[ohlc_cols['high']], errors='coerce').to_numpy(dtype=float)
    l = pd.to_numeric(df[ohlc_cols['low']], errors='coerce').to_numpy(dtype=float)
    c = pd.to_numeric(df[ohlc_cols['close']], errors='coerce').to_numpy(dtype=float)
    if not (np.isfinite(o).all() and np.isfinite(h).all()
            and np.isfinite(l).all() and np.isfinite(c).all()):
        bad = int((~np.isfinite(o)).sum() + (~np.isfinite(h)).sum()
                  + (~np.isfinite(l)).sum() + (~np.isfinite(c)).sum())
        return AuthenticityReport(
            Verdict.CORRUPT, rows, None, None, None, None,
            (CheckResult('numeric_coercion', Status.FAIL,
                         f'{bad} non-finite OHLC value(s) after coercion',
                         Verdict.CORRUPT, {'count': bad}),),
            ('numeric_coercion',))

    col = _resolve_time_column(df, time_column)
    ts, reason = _to_datetime_index(df, col)
    if ts is None:
        base = None
        secs: Optional[float] = None
        bucket: Optional[str] = None
        structure: Optional[str] = None
        checks.append(_skip('time_axis', reason))
        checks.append(_skip('gap_continuity', 'time axis unresolved'))
        checks.append(_skip('zero_gap_rate', 'time axis unresolved'))
        checks.append(_skip('interval_structure', 'time axis unresolved'))
    else:
        order = np.argsort(ts.asi8, kind='stable')
        ts = ts[order]
        o, h, l, c = o[order], h[order], l[order], c[order]
        secs = _median_interval_seconds(ts)
        bucket = _timeframe_bucket(secs)
        structure = _infer_market_structure(ts)
        base = expected_gap_baseline(df, time_column)
        checks.append(_check_time_axis(ts))
        checks.append(_check_interval_structure(ts, structure or 'unknown'))
        checks.append(_check_gap_continuity(o, c, base))
        checks.append(_check_zero_gap_rate(o, c, base))

    checks.append(_check_ohlc_invariants(o, h, l, c))
    checks.append(_check_degenerate(o, h, l, c))
    checks.append(_check_price_grid(o, h, l, c))
    checks.append(_check_volume(df, base))

    skipped = tuple(chk.name for chk in checks if chk.status is Status.SKIPPED)
    severities = [chk.worst for chk in checks]
    if any(s is Verdict.CORRUPT for s in severities):
        verdict = Verdict.CORRUPT
    elif any(s is Verdict.SUSPECT for s in severities):
        verdict = Verdict.SUSPECT
    else:
        verdict = Verdict.CLEAN

    report = AuthenticityReport(verdict, rows, secs, bucket, structure, base,
                                tuple(checks), skipped)
    logger.debug('audit_ohlcv: %s rows=%d verdict=%s skipped=%s',
                 bucket, rows, verdict.value, list(skipped))
    if asset_class is not None:
        logger.debug('audit_ohlcv: caller-declared asset_class=%s', asset_class)
    return report


class InauthenticBarData(AssertionError):
    """Raised by :func:`assert_tradeable` when a frame is not CLEAN."""

    def __init__(self, report: AuthenticityReport):
        self.report = report
        lines = [
            f'bar data failed authenticity audit: {report.verdict.value}',
            f'  rows={report.rows} timeframe={report.timeframe_bucket}'
            f'/{report.market_structure}',
        ]
        for chk in report.checks:
            mark = {'PASS': '  ok  ', 'FAIL': ' FAIL ', 'SKIPPED': ' SKIP '}[chk.status.value]
            lines.append(f'[{mark}] {chk.name}: {chk.detail}')
        super().__init__('\n'.join(lines))


def assert_tradeable(df: pd.DataFrame, time_column: Optional[str] = None,
                     asset_class: Optional[str] = None) -> AuthenticityReport:
    """Return the report, or raise :class:`InauthenticBarData` unless CLEAN.

    Fails closed. A frame that is too short, missing a column, or whose class
    has no real control raises rather than passing, so a caller cannot
    accidentally treat an unaudited series as tradable.

    Raises
    ------
    InauthenticBarData
        When the verdict is anything other than ``Verdict.CLEAN``.
    """
    report = audit_ohlcv(df, time_column=time_column, asset_class=asset_class)
    if report.verdict is not Verdict.CLEAN:
        raise InauthenticBarData(report)
    return report