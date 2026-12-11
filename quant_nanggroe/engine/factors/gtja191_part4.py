"""Guotai Junan 191 Alphas — Part 4."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.factors.base import (
    decay_linear,
    delay,
    delta,
    rank,
    safe_div,
    signed_power,
    ts_argmax,
    ts_argmin,
    ts_corr,
    ts_cov,
    ts_max,
    ts_mean,
    ts_min,
    ts_rank,
    ts_std,
    vwap,
)


def compute_alpha_115(panel):
    """Compute gtja191_115.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    left = rank(ts_corr(h * 0.9 + c * 0.1, ts_mean(v, 30), 10))
    right = rank(ts_corr(ts_rank((h + l) / 2.0, 4), ts_rank(v, 10), 7))
    arr = np.power(left.to_numpy(dtype=np.float64, na_value=np.nan),
                   right.to_numpy(dtype=np.float64, na_value=np.nan))
    out = pd.DataFrame(arr, index=left.index, columns=left.columns)
    return out


__alpha_meta_alpha_116 = {
    'id': 'gtja191_116',
    'theme': ['momentum'],
    'formula_latex': 'regbeta(close,sequence(20),20)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': 'Rolling OLS slope vs. linear index; cov(c,t,20)/var(t,20).',
}



def compute_alpha_116(panel):
    """Compute gtja191_116.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    n = 20
    t = pd.DataFrame(
        np.tile(np.arange(c.shape[0], dtype=np.float64).reshape(-1, 1), (1, c.shape[1])),
        index=c.index, columns=c.columns,
    )
    beta = safe_div(ts_cov(c, t, n), ts_std(t, n) ** 2)
    return beta


__alpha_meta_alpha_117 = {
    'id': 'gtja191_117',
    'theme': ['volume', 'momentum'],
    'formula_latex': 'tsrank(v,32)*(1-tsrank(c+h-l,16))*(1-tsrank(ret,32))',
    'columns_required': ['close', 'high', 'low', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 32,
    'min_warmup_bars': 33,
    'notes': 'ret = close/delay(close,1) - 1.',
}



def compute_alpha_117(panel):
    """Compute gtja191_117.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    ret = safe_div(c, c.shift(1)) - 1.0
    out = (ts_rank(v, 32) * (1.0 - ts_rank((c + h) - l, 16))) * (1.0 - ts_rank(ret, 32))
    return out


