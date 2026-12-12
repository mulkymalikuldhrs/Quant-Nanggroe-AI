"""Guotai Junan 191 Alphas — Part 1."""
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
)


def compute_alpha_001(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    c = panel["close"]
    o = panel["open"]
    x = rank(delta(np.log(v.where(v > 0)), 1))
    y = rank(safe_div(c - o, o))
    return -1.0 * ts_corr(x, y, 6)


__alpha_meta_alpha_002 = {
    "id": "gtja191_002",
    "theme": ['reversal', 'microstructure'],
    "formula_latex": '(-1 * DELTA(((CLOSE - LOW) - (HIGH - CLOSE)) / (HIGH - LOW), 1))',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 2,
    "notes": 'Daily change in close-position-within-range.',
}


def compute_alpha_002(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    raw = safe_div((c - l) - (h - c), h - l)
    return -1.0 * delta(raw, 1)


__alpha_meta_alpha_003 = {
    "id": "gtja191_003",
    "theme": ['momentum'],
    "formula_latex": 'SUM((CLOSE=DELAY(CLOSE,1)?0:CLOSE-(CLOSE>DELAY(CLOSE,1)?MIN(LOW,DELAY(CLOSE,1)):MAX(HIGH,DELAY(CLOSE,1)))),6)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'Wilder-style accumulation of signed daily moves over 6 days.',
}


def compute_alpha_003(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    pc = c.shift(1)
    up = c > pc
    dn = c < pc
    ref = pd.DataFrame(np.where(up, np.minimum(l, pc), np.where(dn, np.maximum(h, pc), c)),
                       index=c.index, columns=c.columns)
    move = (c - ref).where(up | dn, 0.0)
    return move.rolling(6, min_periods=6).sum()


__alpha_meta_alpha_004 = {
    "id": "gtja191_004",
    "theme": ['momentum', 'volume'],
    "formula_latex": '((((SUM(CLOSE,8)/8)+STD(CLOSE,8))<(SUM(CLOSE,2)/2))?(-1):((SUM(CLOSE,2)/2<(SUM(CLOSE,8)/8-STD(CLOSE,8)))?1:((1<(VOLUME/MEAN(VOLUME,20)))?1:(-1))))',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 8,
    "min_warmup_bars": 20,
    "notes": 'Breakout signal: short-MA vs long-MA +/- 1 std, volume-relative tiebreaker. Output in {-1, +1}.',
}


def compute_alpha_004(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    ma8 = ts_mean(c, 8)
    ma2 = ts_mean(c, 2)
    sd8 = ts_std(c, 8)
    vmean20 = ts_mean(v, 20)
    upper = ma8 + sd8
    lower = ma8 - sd8
    cond_top = upper < ma2
    cond_bot = ma2 < lower
    vol_strong = (v / vmean20) > 1.0
    res = np.where(cond_top, -1.0,
                   np.where(cond_bot, 1.0,
                            np.where(vol_strong, 1.0, -1.0)))
    return pd.DataFrame(res, index=c.index, columns=c.columns).astype(float)


__alpha_meta_alpha_005 = {
    "id": "gtja191_005",
    "theme": ['volume'],
    "formula_latex": '(-1 * TSMAX(CORR(TSRANK(VOLUME,5), TSRANK(HIGH,5), 5), 3))',
    "columns_required": ['volume', 'high'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 13,
    "notes": 'Max over 3 days of 5d corr of TSRANK(volume,5) and TSRANK(high,5).',
}


def compute_alpha_005(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    h = panel["high"]
    return -1.0 * ts_max(ts_corr(ts_rank(v, 5), ts_rank(h, 5), 5), 3)


__alpha_meta_alpha_006 = {
    "id": "gtja191_006",
    "theme": ['reversal'],
    "formula_latex": '(RANK(SIGN(DELTA((OPEN*0.85+HIGH*0.15), 4))) * -1)',
    "columns_required": ['open', 'high'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 4,
    "min_warmup_bars": 5,
    "notes": 'Sign of 4d change of weighted price; cross-sectionally ranked, negated.',
}


def compute_alpha_006(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    h = panel["high"]
    x = o * 0.85 + h * 0.15
    return -1.0 * rank(np.sign(delta(x, 4)))


__alpha_meta_alpha_007 = {
    "id": "gtja191_007",
    "theme": ['volume', 'microstructure'],
    "formula_latex": '((RANK(MAX((VWAP-CLOSE),3)) + RANK(MIN((VWAP-CLOSE),3))) * RANK(DELTA(VOLUME,3)))',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 3,
    "min_warmup_bars": 4,
    "notes": 'VWAP via A-share amount/volume (equity_cn convention).',
}


def compute_alpha_007(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    c = panel["close"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    diff = vw - c
    return (rank(ts_max(diff, 3)) + rank(ts_min(diff, 3))) * rank(delta(v, 3))


__alpha_meta_alpha_008 = {
    "id": "gtja191_008",
    "theme": ['reversal'],
    "formula_latex": 'RANK(DELTA(((HIGH+LOW)/2)*0.2 + VWAP*0.8, 4)) * -1',
    "columns_required": ['high', 'low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 4,
    "min_warmup_bars": 5,
    "notes": 'Negated rank of 4d change in mid-vwap composite.',
}


def compute_alpha_008(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    x = ((h + l) / 2.0) * 0.2 + vw * 0.8
    return -1.0 * rank(delta(x, 4))


__alpha_meta_alpha_009 = {
    "id": "gtja191_009",
    "theme": ['volume', 'microstructure'],
    "formula_latex": 'SMA(((HIGH+LOW)/2-(DELAY(HIGH,1)+DELAY(LOW,1))/2)*(HIGH-LOW)/VOLUME,7,2)',
    "columns_required": ['high', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 8,
    "notes": 'SMA(n=7, m=2) of midpoint change times range / volume.',
}


def compute_alpha_009(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    mid = (h + l) / 2.0
    pmid = (h.shift(1) + l.shift(1)) / 2.0
    x = (mid - pmid) * safe_div(h - l, v)
    return x.ewm(alpha=2.0 / 7.0, adjust=False).mean()


__alpha_meta_alpha_010 = {
    "id": "gtja191_010",
    "theme": ['volatility', 'reversal'],
    "formula_latex": 'RANK(MAX(((RET<0)?STD(RET,20):CLOSE)^2,5))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 21,
    "notes": 'Per-day return = pct_change(1) via (close - delay(close,1))/delay(close,1).',
}


def compute_alpha_010(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(1)
    ret = safe_div(c - pc, pc)
    s20 = ts_std(ret, 20)
    pick = ret.copy()
    pick = pick.where(ret < 0, c)
    pick = pick.where(~(ret < 0), s20)
    return rank(ts_max(pick * pick, 5))


__alpha_meta_alpha_011 = {
    "id": "gtja191_011",
    "theme": ['volume', 'microstructure'],
    "formula_latex": 'SUM(((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW)*VOLUME,6)',
    "columns_required": ['close', 'high', 'low', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": 'Accumulated money-flow-multiplier × volume over 6 days.',
}


def compute_alpha_011(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    mfm = safe_div((c - l) - (h - c), h - l)
    return (mfm * v).rolling(6, min_periods=6).sum()


__alpha_meta_alpha_012 = {
    "id": "gtja191_012",
    "theme": ['reversal', 'microstructure'],
    "formula_latex": '(RANK((OPEN - (SUM(VWAP,10)/10))) * (-1 * RANK(ABS((CLOSE - VWAP)))))',
    "columns_required": ['open', 'close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 11,
    "notes": 'Open-minus-10d-vwap rank times negative rank of |close-vwap|.',
}


def compute_alpha_012(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    return rank(o - ts_mean(vw, 10)) * (-1.0 * rank((c - vw).abs()))


__alpha_meta_alpha_013 = {
    "id": "gtja191_013",
    "theme": ['microstructure'],
    "formula_latex": '(((HIGH*LOW)^0.5) - VWAP)',
    "columns_required": ['high', 'low', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "notes": 'Geometric mean of high/low minus vwap.',
}


def compute_alpha_013(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    l = panel["low"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    geo = signed_power(h * l, 0.5)
    return geo - vw


__alpha_meta_alpha_014 = {
    "id": "gtja191_014",
    "theme": ['momentum'],
    "formula_latex": 'CLOSE - DELAY(CLOSE,5)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Simple 5d momentum = delta(close, 5).',
}


def compute_alpha_014(panel: dict) -> pd.DataFrame:
    return delta(panel["close"], 5)


__alpha_meta_alpha_015 = {
    "id": "gtja191_015",
    "theme": ['reversal'],
    "formula_latex": '(OPEN/DELAY(CLOSE,1) - 1)',
    "columns_required": ['open', 'close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 2,
    "notes": 'Overnight gap return.',
}


def compute_alpha_015(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    c = panel["close"]
    pc = c.shift(1)
    return safe_div(o, pc) - 1.0


__alpha_meta_alpha_016 = {
    "id": "gtja191_016",
    "theme": ['volume', 'microstructure'],
    "formula_latex": '(-1 * TSMAX(RANK(CORR(RANK(VOLUME), RANK(VWAP), 5)), 5))',
    "columns_required": ['volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 11,
    "notes": 'Max over 5d of rank of rolling rank-volume vs rank-vwap correlation.',
}


def compute_alpha_016(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    return -1.0 * ts_max(rank(ts_corr(rank(v), rank(vw), 5)), 5)


__alpha_meta_alpha_017 = {
    "id": "gtja191_017",
    "theme": ['reversal'],
    "formula_latex": '(RANK(VWAP - MAX(VWAP,15))^DELTA(CLOSE,5))',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 16,
    "notes": 'rank(vwap - 15d max(vwap)) is non-positive; we use signed_power for safety.',
}


def compute_alpha_017(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    base = rank(vw - ts_max(vw, 15))
    expo = delta(c, 5)
    # Combine via signed_power(base, mean_exp): use elementwise sign-preserving |base|**expo proxy
    out_arr = np.sign(base.to_numpy(dtype=float, na_value=np.nan)) * np.power(
        np.abs(base.to_numpy(dtype=float, na_value=np.nan)),
        np.abs(expo.to_numpy(dtype=float, na_value=np.nan)),
    )
    return pd.DataFrame(out_arr, index=c.index, columns=c.columns)


__alpha_meta_alpha_018 = {
    "id": "gtja191_018",
    "theme": ['momentum'],
    "formula_latex": 'CLOSE/DELAY(CLOSE,5)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": '5d price ratio.',
}


def compute_alpha_018(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    return safe_div(c, c.shift(5))


__alpha_meta_alpha_019 = {
    "id": "gtja191_019",
    "theme": ['reversal'],
    "formula_latex": '(CLOSE<DELAY(CLOSE,5)?(CLOSE-DELAY(CLOSE,5))/DELAY(CLOSE,5):(CLOSE=DELAY(CLOSE,5)?0:(CLOSE-DELAY(CLOSE,5))/CLOSE))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'Piecewise 5d momentum normalized differently in up/down regimes.',
}


def compute_alpha_019(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(5)
    diff = c - pc
    up = c > pc
    dn = c < pc
    out = pd.DataFrame(np.where(dn, safe_div(diff, pc).to_numpy(),
                                np.where(up, safe_div(diff, c).to_numpy(), 0.0)),
                       index=c.index, columns=c.columns)
    return out


__alpha_meta_alpha_020 = {
    "id": "gtja191_020",
    "theme": ['momentum'],
    "formula_latex": '((CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6))*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": '6d return in pct.',
}


def compute_alpha_020(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(6)
    return safe_div(c - pc, pc) * 100.0


__alpha_meta_alpha_021 = {
    "id": "gtja191_021",
    "theme": ['momentum'],
    "formula_latex": 'REGBETA(MEAN(CLOSE,6), SEQUENCE(6))',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 12,
    "notes": 'Rolling 6-day slope of MA6(close) vs time index. REGBETA proxied by ts_cov / ts_std**2.',
}


def compute_alpha_021(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    ma6 = ts_mean(c, 6)
    # build a sequence DataFrame: 1..N broadcast on every column
    seq = pd.DataFrame(
        np.broadcast_to(np.arange(1, c.shape[0] + 1, dtype=float)[:, None], c.shape).copy(),
        index=c.index, columns=c.columns,
    )
    return safe_div(ts_cov(ma6, seq, 6), ts_std(seq, 6) ** 2)


__alpha_meta_alpha_022 = {
    "id": "gtja191_022",
    "theme": ['reversal'],
    "formula_latex": 'SMA(((CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6) - DELAY((CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6),3)),12,1)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 10,
    "notes": 'SMA(12, m=1) of 3-day-difference in price-deviation-from-MA6.',
}


def compute_alpha_022(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    ma6 = ts_mean(c, 6)
    z = safe_div(c - ma6, ma6)
    diff = z - z.shift(3)
    return diff.ewm(alpha=1.0 / 12.0, adjust=False).mean()


__alpha_meta_alpha_023 = {
    "id": "gtja191_023",
    "theme": ['volatility'],
    "formula_latex": 'SMA((CLOSE>DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1)/(SMA((CLOSE>DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1) + SMA((CLOSE<=DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1)) * 100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 22,
    "notes": 'Up-volatility share. SMA(20, m=1) of STD(20) over up/down days.',
}


def compute_alpha_023(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(1)
    s20 = ts_std(c, 20)
    up = (c > pc)
    up_part = s20.where(up, 0.0)
    dn_part = s20.where(~up, 0.0)
    u_sma = up_part.ewm(alpha=1.0 / 20.0, adjust=False).mean()
    d_sma = dn_part.ewm(alpha=1.0 / 20.0, adjust=False).mean()
    return safe_div(u_sma, u_sma + d_sma) * 100.0


__alpha_meta_alpha_024 = {
    "id": "gtja191_024",
    "theme": ['momentum'],
    "formula_latex": 'SMA(CLOSE-DELAY(CLOSE,5),5,1)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "notes": 'SMA(5, m=1) of 5d delta(close).',
}


def compute_alpha_024(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    return delta(c, 5).ewm(alpha=1.0 / 5.0, adjust=False).mean()


__alpha_meta_alpha_025 = {
    "id": "gtja191_025",
    "theme": ['momentum', 'volume'],
    "formula_latex": '((-1*RANK((DELTA(CLOSE,7)*(1-RANK(DECAYLINEAR((VOLUME/MEAN(VOLUME,20)),9))))))*(1+RANK(SUM(RET,250))))',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 9,
    "min_warmup_bars": 61,
    "notes": 'Long-window RET sum approximated with 60d cap (warmup feasibility); see notes.',
}


def compute_alpha_025(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    ret = safe_div(c - pc, pc)
    vmean20 = ts_mean(v, 20)
    decayed = decay_linear(safe_div(v, vmean20), 9)
    term1 = -1.0 * rank(delta(c, 7) * (1.0 - rank(decayed)))
    # Approximate SUM(RET, 250) with min(60, available) window — see notes.
    long_sum = ret.rolling(60, min_periods=20).sum()
    return term1 * (1.0 + rank(long_sum))


__alpha_meta_alpha_026 = {
    "id": "gtja191_026",
    "theme": ['momentum', 'microstructure'],
    "formula_latex": '((((SUM(CLOSE,7)/7)-CLOSE))+((CORR(VWAP,DELAY(CLOSE,5),230))))',
    "columns_required": ['close', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 35,
    "notes": '230d corr approximated with 30d window; see notes.',
}


def compute_alpha_026(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    term1 = ts_mean(c, 7) - c
    term2 = ts_corr(vw, c.shift(5), 30)
    return term1 + term2


__alpha_meta_alpha_027 = {
    "id": "gtja191_027",
    "theme": ['momentum'],
    "formula_latex": 'WMA((CLOSE-DELAY(CLOSE,3))/DELAY(CLOSE,3)*100 + (CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6)*100, 12)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 18,
    "notes": 'WMA proxied by decay_linear.',
}


def compute_alpha_027(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    r3 = safe_div(c - c.shift(3), c.shift(3)) * 100.0
    r6 = safe_div(c - c.shift(6), c.shift(6)) * 100.0
    return decay_linear(r3 + r6, 12)


__alpha_meta_alpha_028 = {
    "id": "gtja191_028",
    "theme": ['momentum'],
    "formula_latex": '3*SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1)-2*SMA(SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1),3,1)',
    "columns_required": ['close', 'high', 'low'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 9,
    "min_warmup_bars": 12,
    "notes": 'Stochastic-like indicator double-smoothed.',
}


def compute_alpha_028(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    h = panel["high"]
    l = panel["low"]
    lo9 = ts_min(l, 9)
    hi9 = ts_max(h, 9)
    raw = safe_div(c - lo9, hi9 - lo9) * 100.0
    s1 = raw.ewm(alpha=1.0 / 3.0, adjust=False).mean()
    s2 = s1.ewm(alpha=1.0 / 3.0, adjust=False).mean()
    return 3.0 * s1 - 2.0 * s2


__alpha_meta_alpha_029 = {
    "id": "gtja191_029",
    "theme": ['momentum', 'volume'],
    "formula_latex": '(CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6)*VOLUME',
    "columns_required": ['close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 7,
    "notes": '6d return times current volume.',
}


def compute_alpha_029(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    v = panel["volume"]
    return safe_div(c - c.shift(6), c.shift(6)) * v


__alpha_meta_alpha_030 = {
    "id": "gtja191_030",
    "theme": ['volatility'],
    "formula_latex": 'WMA((REGRESI(CLOSE/DELAY(CLOSE,1)-1, MKT_RET, SMB, HML, 60))^2, 20)',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": 'Multi-factor REGRESI not implementable in pure-fn zoo; degraded to WMA of squared daily return (idio proxy). See notes.',
}


def compute_alpha_030(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    pc = c.shift(1)
    ret = safe_div(c - pc, pc)
    return decay_linear(ret * ret, 20)


__alpha_meta_alpha_031 = {
    "id": "gtja191_031",
    "theme": ['reversal'],
    "formula_latex": '(CLOSE-MEAN(CLOSE,12))/MEAN(CLOSE,12)*100',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'Bias-12: deviation of close from MA12 in pct.',
}


def compute_alpha_031(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    m12 = ts_mean(c, 12)
    return safe_div(c - m12, m12) * 100.0


__alpha_meta_alpha_032 = {
    "id": "gtja191_032",
    "theme": ['volume'],
    "formula_latex": '(-1 * SUM(RANK(CORR(RANK(HIGH), RANK(VOLUME), 3)), 3))',
    "columns_required": ['high', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 3,
    "min_warmup_bars": 7,
    "notes": 'Negated 3d sum of rank-corr(rank(high), rank(volume), 3).',
}


def compute_alpha_032(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    v = panel["volume"]
    inner = rank(ts_corr(rank(h), rank(v), 3))
    return -1.0 * inner.rolling(3, min_periods=3).sum()


__alpha_meta_alpha_033 = {
    "id": "gtja191_033",
    "theme": ['momentum', 'volume'],
    "formula_latex": '((((-1*TSMIN(LOW,5))+DELAY(TSMIN(LOW,5),5))*RANK(((SUM(RET,240)-SUM(RET,20))/220)))*TSRANK(VOLUME,5))',
    "columns_required": ['low', 'close', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 61,
    "notes": '240d/20d long-window approximated with 60d/20d (warmup feasibility).',
}


def compute_alpha_033(panel: dict) -> pd.DataFrame:
    l = panel["low"]
    c = panel["close"]
    v = panel["volume"]
    pc = c.shift(1)
    ret = safe_div(c - pc, pc)
    tmin5 = ts_min(l, 5)
    a = -1.0 * tmin5 + tmin5.shift(5)
    long_diff = (ret.rolling(60, min_periods=30).sum() - ret.rolling(20, min_periods=10).sum()) / 40.0
    return a * rank(long_diff) * ts_rank(v, 5)


__alpha_meta_alpha_034 = {
    "id": "gtja191_034",
    "theme": ['reversal'],
    "formula_latex": 'MEAN(CLOSE,12)/CLOSE',
    "columns_required": ['close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 12,
    "min_warmup_bars": 13,
    "notes": 'MA12 over close.',
}


def compute_alpha_034(panel: dict) -> pd.DataFrame:
    c = panel["close"]
    return safe_div(ts_mean(c, 12), c)


__alpha_meta_alpha_035 = {
    "id": "gtja191_035",
    "theme": ['volume'],
    "formula_latex": '(MIN(RANK(DECAYLINEAR(DELTA(OPEN,1),15)), RANK(DECAYLINEAR(CORR(VOLUME,((OPEN*0.65)+(OPEN*0.35)),17),7))) * -1)',
    "columns_required": ['open', 'volume'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 15,
    "min_warmup_bars": 25,
    "notes": 'Element-wise min of two ranks, negated.',
}


def compute_alpha_035(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    v = panel["volume"]
    p1 = rank(decay_linear(delta(o, 1), 15))
    weighted = o * 0.65 + o * 0.35
    p2 = rank(decay_linear(ts_corr(v, weighted, 17), 7))
    return -1.0 * pd.DataFrame(np.minimum(p1.to_numpy(), p2.to_numpy()),
                               index=o.index, columns=o.columns)


__alpha_meta_alpha_036 = {
    "id": "gtja191_036",
    "theme": ['volume'],
    "formula_latex": 'RANK(SUM(CORR(RANK(VOLUME), RANK(VWAP), 6), 2))',
    "columns_required": ['volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 6,
    "min_warmup_bars": 8,
    "notes": 'Rolling 6d corr summed over 2 days then ranked.',
}


def compute_alpha_036(panel: dict) -> pd.DataFrame:
    v = panel["volume"]
    vw = safe_div(panel["amount"], v * 100.0 + 1.0)
    inner = ts_corr(rank(v), rank(vw), 6)
    return rank(inner.rolling(2, min_periods=2).sum())


__alpha_meta_alpha_037 = {
    "id": "gtja191_037",
    "theme": ['momentum'],
    "formula_latex": '(-1*RANK(((SUM(OPEN,5)*SUM(RET,5))-DELAY((SUM(OPEN,5)*SUM(RET,5)),10))))',
    "columns_required": ['open', 'close'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 16,
    "notes": 'Change over 10d of product (sum(open,5)*sum(ret,5)).',
}


def compute_alpha_037(panel: dict) -> pd.DataFrame:
    o = panel["open"]
    c = panel["close"]
    pc = c.shift(1)
    ret = safe_div(c - pc, pc)
    prod = o.rolling(5, min_periods=5).sum() * ret.rolling(5, min_periods=5).sum()
    return -1.0 * rank(prod - prod.shift(10))


__alpha_meta_alpha_038 = {
    "id": "gtja191_038",
    "theme": ['reversal'],
    "formula_latex": '(((SUM(HIGH,20)/20)<HIGH)?(-1*DELTA(HIGH,2)):0)',
    "columns_required": ['high'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 20,
    "min_warmup_bars": 21,
    "notes": 'When current high > MA20(high), output -delta(high,2); else 0.',
}


def compute_alpha_038(panel: dict) -> pd.DataFrame:
    h = panel["high"]
    m20 = ts_mean(h, 20)
    cond = m20 < h
    return (-1.0 * delta(h, 2)).where(cond, 0.0)


__alpha_meta_alpha_039 = {
    "id": "gtja191_039",
    "theme": ['volume'],
    "formula_latex": '((RANK(DECAYLINEAR(DELTA(CLOSE,2),8)) - RANK(DECAYLINEAR(CORR(((VWAP*0.3)+(OPEN*0.7)),SUM(MEAN(VOLUME,180),37),14),12)))*-1)',
    "columns_required": ['close', 'open', 'volume', 'amount'],
    "extras_required": [],
    "requires_sector": False,
    "universe": ["equity_cn"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 63,
    "notes": '180d / 37d windows approximated with 30d / 10d. See notes.',
}

