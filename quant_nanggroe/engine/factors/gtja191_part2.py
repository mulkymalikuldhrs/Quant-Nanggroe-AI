"""Guotai Junan 191 Alphas — Part 2."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.factors.base import (
    decay_linear,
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
)


def compute_alpha_039(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    o = panel["open"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    p1 = rank(decay_linear(delta(c, 2), 8))
    blend = vw * 0.3 + o * 0.7
    vmean = ts_mean(v, 30).rolling(10, min_periods=10).sum()
    p2 = rank(decay_linear(ts_corr(blend, vmean, 14), 12))
    return -1.0 * (p1 - p2)


__alpha_meta_alpha_040 = {
    "id": "gtja191_040",
    "theme": ['volume'],
    "formula_latex": 'SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:0),26)/SUM((CLOSE<=DELAY(CLOSE,1)?VOLUME:0),26)*100',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 26,
    "min_warmup_bars": 27,
    "notes": 'Up-volume vs down-volume ratio over 26 days.',
}


def compute_alpha_040(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    up = c > pc
    up_v = v.where(up, 0.0).rolling(26, min_periods=26).sum()
    dn_v = v.where(~up, 0.0).rolling(26, min_periods=26).sum()
    return safe_div(up_v, dn_v) * 100.0


__alpha_meta_alpha_041 = {
    "id": "gtja191_041",
    "theme": ['microstructure'],
    "formula_latex": '(RANK(MAX(DELTA(VWAP,3),5))*-1)',
    "columns_required": ['volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 9,
    "notes": '5d max of 3d delta(vwap), ranked, negated.',
}


def compute_alpha_041(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    return -1.0 * rank(ts_max(delta(vw, 3), 5))


__alpha_meta_alpha_042 = {
    "id": "gtja191_042",
    "theme": ['volume', 'volatility'],
    "formula_latex": '((-1*RANK(STD(HIGH,10)))*CORR(HIGH,VOLUME,10))',
    "columns_required": ['high', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 11,
    "notes": 'Negative rank of 10d std(high) times 10d corr(high, volume).',
}


def compute_alpha_042(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    v = panel["volume"]
    return (-1.0 * rank(ts_std(h, 10))) * ts_corr(h, v, 10)


__alpha_meta_alpha_043 = {
    "id": "gtja191_043",
    "theme": ['volume', 'momentum'],
    "formula_latex": 'SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0)),6)',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'Signed volume accumulation over 6 days.',
}


def compute_alpha_043(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    signed = v.where(c > pc, -v.where(c < pc, 0.0))
    return signed.rolling(6, min_periods=6).sum()


__alpha_meta_alpha_044 = {
    "id": "gtja191_044",
    "theme": ['volume'],
    "formula_latex": '(TSRANK(DECAYLINEAR(CORR(LOW,MEAN(VOLUME,10),7),6),4)+TSRANK(DECAYLINEAR(DELTA(VWAP,3),10),15))',
    "columns_required": ['low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 27,
    "notes": 'Sum of two TSRANK terms.',
}


def compute_alpha_044(panel: dict) -> pd.DataFrame:
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    t1 = ts_rank(decay_linear(ts_corr(l, ts_mean(v, 10), 7), 6), 4)
    t2 = ts_rank(decay_linear(delta(vw, 3), 10), 15)
    return t1 + t2


__alpha_meta_alpha_045 = {
    "id": "gtja191_045",
    "theme": ['volume'],
    "formula_latex": '(RANK(DELTA((((CLOSE*0.6)+(OPEN*0.4))),1)) * RANK(CORR(VWAP,MEAN(VOLUME,150),15)))',
    "columns_required": ['close', 'open', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 44,
    "notes": '150d MA volume approximated with 30d window.',
}


def compute_alpha_045(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    o = panel["open"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    blend = c * 0.6 + o * 0.4
    return rank(delta(blend, 1)) * rank(ts_corr(vw, ts_mean(v, 30), 15))


__alpha_meta_alpha_046 = {
    "id": "gtja191_046",
    "theme": ['reversal'],
    "formula_latex": '(MEAN(CLOSE,3)+MEAN(CLOSE,6)+MEAN(CLOSE,12)+MEAN(CLOSE,24))/(4*CLOSE)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 24,
    "min_warmup_bars": 25,
    "notes": 'Mean of four MA windows over price.',
}


def compute_alpha_046(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    s = ts_mean(c, 3) + ts_mean(c, 6) + ts_mean(c, 12) + ts_mean(c, 24)
    return safe_div(s, 4.0 * c)


__alpha_meta_alpha_047 = {
    "id": "gtja191_047",
    "theme": ['reversal'],
    "formula_latex": 'SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,9,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 9,
    "min_warmup_bars": 10,
    "notes": 'Williams %R style indicator smoothed with SMA(9,1).',
}


def compute_alpha_047(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    hi6 = ts_max(h, 6)
    lo6 = ts_min(l, 6)
    raw = safe_div(hi6 - c, hi6 - lo6) * 100.0
    return raw.ewm(alpha=1.0 / 9.0, adjust=False).mean()


__alpha_meta_alpha_048 = {
    "id": "gtja191_048",
    "theme": ['volume', 'momentum'],
    "formula_latex": '-1*((RANK((SIGN((CLOSE-DELAY(CLOSE,1)))+SIGN((DELAY(CLOSE,1)-DELAY(CLOSE,2)))+SIGN((DELAY(CLOSE,2)-DELAY(CLOSE,3))))))*SUM(VOLUME,5))/SUM(VOLUME,20)',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 21,
    "notes": 'Rank of 3d signed momentum sum times 5d/20d volume ratio, negated.',
}


def compute_alpha_048(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    s = np.sign(c - c.shift(1)) + np.sign(c.shift(1) - c.shift(2)) + np.sign(c.shift(2) - c.shift(3))
    s = pd.DataFrame(s, index=c.index, columns=c.columns)
    sv5 = v.rolling(5, min_periods=5).sum()
    sv20 = v.rolling(20, min_periods=20).sum()
    return -1.0 * rank(s) * safe_div(sv5, sv20)


__alpha_meta_alpha_049 = {
    "id": "gtja191_049",
    "theme": ['reversal'],
    "formula_latex": 'SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)/(SUM(...,12)+SUM(...,12))',
    "columns_required": ['high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'Down-side range as share of total range over 12 days.',
}


def compute_alpha_049(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    hl = h + l
    phl = h.shift(1) + l.shift(1)
    move = pd.DataFrame(
        np.maximum(np.abs(h.to_numpy() - h.shift(1).to_numpy()),
                   np.abs(l.to_numpy() - l.shift(1).to_numpy())),
        index=h.index, columns=h.columns,
    )
    dn = move.where(hl < phl, 0.0)
    up = move.where(hl > phl, 0.0)
    s_dn = dn.rolling(12, min_periods=12).sum()
    s_up = up.rolling(12, min_periods=12).sum()
    return safe_div(s_dn, s_dn + s_up)


__alpha_meta_alpha_050 = {
    "id": "gtja191_050",
    "theme": ['reversal'],
    "formula_latex": 'SUM(up_move,12)/(SUM(up_move,12)+SUM(dn_move,12)) - SUM(dn_move,12)/(SUM(up_move,12)+SUM(dn_move,12))',
    "columns_required": ['high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'Signed version of #49.',
}


def compute_alpha_050(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    hl = h + l
    phl = h.shift(1) + l.shift(1)
    move = pd.DataFrame(
        np.maximum(np.abs(h.to_numpy() - h.shift(1).to_numpy()),
                   np.abs(l.to_numpy() - l.shift(1).to_numpy())),
        index=h.index, columns=h.columns,
    )
    dn = move.where(hl < phl, 0.0)
    up = move.where(hl > phl, 0.0)
    s_dn = dn.rolling(12, min_periods=12).sum()
    s_up = up.rolling(12, min_periods=12).sum()
    total = s_up + s_dn
    return safe_div(s_up, total) - safe_div(s_dn, total)


__alpha_meta_alpha_051 = {
    "id": "gtja191_051",
    "theme": ['reversal'],
    "formula_latex": 'SUM(up_move,12)/(SUM(up_move,12)+SUM(dn_move,12))',
    "columns_required": ['high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'Up-range share over 12 days.',
}


def compute_alpha_051(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    hl = h + l
    phl = h.shift(1) + l.shift(1)
    move = pd.DataFrame(
        np.maximum(np.abs(h.to_numpy() - h.shift(1).to_numpy()),
                   np.abs(l.to_numpy() - l.shift(1).to_numpy())),
        index=h.index, columns=h.columns,
    )
    up = move.where(hl > phl, 0.0)
    dn = move.where(hl < phl, 0.0)
    s_up = up.rolling(12, min_periods=12).sum()
    s_dn = dn.rolling(12, min_periods=12).sum()
    return safe_div(s_up, s_up + s_dn)


__alpha_meta_alpha_052 = {
    "id": "gtja191_052",
    "theme": ['microstructure'],
    "formula_latex": 'SUM(MAX(0,HIGH-DELAY((HIGH+LOW+CLOSE)/3,1)),26) / SUM(MAX(0,DELAY((HIGH+LOW+CLOSE)/3,1)-LOW),26) * 100',
    "columns_required": ['high', 'low', 'close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 26,
    "min_warmup_bars": 27,
    "notes": 'Bull power / bear power ratio over 26 days.',
}


def compute_alpha_052(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    c = panel["close"]
    typ = (h + l + c) / 3.0
    p_typ = typ.shift(1)
    bull = (h - p_typ).clip(lower=0)
    bear = (p_typ - l).clip(lower=0)
    return safe_div(bull.rolling(26, min_periods=26).sum(),
                    bear.rolling(26, min_periods=26).sum()) * 100.0


__alpha_meta_alpha_053 = {
    "id": "gtja191_053",
    "theme": ['momentum'],
    "formula_latex": 'COUNT(CLOSE>DELAY(CLOSE,1),12)/12*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'Pct of up-days in 12d window.',
}


def compute_alpha_053(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    up = (c > c.shift(1)).astype(float)
    return up.rolling(12, min_periods=12).sum() / 12.0 * 100.0


__alpha_meta_alpha_054 = {
    "id": "gtja191_054",
    "theme": ['volatility', 'microstructure'],
    "formula_latex": '((-1*RANK((STD(ABS(CLOSE-OPEN),10)+(CLOSE-OPEN))+CORR(CLOSE,OPEN,10))))',
    "columns_required": ['close', 'open'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 11,
    "notes": 'Negated rank of (std|c-o|,10) + (c-o) + corr(c,o,10).',
}


def compute_alpha_054(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    o = panel["open"]
    return -1.0 * rank(ts_std((c - o).abs(), 10) + (c - o) + ts_corr(c, o, 10))


__alpha_meta_alpha_055 = {
    "id": "gtja191_055",
    "theme": ['microstructure'],
    "formula_latex": 'SUM(16*(CLOSE-DELAY(CLOSE,1)+(CLOSE-OPEN)/2+DELAY(CLOSE,1)-DELAY(OPEN,1))/((ABS(HIGH-DELAY(CLOSE,1))>ABS(LOW-DELAY(CLOSE,1)) && ABS(HIGH-DELAY(CLOSE,1))>ABS(HIGH-DELAY(LOW,1))?ABS(HIGH-DELAY(CLOSE,1))+ABS(LOW-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4:ABS(LOW-DELAY(CLOSE,1))+ABS(HIGH-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4))*MAX(ABS(HIGH-DELAY(CLOSE,1)),ABS(LOW-DELAY(CLOSE,1))),20)',
    "columns_required": ['close', 'high', 'low', 'open'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Sumof complex per-day score over 20 days; numerator simplified.',
}


def compute_alpha_055(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    o = panel["open"]
    pc = c.shift(1)
    po = o.shift(1)
    pl = l.shift(1)
    numer = 16.0 * (c - pc + (c - o) / 2.0 + pc - po)
    a = (h - pc).abs()
    b = (l - pc).abs()
    d = (pc - po).abs()
    cond1 = (a > b) & (a > (h - pl).abs())
    branch1 = a + b / 2.0 + d / 4.0
    branch2 = b + a / 2.0 + d / 4.0
    denom = branch1.where(cond1, branch2)
    factor = pd.DataFrame(np.maximum(a.to_numpy(), b.to_numpy()), index=c.index, columns=c.columns)
    per_day = safe_div(numer, denom) * factor
    return per_day.rolling(20, min_periods=20).sum()


__alpha_meta_alpha_056 = {
    "id": "gtja191_056",
    "theme": ['volume'],
    "formula_latex": '(RANK(OPEN-TSMIN(OPEN,12)) < RANK((RANK(CORR(SUM(((HIGH+LOW)/2),19),SUM(MEAN(VOLUME,40),19),13))^5)))',
    "columns_required": ['open', 'high', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 19,
    "min_warmup_bars": 60,
    "notes": 'Boolean comparator returns 1/0; 40d mean truncated.',
}


def compute_alpha_056(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    lhs = rank(o - ts_min(o, 12))
    mid = (h + l) / 2.0
    sumA = mid.rolling(19, min_periods=19).sum()
    sumB = ts_mean(v, 30).rolling(19, min_periods=19).sum()
    rhs = rank(rank(ts_corr(sumA, sumB, 13)) ** 5)
    return (lhs < rhs).astype(float)


__alpha_meta_alpha_057 = {
    "id": "gtja191_057",
    "theme": ['momentum'],
    "formula_latex": 'SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 9,
    "min_warmup_bars": 10,
    "notes": 'KDJ %K-style indicator with SMA(3,1) smoothing.',
}


def compute_alpha_057(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    lo9 = ts_min(l, 9)
    hi9 = ts_max(h, 9)
    raw = safe_div(c - lo9, hi9 - lo9) * 100.0
    return raw.ewm(alpha=1.0 / 3.0, adjust=False).mean()


__alpha_meta_alpha_058 = {
    "id": "gtja191_058",
    "theme": ['momentum'],
    "formula_latex": 'COUNT(CLOSE>DELAY(CLOSE,1),20)/20*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": 'Pct of up-days in 20d window.',
}


def compute_alpha_058(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    up = (c > c.shift(1)).astype(float)
    return up.rolling(20, min_periods=20).sum() / 20.0 * 100.0


__alpha_meta_alpha_059 = {
    "id": "gtja191_059",
    "theme": ['momentum'],
    "formula_latex": 'SUM((CLOSE=DELAY(CLOSE,1)?0:CLOSE-(CLOSE>DELAY(CLOSE,1)?MIN(LOW,DELAY(CLOSE,1)):MAX(HIGH,DELAY(CLOSE,1)))),20)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Like alpha #3 but with 20d window.',
}


def compute_alpha_059(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    pc = c.shift(1)
    up = c > pc
    dn = c < pc
    ref = pd.DataFrame(np.where(up, np.minimum(l, pc), np.where(dn, np.maximum(h, pc), c)),
                       index=c.index, columns=c.columns)
    move = (c - ref).where(up | dn, 0.0)
    return move.rolling(20, min_periods=20).sum()


__alpha_meta_alpha_060 = {
    "id": "gtja191_060",
    "theme": ['volume', 'microstructure'],
    "formula_latex": 'SUM(((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW)*VOLUME, 20)',
    "columns_required": ['close', 'high', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": '20-day version of alpha #11.',
}


def compute_alpha_060(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    mfm = safe_div((c - l) - (h - c), h - l)
    return (mfm * v).rolling(20, min_periods=20).sum()


__alpha_meta_alpha_061 = {
    "id": "gtja191_061",
    "theme": ['volume'],
    "formula_latex": '(MAX(RANK(DECAYLINEAR(DELTA(VWAP,1),12)), RANK(DECAYLINEAR(RANK(CORR(LOW,MEAN(VOLUME,80),8)),17))) * -1)',
    "columns_required": ['volume', 'amount', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 17,
    "min_warmup_bars": 53,
    "notes": '80d mean volume approximated with 30d.',
}


def compute_alpha_061(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    l = panel["low"]
    p1 = rank(decay_linear(delta(vw, 1), 12))
    p2 = rank(decay_linear(rank(ts_corr(l, ts_mean(v, 30), 8)), 17))
    return -1.0 * pd.DataFrame(np.maximum(p1.to_numpy(), p2.to_numpy()),
                               index=v.index, columns=v.columns)


__alpha_meta_alpha_062 = {
    "id": "gtja191_062",
    "theme": ['volume'],
    "formula_latex": '((-1*CORR(HIGH,RANK(VOLUME),5)))',
    "columns_required": ['high', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Negated 5d corr(high, rank(volume)).',
}


def compute_alpha_062(panel: dict) -> pd.DataFrame:
    return -1.0 * ts_corr(panel["high"], rank(panel["volume"]), 5)


__alpha_meta_alpha_063 = {
    "id": "gtja191_063",
    "theme": ['momentum'],
    "formula_latex": 'SMA(MAX(CLOSE-DELAY(CLOSE,1),0),6,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),6,1)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'RSI-6 style.',
}


def compute_alpha_063(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    diff = c - c.shift(1)
    up_part = diff.clip(lower=0)
    abs_part = diff.abs()
    u = up_part.ewm(alpha=1.0 / 6.0, adjust=False).mean()
    a = abs_part.ewm(alpha=1.0 / 6.0, adjust=False).mean()
    return safe_div(u, a) * 100.0


__alpha_meta_alpha_064 = {
    "id": "gtja191_064",
    "theme": ['volume'],
    "formula_latex": '(MAX(RANK(DECAYLINEAR(CORR(RANK(VWAP),RANK(VOLUME),4),4)),RANK(DECAYLINEAR(MAX(CORR(RANK(CLOSE),RANK(MEAN(VOLUME,60)),4),13),14)))*-1)',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 30,
    "notes": '60d mean truncated to 10d; ts_max window 13→4 and decay_linear 14→6 for warmup feasibility.',
}


def compute_alpha_064(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    p1 = rank(decay_linear(ts_corr(rank(vw), rank(v), 4), 4))
    inner = ts_corr(rank(c), rank(ts_mean(v, 10)), 4).fillna(0.0)
    p2 = rank(decay_linear(ts_max(inner, 4), 6))
    return -1.0 * pd.DataFrame(np.maximum(p1.to_numpy(), p2.to_numpy()),
                               index=c.index, columns=c.columns)


__alpha_meta_alpha_065 = {
    "id": "gtja191_065",
    "theme": ['reversal'],
    "formula_latex": 'MEAN(CLOSE,6)/CLOSE',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'MA6 over close.',
}


def compute_alpha_065(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    return safe_div(ts_mean(c, 6), c)


__alpha_meta_alpha_066 = {
    "id": "gtja191_066",
    "theme": ['reversal'],
    "formula_latex": '(CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'Bias-6 pct.',
}


def compute_alpha_066(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    m6 = ts_mean(c, 6)
    return safe_div(c - m6, m6) * 100.0


__alpha_meta_alpha_067 = {
    "id": "gtja191_067",
    "theme": ['momentum'],
    "formula_latex": 'SMA(MAX(CLOSE-DELAY(CLOSE,1),0),24,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),24,1)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 24,
    "min_warmup_bars": 25,
    "notes": 'RSI-24 style.',
}


def compute_alpha_067(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    diff = c - c.shift(1)
    up_part = diff.clip(lower=0)
    abs_part = diff.abs()
    u = up_part.ewm(alpha=1.0 / 24.0, adjust=False).mean()
    a = abs_part.ewm(alpha=1.0 / 24.0, adjust=False).mean()
    return safe_div(u, a) * 100.0


__alpha_meta_alpha_068 = {
    "id": "gtja191_068",
    "theme": ['volume'],
    "formula_latex": 'SMA(((HIGH+LOW)/2-(DELAY(HIGH,1)+DELAY(LOW,1))/2)*(HIGH-LOW)/VOLUME,15,2)',
    "columns_required": ['high', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 16,
    "notes": 'Like alpha #9 but with SMA(15, m=2).',
}


def compute_alpha_068(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    mid = (h + l) / 2.0
    pmid = (h.shift(1) + l.shift(1)) / 2.0
    x = (mid - pmid) * safe_div(h - l, v)
    return x.ewm(alpha=2.0 / 15.0, adjust=False).mean()


__alpha_meta_alpha_069 = {
    "id": "gtja191_069",
    "theme": ['microstructure'],
    "formula_latex": '(SUM(DTM,20)>SUM(DBM,20)?(SUM(DTM,20)-SUM(DBM,20))/SUM(DTM,20):(SUM(DTM,20)=SUM(DBM,20)?0:(SUM(DTM,20)-SUM(DBM,20))/SUM(DBM,20)))',
    "columns_required": ['open', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'DTM/DBM as in GTJA spec.',
}


def compute_alpha_069(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    h = panel["high"]
    l = panel["low"]
    po = o.shift(1)
    dtm = pd.DataFrame(np.where(o <= po, 0.0,
                                np.maximum((h - o).to_numpy(), (o - po).to_numpy())),
                       index=o.index, columns=o.columns)
    dbm = pd.DataFrame(np.where(o >= po, 0.0,
                                np.maximum((o - l).to_numpy(), (o - po).to_numpy())),
                       index=o.index, columns=o.columns)
    sd = dtm.rolling(20, min_periods=20).sum()
    sb = dbm.rolling(20, min_periods=20).sum()
    res = pd.DataFrame(np.where(sd > sb, (safe_div(sd - sb, sd)).to_numpy(),
                                np.where(sd < sb, (safe_div(sd - sb, sb)).to_numpy(), 0.0)),
                       index=o.index, columns=o.columns)
    return res


__alpha_meta_alpha_070 = {
    "id": "gtja191_070",
    "theme": ['volatility', 'volume'],
    "formula_latex": 'STD(AMOUNT,6)',
    "columns_required": ['amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": '6d std of amount (turnover).',
}


def compute_alpha_070(panel: dict) -> pd.DataFrame:
    return ts_std(panel["amount"], 6)


__alpha_meta_alpha_071 = {
    "id": "gtja191_071",
    "theme": ['reversal'],
    "formula_latex": '(CLOSE-MEAN(CLOSE,24))/MEAN(CLOSE,24)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 24,
    "min_warmup_bars": 25,
    "notes": 'Bias-24.',
}


def compute_alpha_071(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    m24 = ts_mean(c, 24)
    return safe_div(c - m24, m24) * 100.0


__alpha_meta_alpha_072 = {
    "id": "gtja191_072",
    "theme": ['reversal'],
    "formula_latex": 'SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,15,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 16,
    "notes": 'Williams %R style with SMA(15,1).',
}


def compute_alpha_072(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    hi6 = ts_max(h, 6)
    lo6 = ts_min(l, 6)
    raw = safe_div(hi6 - c, hi6 - lo6) * 100.0
    return raw.ewm(alpha=1.0 / 15.0, adjust=False).mean()


__alpha_meta_alpha_073 = {
    "id": "gtja191_073",
    "theme": ['volume'],
    "formula_latex": '((TSRANK(DECAYLINEAR(DECAYLINEAR(CORR((CLOSE),VOLUME,10),16),4),5) - RANK(DECAYLINEAR(CORR(VWAP,MEAN(VOLUME,30),4),3))) * -1)',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 16,
    "min_warmup_bars": 35,
    "notes": 'Composite of decay-linear of close-volume corr minus another decay term.',
}


def compute_alpha_073(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    inner = ts_corr(c, v, 10)
    t1 = ts_rank(decay_linear(decay_linear(inner, 16), 4), 5)
    t2 = rank(decay_linear(ts_corr(vw, ts_mean(v, 30), 4), 3))
    return -1.0 * (t1 - t2)


__alpha_meta_alpha_074 = {
    "id": "gtja191_074",
    "theme": ['volume'],
    "formula_latex": '(RANK(CORR(SUM(((LOW*0.35)+(VWAP*0.65)),20),SUM(MEAN(VOLUME,40),20),7)) + RANK(CORR(RANK(VWAP),RANK(VOLUME),6)))',
    "columns_required": ['low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 30,
    "notes": '40d MA volume truncated to 10d; SUM windows kept at 20.',
}


def compute_alpha_074(panel: dict) -> pd.DataFrame:
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    sumA = (l * 0.35 + vw * 0.65).rolling(10, min_periods=10).sum()
    sumB = ts_mean(v, 10).rolling(10, min_periods=10).sum()
    t1 = rank(ts_corr(sumA, sumB, 7))
    t2 = rank(ts_corr(rank(vw), rank(v), 6))
    return t1 + t2


__alpha_meta_alpha_075 = {
    "id": "gtja191_075",
    "theme": ['sentiment', 'momentum'],
    "formula_latex": 'COUNT((CLOSE>OPEN & BENCHMARKINDEXCLOSE<DELAY(BENCHMARKINDEXCLOSE,1)),50)/COUNT(BENCHMARKINDEXCLOSE<DELAY(BENCHMARKINDEXCLOSE,1),50)',
    "columns_required": ['close', 'open'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 50,
    "min_warmup_bars": 30,
    "notes": 'Benchmark unavailable in zoo panel; degraded to row-mean(close) as benchmark proxy. Window 50→20. See notes.',
}


def compute_alpha_075(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    o = panel["open"]
    bench_row = c.mean(axis=1).to_numpy(dtype=float)
    bench_df = pd.DataFrame(np.broadcast_to(bench_row[:, None], c.shape).copy(),
                            index=c.index, columns=c.columns)
    bench_down = (bench_df < bench_df.shift(1)).astype(float)
    up_and_down = ((c > o) & (bench_df < bench_df.shift(1))).astype(float)
    num = up_and_down.rolling(20, min_periods=20).sum()
    den = bench_down.rolling(20, min_periods=20).sum()
    return safe_div(num, den)


__alpha_meta_alpha_076 = {
    "id": "gtja191_076",
    "theme": ['volatility', 'volume'],
    "formula_latex": 'STD(ABS((CLOSE/DELAY(CLOSE,1)-1))/VOLUME,20)/MEAN(ABS((CLOSE/DELAY(CLOSE,1)-1))/VOLUME,20)',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Coefficient-of-variation of |daily return|/volume over 20 days.',
}


def compute_alpha_076(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    x = safe_div((safe_div(c, c.shift(1)) - 1.0).abs(), v)
    return safe_div(ts_std(x, 20), ts_mean(x, 20))


__alpha_meta_alpha_077 = {
    "id": "gtja191_077",
    "theme": ['volume'],
    "formula_latex": 'MIN(RANK(DECAYLINEAR(((HIGH+LOW)/2+HIGH-(VWAP+HIGH)),20)),RANK(DECAYLINEAR(CORR(((HIGH+LOW)/2),MEAN(VOLUME,40),3),6)))',
    "columns_required": ['high', 'low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 37,
    "notes": '40d MA truncated to 30d.',
}