__alpha_meta_alpha_118 = {
    'id': 'gtja191_118',
    'theme': ['reversal'],
    'formula_latex': 'sum(h-o,20)/sum(o-l,20)*100',
    'columns_required': ['open', 'high', 'low', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_118(panel):
    """Compute gtja191_118.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    out = safe_div((h - o).rolling(20).sum(), (o - l).rolling(20).sum()) * 100.0
    return out


__alpha_meta_alpha_119 = {
    'id': 'gtja191_119',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 26,
    'min_warmup_bars': 60,
    'notes': '',
}



def compute_alpha_119(panel):
    """Compute gtja191_119.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = rank(decay_linear(ts_corr(vw, ts_mean(v, 5).rolling(26).sum(), 5), 7))
    inner = ts_min(ts_corr(rank(o), rank(ts_mean(v, 15)), 21), 9)
    right = rank(decay_linear(ts_rank(inner, 7), 8))
    out = left - right
    return out


__alpha_meta_alpha_120 = {
    'id': 'gtja191_120',
    'theme': ['reversal'],
    'formula_latex': 'rank(vwap-close)/rank(vwap+close)',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 1,
    'notes': '',
}



def compute_alpha_120(panel):
    """Compute gtja191_120.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    vw = vwap(panel, "equity_cn")

    out = safe_div(rank(vw - c), rank(vw + c))
    return out


__alpha_meta_alpha_121 = {
    'id': 'gtja191_121',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 80,
    'notes': '',
}



def compute_alpha_121(panel):
    """Compute gtja191_121.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = rank(vw - ts_min(vw, 12))
    inner = ts_corr(ts_rank(vw, 20), ts_rank(ts_mean(v, 60), 2), 18)
    right = ts_rank(inner, 3)
    arr = np.power(left.to_numpy(dtype=np.float64, na_value=np.nan),
                   right.to_numpy(dtype=np.float64, na_value=np.nan))
    out = pd.DataFrame(arr, index=left.index, columns=left.columns) * -1.0
    return out


__alpha_meta_alpha_122 = {
    'id': 'gtja191_122',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 13,
    'min_warmup_bars': 40,
    'notes': 'Triple SMA of log close.',
}



def compute_alpha_122(panel):
    """Compute gtja191_122.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    s = _sma(_sma(_sma(np.log(c), 13, 2), 13, 2), 13, 2)
    out = safe_div(s - s.shift(1), s.shift(1))
    return out


__alpha_meta_alpha_123 = {
    'id': 'gtja191_123',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 90,
    'notes': '',
}



def compute_alpha_123(panel):
    """Compute gtja191_123.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    left = rank(ts_corr(((h + l) / 2.0).rolling(20).sum(), ts_mean(v, 60).rolling(20).sum(), 9))
    right = rank(ts_corr(l, v, 6))
    out = (left < right).astype("float64") * -1.0
    return out


__alpha_meta_alpha_124 = {
    'id': 'gtja191_124',
    'theme': ['reversal'],
    'formula_latex': '(close-vwap)/decay_linear(rank(tsmax(close,30)),2)',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 30,
    'min_warmup_bars': 32,
    'notes': '',
}



def compute_alpha_124(panel):
    """Compute gtja191_124.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    vw = vwap(panel, "equity_cn")

    out = safe_div(c - vw, decay_linear(rank(ts_max(c, 30)), 2))
    return out


__alpha_meta_alpha_125 = {
    'id': 'gtja191_125',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 120,
    'notes': '',
}



def compute_alpha_125(panel):
    """Compute gtja191_125.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    num = rank(decay_linear(ts_corr(vw, ts_mean(v, 80), 17), 20))
    den = rank(decay_linear(delta(c * 0.5 + vw * 0.5, 3), 16))
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_126 = {
    'id': 'gtja191_126',
    'theme': ['reversal'],
    'formula_latex': '(c+h+l)/3',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 1,
    'notes': '',
}



def compute_alpha_126(panel):
    """Compute gtja191_126.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    out = (c + h + l) / 3.0
    return out


__alpha_meta_alpha_127 = {
    'id': 'gtja191_127',
    'theme': ['volatility'],
    'formula_latex': 'sqrt(mean((100*(c-tsmax(c,12))/tsmax(c,12))^2,12))',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 24,
    'notes': '',
}



def compute_alpha_127(panel):
    """Compute gtja191_127.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    ratio = safe_div(c - ts_max(c, 12), ts_max(c, 12)) * 100.0
    out = ts_mean(ratio ** 2, 12) ** 0.5
    return out


__alpha_meta_alpha_128 = {
    'id': 'gtja191_128',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 14,
    'min_warmup_bars': 16,
    'notes': '',
}



def compute_alpha_128(panel):
    """Compute gtja191_128.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    tp = (h + l + c) / 3.0
    dtp = tp - tp.shift(1)
    up = (tp * v).where(dtp > 0, 0.0).rolling(14).sum()
    down = (tp * v).where(dtp < 0, 0.0).rolling(14).sum()
    ratio = safe_div(up, down)
    out = 100.0 - 100.0 / (1.0 + ratio)
    return out


__alpha_meta_alpha_129 = {
    'id': 'gtja191_129',
    'theme': ['momentum'],
    'formula_latex': 'sum(abs(c-delay(c,1)) if dc<0 else 0,12)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 13,
    'notes': '',
}



def compute_alpha_129(panel):
    """Compute gtja191_129.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    dc = c - c.shift(1)
    out = (-dc).where(dc < 0, 0.0).rolling(12).sum()
    return out


__alpha_meta_alpha_130 = {
    'id': 'gtja191_130',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 40,
    'min_warmup_bars': 60,
    'notes': '',
}



def compute_alpha_130(panel):
    """Compute gtja191_130.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    num = rank(decay_linear(ts_corr((h + l) / 2.0, ts_mean(v, 40), 9), 10))
    den = rank(decay_linear(ts_corr(rank(vw), rank(v), 7), 3))
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_131 = {
    'id': 'gtja191_131',
    'theme': ['volume'],
    'formula_latex': 'rank(delta(vwap,1))^tsrank(corr(close,mean(v,50),18),18)',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 50,
    'min_warmup_bars': 84,
    'notes': 'DELAT in report typo = DELTA.',
}



def compute_alpha_131(panel):
    """Compute gtja191_131.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = rank(delta(vw, 1))
    right = ts_rank(ts_corr(c, ts_mean(v, 50), 18), 18)
    arr = np.power(left.to_numpy(dtype=np.float64, na_value=np.nan),
                   right.to_numpy(dtype=np.float64, na_value=np.nan))
    out = pd.DataFrame(arr, index=left.index, columns=left.columns)
    return out


__alpha_meta_alpha_132 = {
    'id': 'gtja191_132',
    'theme': ['liquidity'],
    'formula_latex': 'mean(amount,20)',
    'columns_required': ['close', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_132(panel):
    """Compute gtja191_132.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    amt = panel["amount"]
    out = ts_mean(amt, 20)
    return out


__alpha_meta_alpha_133 = {
    'id': 'gtja191_133',
    'theme': ['momentum'],
    'formula_latex': '((20-highday(high,20))/20)*100-((20-lowday(low,20))/20)*100',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_133(panel):
    """Compute gtja191_133.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    l = panel["low"]
    out = (20.0 - ts_argmax(h, 20)) / 20.0 * 100.0 - (20.0 - ts_argmin(l, 20)) / 20.0 * 100.0
    return out


__alpha_meta_alpha_134 = {
    'id': 'gtja191_134',
    'theme': ['momentum', 'volume'],
    'formula_latex': '(close-delay(close,12))/delay(close,12)*volume',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 13,
    'notes': '',
}



def compute_alpha_134(panel):
    """Compute gtja191_134.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    out = safe_div(c - c.shift(12), c.shift(12)) * v
    return out


__alpha_meta_alpha_135 = {
    'id': 'gtja191_135',
    'theme': ['momentum'],
    'formula_latex': 'sma(delay(c/delay(c,20),1),20,1)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 22,
    'notes': '',
}



def compute_alpha_135(panel):
    """Compute gtja191_135.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    ratio = safe_div(c, c.shift(20)).shift(1)
    out = _sma(ratio, 20, 1)
    return out


__alpha_meta_alpha_136 = {
    'id': 'gtja191_136',
    'theme': ['momentum', 'volume'],
    'formula_latex': '-1*rank(delta(ret,3))*corr(open,volume,10)',
    'columns_required': ['open', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 10,
    'min_warmup_bars': 11,
    'notes': 'ret = close/delay(close,1) - 1.',
}



def compute_alpha_136(panel):
    """Compute gtja191_136.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    v = panel["volume"]
    ret = safe_div(c, c.shift(1)) - 1.0
    out = (-1.0 * rank(delta(ret, 3))) * ts_corr(o, v, 10)
    return out


__alpha_meta_alpha_137 = {
    'id': 'gtja191_137',
    'theme': ['volatility'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 2,
    'notes': 'Transcribed from the standard 137 implementation; piecewise denominator.',
}



def compute_alpha_137(panel):
    """Compute gtja191_137.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    dc1 = c.shift(1)
    do1 = o.shift(1)
    dl1 = l.shift(1)
    abs_hdc = (h - dc1).abs()
    abs_ldc = (l - dc1).abs()
    abs_hdl1 = (h - dl1).abs()
    # Three candidate denominators per report
    cond1 = (abs_hdc > abs_ldc) & (abs_hdc > abs_hdl1)
    cond2 = (abs_ldc > abs_hdl1) & (abs_ldc > abs_hdc)
    den_a = abs_hdc + abs_ldc / 2.0 + (dc1 - do1).abs() / 4.0
    den_b = abs_ldc + abs_hdc / 2.0 + (dc1 - do1).abs() / 4.0
    den_c = abs_hdl1 + (dc1 - do1).abs() / 4.0
    den = den_c.where(~cond2, den_b).where(~cond1, den_a)
    num = c - dc1 + (c - o) / 2.0 + dc1 - do1
    mx = pd.DataFrame(
        np.maximum(abs_hdc.to_numpy(dtype=np.float64, na_value=np.nan),
                   abs_ldc.to_numpy(dtype=np.float64, na_value=np.nan)),
        index=c.index, columns=c.columns,
    )
    out = 16.0 * safe_div(num, den) * mx
    return out


__alpha_meta_alpha_138 = {
    'id': 'gtja191_138',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 119,
    'notes': '',
}



def compute_alpha_138(panel):
    """Compute gtja191_138.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    l = panel["low"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = rank(decay_linear(delta(l * 0.7 + vw * 0.3, 3), 20))
    inner = ts_corr(ts_rank(l, 8), ts_rank(ts_mean(v, 60), 17), 5)
    right = ts_rank(decay_linear(ts_rank(inner, 19), 16), 7)
    out = (left - right) * -1.0
    return out


__alpha_meta_alpha_139 = {
    'id': 'gtja191_139',
    'theme': ['volume'],
    'formula_latex': '-1*corr(open,volume,10)',
    'columns_required': ['open', 'volume', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 10,
    'min_warmup_bars': 10,
    'notes': '',
}



def compute_alpha_139(panel):
    """Compute gtja191_139.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    v = panel["volume"]
    out = -1.0 * ts_corr(o, v, 10)
    return out


__alpha_meta_alpha_140 = {
    'id': 'gtja191_140',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 100,
    'notes': 'MIN(a,b) elementwise -> np.minimum.',
}



def compute_alpha_140(panel):
    """Compute gtja191_140.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    left = rank(decay_linear((rank(o) + rank(l)) - (rank(h) + rank(c)), 8))
    inner = ts_corr(ts_rank(c, 8), ts_rank(ts_mean(v, 60), 20), 8)
    right = ts_rank(decay_linear(ts_rank(inner, 7), 7), 3)
    arr = np.minimum(left.to_numpy(dtype=np.float64, na_value=np.nan),
                     right.to_numpy(dtype=np.float64, na_value=np.nan))
    out = pd.DataFrame(arr, index=left.index, columns=left.columns)
    return out


__alpha_meta_alpha_141 = {
    'id': 'gtja191_141',
    'theme': ['volume'],
    'formula_latex': 'rank(corr(rank(high),rank(mean(v,15)),9))*-1',
    'columns_required': ['high', 'volume', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 15,
    'min_warmup_bars': 24,
    'notes': '',
}



def compute_alpha_141(panel):
    """Compute gtja191_141.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    v = panel["volume"]
    out = rank(ts_corr(rank(h), rank(ts_mean(v, 15)), 9)) * -1.0
    return out


__alpha_meta_alpha_142 = {
    'id': 'gtja191_142',
    'theme': ['volume', 'reversal'],
    'formula_latex': 'see body',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 26,
    'notes': '',
}



def compute_alpha_142(panel):
    """Compute gtja191_142.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    a = -1.0 * rank(ts_rank(c, 10))
    b = rank(delta(delta(c, 1), 1))
    d = rank(ts_rank(safe_div(v, ts_mean(v, 20)), 5))
    out = a * b * d
    return out


__alpha_meta_alpha_143 = {
    'id': 'gtja191_143',
    'theme': ['momentum'],
    'formula_latex': 'cumprod(1 + (c/delay(c,1)-1) if c>delay(c,1) else 0)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 2,
    'notes': 'Recursive SELF unrolled to cumulative product of (1 + up_return) since series start.',
}



def compute_alpha_143(panel):
    """Compute gtja191_143.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    dc = c - c.shift(1)
    inc = safe_div(dc, c.shift(1)).where(dc > 0, 0.0)
    out = (1.0 + inc).cumprod()
    return out


__alpha_meta_alpha_144 = {
    'id': 'gtja191_144',
    'theme': ['liquidity'],
    'formula_latex': 'see body',
    'columns_required': ['close', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': 'SUMIF -> (x*cond).rolling(n).sum(); COUNT -> cond.rolling(n).sum().',
}



def compute_alpha_144(panel):
    """Compute gtja191_144.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    amt = panel["amount"]
    dc = c - c.shift(1)
    cond = (dc < 0).astype("float64")
    x = safe_div((safe_div(c, c.shift(1)) - 1.0).abs(), amt)
    sumif = (x * cond).rolling(20).sum()
    cnt = cond.rolling(20).sum().where(lambda d: d > 0)
    out = safe_div(sumif, cnt)
    return out


__alpha_meta_alpha_145 = {
    'id': 'gtja191_145',
    'theme': ['volume'],
    'formula_latex': '(mean(v,9)-mean(v,26))/mean(v,12)*100',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 26,
    'min_warmup_bars': 26,
    'notes': '',
}



def compute_alpha_145(panel):
    """Compute gtja191_145.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    v = panel["volume"]
    out = safe_div(ts_mean(v, 9) - ts_mean(v, 26), ts_mean(v, 12)) * 100.0
    return out


__alpha_meta_alpha_146 = {
    'id': 'gtja191_146',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 81,
    'notes': 'Standardised return deviation; SMA(.,61,2)=ewm(alpha=2/61).',
}



def compute_alpha_146(panel):
    """Compute gtja191_146.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    ret = safe_div(c - c.shift(1), c.shift(1))
    ewm_ret = _sma(ret, 61, 2)
    dev = ret - ewm_ret
    left = ts_mean(dev, 20)
    right = dev
    den = _sma(dev ** 2, 60, 2)
    out = safe_div(left * right, den)
    return out


__alpha_meta_alpha_147 = {
    'id': 'gtja191_147',
    'theme': ['momentum'],
    'formula_latex': 'regbeta(mean(close,12),sequence(12))',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 24,
    'notes': 'Rolling OLS slope of MA12 against linear index, window 12.',
}



def compute_alpha_147(panel):
    """Compute gtja191_147.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    n = 12
    m = ts_mean(c, 12)
    t = pd.DataFrame(
        np.tile(np.arange(c.shape[0], dtype=np.float64).reshape(-1, 1), (1, c.shape[1])),
        index=c.index, columns=c.columns,
    )
    out = safe_div(ts_cov(m, t, n), ts_std(t, n) ** 2)
    return out


__alpha_meta_alpha_148 = {
    'id': 'gtja191_148',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 75,
    'notes': '',
}



def compute_alpha_148(panel):
    """Compute gtja191_148.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    v = panel["volume"]
    left = rank(ts_corr(o, ts_mean(v, 60).rolling(9).sum(), 6))
    right = rank(o - ts_min(o, 14))
    out = (left < right).astype("float64") * -1.0
    return out


__alpha_meta_alpha_149 = {
    'id': 'gtja191_149',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 253,
    'notes': 'Downside beta vs. benchmark; uses fallback cross-sectional mean if benchmark_close missing.',
}



def compute_alpha_149(panel):
    """Compute gtja191_149.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _bench_close():
        """Benchmark close fallback: cross-sectional mean of `close`."""
        if "benchmark_close" in panel:
            return panel["benchmark_close"]
        c = panel["close"]
        return pd.DataFrame(
            np.tile(c.mean(axis=1).to_numpy().reshape(-1, 1), (1, c.shape[1])),
            index=c.index,
            columns=c.columns,
        )
    c = panel["close"]
    bench = _bench_close()
    br = safe_div(bench - bench.shift(1), bench.shift(1))
    cr = safe_div(c - c.shift(1), c.shift(1))
    # Multiplicative gating instead of NaN-masking so the rolling window keeps
    # enough valid samples (NaN-masking on roughly half the rows blows the
    # min_periods=n requirement on small panels).
    mask = (bench < bench.shift(1)).astype("float64")
    cr_g = cr * mask
    br_g = br * mask
    n = 20
    out = safe_div(ts_cov(cr_g, br_g, n), ts_std(br_g, n) ** 2)
    return out


__alpha_meta_alpha_150 = {
    'id': 'gtja191_150',
    'theme': ['volume'],
    'formula_latex': '(close+high+low)/3*volume',
    'columns_required': ['close', 'high', 'low', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 1,
    'notes': '',
}



def compute_alpha_150(panel):
    """Compute gtja191_150.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    out = (c + h + l) / 3.0 * v
    return out


__alpha_meta_alpha_151 = {
    'id': 'gtja191_151',
    'theme': ['momentum'],
    'formula_latex': 'sma(close-delay(close,20),20,1)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_151(panel):
    """Compute gtja191_151.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    out = _sma(c - c.shift(20), 20, 1)
    return out


__alpha_meta_alpha_152 = {
    'id': 'gtja191_152',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 26,
    'min_warmup_bars': 50,
    'notes': '',
}



def compute_alpha_152(panel):
    """Compute gtja191_152.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    s = _sma(safe_div(c, c.shift(9)).shift(1), 9, 1).shift(1)
    left = ts_mean(s, 12)
    right = ts_mean(s, 26)
    out = _sma(left - right, 9, 1)
    return out


__alpha_meta_alpha_153 = {
    'id': 'gtja191_153',
    'theme': ['momentum'],
    'formula_latex': '(mean(c,3)+mean(c,6)+mean(c,12)+mean(c,24))/4',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 24,
    'min_warmup_bars': 24,
    'notes': '',
}


