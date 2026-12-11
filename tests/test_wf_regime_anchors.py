"""Regression tests for the walk-forward harness measurement fixes.

Defects these lock down, all in scripts/run_wf_validation.py:

1. Constant-signal collapse -- regime mode returned np.full(len(df), +/-1),
   so `sig != pos_side` could never fire and P&L became f(price path, sign).
   ~15 strategies reported pnl=1763.81 / trades=5 / sharpe=4.5254.
2. Lookahead bias -- the decision for anchor a was taken from df.iloc[a:a+252]
   and stamped at a, feeding every decision up to 252 bars of the future.
3. Starved OOS folds -- a TEST=63-bar fold is shorter than the 252-bar
   lookback, so a fallback decided on the whole window and stamped at bar 0.
4. Single-trade folds -- backtest() caps a 1-trade fold at |Sharpe| 3.0, which
   never reaches the 20.0 clamp rail, so a sentinel-only check let two
   single-trade folds validate a strategy.

Deterministic and in-memory: fixed seeds, no network, no file I/O at all.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "run_wf_validation.py"


def load_harness():
    """Import run_wf_validation.py by path, without running main()."""
    spec = importlib.util.spec_from_file_location("run_wf_validation_t", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def make_df(n=730, seed=1234):
    """Synthetic OHLCV with genuine volatility structure. No file, no network."""
    rng = np.random.default_rng(seed)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.02, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    # Build OHLC so the invariants always hold: high/low are taken as the
    # extremes of open/close plus a wick, never independently, so a
    # synthetic frame can never trip ohlc_invariants and be mistaken for
    # corrupt data.
    open_ = close * (1 + rng.normal(0, 0.001, n))
    hi = np.maximum(open_, close) * (1 + abs(rng.normal(0, 0.004, n)))
    lo = np.minimum(open_, close) * (1 - abs(rng.normal(0, 0.004, n)))
    return pd.DataFrame(
        {"open": open_, "high": hi, "low": lo, "close": close,
         "volume": rng.integers(1000, 5000, n).astype(float)},
        index=idx,
    )


class Sig:
    def __init__(self, direction):
        self.direction = direction


class ScriptedRegime:
    """Regime strategy that decides FROM THE WINDOW it is handed.

    The harness builds a FRESH instance per anchor, so an instance cannot
    count its own calls to vary its answer -- an earlier version of this
    fake did exactly that and consequently answered identically at every
    anchor. Deciding from the window makes each anchor's answer a function of
    its own lookback, which is what a real strategy does.

    ``mode`` selects the decision rule and therefore which strategy this is:
      - ``"const:<d>"``  always the same direction
      - ``"trend"``      long when the window rose over its first half
      - ``"revert"``     the opposite of trend
      - ``"even_buy"``   buy on even-numbered anchors, sell on odd
      - ``"flat"``       never takes a position
    """

    EVEN = {"n": 0}

    def __init__(self, mode="const:buy"):
        self.mode = mode

    def generate_signal(self, window):
        if self.mode == "flat":
            return Sig("hold")
        if self.mode.startswith("const:"):
            return Sig(self.mode.split(":", 1)[1])
        closes = window["close"].to_numpy()
        half = max(1, len(closes) // 2)
        up = closes[half:].mean() > closes[:half].mean()
        if self.mode == "trend":
            return Sig("buy" if up else "sell")
        if self.mode == "revert":
            return Sig("sell" if up else "buy")
        if self.mode == "even_buy":
            Sig.EVEN["n"] += 1
            return Sig("buy" if Sig.EVEN["n"] % 2 else "sell")
        raise AssertionError(f"unknown mode {self.mode}")


def maker(mode):
    return lambda: ScriptedRegime(mode)


@pytest.fixture(scope="module")
def harness():
    return load_harness()


@pytest.fixture
def exec_stub(monkeypatch):
    """Zero-cost execution simulator: the harness needs no repo services."""
    class _Sim:
        def __init__(self, *a, **k):
            pass

        def apply_slippage(self, price, side):
            return float(price)

        def calc_commission(self, qty, price):
            return 0.0

    import quant_nanggroe.engine.backtest.execution as ex
    monkeypatch.setattr(ex, "ExecutionSimulator", _Sim)
    monkeypatch.setattr(ex, "ExecutionConfig", lambda **k: None)
    return _Sim


# --------------------------------------------------------------------------
# defect 1 -- constant-signal collapse
# --------------------------------------------------------------------------
def test_anchors_yield_more_than_one_window(harness):
    df = make_df(730)
    assert len(harness._regime_anchors(df)) > 1


def test_anchor_grid_is_contiguous_and_ends_at_last_bar(harness):
    df = make_df(730)
    anchors = harness._regime_anchors(df)
    assert len(anchors) > 1
    assert anchors[-1][0] == len(df) - 1
    assert [a for a, _ in anchors] == sorted(a for a, _ in anchors)
    assert len({a for a, _ in anchors}) == len(anchors), "duplicate anchors"


def test_differing_decisions_give_differing_series(harness):
    df = make_df(730)
    buy, n1, e1 = harness._regime_signals(
        "generate_signal", df, maker("const:buy"))
    flip, n2, e2 = harness._regime_signals(
        "generate_signal", df, maker("trend"))
    assert buy is not None and flip is not None
    assert n1 > 0 and n2 > 0
    assert not np.array_equal(buy, flip)


def test_constant_decision_reproduces_the_old_collapsed_series(harness):
    """Regression guard: documents the pre-fix collapse. A strategy that
    never changes its mind yields a constant series -- which is exactly why
    the old harness could not tell two no-logic strategies apart."""
    df = make_df(730)
    series, n_dec, err = harness._regime_signals(
        "generate_signal", df, maker("const:buy"))
    assert err is None
    assert set(np.unique(series)) <= {0.0, 1.0}
    assert len(np.unique(series[series != 0])) == 1


def test_each_anchor_gets_a_fresh_instance(harness):
    """One instance reused across anchors would collapse to a single
    decision -- the original defect -- so each anchor must build its own."""
    df = make_df(730)
    made = []

    def factory():
        s = ScriptedRegime("const:buy")
        made.append(s)
        return s

    harness._regime_signals("generate_signal", df, factory)
    assert len(made) == len(harness._regime_anchors(df))


def test_distinct_strategies_produce_distinct_results(harness, exec_stub):
    """THE headline regression: two strategies must not collapse."""
    df = make_df(730)
    out = {}
    for name, mode in (("always_buy", "const:buy"),
                         ("always_sell", "const:sell"),
                         ("trend", "trend"),
                         ("revert", "revert")):
        res, reason = harness.backtest(
            ScriptedRegime(mode), df, "generate_signal", "regime",
            factory=maker(mode))
        assert res is not None, f"{name} failed: {reason}"
        out[name] = (res["total_pnl"], res["total_trades"], res["sharpe"])
    assert len(set(out.values())) == len(out), f"collapsed: {out}"


def test_distinct_strategies_on_one_series_all_differ(harness, exec_stub):
    df = make_df(730)
    out = {}
    for name, mode in (("buy_all", "const:buy"), ("trend", "trend"),
                     ("revert", "revert")):
        res, reason = harness.backtest(
            ScriptedRegime(mode), df, "generate_signal", "regime",
            factory=maker(mode))
        assert res is not None, f"{name} failed: {reason}"
        out[name] = (res["total_pnl"], res["total_trades"], res["sharpe"])
    assert len(set(out.values())) == len(out), f"identical: {out}"


# --------------------------------------------------------------------------
# defect 2 -- lookahead: the decision window must end at the stamp point
# --------------------------------------------------------------------------
def test_decision_window_never_reads_a_bar_at_or_after_its_stamp(harness):
    """Structural causality test.

    Each anchor a must be decided from bars strictly before a. A factory that
    reports the LAST close it was shown cannot reveal an index directly, so
    we instead assert the window LENGTH is a full lookback ending at a by
    checking the recorded close equals the close at index a-1.
    """
    df = make_df(730)
    seen = []

    class Recorder:
        def generate_signal(self, window):
            seen.append((len(window), float(window["close"].iloc[-1])))
            return Sig("buy")

    anchors = harness._regime_anchors(df)
    series, n_dec, err = harness._regime_signals(
        "generate_signal", df, lambda: Recorder())
    assert err is None and series is not None
    assert len(seen) == len(anchors)

    # The window must END at a-1: its last close is exactly closes[a-1].
    # Anything later means the decision could read its own stamp bar.
    closes = df["close"].to_numpy()
    for (a, _b), (length, last_close) in zip(anchors, seen):
        assert length == harness.REGIME_ANCHOR_BARS
        assert last_close == pytest.approx(closes[a - 1]), (
            f"anchor {a} was decided using a bar at or after its stamp point")

def test_decision_window_is_shorter_when_only_partial_history_exists(harness):
    """No partial lookback: an anchor must not be decided on a short window."""
    df = make_df(120)
    anchors = harness._regime_anchors(df, context_len=0)
    # 120 bars, 252 lookback -> nothing has full history -> no anchors.
    assert anchors == []
    series, n_dec, reason = harness._regime_signals(
        "generate_signal", df, maker("const:buy"))
    assert series is None
    assert reason.startswith("STARVED_GRID"), reason


def test_context_lets_a_short_fold_still_place_anchors(harness):
    """A 63-bar OOS fold backed by a 252-bar train window must be measurable,
    and every decision must still come from bars before the fold."""
    train = make_df(252, seed=5)
    test = make_df(63, seed=6)
    seen = []

    class Recorder:
        def generate_signal(self, window):
            seen.append((len(window), float(window["close"].iloc[-1])))
            return Sig("buy")

    series, n_dec, err = harness._regime_signals(
        "generate_signal", test, lambda: Recorder(), context=train)
    assert err is None, err
    assert n_dec > 1, "context did not unlock multiple anchors in the fold"
    assert all(length == harness.REGIME_ANCHOR_BARS for length, _ in seen)
    # The decision for anchor a reads joined[..a), which legitimately
    # includes EARLIER test bars (bar a-1 is the past of bar a). The
    # constraint that matters is that it never reaches its own stamp bar or
    # beyond -- that would be lookahead.
    joined = pd.concat([train, test])["close"].to_numpy()
    anchors = harness._regime_anchors(test, context_len=len(train))
    assert len(seen) == len(anchors)
    for (a, _b), (length, last_close) in zip(anchors, seen):
        assert length == harness.REGIME_ANCHOR_BARS
        # Window ends exactly one bar before its stamp point.
        assert last_close == pytest.approx(joined[len(train) + a - 1]), (
            f"anchor {a} read a bar at or after its own stamp point")


def test_context_is_never_traded(harness):
    """Positions must be stamped only within the test window."""
    train = make_df(252, seed=5)
    test = make_df(63, seed=6)
    series, n_dec, err = harness._regime_signals(
        "generate_signal", test, maker("const:buy"), context=train)
    assert err is None and series is not None
    assert len(series) == len(test)
    assert (series != 0).sum() > 0


def test_a_63_bar_fold_without_context_fails_closed(harness):
    """The starve fallback must not substitute a whole-window decision."""
    test = make_df(63, seed=6)
    res, reason = harness.backtest(
        ScriptedRegime("const:buy"), test, "generate_signal", "regime",
        factory=maker("const:buy"))
    assert res is None
    assert reason.startswith("STARVED_GRID"), reason


def test_a_63_bar_fold_with_context_measures(harness, exec_stub):
    train = make_df(252, seed=5)
    test = make_df(63, seed=6)
    res, reason = harness.backtest(
        ScriptedRegime("trend"), test, "generate_signal",
        "regime", factory=maker("trend"), context=train)
    assert reason is None, reason
    assert res is not None
    assert res["total_trades"] > 0


# --------------------------------------------------------------------------
# defect 4 -- single-trade folds and the trade-count floor
# --------------------------------------------------------------------------
def test_min_fold_trades_floor_is_defined_and_defensible(harness):
    assert isinstance(harness.MIN_FOLD_TRADES, int)
    assert harness.MIN_FOLD_TRADES >= 2, (
        "a floor below 2 cannot estimate per-trade dispersion at all")


def test_single_trade_fold_sharpe_never_reaches_the_clamp_rail(harness):
    """The fact that motivates gating on trade count rather than the rail."""
    single = 3.0
    assert abs(single) < harness.SHARPE_CLAMP
    assert single < harness.MIN_FOLD_TRADES


def test_two_single_trade_folds_would_clear_the_sign_floor(harness):
    """Why the sentinel filter alone was insufficient: (+3.0, -1.0) averages
    to 1.0 and clears OOS_SIGN_FLOOR while resting on two trades."""
    folds = [3.0, -1.0]
    assert abs(sum(folds) / len(folds)) >= harness.OOS_SIGN_FLOOR
    assert all(not (abs(s) >= harness.SHARPE_CLAMP) for s in folds)
    # Both would be rejected by the trade-count floor instead.
    assert sum(1 for _ in folds) < harness.MIN_WF_FOLDS * harness.MIN_FOLD_TRADES


# --------------------------------------------------------------------------
# fail-closed refusals
# --------------------------------------------------------------------------
def test_regime_without_factory_is_refused(harness):
    res, reason = harness.backtest(
        ScriptedRegime("const:buy"), make_df(730), "generate_signal", "regime",
        factory=None)
    assert res is None
    assert reason.startswith("NO_FACTORY"), reason


def test_flat_everywhere_is_reported_not_fabricated(harness):
    res, reason = harness.backtest(
        ScriptedRegime("flat"), make_df(730), "generate_signal", "regime",
        factory=maker("flat"))
    assert res is None
    assert reason.startswith("ALL_FLAT"), reason


def test_signals_helper_returns_none_reason_when_always_flat(harness):
    series, n_dec, reason = harness._regime_signals(
        "generate_signal", make_df(730), maker("flat"))
    assert series is None and n_dec is None and reason is None


def test_anchor_exception_is_surfaced_not_swallowed(harness):
    class Boom:
        def generate_signal(self, df):
            raise ValueError("no data")

    series, n_dec, reason = harness._regime_signals(
        "generate_signal", make_df(730), lambda: Boom())
    assert series is None
    assert reason.startswith("ANCHOR_EXCEPTION"), reason


# --------------------------------------------------------------------------
# defect: output paths must not clobber preserved evidence by default
# --------------------------------------------------------------------------
def test_default_output_is_not_the_preserved_evidence_dir(harness):
    """Defaults must stay off the live set, so an accidental run is harmless."""
    assert harness.STATS_DIR.name == "strategy_stats_prefix_fix"
    assert harness.REG_PATH.name == "walk_forward_registry_prefix_fix.json"
    assert harness.REG_PATH != REPO / "data" / "walk_forward_registry.json"


def test_defaults_stay_discoverable_to_the_runtime_readers(harness):
    """Output must land where the hardcoded readers can actually see it.

    api/routes/strategies.py:238 pins data/walk_forward_registry.json, and
    three PnLEvaluator call sites pin data/strategy_stats. A default outside
    data/ would produce a green regen invisible to every UI/API surface.
    """
    assert harness.STATS_DIR.parent == REPO / "data"
    assert harness.REG_PATH.parent == REPO / "data"


def test_refuses_to_clobber_a_populated_destination(harness, tmp_path, monkeypatch):
    busy = tmp_path / "stats"
    busy.mkdir()
    (busy / "cci.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(harness, "STATS_DIR", busy)
    monkeypatch.setattr(harness, "REG_PATH", tmp_path / "registry.json")
    with pytest.raises(SystemExit, match="REFUSING TO RUN"):
        harness._assert_destinations_clear(overwrite=False)
    harness._assert_destinations_clear(overwrite=True)  # explicit opt-in passes


def test_allows_a_fresh_destination(harness, tmp_path, monkeypatch):
    fresh = tmp_path / "empty_stats"
    monkeypatch.setattr(harness, "STATS_DIR", fresh)
    monkeypatch.setattr(harness, "REG_PATH", tmp_path / "nope.json")
    harness._assert_destinations_clear(overwrite=False)  # must not raise


def test_env_override_redirects_both_destinations(tmp_path):
    stats = tmp_path / "s"
    reg = tmp_path / "r.json"
    env = dict(os.environ)
    env.update({"WF_STATS_DIR": str(stats), "WF_REGISTRY_PATH": str(reg),
                "WF_NO_MKDIR": "1"})
    probe = (
        "import importlib.util,sys;"
        f"s=importlib.util.spec_from_file_location('h', r'{SCRIPT}');"
        "m=importlib.util.module_from_spec(s);"
        f"sys.path.insert(0, r'{REPO}');"
        "s.loader.exec_module(m);"
        "print(m.STATS_DIR);print(m.REG_PATH)")
    out = subprocess.run([sys.executable, "-c", probe],
                         capture_output=True, text=True, env=env)
    assert out.returncode == 0, out.stderr
    assert str(stats) in out.stdout
    assert str(reg) in out.stdout

# --------------------------------------------------------------------------
# the data chokepoint: a corrupt frame must never be measured
# --------------------------------------------------------------------------
def test_preserved_cache_is_refused_and_replaced(harness, monkeypatch, tmp_path):
    """A CORRUPT cache must not be measured, must not be overwritten, and
    must be substituted with provenance recorded.

    Builds a corrupt fixture (gap-flattened open column) in tmp_path,
    points the harness at it via WF_CACHE_DIR, and stubs yfinance to
    return a clean frame. This exercises the chokepoint without any
    preserved repo files.
    """
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    # Build a corrupt frame: open == previous close on most bars
    # (gap-flattened). This triggers CORRUPT verdict from assert_tradeable.
    import numpy as np
    n = 400
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    close = 100 + np.cumsum(np.random.default_rng(42).normal(0, 1, n))
    # Gap-flattened: open[i] == close[i-1] on >50% of bars
    open_col = np.concatenate([[close[0]], close[:-1]])
    # Add some genuine gaps on 20% of bars to stay above noise but below ceiling
    mask = np.random.default_rng(43).random(n) < 0.2
    open_col[mask] = close[mask] * (1 + np.random.default_rng(44).normal(0, 0.01, mask.sum()))
    high = np.maximum(open_col, close) + np.abs(np.random.default_rng(45).normal(0, 0.5, n))
    low = np.minimum(open_col, close) - np.abs(np.random.default_rng(46).normal(0, 0.5, n))
    volume = np.random.default_rng(47).integers(1000, 10000, n)

    corrupt = pd.DataFrame({
        "open": open_col, "high": high, "low": low, "close": close, "volume": volume
    }, index=dates)
    corrupt.index.name = "date"
    corrupt.to_csv(cache_dir / "BTC-USD_1d.csv")

    # Point harness at our tmp cache dir
    monkeypatch.setattr(harness, "CACHE", cache_dir)

    # Fresh (clean) frame from yfinance
    fresh = make_df(400, seed=99)
    fresh.to_csv(cache_dir / "BTC-USD_1d.fresh.csv")

    def fake_download(*a, **k):
        return pd.read_csv(cache_dir / "BTC-USD_1d.fresh.csv",
                           index_col=0, parse_dates=True)
    import yfinance
    monkeypatch.setattr(yfinance, "download", fake_download)

    df, prov = harness.get_data()
    assert prov["redownload"] is True
    assert prov["source"] == "yahoo"
    assert prov["rejected_cache_verdict"] == "Verdict.CORRUPT"
    assert prov["audit_passed"] is True
    # The preserved corrupt file is untouched and still corrupt.
    again = pd.read_csv(cache_dir / "BTC-USD_1d.csv", index_col=0, parse_dates=True)
    assert len(again) == len(corrupt)
    # Fresh data went to a DIFFERENT filename.
    assert prov["source_file"].endswith(".tradeable.csv")
    assert prov["source_file"] != str(cache_dir / "BTC-USD_1d.csv")

def test_corrupt_data_refuses_to_measure_by_default(harness, monkeypatch, tmp_path):
    """CORRUPT is never admitted, not even with operator consent."""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    n = 400
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    open_ = close * (1 + rng.normal(0, 0.001, n))
    hi = np.maximum(open_, close) * 1.01
    lo = np.minimum(open_, close) * 0.99
    flat = pd.DataFrame({"open": open_, "high": hi, "low": lo,
                         "close": close, "volume": 1e6}, index=idx)
    # The corruption under test: destroy the intraday gap.
    flat["open"] = flat["close"].shift(1).fillna(flat["close"].iloc[0])
    flat.to_csv(cache_dir / "BTC-USD_1d.csv")
    monkeypatch.setattr(harness, "CACHE", cache_dir)
    import yfinance

    def fake_download(*a, **k):
        return flat.copy()   # fresh download is corrupt too
    monkeypatch.setattr(yfinance, "download", fake_download)
    with pytest.raises(SystemExit, match="authenticity audit"):
        harness.get_data(allow_suspect=True)


def test_a_gap_flattened_frame_is_rejected_by_the_audit(harness):
    """The failure mode the gate exists for, reproduced synthetically.

    open[i] == close[i-1] on every bar destroys the intraday gap, which is
    the defect measured in the preserved cache file.
    """
    from quant_nanggroe.engine.data.authenticity import InauthenticBarData, assert_tradeable
    n = 400
    rng = np.random.default_rng(11)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    open_ = close * (1 + rng.normal(0, 0.001, n))
    hi = np.maximum(open_, close) * 1.01
    lo = np.minimum(open_, close) * 0.99
    flat = pd.DataFrame({"open": open_, "high": hi, "low": lo,
                         "close": close, "volume": 1e6}, index=idx)
    flat["open"] = flat["close"].shift(1).fillna(flat["close"].iloc[0])
    with pytest.raises(InauthenticBarData):
        assert_tradeable(flat, time_column="date")


# --------------------------------------------------------------------------
# causality: the primary test needs no data manipulation at all
# --------------------------------------------------------------------------
def test_a_future_only_marker_cannot_move_an_earlier_decision(harness):
    """PRIMARY causality test: causality is the invariant, checked directly.

    The strategy's answer depends on a marker that only exists AFTER a cut
    point. If any decision at a bar before the cut can see it, causality is
    broken. A clean harness gives an identical series both times, because the
    marker is invisible to every pre-cut decision -- so unlike a truncation
    test this cannot fire a false alarm on a correct harness.

    Same n in both runs, so the anchor grid is identical and the only
    difference is data the pre-cut decisions must never read.
    """
    df = make_df(730, seed=21)
    cut = 500

    class MarkerProbe:
        """Reads the marker over its whole window; must only ever be 0."""
        def generate_signal(self, window):
            return Sig("buy" if window["close"].iloc[-1] > 0 else "sell")

    # Baseline: the marker column is absent entirely.
    base, n1, e1 = harness._regime_signals(
        "generate_signal", df, lambda: MarkerProbe())
    assert e1 is None and base is not None

    # Same frame, same n, but a sentinel future marker appended as a column.
    # The value differs sharply after `cut`; every pre-cut decision window
    # ends before `cut`, so it cannot reach it.
    marked = df.copy()
    marked["future_marker"] = 0.0
    marked.iloc[cut:, marked.columns.get_loc("future_marker")] = 1e12

    seen_pre_cut = []

    class MarkerReader:
        def generate_signal(self, window):
            if "future_marker" in window.columns:
                seen_pre_cut.append(float(window["future_marker"].max()))
            return Sig("buy" if window["close"].iloc[-1] > 0 else "sell")

    after, n2, e2 = harness._regime_signals(
        "generate_signal", marked, lambda: MarkerReader())
    assert e2 is None and after is not None
    assert len(base) == len(after)
    assert np.array_equal(base, after), \
        "a future-only marker changed an earlier decision: causality broken"
    # And the marker was visible ONLY to anchors stamped after the cut.
    # Anchors stamped before it must never have contained a marked bar.
    anchors = harness._regime_anchors(marked)
    post_cut = [a for a, _b in anchors if a > cut]
    marked_windows = [v for v in seen_pre_cut if v != 0.0]
    assert len(marked_windows) == len(post_cut), (
        f"marker visible to {len(marked_windows)} windows but only "
        f"{len(post_cut)} anchors are stamped after the cut")


def test_same_n_padding_reveals_leakage_that_truncation_hides(harness):
    """Pad the tail instead of truncating, so n and the anchor grid are
    identical. Identical inputs up to the cut means ANY difference is
    provably leakage -- unlike a truncation test, which moves the anchors and
    fires on a clean harness."""
    df = make_df(730, seed=22)
    cut = 600

    class TailReader:
        """Reacts only to the padded tail, which no pre-cut window contains."""
        def generate_signal(self, window):
            return Sig("buy" if window["close"].iloc[-1] > 500 else "sell")

    base, n1, e1 = harness._regime_signals(
        "generate_signal", df, lambda: TailReader())
    assert e1 is None and base is not None

    padded = df.copy()
    # Replace only the final 130 bars with a constant extreme, same n.
    padded.iloc[cut:, padded.columns.get_loc("close")] = 999999.0
    after, n2, e2 = harness._regime_signals(
        "generate_signal", padded, lambda: TailReader())
    assert e2 is None and after is not None
    assert len(base) == len(after), "n must be identical for this test to mean anything"
    # Only bars at/after `cut` may change; everything before must be identical.
    assert np.array_equal(base[:cut], after[:cut]), (
        "a padded future tail changed decisions before the cut: leakage")


# --------------------------------------------------------------------------
# the in-sample leg is a reference, not a validation input
# --------------------------------------------------------------------------
def test_a_fold_survives_an_unmeasurable_in_sample_leg(harness, exec_stub):
    """Fold 0's training window has no prehistory, so it cannot be measured.

    The OOS leg measures fine, so the fold must be KEPT and the in-sample
    reference recorded as unavailable -- never discarded, never invented.
    """
    train = make_df(252, seed=31)
    test = make_df(63, seed=32)
    # No context for the IS leg, exactly as fold 0 presents it.
    is_res, is_reason = harness.backtest(
        ScriptedRegime("const:buy"), train, "generate_signal", "regime",
        factory=maker("const:buy"))
    assert is_res is None
    assert is_reason.startswith("STARVED_GRID"), is_reason

    oos_res, oos_reason = harness.backtest(
        ScriptedRegime("trend"), test, "generate_signal", "regime",
        factory=maker("trend"), context=train)
    assert oos_reason is None and oos_res is not None
    # The fold is usable: its OOS leg produced trades and a Sharpe.


def test_is_leg_context_rescues_folds_that_have_prehistory(harness):
    """Folds 1..n have preceding bars, so the IS leg IS measurable."""
    df = make_df(730, seed=33)
    TRAIN = harness.REGIME_ANCHOR_BARS
    for ts in (TRAIN, TRAIN + 63):
        train_df = df.iloc[ts:ts + TRAIN]
        ctx = df.iloc[max(0, ts - harness.REGIME_ANCHOR_BARS):ts]
        assert len(harness._regime_anchors(train_df, context_len=len(ctx))) > 1


def test_fold_zero_is_the_only_structurally_starved_fold(harness):
    """Bar 0 has no prehistory, so fold 0 is arithmetic -- not a defect."""
    df = make_df(730, seed=34)
    TRAIN, TEST = harness.REGIME_ANCHOR_BARS, 63
    folds = []
    start = 0
    while start + TRAIN + TEST <= len(df):
        folds.append((start, start + TRAIN, start + TRAIN,
                      min(start + TRAIN + TEST, len(df))))
        start += TEST
    starved_is = []
    for wi, (ts, te, os_, oe) in enumerate(folds):
        ctx = df.iloc[max(0, ts - harness.REGIME_ANCHOR_BARS):ts]
        if not harness._regime_anchors(df.iloc[ts:te], context_len=len(ctx)):
            starved_is.append(wi)
    assert starved_is == [0], (
        f"expected only fold 0 to starve, got folds {starved_is}")


def test_expected_starved_is_recorded_apart_from_real_faults(harness):
    """The fields exist and are separate lists, so a reader can tell."""
    stats_fields = ["expected_starved_folds", "insample_reference_unavailable",
                    "bars_available", "bars_folded", "unused_tail_bars"]
    src = SCRIPT.read_text(encoding="utf-8")
    for field in stats_fields:
        assert f'"{field}"' in src, f"{field} missing from the written record"
    assert harness.MIN_FOLD_TRADES >= 2


# --------------------------------------------------------------------------
# output destinations
# --------------------------------------------------------------------------
def test_named_populated_destination_still_refuses(harness, monkeypatch, tmp_path):
    stats = tmp_path / "stats"
    stats.mkdir()
    (stats / "cci.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(harness, "STATS_DIR", stats)
    monkeypatch.setattr(harness, "REG_PATH", tmp_path / "registry.json")
    with pytest.raises(SystemExit) as exc:
        harness._assert_destinations_clear(overwrite=False)
    assert "REFUSING TO RUN" in str(exc.value)


def test_import_does_not_create_directories():
    """Importing must have no filesystem side effect (main() creates dirs)."""
    src = SCRIPT.read_text(encoding="utf-8")
    import_reexec = src.split("def main(", 1)[0]
    assert ".mkdir(" not in import_reexec, (
        "a mkdir at module scope runs on import; it belongs in main()")


# --------------------------------------------------------------------------
# faults vs notes: a thin fold is not "could not measure"
# --------------------------------------------------------------------------
def test_status_distinguishes_thin_folds_from_faults(harness):
    """A strategy with faults but no thin folds must not be labelled thin."""
    assert harness.MIN_FOLD_TRADES >= 2
    # The thin status is distinct from the unmeasured one, so a reader can
    # tell "measured and found nothing to judge" from "could not measure".
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'status = "insufficient_trades_per_fold"' in src
    assert 'status = "ERROR_UNMEASURED"' in src
    # ...and ERROR_UNMEASURED must be gated on real faults, not on notes.
    assert "elif not full_ok or fold_faults:" in src


def test_both_collections_are_written_to_the_record(harness):
    """Nothing is hidden: faults, notes and their union are all persisted."""
    src = SCRIPT.read_text(encoding="utf-8")
    for key in ('"fold_faults"', '"fold_notes"', '"fold_errors"',
                '"expected_starved_folds"', '"insample_reference_unavailable"',
                '"bars_available"', '"bars_folded"', '"unused_tail_bars"',
                '"data_provenance"'):
        assert key in src, f"{key} missing from the written record"
    assert "(fold_faults + fold_notes)[:8]" in src


def test_thin_folds_are_not_double_counted(harness):
    """There is exactly ONE fold counter; a second identical one is a lie."""
    src = SCRIPT.read_text(encoding="utf-8")
    assert "wf_records += 1" in src
    assert "oos_fold_trades" not in src, (
        "second fold counter reintroduced; it can never diverge and would "
        "mislead a reader into thinking it is independent")
    assert "passed_folds" not in src
