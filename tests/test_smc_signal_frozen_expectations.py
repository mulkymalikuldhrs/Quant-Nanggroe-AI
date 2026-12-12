"""Frozen signal expectations for the vectorized SMC strategies.

These literals were captured from the pre-vectorization implementation on
``data/cached_ohlcv/BTC-USD_1h.tradeable.csv`` (sha256
``9a2191f4b46655553560580fe33bb5b0defe39b66efd373e430dfff5a611bdbe``).
They are deliberately not recomputed from the current code: a change in event
attribution, first/second-write order, or NaN handling must fail here.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.dhaher_system import DhaherSystem
from quant_nanggroe.engine.strategies.tradebobby_smc_scanner import (
    TradeBobbySMCStrategy,
)

CSV = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "cached_ohlcv"
    / "BTC-USD_1h.tradeable.csv"
)
EXPECTED_SHA256 = "9a2191f4b46655553560580fe33bb5b0defe39b66efd373e430dfff5a611bdbe"


@pytest.fixture(scope="module")
def frame() -> pd.DataFrame:
    import hashlib

    assert hashlib.sha256(CSV.read_bytes()).hexdigest() == EXPECTED_SHA256
    return pd.read_csv(CSV, parse_dates=["date"], index_col="date")


@pytest.fixture(scope="module")
def dhaher(frame: pd.DataFrame) -> pd.DataFrame:
    return DhaherSystem().generate_signals(frame)


@pytest.fixture(scope="module")
def tradebobby(frame: pd.DataFrame) -> pd.DataFrame:
    return TradeBobbySMCStrategy().generate_signals(frame)


@pytest.mark.parametrize(
    ("timestamp", "ob", "fvg", "bos", "lg"),
    [
        ("2024-11-26 16:00:00+00:00", 1, 0, 0, 0),
        ("2024-11-26 08:00:00+00:00", 0, -1, 0, 0),
        ("2024-11-26 20:00:00+00:00", 0, 0, -1, 0),
        ("2024-11-26 21:00:00+00:00", 0, 0, 0, 1),
    ],
)
def test_dhaher_event_attribution(
    dhaher: pd.DataFrame, timestamp: str, ob: int, fvg: int, bos: int, lg: int
) -> None:
    row = dhaher.loc[pd.Timestamp(timestamp)]
    assert (row["ob"], row["fvg"], row["bos"], row["lg"]) == (ob, fvg, bos, lg)


@pytest.mark.parametrize(
    ("timestamp", "column", "value"),
    [
        ("2024-12-01 21:00:00+00:00", "ob_signal", 1),
        ("2024-12-01 21:00:00+00:00", "ob_strength", 1.357389174871308),
        ("2024-12-01 21:00:00+00:00", "confluence_bull", 2),
        ("2024-11-26 08:00:00+00:00", "fvg_signal", -1),
        ("2024-11-26 08:00:00+00:00", "fvg_size_pct", 0.7625362633069045),
        ("2024-11-26 06:00:00+00:00", "bos_signal", 1),
        ("2024-11-26 21:00:00+00:00", "liq_sweep", 1),
        ("2024-11-28 03:00:00+00:00", "confluence_signal", -1),
        ("2024-11-28 03:00:00+00:00", "entry", -1),
        ("2024-12-05 15:00:00+00:00", "ob_signal", -1),
        ("2024-12-05 15:00:00+00:00", "entry", -1),
    ],
)
def test_tradebobby_frozen_values(
    tradebobby: pd.DataFrame, timestamp: str, column: str, value: float
) -> None:
    assert tradebobby.loc[pd.Timestamp(timestamp), column] == pytest.approx(value)


@pytest.mark.parametrize(
    ("timestamp", "column", "value"),
    [
        ("2024-11-26 08:00:00+00:00", "fvg_top", 94530.5390625),
        ("2024-11-26 08:00:00+00:00", "fvg_bottom", 93821.2421875),
        ("2024-12-01 21:00:00+00:00", "ob_top", 97230.7109375),
        ("2024-12-01 21:00:00+00:00", "ob_bottom", 96892.0625),
        ("2024-11-28 03:00:00+00:00", "zone_pct", 73.41893055477813),
    ],
)
def test_tradebobby_frozen_levels(
    tradebobby: pd.DataFrame, timestamp: str, column: str, value: float
) -> None:
    assert tradebobby.loc[pd.Timestamp(timestamp), column] == pytest.approx(value)


def test_tradebobby_has_no_choch_event_on_this_file(tradebobby: pd.DataFrame) -> None:
    assert not (tradebobby["choch_signal"].fillna(0) != 0).any()
    assert math.isnan(tradebobby.loc[pd.Timestamp("2024-12-01 20:00:00+00:00"), "ob_top"])
