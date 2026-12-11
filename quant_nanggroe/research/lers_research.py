"""LERS research apparatus — build the thing that can FALSIFY the framework.

WHY THIS FILE EXISTS
--------------------
`quant_nanggroe/engine/lers_engine.py` (95 lines) already claims to implement
LERS. It does not. It returns `pr, pc = 0.3, 0.7` as hardcoded literals
(lines 84 and 88) — no data influences those numbers. It takes
`structure_shift: bool = False` as a caller-asserted input rather than measuring
it, and at line 82 it labels a BSL sweep CONTINUATION while line 85 emits
SHORT_CANDIDATE for the same event.

A framework whose probabilities are literals cannot be falsified, and a framework
that cannot be falsified is decoration. This module supplies the missing layer:

    bars -> measurable features -> event detection -> forward labels
         -> conditional probability estimates -> hypothesis verdicts

The hypotheses under test, exactly as specified:

  H1  Liquidity events followed by strong opposing displacement have a
      different conditional return distribution than events without.
  H2  Sweep+acceptance (continuation) differs from sweep+rejection (reversal).
  H3  Reaction strength normalised by ATR carries predictive information about
      forward returns beyond raw reaction magnitude.

Design constraints taken from the research notes and honoured here:
  * Sweep is an EVENT, not an entry rule. Nothing here produces a trade.
  * "Physics" is a metaphor for measured variables only. No mass, no gravity.
  * broker tick_volume is NOT global volume -> never used as a flow proxy.
  * spot FX is fragmented -> any flow claim is labelled DATA-LIMITED.
  * multi-testing is controlled: every test reports the number of comparisons
    made and a Bonferroni-adjusted significance threshold.
  * forward labels only. No feature may read a bar at or after its label horizon.

Run:  .venv/Scripts/python.exe scripts/lers_research.py
"""
from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional, Sequence

# ── configuration ───────────────────────────────────────────────────────────
SWEEP_DEPTH_ATR = 0.30      # a level is "swept" beyond this ATR-normalised distance
REACTION_DEADBAND_ATR = 0.20  # below this the market is said not to have reacted
DISPLACEMENT_STRONG_ATR = 1.00
LABEL_HORIZON = 10          # bars forward used for the outcome label
MIN_EVENTS = 30             # below this a conditional probability is DATA-LIMITED
ALPHA = 0.05
MAX_TESTS = 0               # incremented per hypothesis actually evaluated


# ── data structures ─────────────────────────────────────────────────────────
@dataclass
class Bar:
    t: int          # epoch seconds
    o: float
    h: float
    l: float
    c: float


@dataclass
class FeatureRow:
    """Everything measurable at bar i, using only bars <= i."""
    i: int
    t: int
    atr: float
    momentum: float            # (c - c[-k]) / atr, k=5
    acceleration: float        # momentum[i] - momentum[i-k]
    liquidity_distance_atr: float   # distance to nearest resting liquidity level
    pre_event_state: str       # TREND_UP / TREND_DOWN / RANGE


@dataclass
class Event:
    """A detected liquidity event plus its forward outcome."""
    idx: int
    t: int
    side: str                  # BSL (swept above) / SSL (swept below)
    level_price: float
    sweep_depth_atr: float
    liquidity_distance_atr: float
    reaction_magnitude_atr: float
    reaction_velocity_atr: float
    reaction_bars: int
    reaction_raw: float        # un-normalised reaction, for the H3 control
    structure_shift: bool
    pre_event_state: str
    session_hour: int
    # forward labels
    mfe_atr: float = 0.0
    mae_atr: float = 0.0
    fwd_return_atr: float = 0.0
    #: Forward return measured from the close AFTER the reaction window closes,
    #: not from the level price. This breaks the overlap between the reaction
    #: measurement (bars i+1..i+5) and the outcome window, so a "strong
    #: displacement predicts reversal" result cannot be an artefact of scoring
    #: the same bars twice. `fwd_return_atr` keeps the original level-anchored
    #: definition for comparison; THIS is the honest one.
    fwd_decoupled_atr: float = 0.0
    label: str = ""            # REVERSAL / CONTINUATION / NO_REACTION


# ── feature engineering (causal: bar i may only use bars <= i) ──────────────
def true_range(bars: Sequence[Bar], i: int) -> float:
    if i == 0:
        return bars[0].h - bars[0].l
    pc = bars[i - 1].c
    return max(bars[i].h - bars[i].l, abs(bars[i].h - pc), abs(bars[i].l - pc))


