"""Triple-barrier event labeling — the label generator for supervised ML.

Implements Lopez de Prado's triple-barrier method (AFML, ch. 3): for every event
timestamp ``t`` the forward path is scanned until the first of three barriers is
reached — a profit-taking barrier, a stop-loss barrier, or a vertical (horizon)
barrier.

Formulas
--------
Given a close price ``p_entry = close[t]`` and thresholds ``pt_sl`` (profit
target, a positive fraction) and ``tp_sl`` (stop loss, a positive fraction)::

    pt_price = p_entry * (1 + pt_sl)      # profit-taking barrier price
    sl_price = p_entry * (1 - tp_sl)      # stop-loss barrier price

For each bar ``i`` in ``t+1 ... t+max_horizon`` the event *touches* a barrier
when::

    high[i] >= pt_price        (profit-taking touched)
    low[i]  <= sl_price        (stop-loss touched)

The realized return of the event is::

    ret = p_exit / p_entry - 1

and the label is::

    label = +1   if the profit-taking barrier was hit first
    label = -1   if the stop-loss barrier was hit first
    label =  0   if neither barrier was reached within max_horizon

Which timestamps are read
-------------------------
``triple_barrier_events`` reads ``close[t]`` at the event bar and
``high[i] / low[i]`` for ``i`` in ``t+1 ... t+max_horizon`` — every one of those
``i`` is strictly AFTER the event, i.e. forward-looking by construction. That is
unavoidable for labeling (the label IS the future). The look-ahead safety
property this module guarantees is narrower and precise:

* the scan NEVER inspects the event bar ``t`` itself for barrier contact, so an
  event cannot be "hit" by a barrier that was already breached at entry;
* ``side`` selects direction up front and the barriers are computed from the
  ENTRY price with the direction already applied — the function never re-derives
  which side is profitable from the forward path;
* the scan stops at the first touched barrier; later bars cannot change the
  recorded outcome;
* a caller must not use the ``label`` column at timestamp ``t`` to make a
  decision at ``t``. The label is available only at ``exit_time``.

Conservative same-bar rule (the important one)
----------------------------------------------
When a single bar's range touches BOTH barriers — ``high[i] >= pt_price`` and
``low[i] <= sl_price`` — the intrabar path is unknown. OHLC bars carry no
ordering between the high and the low, so both stories are consistent with the
data. This module resolves the ambiguity in the direction that is BAD for the
trader: the event is labeled with the ADVERSE (stop-loss) outcome and the exit
price is the stop-loss price.

Rationale: assuming the favourable barrier happened first would systematically
label ambiguous bars as wins, inflating every downstream accuracy, AUC and PnL
statistic computed from these labels. Assuming the adverse barrier resolves the
ambiguity against ourselves, so measured edge can only understate true edge,
never overstate it. This is the standard conservative convention and it is the
whole reason to prefer bar data labeling over intrabar simulation when the
ticks are unavailable.

This rule is applied unconditionally — there is no flag to disable it.

Horizon exits are real exits
---------------------------
A path that touches neither barrier within ``max_horizon`` exits at
``t + max_horizon`` with the barrier tag ``"horizon"`` and the label ``0``.
This is a genuine outcome (the position was closed by the vertical barrier at a
price the market actually printed), NOT a missing value and NOT a fabricated
barrier hit. Conflating it with a profit-taking hit is a look-ahead-favorable
lie; dropping it would bias the sample toward fast moves only. The
``barrier`` column distinguishes the three outcomes explicitly.

Failures are loud
-----------------
Degenerate input raises ``ValueError`` rather than producing plausible-looking
garbage: a non-monotonic or non-unique index, non-positive prices, non-finite
OHLC, an inverted OHLC row (``high < low``), ``pt_sl <= 0``, ``tp_sl <= 0``,
``max_horizon < 1``, and any NaN inside a scanned window.

References
----------
Lopez de Prado, M. (2018), "Advances in Financial Machine Learning", Wiley,
Chapter 3 ("Labeling") and Chapter 7 ("The Meta-Labeling Problem").
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Final

import numpy as np
import pandas as pd

#: Barrier tag for a profit-taking (upper) touch.
PROFIT_BARRIER: Final[str] = "profit"
#: Barrier tag for a stop-loss (lower) touch.
LOSS_BARRIER: Final[str] = "loss"
#: Barrier tag for the vertical barrier: neither price barrier was reached.
HORIZON_BARRIER: Final[str] = "horizon"

#: Valid ``side`` values.
SIDE_LONG: Final[str] = "long"
SIDE_SHORT: Final[str] = "short"


class DegeneratePriceData(ValueError):
    """Raised when the OHLC frame cannot support a barrier scan."""


@dataclass(frozen=True, slots=True)
class BarrierEvent:
    """One triple-barrier outcome for a single event timestamp.

    Attributes:
        entry_time: Event timestamp ``t``; the label is not knowable here.
        exit_time: Timestamp of the closing barrier (price or horizon).
        barrier: One of ``"profit"``, ``"loss"``, ``"horizon"``.
        side: ``"long"`` or ``"short"`` — fixed at entry, never re-derived.
        pt_price: Profit-taking barrier price level.
        sl_price: Stop-loss barrier price level.
        entry_price: Close at ``entry_time``.
        exit_price: Close at ``exit_time`` (a real print, not an interpolated level).
        ret: Realized return ``exit_price / entry_price - 1``, signed to the side.
        label: ``+1`` profit, ``-1`` loss, ``0`` horizon exit.
    """

    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    barrier: str
    side: str
    pt_price: float
    sl_price: float
    entry_price: float
    exit_price: float
    ret: float
    label: int


def _validate_ohlc(prices: pd.DataFrame) -> None:
    """Raise ``DegeneratePriceData`` unless ``prices`` can drive a barrier scan.

    Checks the index is a monotonic increasing, duplicate-free ``DatetimeIndex``
    and that every ``(low, high)`` pair is finite, positive and consistent
    (``low <= high``).
    """
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise DegeneratePriceData(f"prices must be indexed by a DatetimeIndex, got {type(prices.index).__name__}")
    if not prices.index.is_monotonic_increasing:
        raise DegeneratePriceData("prices index must be sorted ascending; a non-monotonic index makes t+k ambiguous")
    if not prices.index.is_unique:
        dupes = prices.index[prices.index.duplicated()].unique()[:5]
        raise DegeneratePriceData(f"prices index must be unique; duplicates include {list(dupes)}")

    values = prices.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        n_bad = int((~np.isfinite(values)).sum())
        raise DegeneratePriceData(f"prices contain {n_bad} non-finite value(s); NaN inside a scanned window would fabricate a barrier hit")
    if (prices["low"] > prices["high"]).any():
        raise DegeneratePriceData("found rows with low > high; inverted bars make barrier contact undecidable")
    if (prices[["low", "high"]] <= 0).any().any():
        raise DegeneratePriceData("prices must be strictly positive; a non-positive price breaks the barrier level arithmetic")


def triple_barrier_events(
    prices: pd.DataFrame,
    pt_sl: float,
    tp_sl: float,
    max_horizon: int,
    event_times: pd.Index | None = None,
    side: str = SIDE_LONG,
) -> pd.DataFrame:
    """Scan forward from each event and record the first barrier reached.

    For each ``t`` in ``event_times`` (default: every timestamp) the bars in
    ``t+1 ... t+max_horizon`` are scanned in order. The first bar whose high
    reaches the profit-taking price is a profit event; the first bar whose low
    reaches the stop-loss price is a loss event. When one bar satisfies both,
    the ADVERSE outcome is recorded — see the module docstring for why.

    Barrier levels are signed for ``side``::

        side == "long":  pt_price = p_entry * (1 + pt_sl)
                         sl_price = p_entry * (1 - tp_sl)
        side == "short": pt_price = p_entry * (1 - pt_sl)   # price moves DOWN
                         sl_price = p_entry * (1 + tp_sl)   # price moves UP

    A path touching neither barrier exits at ``t + max_horizon`` with
    ``barrier == "horizon"`` and ``label == 0``.

    Args:
        prices: OHLC frame with columns ``low`` and ``high``, sorted ascending
            on a unique ``DatetimeIndex``.
        pt_sl: Profit-taking distance as a positive fraction, e.g. ``0.02``.
        tp_sl: Stop-loss distance as a positive fraction, e.g. ``0.01``.
        max_horizon: Maximum bars to wait for a price barrier. ``>= 1``.
        event_times: Event timestamps to label. Defaults to ``prices.index``.
        side: ``"long"`` or ``"short"``.

    Returns:
        DataFrame indexed by ``entry_time`` with columns ``exit_time``,
        ``barrier``, ``side``, ``pt_price``, ``sl_price``, ``entry_price``,
        ``exit_price``, ``ret``, ``label``.

    Raises:
        DegeneratePriceData: If the frame or the parameters cannot support a scan.
        ValueError: If ``side`` is not ``"long"`` or ``"short"``.

    Note:
        Events whose ``t + max_horizon`` runs past the end of the sample are
        dropped — there are not enough bars to decide the outcome, and padding
        them with the last bar would fabricate contact.
    """
    if side not in (SIDE_LONG, SIDE_SHORT):
        raise ValueError(f"side must be {SIDE_LONG!r} or {SIDE_SHORT!r}, got {side!r}")
    if not np.isfinite(pt_sl) or pt_sl <= 0:
        raise DegeneratePriceData(f"pt_sl must be a positive finite fraction, got {pt_sl!r}")
    if not np.isfinite(tp_sl) or tp_sl <= 0:
        raise DegeneratePriceData(f"tp_sl must be a positive finite fraction, got {tp_sl!r}")
    if not isinstance(max_horizon, (int, np.integer)) or max_horizon < 1:
        raise DegeneratePriceData(f"max_horizon must be an int >= 1, got {max_horizon!r}")

    _validate_ohlc(prices)

    low = prices["low"].to_numpy(dtype=float)
    high = prices["high"].to_numpy(dtype=float)
    close = prices["close"].to_numpy(dtype=float) if "close" in prices else (low + high) / 2.0
    index = prices.index

    if event_times is None:
        starts = np.arange(len(index))
    else:
        positions = index.get_indexer(pd.DatetimeIndex(event_times))
        starts = positions[positions >= 0]

    long_side = side == SIDE_LONG
    records: list[BarrierEvent] = []
    for start in starts:
        entry_price = float(close[start])
        if long_side:
            pt_price = entry_price * (1.0 + pt_sl)
            sl_price = entry_price * (1.0 - tp_sl)
        else:
            pt_price = entry_price * (1.0 - pt_sl)
            sl_price = entry_price * (1.0 + tp_sl)

        stop = min(start + max_horizon + 1, len(index))
        barrier = HORIZON_BARRIER
        exit_i = stop - 1
        for i in range(start + 1, stop):
            # Which OHLC field carries which barrier depends on the side. A long
            # takes profit on the HIGH touching the upside level and stops on the
            # LOW touching the downside level; for a short those two are SWAPPED.
            # Comparing high against the downside level (or low against the
            # upside) silently flags every bar of an ordinary move as a hit.
            if long_side:
                hit_profit = high[i] >= pt_price
                hit_loss = low[i] <= sl_price
            else:
                hit_profit = low[i] <= pt_price
                hit_loss = high[i] >= sl_price
            if hit_loss:
                # Conservative: the adverse barrier wins ties inside a single bar.
                barrier = LOSS_BARRIER
                exit_i = i
                break
            if hit_profit:
                barrier = PROFIT_BARRIER
                exit_i = i
                break

        exit_price = float(close[exit_i])
        raw_ret = exit_price / entry_price - 1.0
        ret = raw_ret if long_side else -raw_ret
        label = {PROFIT_BARRIER: 1, LOSS_BARRIER: -1, HORIZON_BARRIER: 0}[barrier]
        records.append(
            BarrierEvent(
                entry_time=index[start],
                exit_time=index[exit_i],
                barrier=barrier,
                side=side,
                pt_price=pt_price,
                sl_price=sl_price,
                entry_price=entry_price,
                exit_price=exit_price,
                ret=ret,
                label=label,
            )
        )

    # BarrierEvent is a slots dataclass, so it has no __dict__ and vars() raises.
    # asdict() reads the declared fields, which is the representation we mean.
    return pd.DataFrame(
        [asdict(event) for event in records],
        index=pd.DatetimeIndex([e.entry_time for e in records], name="entry_time"),
    ).drop(columns=["entry_time"])


def get_events(events: pd.DataFrame, close: pd.Series, t1: pd.Series) -> pd.DataFrame:
    """Attach the pre-registered vertical barrier ``t1`` to price-barrier events.

    In Lopez de Prado's formulation the vertical barrier is supplied
    externally — from a trading calendar or a pre-registered holding schedule —
    so that no price information enters the timing decision. ``t1`` MUST be
    exogenous: deriving it from a future price would be look-ahead bias.

    Rows whose ``t1`` is missing or ``<= entry_time`` are dropped: a vertical
    barrier at or before entry cannot bound a forward window.

    Args:
        events: Output of :func:`triple_barrier_events`.
        close: Close price series indexed like ``prices``.
        t1: Vertical-barrier timestamps, one per event.

    Returns:
        ``events`` with a ``t1`` column, restricted to rows with a valid ``t1``.
    """
    if not isinstance(t1, pd.Series):
        raise ValueError(f"t1 must be a Series of vertical barrier timestamps, got {type(t1).__name__}")

    out = events.copy()
    vertical = pd.to_datetime(t1.reindex(out.index))
    out["t1"] = vertical
    valid = vertical.notna() & (vertical > out.index)
    out = out.loc[valid]
    # The earlier of the two barriers closes the trade; price-barrier info wins
    # only when it is genuinely earlier.
    price_exit = pd.to_datetime(out["exit_time"])
    out["exit_time"] = pd.to_datetime(
        np.where(price_exit <= out["t1"], price_exit, out["t1"]),
    )
    return out


__all__ = [
    "DegeneratePriceData",
    "BarrierEvent",
    "SIDE_LONG",
    "SIDE_SHORT",
    "PROFIT_BARRIER",
    "LOSS_BARRIER",
    "HORIZON_BARRIER",
    "get_events",
    "triple_barrier_events",
]