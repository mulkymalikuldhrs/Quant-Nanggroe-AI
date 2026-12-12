"""Guotai Junan 191 Alphas — Part 5."""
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


def compute_alpha_153(panel):
    """Compute gtja191_153.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    out = (ts_mean(c, 3) + ts_mean(c, 6) + ts_mean(c, 12) + ts_mean(c, 24)) / 4.0
    return out


__alpha_meta_alpha_154 = {
    'id': 'gtja191_154',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 198,
    'notes': 'Original returns boolean; we cast to float and multiply by -1.',
}



def compute_alpha_154(panel):
    """Compute gtja191_154.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = vw - ts_min(vw, 16)
    right = ts_corr(vw, ts_mean(v, 180), 18)
    out = (left < right).astype("float64") * -1.0
    return out


__alpha_meta_alpha_155 = {
    'id': 'gtja191_155',
    'theme': ['volume'],
    'formula_latex': 'sma(v,13,2)-sma(v,27,2)-sma(sma(v,13,2)-sma(v,27,2),10,2)',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 27,
    'min_warmup_bars': 40,
    'notes': '',
}



def compute_alpha_155(panel):
    """Compute gtja191_155.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    v = panel["volume"]
    m = _sma(v, 13, 2) - _sma(v, 27, 2)
    out = m - _sma(m, 10, 2)
    return out


__alpha_meta_alpha_156 = {
    'id': 'gtja191_156',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 5,
    'min_warmup_bars': 10,
    'notes': 'MAX elementwise -> np.maximum.',
}



def compute_alpha_156(panel):
    """Compute gtja191_156.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    l = panel["low"]
    vw = vwap(panel, "equity_cn")

    a = rank(decay_linear(delta(vw, 5), 3))
    mix = o * 0.15 + l * 0.85
    b_inner = -1.0 * safe_div(delta(mix, 2), mix)
    b = rank(decay_linear(b_inner, 3))
    arr = np.maximum(a.to_numpy(dtype=np.float64, na_value=np.nan),
                     b.to_numpy(dtype=np.float64, na_value=np.nan))
    out = pd.DataFrame(arr, index=a.index, columns=a.columns) * -1.0
    return out


__alpha_meta_alpha_157 = {
    'id': 'gtja191_157',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 5,
    'min_warmup_bars': 12,
    'notes': 'PROD(.,1) is identity; we use it directly.',
}



def compute_alpha_157(panel):
    """Compute gtja191_157.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    ret = safe_div(c, c.shift(1)) - 1.0
    inner = -1.0 * rank(delta(c - 1.0, 5))
    inner2 = rank(rank(inner))
    inner3 = ts_min(inner2, 2).rolling(1).sum()
    inner4 = np.log(inner3.replace(0.0, np.nan))
    left = ts_min(rank(rank(inner4)), 5)
    right = ts_rank((-1.0 * ret).shift(6), 5)
    out = left + right
    return out


__alpha_meta_alpha_158 = {
    'id': 'gtja191_158',
    'theme': ['volatility'],
    'formula_latex': '((h-sma(c,15,2))-(l-sma(c,15,2)))/c',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 15,
    'min_warmup_bars': 16,
    'notes': '',
}



def compute_alpha_158(panel):
    """Compute gtja191_158.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    s = _sma(c, 15, 2)
    out = safe_div((h - s) - (l - s), c)
    return out


__alpha_meta_alpha_159 = {
    'id': 'gtja191_159',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 24,
    'min_warmup_bars': 25,
    'notes': '',
}



def compute_alpha_159(panel):
    """Compute gtja191_159.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    prev = c.shift(1)
    lo = pd.DataFrame(
        np.minimum(l.to_numpy(dtype=np.float64, na_value=np.nan),
                   prev.to_numpy(dtype=np.float64, na_value=np.nan)),
        index=c.index, columns=c.columns,
    )
    hi = pd.DataFrame(
        np.maximum(h.to_numpy(dtype=np.float64, na_value=np.nan),
                   prev.to_numpy(dtype=np.float64, na_value=np.nan)),
        index=c.index, columns=c.columns,
    )
    def _term(n):
        return safe_div((c - lo.rolling(n).sum()), (hi - lo).rolling(n).sum())
    out = ((_term(6) * 12.0 * 24.0) + (_term(12) * 6.0 * 24.0) + (_term(24) * 6.0 * 12.0)) / (6.0 * 12.0 + 6.0 * 24.0 + 12.0 * 24.0) * 100.0
    return out


__alpha_meta_alpha_160 = {
    'id': 'gtja191_160',
    'theme': ['volatility'],
    'formula_latex': 'sma((c<=delay(c,1)?std(c,20):0),20,1)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 22,
    'notes': '',
}



def compute_alpha_160(panel):
    """Compute gtja191_160.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    cond = (c <= c.shift(1)).astype("float64")
    out = _sma(ts_std(c, 20) * cond, 20, 1)
    return out