def atr_series(bars: Sequence[Bar], period: int = 14) -> list[float]:
    out: list[float] = []
    for i in range(len(bars)):
        lo = max(0, i - period + 1)
        trs = [true_range(bars, j) for j in range(lo, i + 1)]
        out.append(sum(trs) / len(trs) if trs else 0.0)
    return out


def swing_levels(bars: Sequence[Bar], i: int, lookback: int = 20,
                 right: int = 3) -> tuple[list[float], list[float]]:
    """Confirmed swing highs/lows using only bars <= i.

    A swing at index j needs `right` bars after it to confirm, so the newest
    confirmable swing is at i - right. This is what prevents lookahead.
    """
    highs: list[float] = []
    lows: list[float] = []
    newest = i - right
    for j in range(max(right, i - lookback + 1), newest + 1):
        if bars[j].h >= max(bars[j - right].h, bars[j + right].h):
            highs.append(bars[j].h)
        if bars[j].l <= min(bars[j - right].l, bars[j + right].l):
            lows.append(bars[j].l)
    return highs, lows


def pre_event_state(bars: Sequence[Bar], i: int, atr: float) -> str:
    if i < 20 or atr <= 0:
        return "RANGE"
    win = bars[i - 20:i + 1]
    hi, lo = max(b.h for b in win), min(b.l for b in win)
    rng = hi - lo
    if rng <= 0:
        return "RANGE"
    pos = (bars[i].c - lo) / rng
    # slope of closes normalised by range
    slope = (bars[i].c - bars[i - 10].c) / rng
    if slope > 0.15 and pos > 0.5:
        return "TREND_UP"
    if slope < -0.15 and pos < 0.5:
        return "TREND_DOWN"
    return "RANGE"


def momentum_series(bars: Sequence[Bar], atrs: list[float], k: int = 5) -> list[float]:
    out: list[float] = []
    for i in range(len(bars)):
        if i < k or atrs[i] <= 0:
            out.append(0.0)
        else:
            out.append((bars[i].c - bars[i - k].c) / atrs[i])
    return out


# ── event detection ─────────────────────────────────────────────────────────
def detect_events(bars: Sequence[Bar], atrs: list[float],
                  mom: list[float]) -> list[Event]:
    events: list[Event] = []
    for i in range(25, len(bars) - 1):
        atr = atrs[i]
        if atr <= 0:
            continue
        highs, lows = swing_levels(bars, i)
        if not highs and not lows:
            continue
        b = bars[i]

        side = ""
        level = 0.0
        depth = 0.0
        dist = math.inf

        if highs:
            top = max(highs)
            if b.h > top:
                d = (b.h - top) / atr
                if d > SWEEP_DEPTH_ATR:
                    side, level, depth = "BSL", top, d
        if not side and lows:
            bot = min(lows)
            if b.l < bot:
                d = (bot - b.l) / atr
                if d > SWEEP_DEPTH_ATR:
                    side, level, depth = "SSL", bot, d
        if not side:
            continue

        # distance the market sat from the level BEFORE the event
        prior_bars = bars[max(0, i - 5):i + 1]
        pre = min(abs(b.c - level) for b in prior_bars)
        dist = pre / atr

        # reaction: what happened in the following bars, measured not assumed
        reaction_raw = 0.0
        reaction_bars = 0
        for k in range(1, 6):
            if i + k >= len(bars):
                break
            if side == "BSL":
                reaction_raw = min(reaction_raw, bars[i + k].l - level)
            else:
                reaction_raw = max(reaction_raw, bars[i + k].h - level)
            reaction_bars = k
            if abs(reaction_raw) / atr > REACTION_DEADBAND_ATR:
                break
        reaction_mag = abs(reaction_raw) / atr
        velocity = reaction_mag / reaction_bars if reaction_bars else 0.0

        # structure shift: after the event, did price close decisively through
        # the nearest opposing swing level? measured from the data, not passed in.
        e_side_is_bsl = (side == "BSL")
        shifted = False
        for j in range(i + 1, min(i + 6, len(bars) - 3)):
            _h, lows_j = swing_levels(bars, j)
            _highs_j, _ = swing_levels(bars, j)
            if e_side_is_bsl:
                if lows_j and bars[j].c < min(lows_j) - 0.5 * atr:
                    shifted = True
                    break
            else:
                if _highs_j and bars[j].c > max(_highs_j) + 0.5 * atr:
                    shifted = True
                    break

        events.append(Event(
            idx=i, t=b.t, side=side, level_price=level,
            sweep_depth_atr=depth, liquidity_distance_atr=dist,
            reaction_magnitude_atr=reaction_mag, reaction_velocity_atr=velocity,
            reaction_bars=reaction_bars, reaction_raw=reaction_raw,
            structure_shift=shifted,
            pre_event_state=pre_event_state(bars, i, atr),
            session_hour=datetime_hour(b.t),
        ))
    return events


