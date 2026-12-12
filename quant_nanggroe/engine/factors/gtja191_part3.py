"""Guotai Junan 191 Alphas — Part 3."""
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


def compute_alpha_077(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    mid = (h + l) / 2.0
    p1 = rank(decay_linear(mid + h - (vw + h), 20))
    p2 = rank(decay_linear(ts_corr(mid, ts_mean(v, 30), 3), 6))
    return pd.DataFrame(np.minimum(p1.to_numpy(), p2.to_numpy()),
                        index=h.index, columns=h.columns)


__alpha_meta_alpha_078 = {
    "id": "gtja191_078",
    "theme": ['reversal'],
    "formula_latex": '((HIGH+LOW+CLOSE)/3-MA((HIGH+LOW+CLOSE)/3,12))/(0.015*MEAN(ABS(CLOSE-MA((HIGH+LOW+CLOSE)/3,12)),12))',
    "columns_required": ['high', 'low', 'close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 23,
    "notes": 'CCI-12 style.',
}


def compute_alpha_078(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    c = panel["close"]
    typ = (h + l + c) / 3.0
    ma = ts_mean(typ, 12)
    md = ts_mean((c - ma).abs(), 12)
    return safe_div(typ - ma, 0.015 * md)


__alpha_meta_alpha_079 = {
    "id": "gtja191_079",
    "theme": ['momentum'],
    "formula_latex": 'SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'RSI-12.',
}


def compute_alpha_079(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    diff = c - c.shift(1)
    u = diff.clip(lower=0).ewm(alpha=1.0 / 12.0, adjust=False).mean()
    a = diff.abs().ewm(alpha=1.0 / 12.0, adjust=False).mean()
    return safe_div(u, a) * 100.0


__alpha_meta_alpha_080 = {
    "id": "gtja191_080",
    "theme": ['volume'],
    "formula_latex": '(VOLUME-DELAY(VOLUME,5))/DELAY(VOLUME,5)*100',
    "columns_required": ['volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": '5d volume change pct.',
}


def compute_alpha_080(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    pv = v.shift(5)
    return safe_div(v - pv, pv) * 100.0


__alpha_meta_alpha_081 = {
    "id": "gtja191_081",
    "theme": ['volume'],
    "formula_latex": 'SMA(VOLUME,21,2)',
    "columns_required": ['volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 22,
    "notes": 'SMA(21, m=2) of volume.',
}


def compute_alpha_081(panel: dict) -> pd.DataFrame:
    return panel["volume"].ewm(alpha=2.0 / 21.0, adjust=False).mean()


__alpha_meta_alpha_082 = {
    "id": "gtja191_082",
    "theme": ['reversal'],
    "formula_latex": 'SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,20,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": 'Williams %R with SMA(20,1).',
}


def compute_alpha_082(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    hi6 = ts_max(h, 6)
    lo6 = ts_min(l, 6)
    raw = safe_div(hi6 - c, hi6 - lo6) * 100.0
    return raw.ewm(alpha=1.0 / 20.0, adjust=False).mean()


__alpha_meta_alpha_083 = {
    "id": "gtja191_083",
    "theme": ['volume'],
    "formula_latex": '(-1*RANK(COVIANCE(RANK(HIGH),RANK(VOLUME),5)))',
    "columns_required": ['high', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Negated rank of 5d cov(rank(high), rank(volume)).',
}


def compute_alpha_083(panel: dict) -> pd.DataFrame:
    return -1.0 * rank(ts_cov(rank(panel["high"]), rank(panel["volume"]), 5))


__alpha_meta_alpha_084 = {
    "id": "gtja191_084",
    "theme": ['volume', 'momentum'],
    "formula_latex": 'SUM(CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0),20)',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": '20d version of alpha #43.',
}


def compute_alpha_084(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    signed = v.where(c > pc, -v.where(c < pc, 0.0))
    return signed.rolling(20, min_periods=20).sum()


__alpha_meta_alpha_085 = {
    "id": "gtja191_085",
    "theme": ['volume', 'momentum'],
    "formula_latex": '(TSRANK((VOLUME/MEAN(VOLUME,20)),20)*TSRANK((-1*DELTA(CLOSE,7)),8))',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 39,
    "notes": 'Vol-adjusted contrarian momentum.',
}


def compute_alpha_085(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    c = panel["close"]
    vol_ratio = safe_div(v, ts_mean(v, 20))
    return ts_rank(vol_ratio, 20) * ts_rank(-1.0 * delta(c, 7), 8)


__alpha_meta_alpha_086 = {
    "id": "gtja191_086",
    "theme": ['momentum'],
    "formula_latex": '((0.25 < (((DELAY(CLOSE,20)-DELAY(CLOSE,10))/10) - ((DELAY(CLOSE,10)-CLOSE)/10))) ? -1 : (((((DELAY(CLOSE,20)-DELAY(CLOSE,10))/10) - ((DELAY(CLOSE,10)-CLOSE)/10)) < 0) ? 1 : (-1*(CLOSE-DELAY(CLOSE,1)))))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Returns -1 / +1 / -delta depending on second-derivative thresholds.',
}


def compute_alpha_086(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    a = (c.shift(20) - c.shift(10)) / 10.0
    b = (c.shift(10) - c) / 10.0
    diff = a - b
    last = -1.0 * (c - c.shift(1))
    out = pd.DataFrame(np.where(0.25 < diff, -1.0,
                                np.where(diff < 0, 1.0, last.to_numpy())),
                       index=c.index, columns=c.columns)
    return out


__alpha_meta_alpha_087 = {
    "id": "gtja191_087",
    "theme": ['microstructure'],
    "formula_latex": '((RANK(DECAYLINEAR(DELTA(VWAP,4),7))+TSRANK(DECAYLINEAR((((LOW*0.9)+(LOW*0.1))-VWAP)/(OPEN-((HIGH+LOW)/2)),11),7))*-1)',
    "columns_required": ['close', 'open', 'high', 'low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 11,
    "min_warmup_bars": 22,
    "notes": 'Sum of two decay-linear terms, negated.',
}


def compute_alpha_087(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    p1 = rank(decay_linear(delta(vw, 4), 7))
    numer = (l * 0.9 + l * 0.1) - vw
    denom = o - (h + l) / 2.0
    p2 = ts_rank(decay_linear(safe_div(numer, denom), 11), 7)
    return -1.0 * (p1 + p2)


__alpha_meta_alpha_088 = {
    "id": "gtja191_088",
    "theme": ['momentum'],
    "formula_latex": '(CLOSE-DELAY(CLOSE,20))/DELAY(CLOSE,20)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": '20d return pct.',
}


def compute_alpha_088(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(20)
    return safe_div(c - pc, pc) * 100.0


__alpha_meta_alpha_089 = {
    "id": "gtja191_089",
    "theme": ['momentum'],
    "formula_latex": '2*(SMA(CLOSE,13,2)-SMA(CLOSE,27,2)-SMA(SMA(CLOSE,13,2)-SMA(CLOSE,27,2),10,2))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 27,
    "min_warmup_bars": 28,
    "notes": 'MACD-like signal.',
}


def compute_alpha_089(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    short = c.ewm(alpha=2.0 / 13.0, adjust=False).mean()
    long_ = c.ewm(alpha=2.0 / 27.0, adjust=False).mean()
    dif = short - long_
    dea = dif.ewm(alpha=2.0 / 10.0, adjust=False).mean()
    return 2.0 * (dif - dea)


__alpha_meta_alpha_090 = {
    "id": "gtja191_090",
    "theme": ['volume'],
    "formula_latex": '((-1*RANK(CORR(RANK(VWAP),RANK(VOLUME),5))))',
    "columns_required": ['volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Negated rank of 5d corr(rank vwap, rank volume).',
}


def compute_alpha_090(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    return -1.0 * rank(ts_corr(rank(vw), rank(v), 5))


__alpha_meta_alpha_091 = {
    "id": "gtja191_091",
    "theme": ['volume', 'reversal'],
    "formula_latex": '((-1*RANK((CLOSE-MAX(CLOSE,5))))*RANK(CORR(MEAN(VOLUME,40),LOW,5)))',
    "columns_required": ['close', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 35,
    "notes": '40d mean truncated to 30d.',
}


def compute_alpha_091(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    l = panel["low"]
    v = panel["volume"]
    return -1.0 * rank(c - ts_max(c, 5)) * rank(ts_corr(ts_mean(v, 30), l, 5))


__alpha_meta_alpha_092 = {
    "id": "gtja191_092",
    "theme": ['volume'],
    "formula_latex": '(MAX(RANK(DECAYLINEAR(DELTA(((CLOSE*0.35)+(VWAP*0.65)),2),3)),TSRANK(DECAYLINEAR(ABS(CORR(MEAN(VOLUME,180),CLOSE,13)),5),15))*-1)',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 60,
    "notes": '180d mean truncated to 30d.',
}


def compute_alpha_092(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    blend = c * 0.35 + vw * 0.65
    p1 = rank(decay_linear(delta(blend, 2), 3))
    p2 = ts_rank(decay_linear(ts_corr(ts_mean(v, 30), c, 13).abs(), 5), 15)
    return -1.0 * pd.DataFrame(np.maximum(p1.to_numpy(), p2.to_numpy()),
                               index=c.index, columns=c.columns)


__alpha_meta_alpha_093 = {
    "id": "gtja191_093",
    "theme": ['microstructure'],
    "formula_latex": 'SUM((OPEN>=DELAY(OPEN,1)?0:MAX(OPEN-LOW,OPEN-DELAY(OPEN,1))),20)',
    "columns_required": ['open', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Sum of downside range moves over 20 days.',
}


def compute_alpha_093(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    l = panel["low"]
    po = o.shift(1)
    move = pd.DataFrame(np.maximum((o - l).to_numpy(), (o - po).to_numpy()),
                        index=o.index, columns=o.columns)
    keep = move.where(o < po, 0.0)
    return keep.rolling(20, min_periods=20).sum()


__alpha_meta_alpha_094 = {
    "id": "gtja191_094",
    "theme": ['volume', 'momentum'],
    "formula_latex": 'SUM(CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0),30)',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 30,
    "min_warmup_bars": 31,
    "notes": '30d signed volume.',
}


def compute_alpha_094(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    signed = v.where(c > pc, -v.where(c < pc, 0.0))
    return signed.rolling(30, min_periods=30).sum()


__alpha_meta_alpha_095 = {
    "id": "gtja191_095",
    "theme": ['volatility', 'volume'],
    "formula_latex": 'STD(AMOUNT,20)',
    "columns_required": ['amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": '20d std of amount.',
}


def compute_alpha_095(panel: dict) -> pd.DataFrame:
    return ts_std(panel["amount"], 20)


__alpha_meta_alpha_096 = {
    "id": "gtja191_096",
    "theme": ['momentum'],
    "formula_latex": 'SMA(SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1),3,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 9,
    "min_warmup_bars": 12,
    "notes": 'KDJ %D-style double smoothed.',
}


def compute_alpha_096(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    raw = safe_div(c - ts_min(l, 9), ts_max(h, 9) - ts_min(l, 9)) * 100.0
    return raw.ewm(alpha=1.0 / 3.0, adjust=False).mean().ewm(alpha=1.0 / 3.0, adjust=False).mean()


__alpha_meta_alpha_097 = {
    "id": "gtja191_097",
    "theme": ['volatility', 'volume'],
    "formula_latex": 'STD(VOLUME,10)',
    "columns_required": ['volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 11,
    "notes": '10d std of volume.',
}


def compute_alpha_097(panel: dict) -> pd.DataFrame:
    return ts_std(panel["volume"], 10)


__alpha_meta_alpha_098 = {
    "id": "gtja191_098",
    "theme": ['reversal'],
    "formula_latex": '((((DELTA((SUM(CLOSE,100)/100),100)/DELAY(CLOSE,100))<0.05) || ((DELTA((SUM(CLOSE,100)/100),100)/DELAY(CLOSE,100))==0.05)) ? (-1*(CLOSE-TSMIN(CLOSE,100))) : (-1*DELTA(CLOSE,3)))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 30,
    "min_warmup_bars": 60,
    "notes": '100d windows truncated to 30d for warmup feasibility.',
}


def compute_alpha_098(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    ma = ts_mean(c, 30)
    cond_a = safe_div(delta(ma, 30), c.shift(30)) <= 0.05
    branch1 = -1.0 * (c - ts_min(c, 30))
    branch2 = -1.0 * delta(c, 3)
    return branch1.where(cond_a, branch2)


__alpha_meta_alpha_099 = {
    "id": "gtja191_099",
    "theme": ['volume'],
    "formula_latex": '(-1*RANK(COVIANCE(RANK(CLOSE),RANK(VOLUME),5)))',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Negated rank of 5d cov(rank close, rank volume).',
}


def compute_alpha_099(panel: dict) -> pd.DataFrame:
    return -1.0 * rank(ts_cov(rank(panel["close"]), rank(panel["volume"]), 5))


__alpha_meta_alpha_100 = {
    "id": "gtja191_100",
    "theme": ['volatility', 'volume'],
    "formula_latex": 'STD(VOLUME,20)',
    "columns_required": ['volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": '20d std of volume.',
}


def compute_alpha_100(panel: dict) -> pd.DataFrame:
    return ts_std(panel["volume"], 20)


__alpha_meta_alpha_101 = {
    'id': 'gtja191_101',
    'theme': ['volume', 'momentum'],
    'formula_latex': '((rank(ts\\_corr(close, sum(ts\\_mean(volume,30),37), 15)) < rank(ts\\_corr(rank(high), rank(ts\\_mean(volume,10)), 11))) * -1)',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 15,
    'min_warmup_bars': 80,
    'notes': "Inequality cast to float via .astype('float64').",
}



def compute_alpha_101(panel):
    """Compute gtja191_101.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    v = panel["volume"]
    left = rank(ts_corr(c, ts_mean(v, 30).rolling(37).sum(), 15))
    right = rank(ts_corr(rank(h), rank(ts_mean(v, 10)), 11))
    out = (left < right).astype("float64") * -1.0
    return out


__alpha_meta_alpha_102 = {
    'id': 'gtja191_102',
    'theme': ['volume'],
    'formula_latex': 'sma(max(volume-delay(volume,1),0),6,1)/sma(abs(volume-delay(volume,1)),6,1)*100',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 6,
    'min_warmup_bars': 7,
    'notes': 'SMA(x,n,m) -> x.ewm(alpha=m/n, adjust=False).mean().',
}



def compute_alpha_102(panel):
    """Compute gtja191_102.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    def _sma(x, n, m):
        """SMA(x, n, m) per GTJA convention -> ewm with alpha = m/n."""
        return x.ewm(alpha=m / n, adjust=False).mean()
    v = panel["volume"]
    dv = v - v.shift(1)
    num = _sma(dv.clip(lower=0.0), 6, 1)
    den = _sma(dv.abs(), 6, 1)
    out = safe_div(num, den) * 100.0
    return out


__alpha_meta_alpha_103 = {
    'id': 'gtja191_103',
    'theme': ['reversal'],
    'formula_latex': '((20-lowday(low,20))/20)*100',
    'columns_required': ['close', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 20,
    'notes': 'LOWDAY -> ts_argmin (0-based); (20 - argmin)/20 * 100.',
}



def compute_alpha_103(panel):
    """Compute gtja191_103.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    l = panel["low"]
    am = ts_argmin(l, 20)
    out = (20.0 - am) / 20.0 * 100.0
    return out


__alpha_meta_alpha_104 = {
    'id': 'gtja191_104',
    'theme': ['volume', 'volatility'],
    'formula_latex': '-1*delta(corr(high,volume,5),5)*rank(std(close,20))',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 25,
    'notes': '',
}



def compute_alpha_104(panel):
    """Compute gtja191_104.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    v = panel["volume"]
    corr_hv = ts_corr(h, v, 5)
    out = -1.0 * (delta(corr_hv, 5) * rank(ts_std(c, 20)))
    return out


__alpha_meta_alpha_105 = {
    'id': 'gtja191_105',
    'theme': ['volume'],
    'formula_latex': '-1*corr(rank(open),rank(volume),10)',
    'columns_required': ['open', 'volume', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 10,
    'min_warmup_bars': 10,
    'notes': '',
}



def compute_alpha_105(panel):
    """Compute gtja191_105.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    o = panel["open"]
    v = panel["volume"]
    out = -1.0 * ts_corr(rank(o), rank(v), 10)
    return out


__alpha_meta_alpha_106 = {
    'id': 'gtja191_106',
    'theme': ['momentum'],
    'formula_latex': 'close-delay(close,20)',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_106(panel):
    """Compute gtja191_106.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    out = delta(c, 20)
    return out


__alpha_meta_alpha_107 = {
    'id': 'gtja191_107',
    'theme': ['reversal'],
    'formula_latex': '-1*rank(open-delay(high,1))*rank(open-delay(close,1))*rank(open-delay(low,1))',
    'columns_required': ['open', 'high', 'low', 'close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 1,
    'min_warmup_bars': 2,
    'notes': '',
}



def compute_alpha_107(panel):
    """Compute gtja191_107.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    out = (-1.0 * rank(o - h.shift(1))) * rank(o - c.shift(1)) * rank(o - l.shift(1))
    return out


__alpha_meta_alpha_108 = {
    'id': 'gtja191_108',
    'theme': ['reversal', 'volume'],
    'formula_latex': '(rank(high-min(high,2))^rank(corr(vwap,mean(volume,120),6)))*-1',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 6,
    'min_warmup_bars': 125,
    'notes': 'x^y interpreted as x ** y after rank; both terms in (0,1].',
}



def compute_alpha_108(panel):
    """Compute gtja191_108.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    h = panel["high"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    left = rank(h - ts_min(h, 2))
    right = rank(ts_corr(vw, ts_mean(v, 120), 6))
    out = signed_power(left, 1.0) * 0  # placeholder to load library
    # We compute left ** right with NaN safety.
    arr_l = left.to_numpy(dtype=np.float64, na_value=np.nan)
    arr_r = right.to_numpy(dtype=np.float64, na_value=np.nan)
    arr = np.power(arr_l, arr_r)
    out = pd.DataFrame(arr, index=left.index, columns=left.columns) * -1.0
    return out


__alpha_meta_alpha_109 = {
    'id': 'gtja191_109',
    'theme': ['volatility'],
    'formula_latex': 'sma(high-low,10,2)/sma(sma(high-low,10,2),10,2)',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 10,
    'min_warmup_bars': 20,
    'notes': 'SMA -> ewm(alpha=2/10).',
}



def compute_alpha_109(panel):
    """Compute gtja191_109.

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
    num = _sma(hl, 10, 2)
    den = _sma(num, 10, 2)
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_110 = {
    'id': 'gtja191_110',
    'theme': ['momentum'],
    'formula_latex': 'sum(max(0,high-delay(close,1)),20)/sum(max(0,delay(close,1)-low),20)*100',
    'columns_required': ['close', 'high', 'low'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 21,
    'notes': '',
}



def compute_alpha_110(panel):
    """Compute gtja191_110.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    prev_c = c.shift(1)
    num = (h - prev_c).clip(lower=0.0).rolling(20).sum()
    den = (prev_c - l).clip(lower=0.0).rolling(20).sum()
    out = safe_div(num, den) * 100.0
    return out


__alpha_meta_alpha_111 = {
    'id': 'gtja191_111',
    'theme': ['volume', 'microstructure'],
    'formula_latex': 'sma(v*((c-l)-(h-c))/(h-l),11,2)-sma(v*((c-l)-(h-c))/(h-l),4,2)',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 11,
    'min_warmup_bars': 12,
    'notes': '',
}



def compute_alpha_111(panel):
    """Compute gtja191_111.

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
    v = panel["volume"]
    ratio = safe_div(v * ((c - l) - (h - c)), h - l)
    out = _sma(ratio, 11, 2) - _sma(ratio, 4, 2)
    return out


__alpha_meta_alpha_112 = {
    'id': 'gtja191_112',
    'theme': ['momentum'],
    'formula_latex': '(sum_up(12)-sum_down(12))/(sum_up(12)+sum_down(12))*100',
    'columns_required': ['close'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 12,
    'min_warmup_bars': 13,
    'notes': '',
}



def compute_alpha_112(panel):
    """Compute gtja191_112.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    dc = c - c.shift(1)
    up = dc.where(dc > 0, 0.0).rolling(12).sum()
    down = (-dc).where(dc < 0, 0.0).rolling(12).sum()
    out = safe_div(up - down, up + down) * 100.0
    return out


__alpha_meta_alpha_113 = {
    'id': 'gtja191_113',
    'theme': ['volume'],
    'formula_latex': '-1*(rank(mean(delay(c,5),20))*corr(c,v,2))*rank(corr(sum(c,5),sum(c,20),2))',
    'columns_required': ['close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 27,
    'notes': '',
}



def compute_alpha_113(panel):
    """Compute gtja191_113.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    v = panel["volume"]
    m1 = rank(c.shift(5).rolling(20).sum() / 20.0)
    m2 = ts_corr(c, v, 2)
    m3 = rank(ts_corr(c.rolling(5).sum(), c.rolling(20).sum(), 2))
    out = -1.0 * (m1 * m2) * m3
    return out


__alpha_meta_alpha_114 = {
    'id': 'gtja191_114',
    'theme': ['volume', 'volatility'],
    'formula_latex': 'see body',
    'columns_required': ['open', 'high', 'low', 'close', 'volume', 'amount'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 5,
    'min_warmup_bars': 7,
    'notes': '',
}



def compute_alpha_114(panel):
    """Compute gtja191_114.

    Args:
        panel: dict[str, pd.DataFrame] with at least the required columns.

    Returns:
        pd.DataFrame with index = panel["close"].index, columns = panel["close"].columns.
    """
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = vwap(panel, "equity_cn")

    hl_ratio = safe_div(h - l, c.rolling(5).sum() / 5.0)
    num = rank(hl_ratio.shift(2)) * rank(rank(v))
    den = safe_div(hl_ratio, vw - c)
    out = safe_div(num, den)
    return out


__alpha_meta_alpha_115 = {
    'id': 'gtja191_115',
    'theme': ['volume'],
    'formula_latex': 'rank(corr(0.9h+0.1c,mean(v,30),10))^rank(corr(tsrank((h+l)/2,4),tsrank(v,10),7))',
    'columns_required': ['open', 'high', 'low', 'close', 'volume'],
    'extras_required': [],
    'universe': ['equity_cn'],
    'frequency': ['1d'],
    'decay_horizon': 30,
    'min_warmup_bars': 40,
    'notes': 'x^y -> np.power after rank.',
}