__alpha_meta_alpha_161 = {
    'id': 'gtja191_161',
    'theme': ['volatility'],
    'formula_latex': 'mean(true_range,12)',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 13,
    'notes': 'Average True Range (12).',
}



def compute_alpha_161(panel):
    """Compute gtja191_161.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    prev = c.shift(1)
    a = (h - l).to_numpy(dtype=np.float64, na_value=np.nan)
    b = (prev - h).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    d = (prev - l).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    tr = np.maximum(np.maximum(a, b), d)
    tr_df = pd.DataFrame(tr, index=c.index, columns=c.columns)
    out = ts_mean(tr_df, 12)
    return out


__alpha_meta_alpha_162 = {
    'id': 'gtja191_162',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 24,
    'notes': 'RSI-style normalised.',
}



def compute_alpha_162(panel):
    """Compute gtja191_162.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    dc = c - c.shift(1)
    rsi = safe_div(_sma(dc.clip(lower=0.0), 12, 1), _sma(dc.abs(), 12, 1)) * 100.0
    out = safe_div(rsi - ts_min(rsi, 12), ts_max(rsi, 12) - ts_min(rsi, 12))
    return out


__alpha_meta_alpha_163 = {
    'id': 'gtja191_163',
    'theme': ['volume'],
    'formula_latex': 'rank(((-1*ret)*mean(v,20))*vwap*(high-close))',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_163(panel):
    """Compute gtja191_163.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    ret = safe_div(c, c.shift(1)) - 1.0
    out = rank(((-1.0 * ret) * ts_mean(v, 20)) * vw * (h - c))
    return out


__alpha_meta_alpha_164 = {
    'id': 'gtja191_164',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 13,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_164(panel):
    """Compute gtja191_164.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    dc = c - c.shift(1)
    inv = safe_div(pd.DataFrame(np.ones_like(c, dtype=np.float64), index=c.index, columns=c.columns), dc)
    val = inv.where(dc > 0, 1.0)
    x = safe_div(val - ts_min(val, 12), (h - l)) * 100.0
    out = _sma(x, 13, 2)
    return out


__alpha_meta_alpha_165 = {
    'id': 'gtja191_165',
    'theme': ['volatility'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 48,
    'min_warmup_bars': 142,
    'notes': 'SUMAC = expanding cumulative sum approximated by rolling 48-day cumulative sum.',
}



def compute_alpha_165(panel):
    """Compute gtja191_165.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    dev = c - ts_mean(c, 48)
    csum = dev.rolling(48).sum()
    out = safe_div(ts_max(csum, 48) - ts_min(csum, 48), ts_std(c, 48))
    return out


__alpha_meta_alpha_166 = {
    'id': 'gtja191_166',
    'theme': ['volatility'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 40,
    'notes': 'Skewness-style; constants from report.',
}



def compute_alpha_166(panel):
    """Compute gtja191_166.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    ret = safe_div(c, c.shift(1)) - 1.0
    m = ts_mean(ret, 20)
    num = (ret - m).rolling(20).sum() * -20.0 * (20.0 - 1.0) ** 1.5
    den = (20.0 - 1.0) * (20.0 - 2.0) * (ret ** 2).rolling(20).sum() ** 1.5
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_167 = {
    'id': 'gtja191_167',
    'theme': ['momentum'],
    'formula_latex': 'sum(max(0,c-delay(c,1)),12)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 13,
    'notes': '',
}



def compute_alpha_167(panel):
    """Compute gtja191_167.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    out = (c - c.shift(1)).clip(lower=0.0).rolling(12).sum()
    return out


__alpha_meta_alpha_168 = {
    'id': 'gtja191_168',
    'theme': ['volume'],
    'formula_latex': '-1*volume/mean(volume,20)',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_168(panel):
    """Compute gtja191_168.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    v = panel["volume"]
    out = -1.0 * safe_div(v, ts_mean(v, 20))
    return out


__alpha_meta_alpha_169 = {
    'id': 'gtja191_169',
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



def compute_alpha_169(panel):
    """Compute gtja191_169.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    s = _sma(c - c.shift(1), 9, 1).shift(1)
    out = _sma(ts_mean(s, 12) - ts_mean(s, 26), 10, 1)
    return out


__alpha_meta_alpha_170 = {
    'id': 'gtja191_170',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_170(panel):
    """Compute gtja191_170.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    a = safe_div(rank(safe_div(pd.DataFrame(1.0, index=c.index, columns=c.columns), c)) * v, ts_mean(v, 20))
    b = safe_div(h * rank(h - c), c.rolling(5).sum() / 5.0)
    d = rank(vw - vw.shift(5))
    out = a * b - d
    return out


__alpha_meta_alpha_171 = {
    'id': 'gtja191_171',
    'theme': ['microstructure'],
    'formula_latex': '-1*((l-c)*(o^5))/((c-h)*(c^5))',
    'columns_required': ['open', 'high', 'low', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 1,
    'notes': '',
}



def compute_alpha_171(panel):
    """Compute gtja191_171.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    out = safe_div(-1.0 * ((l - c) * (o ** 5)), (c - h) * (c ** 5))
    return out


__alpha_meta_alpha_172 = {
    'id': 'gtja191_172',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 14,
    'min_warmup_bars': 20,
    'notes': "Wilder's ADX-style indicator; mean over last 6 bars.",
}



def compute_alpha_172(panel):
    """Compute gtja191_172.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    HD = h - h.shift(1)
    LD = l.shift(1) - l
    prev = c.shift(1)
    a = (h - l).to_numpy(dtype=np.float64, na_value=np.nan)
    b = (prev - h).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    d = (prev - l).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    TR = pd.DataFrame(np.maximum(np.maximum(a, b), d), index=c.index, columns=c.columns)
    ld_cond = ((LD > 0) & (LD > HD)).astype("float64")
    hd_cond = ((HD > 0) & (HD > LD)).astype("float64")
    dm_plus = (LD * ld_cond).rolling(14).sum() * 100.0
    dm_minus = (HD * hd_cond).rolling(14).sum() * 100.0
    tr14 = TR.rolling(14).sum()
    di_p = safe_div(dm_plus, tr14)
    di_m = safe_div(dm_minus, tr14)
    dx = safe_div((di_p - di_m).abs(), di_p + di_m) * 100.0
    out = ts_mean(dx, 6)
    return out


__alpha_meta_alpha_173 = {
    'id': 'gtja191_173',
    'theme': ['momentum'],
    'formula_latex': '3*sma(c,13,2)-2*sma(sma(c,13,2),13,2)+sma(sma(sma(log(c),13,2),13,2),13,2)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 13,
    'min_warmup_bars': 40,
    'notes': '',
}



def compute_alpha_173(panel):
    """Compute gtja191_173.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    s1 = _sma(c, 13, 2)
    s2 = _sma(s1, 13, 2)
    s3 = _sma(_sma(_sma(np.log(c), 13, 2), 13, 2), 13, 2)
    out = 3.0 * s1 - 2.0 * s2 + s3
    return out


__alpha_meta_alpha_174 = {
    'id': 'gtja191_174',
    'theme': ['volatility'],
    'formula_latex': 'sma((c>delay(c,1)?std(c,20):0),20,1)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 22,
    'notes': '',
}



def compute_alpha_174(panel):
    """Compute gtja191_174.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    c = panel["close"]
    cond = (c > c.shift(1)).astype("float64")
    out = _sma(ts_std(c, 20) * cond, 20, 1)
    return out


__alpha_meta_alpha_175 = {
    'id': 'gtja191_175',
    'theme': ['volatility'],
    'formula_latex': 'mean(true_range,6)',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 6,
    'min_warmup_bars': 7,
    'notes': 'ATR(6).',
}



def compute_alpha_175(panel):
    """Compute gtja191_175.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    prev = c.shift(1)
    a = (h - l).to_numpy(dtype=np.float64, na_value=np.nan)
    b = (prev - h).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    d = (prev - l).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    tr = np.maximum(np.maximum(a, b), d)
    tr_df = pd.DataFrame(tr, index=c.index, columns=c.columns)
    out = ts_mean(tr_df, 6)
    return out


__alpha_meta_alpha_176 = {
    'id': 'gtja191_176',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 18,
    'notes': '',
}



def compute_alpha_176(panel):
    """Compute gtja191_176.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    ll = ts_min(l, 12)
    hh = ts_max(h, 12)
    pos = safe_div(c - ll, hh - ll)
    out = ts_corr(rank(pos), rank(v), 6)
    return out


__alpha_meta_alpha_177 = {
    'id': 'gtja191_177',
    'theme': ['momentum'],
    'formula_latex': '((20-highday(h,20))/20)*100',
    'columns_required': ['close', 'high'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': '',
}



def compute_alpha_177(panel):
    """Compute gtja191_177.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    out = (20.0 - ts_argmax(h, 20)) / 20.0 * 100.0
    return out


__alpha_meta_alpha_178 = {
    'id': 'gtja191_178',
    'theme': ['momentum', 'volume'],
    'formula_latex': '(c-delay(c,1))/delay(c,1)*v',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 2,
    'notes': '',
}



def compute_alpha_178(panel):
    """Compute gtja191_178.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    out = safe_div(c - c.shift(1), c.shift(1)) * v
    return out


__alpha_meta_alpha_179 = {
    'id': 'gtja191_179',
    'theme': ['volume'],
    'formula_latex': 'rank(corr(vwap,v,4))*rank(corr(rank(low),rank(mean(v,50)),12))',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 50,
    'min_warmup_bars': 62,
    'notes': '',
}



def compute_alpha_179(panel):
    """Compute gtja191_179.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    l = panel["low"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    out = rank(ts_corr(vw, v, 4)) * rank(ts_corr(rank(l), rank(ts_mean(v, 50)), 12))
    return out


__alpha_meta_alpha_180 = {
    'id': 'gtja191_180',
    'theme': ['volume', 'reversal'],
    'formula_latex': 'see body',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 67,
    'notes': '',
}



def compute_alpha_180(panel):
    """Compute gtja191_180.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    big = (ts_mean(v, 20) < v).astype("float64")
    left = -1.0 * ts_rank(delta(c, 7).abs(), 60) * np.sign(delta(c, 7))
    right = -1.0 * v
    out = left * big + right * (1.0 - big)
    return out


__alpha_meta_alpha_181 = {
    'id': 'gtja191_181',
    'theme': ['volatility'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 40,
    'notes': 'Benchmark falls back to cross-sectional mean of close.',
}



def compute_alpha_181(panel):
    """Compute gtja191_181.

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
    br = safe_div(bench, bench.shift(1)) - 1.0
    cr = safe_div(c, c.shift(1)) - 1.0
    diff = (cr - ts_mean(cr, 20)) - (br - ts_mean(br, 20)) ** 2
    num = diff.rolling(20).sum()
    den = ((br - ts_mean(br, 20)) ** 3).rolling(20).sum()
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_182 = {
    'id': 'gtja191_182',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': 'Benchmark falls back to cross-sectional mean of close.',
}



def compute_alpha_182(panel):
    """Compute gtja191_182.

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
    o = panel["open"]
    bench = _bench_close()
    up = ((c > o) & (bench > bench.shift(1)))
    dn = ((c < o) & (bench < bench.shift(1)))
    cond = (up | dn).astype("float64")
    out = cond.rolling(20).sum() / 20.0
    return out


__alpha_meta_alpha_183 = {
    'id': 'gtja191_183',
    'theme': ['volatility'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 24,
    'min_warmup_bars': 70,
    'notes': '',
}



def compute_alpha_183(panel):
    """Compute gtja191_183.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    dev = c - ts_mean(c, 24)
    csum = dev.rolling(24).sum()
    out = safe_div(ts_max(csum, 24) - ts_min(csum, 24), ts_std(c, 24))
    return out


__alpha_meta_alpha_184 = {
    'id': 'gtja191_184',
    'theme': ['reversal'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 60,
    'min_warmup_bars': 202,
    'notes': '',
}



def compute_alpha_184(panel):
    """Compute gtja191_184.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    left = rank(ts_corr((o - c).shift(1), c, 200))
    right = rank(o - c)
    out = left + right
    return out


__alpha_meta_alpha_185 = {
    'id': 'gtja191_185',
    'theme': ['reversal'],
    'formula_latex': 'rank(-1*(1-open/close)^2)',
    'columns_required': ['open', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 1,
    'notes': '',
}



def compute_alpha_185(panel):
    """Compute gtja191_185.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    out = rank(-1.0 * (1.0 - safe_div(o, c)) ** 2)
    return out


__alpha_meta_alpha_186 = {
    'id': 'gtja191_186',
    'theme': ['momentum'],
    'formula_latex': 'see body (alpha172 averaged with its 6-day lag)',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 14,
    'min_warmup_bars': 27,
    'notes': 'alpha172 averaged with its 6-day lag.',
}



def compute_alpha_186(panel):
    """Compute gtja191_186.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    HD = h - h.shift(1)
    LD = l.shift(1) - l
    prev = c.shift(1)
    a = (h - l).to_numpy(dtype=np.float64, na_value=np.nan)
    b = (prev - h).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    d = (prev - l).abs().to_numpy(dtype=np.float64, na_value=np.nan)
    TR = pd.DataFrame(np.maximum(np.maximum(a, b), d), index=c.index, columns=c.columns)
    ld_cond = ((LD > 0) & (LD > HD)).astype("float64")
    hd_cond = ((HD > 0) & (HD > LD)).astype("float64")
    dm_plus = (LD * ld_cond).rolling(14).sum() * 100.0
    dm_minus = (HD * hd_cond).rolling(14).sum() * 100.0
    tr14 = TR.rolling(14).sum()
    di_p = safe_div(dm_plus, tr14)
    di_m = safe_div(dm_minus, tr14)
    dx = safe_div((di_p - di_m).abs(), di_p + di_m) * 100.0
    a172 = ts_mean(dx, 6)
    out = (a172 + a172.shift(6)) / 2.0
    return out


__alpha_meta_alpha_187 = {
    'id': 'gtja191_187',
    'theme': ['reversal'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_187(panel):
    """Compute gtja191_187.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    h = panel["high"]
    prev = o.shift(1)
    cond = (o <= prev).astype("float64")
    arr_a = (h - o).to_numpy(dtype=np.float64, na_value=np.nan)
    arr_b = (o - prev).to_numpy(dtype=np.float64, na_value=np.nan)
    mx = pd.DataFrame(np.maximum(arr_a, arr_b), index=o.index, columns=o.columns)
    val = mx * (1.0 - cond)
    out = val.rolling(20).sum()
    return out


__alpha_meta_alpha_188 = {
    'id': 'gtja191_188',
    'theme': ['volatility'],
    'formula_latex': '(h-l-sma(h-l,11,2))/sma(h-l,11,2)*100',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 11,
    'min_warmup_bars': 13,
    'notes': '',
}



def compute_alpha_188(panel):
    """Compute gtja191_188.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    h = panel["high"]
    l = panel["low"]
    hl = h - l
    s = _sma(hl, 11, 2)
    out = safe_div(hl - s, s) * 100.0
    return out


__alpha_meta_alpha_189 = {
    'id': 'gtja191_189',
    'theme': ['volatility'],
    'formula_latex': 'mean(abs(c-mean(c,6)),6)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 6,
    'min_warmup_bars': 12,
    'notes': '',
}



def compute_alpha_189(panel):
    """Compute gtja191_189.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    out = ts_mean((c - ts_mean(c, 6)).abs(), 6)
    return out


__alpha_meta_alpha_190 = {
    'id': 'gtja191_190',
    'theme': ['momentum'],
    'formula_latex': 'see body',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 39,
    'notes': 'Complex log of ratio of conditional squared deviations.',
}



def compute_alpha_190(panel):
    """Compute gtja191_190.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    ret = safe_div(c, c.shift(1)) - 1.0
    geo = signed_power(safe_div(c, c.shift(19)), 1.0 / 20.0) - 1.0
    cond_up = (ret > geo).astype("float64")
    cond_dn = (ret < geo).astype("float64")
    cnt_up = cond_up.rolling(20).sum() - 1.0
    cnt_dn = cond_dn.rolling(20).sum()
    sumif_dn = (((ret - geo) ** 2) * cond_dn).rolling(20).sum()
    sumif_up = (((ret - geo) ** 2) * cond_up).rolling(20).sum()
    out = np.log(safe_div(cnt_up * sumif_dn, cnt_dn * sumif_up).replace([0, np.inf, -np.inf], np.nan))
    return out


__alpha_meta_alpha_191 = {
    'id': 'gtja191_191',
    'theme': ['volume'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 25,
    'notes': '',
}



def compute_alpha_191(panel):
    """Compute gtja191_191.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    out = (ts_corr(ts_mean(v, 20), l, 5) + (h + l) / 2.0) - c
    return out