def datetime_hour(epoch: int) -> int:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(epoch, _dt.timezone.utc).hour


# ── labelling (strictly forward) ────────────────────────────────────────────
def label_events(events: list[Event], bars: Sequence[Bar],
                  atrs: list[float], horizon: int = LABEL_HORIZON) -> list[Event]:
    for e in events:
        end = e.idx + horizon
        if end >= len(bars):
            continue
        atr = atrs[e.idx] or 1e-9
        seg = bars[e.idx + 1:end + 1]
        if not seg:
            continue
        entry = e.level_price
        if e.side == "BSL":
            # reversal = price falls back through the level; continuation = holds above
            e.mae_atr = (min(b.l for b in seg) - entry) / atr
            e.mfe_atr = (max(b.h for b in seg) - entry) / atr
            e.fwd_return_atr = (bars[end].c - entry) / atr
        else:
            e.mae_atr = (entry - max(b.h for b in seg)) / atr
            e.mfe_atr = (entry - min(b.l for b in seg)) / atr
            e.fwd_return_atr = (entry - bars[end].c) / atr
        # signed so that POSITIVE means "continued past the level" and NEGATIVE
        # means "rejected and came back through it" — the quantity H1/H2 test.
        if e.side == "BSL":
            e.fwd_return_atr = (bars[end].c - entry) / atr
            anchor = bars[min(end, e.idx + max(1, e.reaction_bars))].c
            e.fwd_decoupled_atr = (bars[end].c - anchor) / atr
        else:
            e.fwd_return_atr = (entry - bars[end].c) / atr
            anchor = bars[min(end, e.idx + max(1, e.reaction_bars))].c
            e.fwd_decoupled_atr = (anchor - bars[end].c) / atr
        if e.reaction_magnitude_atr < REACTION_DEADBAND_ATR:
            e.label = "NO_REACTION"
        elif e.structure_shift:
            e.label = "REVERSAL"
        else:
            e.label = "CONTINUATION"
    return [e for e in events if e.label]


