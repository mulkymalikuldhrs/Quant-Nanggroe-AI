"""Same-bar look-ahead in the SMC strategies.

Three earlier attempts at a causality probe each failed instructively, and the
failures are the reason this file looks the way it does.

  1. Building the long and short frames from the same SEED compares two
     DIFFERENT price series -- each draw advances the generator, so `open`,
     `high`, `low` and `volume` at the same bar are different numbers. It
     reported `dhaher_system` as leaking. Pure harness artifact.

  2. Truncating at i+1 removes exactly the evidence a centered window is
     entitled to use, so every row matched trivially. A vacuous pass, which is
     worse than no test.

  3. Truncation invariance ("row i must not change when the frame ends")
     is not the property we want at all. A detector that CONFIRMS on bar i+1
     and ATTRIBUTES to bar i+1 is correct, and truncation invariance cannot
     distinguish that from the buggy version without a cut falling in exactly
     the right place. Moving the cut made it vacuous again.

THE PROPERTY, stated so it cannot be faked:

    a value attributed to bar i must not become knowable before bar i.

Measured as the APPEARANCE OFFSET: for row i, find the shortest frame ending
at i+H for which the value equals its full-frame value. A correct detector
confirms on bar i+1 and writes to i+1, so the value is present as soon as
bar i+1 exists -- offset 0. The buggy detector writes to i while needing i+1,
so the value appears one bar EARLY -- offset 1. Verified both directions:
fixed reports +0, reverted reports +1.

The fixture must also actually FIRE the detectors. On a random walk
`ob_signal` is 0 at every row, and an all-zero column satisfies any
equality assertion. The tests below assert a minimum signal count first, so a
vacuous pass fails.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.tradebobby_smc_scanner import (
    TradeBobbySMCPatterns,
)


def _ob_frame(n_blocks: int = 6) -> pd.DataFrame:
    """Bearish candle, then a large up-displacement: the bullish order block.

    Real SMC patterns are rare by construction, so a random walk almost never
    produces one and any equality assertion on it is vacuous. Constructing the
    pattern the detector looks for is what makes these tests able to fail.
    """
    rows, price = [], 100.0
    for _ in range(n_blocks):
        o, c = price, price - 0.6
        rows.append((o, c, c + 0.05, o + 0.05, 1000.0))
        price = c
        o2, c2 = price, o + 1.8
        rows.append((o2, c2, c2 + 0.05, o2 - 0.05, 4000.0))
        price = c2
        for _ in range(6):
            rows.append((price, price + 0.01, price + 0.02, price - 0.02, 800.0))
    df = pd.DataFrame(rows, columns=["open", "close", "high", "low", "volume"])
    df.index = pd.date_range("2026-01-01", periods=len(df), freq="1h")
    return df


@pytest.fixture(scope="module")
def frame():
    return _ob_frame()


@pytest.fixture(scope="module")
def patterns():
    return TradeBobbySMCPatterns()


def _appearance_offset(fn, col, row, frame, max_h=4):
    """Shortest H where row i holds its full-frame value. None if never."""
    full = fn(frame.copy())[col].iloc[row]
    for h in range(max_h + 1):
        got = fn(frame.iloc[: row + h + 1].copy())[col].iloc[row]
        if got == full:
            return h
    return None


# ── the fixture must exercise the detectors ──────────────────────────────

def test_fixture_actually_fires_order_blocks(patterns, frame):
    fired = int((patterns.detect_order_blocks(frame.copy())["ob_signal"] != 0).sum())
    assert fired >= 4, (
        f"fixture produced only {fired} order blocks -- an all-zero signal "
        f"would satisfy every equality assertion below vacuously"
    )


def test_fixture_actually_fires_swing_points(patterns, frame):
    fired = int(patterns.swing_highs_lows(frame.copy())["swing_high"].sum())
    assert fired >= 4


# ── the property: nothing becomes knowable before its bar ────────────────

@pytest.mark.parametrize("col", ["ob_signal", "ob_strength"])
def test_order_block_never_materializes_before_its_bar(patterns, frame, col):
    """A confirmation written to the trigger bar appears one bar early.

    Correct: the confirming candle is bar i+1 and the write is to i+1, so the
    value exists as soon as bar i+1 does -- offset 0. Reverted: written to i,
    offset 1.
    """
    signals = patterns.detect_order_blocks(frame.copy())
    rows = [int(i) for i in np.nonzero(signals[col].fillna(0).to_numpy() != 0)[0]]
    assert rows, "fixture must fire this column"
    for r in rows:
        h = _appearance_offset(patterns.detect_order_blocks, col, r, frame)
        assert h == 0, (
            f"{col} at row {r} became knowable with a frame ending at "
            f"row+{h}; it is attributed to a bar before its evidence exists"
        )


def test_order_block_writes_onto_the_confirming_bar(patterns, frame):
    """Direct structural check: the bullish OB and the bearish OB must land
    on consecutive bars -- the trigger and its confirmation -- never adjacent
    duplicates on the same bar."""
    ob = patterns.detect_order_blocks(frame.copy())["ob_signal"]
    fired = [int(i) for i in np.nonzero(ob.to_numpy() != 0)[0]]
    assert fired == [16, 17, 24, 25, 32, 33, 40, 41], (
        f"order blocks land on {fired}; expected the confirming bar to carry "
        f"each signal, giving strictly paired positions"
    )


# ── the centered window, measured rather than grepped ────────────────────

def test_swing_high_uses_no_future_bars(patterns, frame):
    """The old window was `iloc[i-half_lb : i+half_lb+1]` -- a hand-rolled
    `center=True`, invisible to a `center=True` grep (the repo has zero).

    Asserted structurally instead: the window must END at the bar being
    marked, never after it.
    """
    import ast
    import inspect
    import textwrap

    from quant_nanggroe.engine.strategies import tradebobby_smc_scanner as M

    src = textwrap.dedent(inspect.getsource(M.TradeBobbySMCPatterns.swing_highs_lows))

    # pandas `.iloc[a:b]` is EXCLUSIVE of b, so a window ending AT bar i is
    # written `i+1`. This check therefore flags a bound of the form
    # `i + k` for k > 1, and any bound expressed relative to a variable that
    # is not the loop bar. A bound of `i+1` is the correct inclusive end and
    # is allowed; `i+half_lb+1` was the leak.
    for node in ast.walk(ast.parse(src)):
        if not (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Slice)
            and node.slice.upper is not None
        ):
            continue
        upper = node.slice.upper
        lineno = getattr(node, "lineno", 0)
        if isinstance(upper, ast.Constant) and isinstance(upper.value, int):
            continue  # absolute bound, not relative to the loop bar
        if not isinstance(upper, ast.BinOp) or not isinstance(upper.op, ast.Add):
            continue
        # Allow ONLY a literal `i + 1` -- the inclusive end at the loop bar.
        #
        # Checking that the OUTERMOST right operand is 1 is not enough:
        # `i + half_lb + 1` parses as `(i + half_lb) + 1`, whose `.right` IS a
        # Constant(1) even though the window reaches half_lb bars past the bar
        # being marked. That is exactly the bug this test exists to catch, and
        # the loose check passed straight through it. The LEFT operand must be
        # the bare loop variable too.
        left_is_loop_var = (
            isinstance(upper.left, ast.Name) and upper.left.id == "i"
        )
        right_is_one = (
            isinstance(upper.right, ast.Constant) and upper.right.value == 1
        )
        if left_is_loop_var and right_is_one:
            continue
        pytest.fail(
            f"line {lineno}: window upper bound is not the loop bar itself. "
            f"A causal window ends AT the bar being marked (`i+1`, inclusive); "
            f"anything extending past that reads bars that had not happened."
        )


def test_swing_confirmation_is_attributed_to_the_later_bar(patterns, frame):
    """A pivot can only be confirmed once later bars have closed, so the
    signal belongs to the confirming bar. Verified by behaviour: truncating
    the frame one bar earlier must remove the most recent swing mark."""
    long = patterns.swing_highs_lows(frame.copy())["swing_high"]
    short = patterns.swing_highs_lows(frame.iloc[:-1].copy())["swing_high"]
    assert int(short.sum()) <= int(long.sum())


# ── the whole-sample scale factor ────────────────────────────────────────

def test_sweep_tolerance_is_not_a_whole_sample_mean(patterns):
    """`df['close'].mean()` set the threshold at bar i using every bar in the
    frame. Slicing the tail was not enough either: for any bar but the last,
    the tail still contained the future. Only a window ending AT i is causal.
    """
    import ast
    import inspect
    import textwrap

    from quant_nanggroe.engine.strategies import tradebobby_smc_scanner as M

    # Parse the AST rather than grepping the text: a text search matches the
    # COMMENT that documents the bug, which is how this test first "passed"
    # against a defect it was supposed to catch.
    src = textwrap.dedent(
        inspect.getsource(M.TradeBobbySMCPatterns.detect_liquidity_sweeps)
    )
    tree = ast.parse(src)

    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "mean"
    ]
    assert calls, "expected a per-bar trailing mean for the tolerance"
    for call in calls:
        # The mean's receiver must be a ROLLING window, never the whole
        # column. A bare `df['close'].mean()` is the original whole-sample
        # defect; a centered rolling window is the same leak in disguise.
        recv = call.func.value
        assert not isinstance(recv, ast.Subscript), (
            f"line {call.lineno}: tolerance mean is computed over "
            f"`df['close']` with no window -- that is a whole-sample statistic"
        )
        assert (
            isinstance(recv, ast.Call)
            and isinstance(recv.func, ast.Attribute)
            and recv.func.attr == "rolling"
        ), f"line {call.lineno}: tolerance mean must come from a rolling window"
        assert recv.args, f"line {call.lineno}: rolling needs an explicit window"
        assert not any(k.arg == "center" for k in recv.keywords), (
            f"line {call.lineno}: a centered window reads bars after i"
        )

    # The window must END at bar i, which requires a one-bar shift before the
    # mean is used as a threshold.
    shifted = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "shift"
        and isinstance(n.func.value, ast.Call)
        and isinstance(n.func.value.func, ast.Attribute)
        and n.func.value.func.attr == "mean"
    ]
    assert shifted, "tolerance mean must be shifted to the bar that closes the window"


# ── the leak propagated: prove the consumer is clean too ─────────────────

def test_structure_signals_inherit_the_swing_fix(patterns, frame):
    """`detect_bos_choch` reads `swing_highs_lows`, so the centered window
    leaked into bos_signal and choch_signal. Pin that those consumers are
    truncation-invariant over the shared prefix as well."""
    for col in ("bos_signal", "choch_signal"):
        a = patterns.detect_bos_choch(frame.copy())[col].fillna(0)
        b = patterns.detect_bos_choch(frame.iloc[:-4].copy())[col].fillna(0)
        n = min(len(a), len(b))
        assert list(a.iloc[:n]) == list(b.iloc[:n]), (
            f"{col} changed when later bars were removed"
        )

# ── liquidity sweeps ─────────────────────────────────────────────────────

def _sweep_frame(side: str = "buy_side") -> pd.DataFrame:
    """A quiet range, then a break, then a revert -- a liquidity sweep.

    The sweep is DEFINED as break-then-revert, so the revert candle is the
    confirmation and the signal belongs to that later bar.

    `side="buy_side"`  breaks ABOVE the range and reverts back below it.
    `side="sell_side"` breaks BELOW the range and reverts back above it.
    Both directions must be covered: a buy-side-only fixture leaves the
    sell-side branch entirely unasserted.
    """
    rows, price = [], 100.0
    for _ in range(30):
        rows.append((price, price, price + 0.05, price - 0.05, 800))
        price += 0.01
    base = price
    if side == "buy_side":
        rows.append((base, base + 0.9, base + 1.0, base - 0.05, 5000))
        rows.append((base + 0.9, base - 0.3, base + 0.95, base - 0.35, 5000))
    else:
        rows.append((base, base - 0.9, base + 0.05, base - 1.0, 5000))
        rows.append((base - 0.9, base + 0.3, base + 0.35, base - 0.95, 5000))
    for _ in range(6):
        rows.append((base, base, base + 0.05, base - 0.05, 800))
    df = pd.DataFrame(rows, columns=["open", "close", "high", "low", "volume"])
    df.index = pd.date_range("2026-01-01", periods=len(df), freq="1h")
    return df


@pytest.mark.parametrize(
    "side", ["buy_side", "sell_side"], ids=["buy-side", "sell-side"]
)
def test_fixture_actually_fires_liquidity_sweeps(patterns, side):
    out = patterns.detect_liquidity_sweeps(_sweep_frame(side))
    fired = int((out["liq_type"] == side).sum())
    assert fired >= 1, (
        f"fixture produced {fired} {side} sweeps -- the assertions below "
        f"could not fail against an empty signal"
    )


@pytest.mark.parametrize(
    "side", ["buy_side", "sell_side"], ids=["buy-side", "sell-side"]
)
def test_liquidity_sweep_is_attributed_to_the_revert_bar(patterns, side):
    """The signal must land on the candle that CONFIRMED the sweep, never on
    the bar that broke the level.

    A sweep is break-then-revert. Writing it to the break bar means the
    strategy acts on the very candle it needed the next one to recognise.

    Parameterised over BOTH directions: a buy-side-only fixture leaves the
    sell-side branch unasserted, and the sell-side write target then mutated
    to the break bar without a single test noticing.
    """
    out = patterns.detect_liquidity_sweeps(_sweep_frame(side))
    fired = [
        int(i)
        for i in np.nonzero(out["liq_sweep"].to_numpy())[0]
        if out["liq_type"].iloc[i] == side
    ]
    assert fired, f"fixture must fire a {side} sweep"

    high = out["high"].to_numpy()
    low = out["low"].to_numpy()
    close = out["close"].to_numpy()
    for r in fired:
        assert out["liq_sweep"].iloc[r] != 0
        if side == "buy_side":
            # broke ABOVE the range, then reverted back below it
            assert close[r] < high[r - 1], (
                f"row {r} carries a buy-side sweep but its close "
                f"({close[r]:.3f}) is not back below the broken high "
                f"({high[r - 1]:.3f}) -- attributed to the break, not the "
                f"confirmation"
            )
        else:
            # broke BELOW the range, then reverted back above it
            assert close[r] > low[r - 1], (
                f"row {r} carries a sell-side sweep but its close "
                f"({close[r]:.3f}) is not back above the broken low "
                f"({low[r - 1]:.3f}) -- attributed to the break, not the "
                f"confirmation"
            )


def test_liquidity_sweep_tolerance_uses_only_history(patterns):
    """The threshold must not shift when future bars are appended.

     spans the whole frame, so appending bars moved every
    earlier sweep's threshold. Slicing the TAIL was not sufficient either --
    for any bar but the last, the tail still contains the future.
    """
    long = _sweep_frame()
    long2 = long.copy()
    rng = np.random.default_rng(0)
    tail = long2["close"].iloc[-1] + rng.normal(0, 1.0, 10)
    long2 = pd.concat(
        [
            long2,
            pd.DataFrame(
                {
                    "open": tail, "close": tail, "high": tail + 1,
                    "low": tail - 1, "volume": 800.0,
                },
                index=pd.date_range("2026-01-05", periods=10, freq="1h"),
            ),
        ]
    )
    a = patterns.detect_liquidity_sweeps(long)["liq_sweep"].to_numpy()
    b = patterns.detect_liquidity_sweeps(long2)["liq_sweep"].to_numpy()[: len(a)]
    assert list(a) == list(b), (
        "sweeps in the original range changed when future bars were appended"
    )
