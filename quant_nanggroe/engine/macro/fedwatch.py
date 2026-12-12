"""CME FedWatch — Fed Funds futures probability tree (CME methodology).

Implements the binary probability-tree calculation from:
  CME Group, "Understanding the CME Group FedWatch Tool Methodology"
  (Arthur Lobao, 23 Jan 2025).

Inputs: 30-Day Fed Funds (ZQ) futures prices + FOMC decision dates.
Output: per-meeting unconditional probabilities + cumulative tree.

Fail-closed: insufficient/invalid prices -> None. No fabricated data.
Calculator is pure math (no I/O). Provider fetch is best-effort + cache.
"""

from __future__ import annotations

import json
import logging
import math
import time
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

BPS = 0.25  # FOMC moves in 25bp increments

# Fed funds futures month codes (CBOT ZQ)
MONTH_CODE: Dict[int, str] = {
    1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M",
    7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z",
}

# 2026 FOMC decision dates (day 2 of meeting) — federalreserve.gov, verified 2026-09-23
FOMC_2026: List[date] = [
    date(2026, 1, 28), date(2026, 3, 18), date(2026, 4, 29), date(2026, 6, 17),
    date(2026, 7, 29), date(2026, 9, 16), date(2026, 10, 28), date(2026, 12, 9),
]

# 2027 tentative (federalreserve.gov announcement 2024-08-09): Jan 26-27
FOMC_2027: List[date] = [date(2027, 1, 27)]

DEFAULT_MEETINGS: List[date] = sorted(FOMC_2026 + FOMC_2027)

PRICE_CACHE = Path("data/fedwatch_prices.json")

# sanity bounds: ZQ quote = 100 - rate%; rate 0-10% -> price 90-100
PRICE_MIN, PRICE_MAX = 90.0, 100.5

_SNAPSHOT_CACHE: Optional["FedWatchSnapshot"] = None
_SNAPSHOT_TS: float = 0.0
SNAPSHOT_TTL = 3600.0