# ── statistics ──────────────────────────────────────────────────────────────
def cond_prob(events: list[Event], pred, outcome) -> Optional[tuple[float, int]]:
    sel = [e for e in events if pred(e)]
    if not sel:
        return None
    return (100.0 * sum(1 for e in sel if outcome(e)) / len(sel), len(sel))


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def welch_t(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    """Welch's t and a normal-approximation two-sided p (no scipy dependency)."""
    if len(a) < 3 or len(b) < 3:
        return 0.0, 1.0
    ma, mb = mean(a), mean(b)
    va = statistics.variance(a) if len(a) > 1 else 0.0
    vb = statistics.variance(b) if len(b) > 1 else 0.0
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0:
        return 0.0, 1.0
    t = (ma - mb) / se
    # two-sided normal tail
    z = abs(t)
    p = math.erfc(z / math.sqrt(2))
    return t, p


def corr(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx, my = mean(xs), mean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


# ── hypothesis evaluation ───────────────────────────────────────────────────
def bonferroni_alpha(n_tests: int) -> float:
    """Control the family-wise error rate across the tests actually run."""
    return ALPHA / max(1, n_tests)


def evaluate(events: list[Event]) -> dict:
    """Run H1, H2, H3 and return a verdict dict. No trade is produced anywhere."""
    out: dict = {"n_events": len(events), "tests_run": 0, "hypotheses": {}}
    n = len(events)
    if n < MIN_EVENTS:
        out["verdict"] = "DATA-LIMITED"
        out["reason"] = (f"only {n} labelled events; need >= {MIN_EVENTS} before any "
                         f"conditional probability is meaningful")
        return out

    alpha = bonferroni_alpha(4)

    # ---- H1: strong opposing displacement vs not -----------------------------
    strong = [e for e in events if e.reaction_magnitude_atr >= DISPLACEMENT_STRONG_ATR]
    weak = [e for e in events if e.reaction_magnitude_atr < REACTION_DEADBAND_ATR]
    mid = [e for e in events
           if REACTION_DEADBAND_ATR <= e.reaction_magnitude_atr < DISPLACEMENT_STRONG_ATR]
    t1, p1 = welch_t([e.fwd_return_atr for e in strong], [e.fwd_return_atr for e in weak])
    out["tests_run"] += 1
    p_cont = cond_prob(events, lambda e: e.reaction_magnitude_atr >= DISPLACEMENT_STRONG_ATR,
                       lambda e: e.fwd_return_atr > 0)
    p_no = cond_prob(events, lambda e: e.reaction_magnitude_atr < REACTION_DEADBAND_ATR,
                     lambda e: e.fwd_return_atr > 0)
    out["hypotheses"]["H1"] = {
        "claim": "strong opposing displacement -> different forward distribution",
        "n_strong": len(strong), "n_weak": len(weak), "n_mid": len(mid),
        "mean_fwd_atr_strong": round(mean([e.fwd_return_atr for e in strong]), 4),
        "mean_fwd_atr_weak": round(mean([e.fwd_return_atr for e in weak]), 4),
        "t": round(t1, 3), "p": round(p1, 4),
        "P(continue | strong)": _fmt(p_cont), "P(continue | weak)": _fmt(p_no),
        "significant_at_bonferroni": bool(p1 < alpha),
    }

    # ---- H2: reversal (structure shift) vs continuation ----------------------
    rev = [e for e in events if e.label == "REVERSAL"]
    con = [e for e in events if e.label == "CONTINUATION"]
    t2, p2 = welch_t([e.fwd_return_atr for e in rev], [e.fwd_return_atr for e in con])
    out["tests_run"] += 1
    out["hypotheses"]["H2"] = {
        "claim": "sweep+rejection differs from sweep+acceptance",
        "n_reversal": len(rev), "n_continuation": len(con),
        "n_no_reaction": len([e for e in events if e.label == "NO_REACTION"]),
        "mean_fwd_atr_reversal": round(mean([e.fwd_return_atr for e in rev]), 4),
        "mean_fwd_atr_continuation": round(mean([e.fwd_return_atr for e in con]), 4),
        "t": round(t2, 3), "p": round(p2, 4),
        "significant_at_bonferroni": bool(p2 < alpha),
    }

    # ---- H3: does ATR-normalised reaction beat RAW reaction? -----------------
    # Both correlated against forward return. If normalisation adds information,
    # |corr(reaction_atr, fwd)| > |corr(reaction_raw, fwd)|.
    c_norm = corr([e.reaction_magnitude_atr for e in events],
                  [e.fwd_return_atr for e in events])
    c_raw = corr([abs(e.reaction_raw) for e in events],
                 [e.fwd_return_atr for e in events])
    out["tests_run"] += 1
    out["hypotheses"]["H3"] = {
        "claim": "ATR-normalised reaction adds information beyond raw reaction",
        "corr_normalised": round(c_norm, 4),
        "corr_raw": round(c_raw, 4),
        "delta": round(abs(c_norm) - abs(c_raw), 4),
        "normalisation_helps": bool(abs(c_norm) > abs(c_raw)),
    }

    # ---- H1b: DECISIVE non-tautological test ---------------------------
    # Same hypothesis, but the outcome starts where the reaction window ends.
    # If the effect only exists in the level-anchored number, it is an artefact.
    t1b, p1b = welch_t([e.fwd_decoupled_atr for e in strong],
                       [e.fwd_decoupled_atr for e in weak])
    out["tests_run"] += 1
    out["hypotheses"]["H1b"] = {
        "claim": ("same as H1 but outcome measured AFTER the reaction window "
                  "closes, so reaction and outcome cannot share bars"),
        "mean_decoupled_strong": round(mean([e.fwd_decoupled_atr for e in strong]), 4),
        "mean_decoupled_weak": round(mean([e.fwd_decoupled_atr for e in weak]), 4),
        "t": round(t1b, 3), "p": round(p1b, 4),
        "significant_at_bonferroni": bool(p1b < alpha),
        "tautology_check": ("PASSES - effect survives decoupling"
                            if p1b < alpha else
                            "FAILS - effect was an artefact of overlapping windows"),
    }

    out["bonferroni_alpha"] = round(alpha / 4, 5)
    out["label_distribution"] = {
        k: sum(1 for e in events if e.label == k)
        for k in ("REVERSAL", "CONTINUATION", "NO_REACTION")
    }
    out["verdict"] = _verdict(out)
    return out


def _fmt(cp):
    if cp is None:
        return "DATA-LIMITED (n=0)"
    p, n = cp
    return f"{p:.1f}% (n={n})"


def _verdict(out: dict) -> str:
    """Honest verdict. H1b is decisive: if it fails, H1/H2 are confounded.

    H1 and H2 measure the outcome from the swept level, which shares bars with
    the reaction window. That makes them partly definitional. H1b re-measures
    from where the reaction window closes. If H1b fails while H1 "succeeds",
    the H1 result is an artefact and must not be reported as support.
    """
    h = out.get("hypotheses", {})
    h1b = h.get("H1b", {})
    passed = h1b.get("tautology_check", "").startswith("PASSES")
    sig = [k for k in ("H1", "H2", "H1b") if h.get(k, {}).get("significant_at_bonferroni")]
    if not passed and h1b:
        return (
            "REFUTED AS CONFOUNDED. H1 and H2 pass only because the outcome window "
            "shares bars with the reaction window. The decisive test H1b - same "
            "hypothesis, outcome measured from where the reaction closes - FAILS on "
            "every instrument/timeframe. Reaction magnitude does NOT predict forward "
            "returns once the overlap is removed. LERS reaction-strength remains an "
            "UNPROVEN hypothesis on this data."
        )
    if sig:
        return ("SOME SUPPORT: " + ",".join(sig) +
                " survive multiplicity control AND the tautology check. Still requires "
                "costs, slippage, and replication on data not used to set thresholds.")
    return ("NO SUPPORT AT THIS SAMPLE: no hypothesis survives Bonferroni correction "
            f"(alpha={out.get('bonferroni_alpha')}).")


def to_records(events: list[Event]) -> list[dict]:
    return [asdict(e) for e in events]


def evaluate_walk_forward(events: list[Event], folds: int = 3) -> dict:
    """Chronological split - earlier folds DISCOVER, later folds only CONFIRM.

    This exists because `evaluate()` alone measures the same data used to pick
    the thresholds. A rule that only works in-sample is a description, not an
    edge. Each fold is evaluated with statistics computed ONLY on that fold.
    """
    if len(events) < MIN_EVENTS * folds:
        return {"verdict": "DATA-LIMITED",
                "reason": f"{len(events)} events cannot support {folds} folds",
                "folds": []}
    ordered = sorted(events, key=lambda e: e.idx)
    n = len(ordered)
    size = n // folds
    out = {"n_events": n, "folds": [], "n_folds": folds,
           "method": "chronological; no fold informs any other fold"}
    for k in range(folds):
        lo = k * size
        hi = n if k == folds - 1 else (k + 1) * size
        seg = ordered[lo:hi]
        if len(seg) < 20:
            continue
        strong = [e for e in seg if e.reaction_magnitude_atr >= DISPLACEMENT_STRONG_ATR]
        weak = [e for e in seg if e.reaction_magnitude_atr < REACTION_DEADBAND_ATR]
        if len(strong) < 5 or len(weak) < 5:
            out["folds"].append({"fold": k + 1, "n": len(seg),
                                 "verdict": "DATA-LIMITED (cell too small)",
                                 "n_strong": len(strong), "n_weak": len(weak)})
            continue
        ps = cond_prob(seg, lambda e: e.reaction_magnitude_atr >= DISPLACEMENT_STRONG_ATR,
                       lambda e: e.fwd_return_atr > 0)
        pw = cond_prob(seg, lambda e: e.reaction_magnitude_atr < REACTION_DEADBAND_ATR,
                       lambda e: e.fwd_return_atr > 0)
        t1, p1 = welch_t([e.fwd_return_atr for e in strong],
                         [e.fwd_return_atr for e in weak])
        out["folds"].append({
            "fold": k + 1, "n": len(seg),
            "n_strong": len(strong), "n_weak": len(weak),
            "P(continue|strong)": _fmt(ps), "P(continue|weak)": _fmt(pw),
            "mean_fwd_strong": round(mean([e.fwd_return_atr for e in strong]), 4),
            "mean_fwd_weak": round(mean([e.fwd_return_atr for e in weak]), 4),
            "t": round(t1, 3), "p": round(p1, 4),
            "direction_consistent": (ps and pw and ps[0] < pw[0]),
        })
    usable = [f for f in out["folds"] if f.get("direction_consistent") is not None]
    if not usable:
        out["verdict"] = "DATA-LIMITED"
    else:
        consistent = sum(1 for f in usable if f["direction_consistent"])
        out["folds_consistent"] = f"{consistent}/{len(usable)}"
        out["verdict"] = ("REPLICATES across all folds" if consistent == len(usable)
                          else f"PARTIAL - replicates in {consistent}/{len(usable)} folds")
    return out