def month_key(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def parse_month(key: str) -> Optional[Tuple[int, int]]:
    try:
        y_s, m_s = key.split("-")
        y, m = int(y_s), int(m_s)
        if not (1 <= m <= 12 and 2000 <= y <= 2100):
            return None
        return y, m
    except (ValueError, AttributeError):
        return None


def _add_months(ym: Tuple[int, int], delta: int) -> Tuple[int, int]:
    total = ym[0] * 12 + (ym[1] - 1) + delta
    return total // 12, total % 12 + 1


def _validate_prices(raw: Dict[str, float]) -> Dict[Tuple[int, int], float]:
    """Parse + bound-check prices. Drop anything invalid (fail-closed)."""
    out: Dict[Tuple[int, int], float] = {}
    for key, val in raw.items():
        ym = parse_month(str(key))
        if ym is None:
            continue
        try:
            px = float(val)
        except (TypeError, ValueError):
            continue
        if not (PRICE_MIN < px <= PRICE_MAX):
            logger.debug("fedwatch: price out of bounds %s=%s", key, px)
            continue
        out[ym] = px
    return out


def probs_from_delta(delta: float) -> Dict[int, float]:
    """Convert expected EFFR change (decimal rate) to 25bp-step probabilities.

    CME: n = floor(|delta|/0.25), frac = remainder;
    prob(n-step) = 1 - frac, prob((n+1)-step) = frac.
    delta in [0, 0.25) -> {0: 1-frac, +25: frac} (no-hike vs 25bp).
    """
    eq = delta / BPS
    if eq >= 0:
        n = math.floor(eq + 1e-12)
        frac = eq - n
        out: Dict[int, float] = {}
        if 1.0 - frac > 1e-12:
            out[int(n * 25)] = 1.0 - frac
        if frac > 1e-12:
            out[int((n + 1) * 25)] = frac
        return out or {0: 1.0}
    eqc = -eq
    n = math.floor(eqc + 1e-12)
    frac = eqc - n
    out = {}
    if 1.0 - frac > 1e-12:
        out[int(-n * 25)] = 1.0 - frac
    if frac > 1e-12:
        out[int(-(n + 1) * 25)] = frac
    return out or {0: 1.0}


@dataclass
class MeetingOutcome:
    meeting: date
    effr_start: float
    effr_end: float
    expected_bp: float
    probs: Dict[int, float]
    cumulative: Dict[int, float] = field(default_factory=dict)

    @property
    def modal_bp(self) -> int:
        return max(self.probs, key=lambda k: self.probs[k])

    @property
    def modal_prob(self) -> float:
        return self.probs[self.modal_bp]

    def to_dict(self) -> dict:
        return {
            "meeting": self.meeting.isoformat(),
            "effr_start": round(self.effr_start, 4),
            "effr_end": round(self.effr_end, 4),
            "expected_bp": round(self.expected_bp, 2),
            "probs": {str(k): round(v, 6) for k, v in sorted(self.probs.items())},
            "cumulative": {str(k): round(v, 6) for k, v in sorted(self.cumulative.items())},
            "modal_bp": self.modal_bp,
            "modal_prob": round(self.modal_prob, 6),
        }


@dataclass
class FedWatchSnapshot:
    generated_at: str
    anchor_month: str
    meetings: List[MeetingOutcome]
    prices_used: Dict[str, float]
    source: str = "cme_fedwatch_methodology"

    @property
    def next_meeting(self) -> Optional[MeetingOutcome]:
        today = date.today()
        future = [m for m in self.meetings if m.meeting >= today]
        if future:
            return future[0]
        return self.meetings[-1] if self.meetings else None

    def to_dict(self) -> dict:
        nm = self.next_meeting
        return {
            "generated_at": self.generated_at,
            "anchor_month": self.anchor_month,
            "source": self.source,
            "prices_used": self.prices_used,
            "meetings": [m.to_dict() for m in self.meetings],
            "next_meeting": nm.to_dict() if nm else None,
        }


class FedWatchCalculator:
    """Pure CME FedWatch probability-tree calculator (no I/O).

    Algorithm (CME article):
      1. EFFR(Avg)T = 100 - ZQ priceT.
      2. Anchor = non-FOMC month: start = end = avg.
      3. Walk backward: FOMC month T gets end[T] = start[T+1],
         start[T] = (avg[T]*D - M*end[T]) / N,
         N = decision day-of-month, M = D - N.
      4. Walk forward: FOMC month T gets start[T] = end[T-1],
         end[T] = (avg[T]*D - N*start[T]) / M.
      5. delta = end - start -> 25bp-step probs via floor/frac.
      6. Cumulative tree = product of successive meeting probs.
    """

    def __init__(self, meetings: Optional[List[date]] = None):
        self.meetings = sorted(meetings or DEFAULT_MEETINGS)

    def calculate(
        self,
        futures_prices: Dict[str, float],
        as_of: Optional[date] = None,
    ) -> Optional[FedWatchSnapshot]:
        as_of = as_of or date.today()
        prices = _validate_prices(futures_prices)
        if not prices:
            logger.warning("fedwatch: no valid prices after validation")
            return None

        fomc_map = {(d.year, d.month): d for d in self.meetings}
        months = sorted(prices.keys())

        # anchor: nearest non-FOMC month at/after as_of, else any non-FOMC in span
        anchor: Optional[Tuple[int, int]] = None
        as_ym = (as_of.year, as_of.month)
        for ym in months:
            if ym not in fomc_map and ym >= as_ym:
                anchor = ym
                break
        if anchor is None:
            for ym in months:
                if ym not in fomc_map:
                    anchor = ym
                    break
        if anchor is None:
            logger.warning("fedwatch: no non-FOMC anchor month in price span")
            return None

        avg: Dict[Tuple[int, int], float] = {ym: 100.0 - px for ym, px in prices.items()}
        start: Dict[Tuple[int, int], float] = {}
        end: Dict[Tuple[int, int], float] = {}

        start[anchor] = end[anchor] = avg[anchor]

        # walk backward from anchor-1
        nxt = anchor
        prv = _add_months(anchor, -1)
        while prv in prices or prv in fomc_map:
            if prv in fomc_map:
                if prv not in avg:
                    break  # FOMC month without price — cannot solve
                dec = fomc_map[prv]
                d_in_month = monthrange(prv[0], prv[1])[1]
                if dec.month != prv[1] or len([d for d in self.meetings if (d.year, d.month) == prv]) > 1:
                    logger.warning("fedwatch: multi/meeting-month mismatch %s — skipped", prv)
                    break
                n_days = dec.day
                m_days = d_in_month - n_days
                if n_days <= 0 or m_days <= 0:
                    break
                end[prv] = start[nxt]
                start[prv] = (avg[prv] * d_in_month - m_days * end[prv]) / n_days
            else:
                start[prv] = end[prv] = avg[prv]
            nxt = prv
            prv = _add_months(prv, -1)

        # walk forward from anchor+1
        prv = anchor
        nxt = _add_months(anchor, 1)
        while nxt in prices or nxt in fomc_map:
            if nxt in fomc_map:
                if nxt not in avg:
                    break
                dec = fomc_map[nxt]
                d_in_month = monthrange(nxt[0], nxt[1])[1]
                if dec.month != nxt[1] or len([d for d in self.meetings if (d.year, d.month) == nxt]) > 1:
                    logger.warning("fedwatch: multi/meeting-month mismatch %s — skipped", nxt)
                    break
                n_days = dec.day
                m_days = d_in_month - n_days
                if n_days <= 0 or m_days <= 0:
                    break
                start[nxt] = end[prv]
                end[nxt] = (avg[nxt] * d_in_month - n_days * start[nxt]) / m_days
            else:
                start[nxt] = end[nxt] = avg[nxt]
            prv = nxt
            nxt = _add_months(nxt, 1)

        # build meeting outcomes for FOMC months we solved (chronological)
        solved: List[MeetingOutcome] = []
        for dec in self.meetings:
            ym = (dec.year, dec.month)
            if ym in start and ym in end:
                delta = end[ym] - start[ym]
                solved.append(
                    MeetingOutcome(
                        meeting=dec,
                        effr_start=start[ym],
                        effr_end=end[ym],
                        expected_bp=delta * 100.0,
                        probs=probs_from_delta(delta),
                    )
                )
        if not solved:
            logger.warning("fedwatch: no FOMC meetings solved from price span")
            return None

        # cumulative tree (chronological product)
        cum: Dict[int, float] = {0: 1.0}
        for mo in solved:
            new_cum: Dict[int, float] = {}
            for prev_bp, prev_p in cum.items():
                for bp, p in mo.probs.items():
                    key = prev_bp + bp
                    new_cum[key] = new_cum.get(key, 0.0) + prev_p * p
            mo.cumulative = new_cum
            cum = new_cum

        return FedWatchSnapshot(
            generated_at=datetime.now(timezone.utc).isoformat(),
            anchor_month=month_key(*anchor),
            meetings=solved,
            prices_used={month_key(y, m): prices[(y, m)] for (y, m) in months},
        )


def _needed_months(as_of: date, n_meetings: int = 4) -> List[Tuple[int, int]]:
    """Months to fetch: from as_of-1 (anchor before) through last future meeting+1."""
    future = [d for d in DEFAULT_MEETINGS if d >= as_of][:n_meetings]
    if not future:
        future = DEFAULT_MEETINGS[-2:]
    lo = _add_months((as_of.year, as_of.month), -1)
    hi = _add_months((future[-1].year, future[-1].month), 1)
    out: List[Tuple[int, int]] = []
    cur = lo
    while cur <= hi:
        out.append(cur)
        cur = _add_months(cur, 1)
    return out


class FedWatchProvider:
    """Best-effort ZQ futures price fetcher. Fail-closed: bad entries dropped.

    Sources (merged, later overrides earlier per-month):
      1. data/fedwatch_prices.json cache (manual/cron updated)
      2. yfinance per-month tickers ZQ{code}{yy}.CBT / ZQ{code}{yy}=F
    """

    def __init__(self, cache_path: Optional[Path] = None):
        self.cache_path = cache_path or PRICE_CACHE

    def get_prices(self, months: List[Tuple[int, int]]) -> Dict[str, float]:
        prices: Dict[str, float] = {}

        # 1. cache file
        try:
            if self.cache_path.is_file():
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
                for key, val in (raw or {}).items():
                    ym = parse_month(key)
                    if ym is None:
                        continue
                    if ym in months:
                        try:
                            px = float(val)
                        except (TypeError, ValueError):
                            continue
                        if PRICE_MIN < px <= PRICE_MAX:
                            prices[ym] = px
        except Exception as exc:
            logger.debug("fedwatch cache read failed: %s", exc)

        # 2. yfinance live per missing month
        missing = [ym for ym in months if ym not in prices]
        if missing:
            try:
                import yfinance as yf

                for ym in missing:
                    code = MONTH_CODE.get(ym[1])
                    if not code:
                        continue
                    yy = ym[0] % 100
                    for sym in (f"ZQ{code}{yy}.CBT", f"ZQ{code}{yy}=F"):
                        try:
                            t = yf.Ticker(sym)
                            h = t.history(period="5d")
                            if h is not None and not h.empty:
                                px = float(h["Close"].iloc[-1])
                                if PRICE_MIN < px <= PRICE_MAX:
                                    prices[ym] = px
                                    break
                        except Exception:
                            continue
            except Exception as exc:
                logger.debug("fedwatch yfinance fetch failed: %s", exc)

        return prices


def get_snapshot(force: bool = False) -> Optional[FedWatchSnapshot]:
    """Cached snapshot: fetch prices -> calculate. None = fail-closed."""
    global _SNAPSHOT_CACHE, _SNAPSHOT_TS
    now = time.monotonic()
    if not force and _SNAPSHOT_CACHE is not None and (now - _SNAPSHOT_TS) < SNAPSHOT_TTL:
        return _SNAPSHOT_CACHE

    as_of = date.today()
    months = _needed_months(as_of)
    provider = FedWatchProvider()
    prices = provider.get_prices(months)
    if not prices:
        logger.warning("fedwatch: no prices from any source (fail-closed)")
        return None

    calc = FedWatchCalculator()
    snap = calc.calculate({month_key(y, m): px for (y, m), px in prices.items()}, as_of=as_of)
    if snap is None:
        return None
    _SNAPSHOT_CACHE = snap
    _SNAPSHOT_TS = now
    return snap


def get_fedwatch_summary(symbol: str = "") -> Optional[dict]:
    """MacroAnalyst evidence line. None = skip (fail-closed, zero behavior change)."""
    try:
        snap = get_snapshot()
    except Exception as exc:
        logger.debug("fedwatch summary failed: %s", exc)
        return None
    if snap is None:
        return None
    nm = snap.next_meeting
    if nm is None:
        return None
    evidence = (
        f"FedWatch: FOMC {nm.meeting.isoformat()} modal {nm.modal_bp:+d}bp "
        f"@ {nm.modal_prob:.0%} (exp {nm.expected_bp:+.0f}bp)"
    )
    return {
        "evidence": evidence,
        "score": 0.05 if nm.modal_prob >= 0.60 else 0.0,
        "next_meeting": nm.to_dict(),
        "snapshot": snap.to_dict(),
    }


def get_fomc_events() -> list[dict]:
    """FOMC decision schedule (past + future). Source: federalreserve.gov."""
    today = date.today()
    events = []
    for d in sorted(DEFAULT_MEETINGS):
        events.append({
            "date": d.isoformat(),
            "month_key": month_key(d.year, d.month),
            "is_future": d >= today,
            "days_until": (d - today).days if d >= today else None,
        })
    return events


def _asset_class(symbol: str) -> str:
    s = symbol.upper()
    if any(x in s for x in ("XAU", "GOLD", "GC")):
        return "gold"
    if any(x in s for x in ("BTC", "ETH", "CRYPTO", "USDT")):
        return "crypto"
    if any(x in s for x in ("SPX", "NDX", "US30", "ES", "NQ", "INDEX")):
        return "equity_index"
    if any(x in s for x in ("JPY", "CHF", "USDJPY", "USDCHF")):
        return "fx_safe_haven"
    if any(x in s for x in ("EUR", "GBP", "AUD", "NZD", "CAD", "USD")):
        return "fx_major"
    return "other"


def get_symbol_impact(symbol: str = "") -> Optional[dict]:
    """Symbol-specific FedWatch interpretation. Fail-closed → None.

    FedWatch probs are global (rate path). Impact varies by asset class:
      - fx_major: rate differential vs USD
      - gold: real-rate inverse (higher nominal → gold bearish if real follows)
      - crypto: liquidity/dollar inverse
      - equity_index: discount-rate pressure
      - fx_safe_haven: traditional safe-haven flow on risk-off
    """
    try:
        snap = get_snapshot()
    except Exception as exc:
        logger.debug("symbol impact failed: %s", exc)
        return None
    if snap is None:
        return None
    nm = snap.next_meeting
    if nm is None:
        return None
    cls = _asset_class(symbol) if symbol else "all"
    modal = nm.modal_bp
    prob = nm.modal_prob
    # Directional bias: positive rates → USD up, gold down, crypto down, equities down (all else equal)
    if modal > 0:  # hike
        bias_map = {"fx_major": "USD_bullish", "gold": "bearish", "crypto": "bearish",
                    "equity_index": "bearish", "fx_safe_haven": "USD_bullish", "all": "USD_bullish", "other": "neutral"}
        strength = "strong" if prob >= 0.70 else ("moderate" if prob >= 0.55 else "weak")
    elif modal < 0:  # cut
        bias_map = {"fx_major": "USD_bearish", "gold": "bullish", "crypto": "bullish",
                    "equity_index": "bullish", "fx_safe_haven": "risk_on", "all": "USD_bearish", "other": "neutral"}
        strength = "strong" if prob >= 0.70 else ("moderate" if prob >= 0.55 else "weak")
    else:  # hold
        bias_map = {k: "neutral" for k in ("fx_major", "gold", "crypto", "equity_index", "fx_safe_haven", "all", "other")}
        strength = "hold"
    return {
        "symbol": symbol or "ALL",
        "asset_class": cls,
        "bias": bias_map.get(cls, "neutral"),
        "strength": strength,
        "modal_bp": modal,
        "modal_prob": round(prob, 4),
        "expected_bp": round(nm.expected_bp, 2),
        "next_meeting": nm.meeting.isoformat(),
        "evidence": (
            f"FOMC {nm.meeting.isoformat()}: modal {modal:+d}bp @ {prob:.0%} → "
            f"{cls} bias {bias_map.get(cls, 'neutral')} ({strength})"
        ),
    }


__all__ = [
    "BPS",
    "DEFAULT_MEETINGS",
    "FOMC_2026",
    "FOMC_2027",
    "FedWatchCalculator",
    "FedWatchProvider",
    "FedWatchSnapshot",
    "MeetingOutcome",
    "get_fedwatch_summary",
    "get_fomc_events",
    "get_snapshot",
    "get_symbol_impact",
    "month_key",
    "parse_month",
    "probs_from_delta",
]
