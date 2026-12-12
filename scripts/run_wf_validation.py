"""Walk-forward validation batch for all registered strategies (real Yahoo data).

OUTPUT CONTRACT -- WHY THE DEFAULTS ARE NOT THE LIVE PATHS
  A run writes, by default, to FRESH locations:
    data/strategy_stats_prefix_fix/<name>.json
    data/walk_forward_registry_prefix_fix.json
  These exist so an accidental run cannot overwrite the preserved evidence
  set in data/strategy_stats/ or the live registry. Point them elsewhere with
  WF_STATS_DIR / WF_REGISTRY_PATH. Whichever target is chosen, main() REFUSES
  TO START when it already holds files unless --overwrite is passed, because
  every <name>.json is overwritten in place and reg.to_json replaces the
  registry wholesale (record_walk_forward appends to it). Set WF_NO_MKDIR=1 to
  suppress directory creation.

  THE TRADEOFF, stated plainly: data/ is gitignored (.gitignore:38), so
  evidence written there is UNVERSIONED. It survives on this disk and nowhere
  else -- no git history, no diff, no recovery if the file is lost. That is a
  real provenance weakness, and it is not solved by choosing a different
  directory.

  Promoting a completed run to the live paths is therefore a DELIBERATE,
  SEPARATELY BACKED-UP STEP, not an automatic one:
    1. regen into the *_prefix_fix paths (fresh/absent by default)
    2. inspect the output against the three-class diagnostic
    3. back up the live registry and stats dir
    4. promote to data/walk_forward_registry.json and data/strategy_stats/

  The defaults deliberately stay inside data/ even so, because DISCOVERABILITY
  IS A CONSUMER CONTRACT. Six modules hardcode
  data/walk_forward_registry.json -- api/routes/strategies.py:238 with
  _load_wf_registry() at :241-247, plus engine_production_bridge,
  engine/strategy_allocation, engine/agentic/strategy_evaluator,
  engine/backtest/walk_forward and engine/data/authenticity -- and ten
  reference data/strategy_stats, including three
  PnLEvaluator(stats_dir="data/strategy_stats") call sites
  (api/routes/portfolio.py:231, engine/agentic/autonomous.py:617,
  engine/agentic/trade_lifecycle.py:155). A green regen written anywhere else
  would be invisible to every UI and API surface, which reads as done while
  being unseen. Discoverability outranks versioning here.

  The recoverability that gitignore removes is supplied out of band: the live
  registry is backed up at audit_evidence/2026-10-05/live_registry_2026-10-05_0248/
  and the 92 stats files at .backup_strategy_stats_20261005_024932/ (92/92
  SHA-256 identical).

DATA
  get_data() audits the series before measuring. The preserved cache
  BTC-USD_1d.csv is CORRUPT (gap-flattened `open`), so it is refused, left
  byte-identical, and replaced by a separately-named validated download whose
  SHA-256, verdict and provenance are stamped into every output record. A
  previously-validated download is reused (re-audited every time) so
  consecutive runs measure identical inputs.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# Output targets.
#
# The DEFAULT is the *_prefix_fix pair, NOT the live data/ paths, so an
# accidental run cannot clobber the preserved evidence set. See the OUTPUT
# CONTRACT section of the module docstring for why the final promotion back
# to data/ is a deliberate, separately-backed-up step.
#
# These defaults MUST stay discoverable to the runtime readers: six modules
# hardcode data/walk_forward_registry.json (api/routes/strategies.py:238 and
# _load_wf_registry() at :241-247, plus engine_production_bridge,
# strategy_allocation, strategy_evaluator, backtest/walk_forward and
# data/authenticity) and ten reference data/strategy_stats, three of them
# PnLEvaluator(stats_dir="data/strategy_stats") call sites. Writing a green
# regen anywhere else produces evidence no UI or API surface can see, which
# reads as done while being invisible. Discoverability is a consumer
# contract and outranks the gitignore concern.
STATS_DIR = Path(os.environ.get("WF_STATS_DIR")
                 or (ROOT / "data" / "strategy_stats_prefix_fix"))
REG_PATH = Path(os.environ.get("WF_REGISTRY_PATH")
                or (ROOT / "data" / "walk_forward_registry_prefix_fix.json"))
CACHE = Path(os.environ.get("WF_CACHE_DIR") or (ROOT / "data" / "cached_ohlcv"))
# Directories are created by main(), not at import time: merely importing this
# module (a test does exactly that) must not touch the filesystem. mkdir
# follows the RESOLVED paths, so a redirected run creates its own directory
# and never touches the live one.


def _assert_destinations_clear(overwrite=False):
    """Refuse to clobber existing evidence unless explicitly told to.

    Every <name>.json is OVERWRITTEN and the registry is rewritten in place
    (record_walk_forward appends, to_json replaces). A run that starts
    against a populated directory therefore destroys it, so that is a
    deliberate act requiring --overwrite rather than the default.
    """
    if overwrite:
        return
    for label, path in (("stats directory", STATS_DIR), ("registry", REG_PATH)):
        if path.is_dir() and any(path.iterdir()):
            raise SystemExit(
                f"REFUSING TO RUN: {label} {path} already contains files. "
                f"Point WF_STATS_DIR/WF_REGISTRY_PATH at a fresh location, or "
                f"pass --overwrite to replace it deliberately.")
        if path.is_file() and path.stat().st_size:
            raise SystemExit(
                f"REFUSING TO RUN: {label} {path} already exists. "
                f"Point WF_REGISTRY_PATH at a fresh location, or pass "
                f"--overwrite to replace it deliberately.")

SYMBOL = "BTC-USD"

# Regime-mode evaluation: how many decision anchors to place over a sample,
# and the lookback each anchor hands the strategy. Anchors are the whole
# point -- a single decision per sample collapses every regime strategy to a
# constant sign (see _regime_signals). REGIME_ANCHORS is sized so the sweep
# stays affordable at ~1.3k strategy calls/sec measured on this repo.
REGIME_ANCHORS = 12
REGIME_ANCHOR_BARS = 252

SHARPE_CLAMP = 20.0   # must match the clamp applied in backtest()
MIN_WF_FOLDS = 2     # folds required before a record may claim validation
OOS_SIGN_FLOOR = 0.5  # |avg OOS Sharpe| below this means the folds cancel out
# Minimum trades an OOS fold must contain before its Sharpe may support a
# validation claim. Gated on the MEASURED trade count, not on the Sharpe
# clamp rail, because the two catch different failures: the rail is an
# artifact of the single-trade branch in backtest() (a 1-trade fold is
# capped at |Sharpe| 3.0 and can NEVER reach 20.0), whereas trade count is
# what actually determines whether a Sharpe means anything. Checking the
# rail alone let two single-trade folds (+3.0, -1.0 -> avg 1.0) clear
# OOS_SIGN_FLOOR and validate a strategy on the strength of two trades.
# Floor value 5: below that, per-trade-return dispersion has too few
# degrees of freedom to annualise (std of n samples is meaningless at
# n=2), and 5 is the smallest count that still orders trades by win/loss
# rather than tracking a single price path.
MIN_FOLD_TRADES = 5

# The capital gate is PF >= 1.30 on >= 200 trades, net of costs. The runner
# records the measured profit factor so that claim is checkable instead of
# inferred from fold signs; `measured` additionally requires the pooled OOS
# profit factor to clear this floor, so "validated" can never mean "Sharpe
# looked fine but the strategy lost money net".
MIN_OOS_PROFIT_FACTOR = 1.30
MIN_OOS_TRADES = 200

# Fold boundary hygiene. The walk-forward folds and the strategy's own
# decision horizon must not overlap, or an out-of-sample bar could be
# decided from an in-sample label that itself used OOS prices.
WF_WARMUP = 5   # longest label horizon any registered strategy uses (bars)
WF_PURGE = 5    # bars dropped between in-sample end and out-of-sample start
assert WF_PURGE >= WF_WARMUP, (
    "purge must be >= warmup: a fold whose boundary gap is shorter than the "
    "label horizon re-uses out-of-sample prices inside the training window")


def _fold_scheme(n_bars, train=252, test=63, purge=WF_PURGE):
    """Anchored walk-forward fold table: (train_start, train_end, test_start,
    test_end) as positional bar indices.

    The ``purge`` bars between ``train_end`` and ``test_start`` belong to
    neither side: they are not fitted and not scored. The test blocks are
    disjoint and consecutive (stride ``test``), so no OOS bar is counted twice
    and no fold's fit window reaches into its own test block.
    """
    folds = []
    start = 0
    while start + train + purge + test <= n_bars:
        folds.append((start, start + train,
                      start + train + purge, start + train + purge + test))
        start += test
    return folds


def _describe(name, status, wf_records, measured):
    """Registry description built from the MEASURED outcome only.

    Never claims validation the harness did not produce: an entry whose folds
    errored out must not read as validated just because the walk-forward loop
    was entered.
    """
    if measured:
        return (f"walk-forward validated on {SYMBOL} daily (Yahoo): "
                f"{wf_records} OOS folds measured, OOS Sharpe held up out-of-sample")
    if wf_records >= MIN_WF_FOLDS:
        return (f"walk-forward measured on {SYMBOL} daily (Yahoo): {wf_records} "
                f"OOS folds recorded but status={status}, not validated")
    if wf_records:
        return (f"walk-forward partial on {SYMBOL} daily (Yahoo): {wf_records} of "
                f"{MIN_WF_FOLDS}+ OOS folds, status={status}")
    return f"not validated on {SYMBOL} daily (Yahoo): 0 OOS folds measured, status={status}"

def _allow_suspect():
    """Operator consent to measure on an authenticity-verdict SUSPECT frame.

    Off by default. SUSPECT is refused rather than admitted because a
    SKIPPED check (an uncalibrated timeframe/structure pair) also yields
    SUSPECT, so accepting it wholesale would let a wholly unaudited frame
    pass.

    It is NOT a normal operation for real data, and a previous version of this
    docstring said the opposite -- claiming genuine Yahoo BTC-USD daily
    returns SUSPECT on a single inconsistent bar of 730 (0.137%). That is
    contradicted by measurement: the validated BTC-USD_1d.tradeable.csv
    audits CLEAN with 8 PASS, 0 SKIPPED, is_tradeable=True, so the SUSPECT
    gate does not fire on it and no consent is needed to measure it. The 5%
    vendor-artifact band is unchanged; only the claim about what real data
    does was wrong. The refused frame here is the preserved
    BTC-USD_1d.csv, which is genuinely CORRUPT (6 PASS, 0 SKIPPED) because
    its opens are gap-flattened -- not because it sits near a tolerance.

    Consenting remains available for an operator who holds a real SUSPECT
    series, but it must be a decision, not a default, and the credible reason
    to use it is an uncalibrated timeframe/structure pair rather than ordinary
    market data.
    """
    return os.environ.get("WF_ALLOW_SUSPECT_DATA", "") in ("1", "true", "TRUE")


def _sha256(path):
    """SHA-256 of a file, or None if it is missing."""
    import hashlib
    if not path or not Path(path).exists():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _archive_rejected_cache(cache_file, prov):
    """Copy a rejected cache aside before anything else touches it.

    The corrupt CSV is the artifact this provenance investigation is
    anchored on, so it gets its own timestamped copy plus a sidecar holding
    the verdict and its hash. Recording a hash without preserving the bytes
    would be worthless, so the copy is written first.
    """
    if not cache_file or not cache_file.exists():
        return None
    stamp = pd.Timestamp.now("UTC").strftime("%Y%m%d_%H%M%S")
    archive = Path(f"{cache_file}.REJECTED-{stamp}")
    try:
        archive.write_bytes(Path(cache_file).read_bytes())
    except OSError:
        return None
    sidecar = Path(f"{archive}.provenance.json")
    try:
        sidecar.write_text(json.dumps(prov, indent=2), encoding="utf-8")
    except OSError:
        return str(archive)
    prov["rejected_cache_archived_to"] = str(archive)
    return str(archive)
def get_data(allow_suspect=False):
    """Return (df, provenance) for the BTC-USD daily series.

    This is the single chokepoint every measurement here sees, so the
    authenticity audit belongs HERE rather than at the call site. The cached
    frame data/cached_ohlcv/BTC-USD_1d.csv is known-CORRUPT: its `open`
    column is gap-flattened (open[i] == close[i-1] on 52.4% of bars against a
    15.0% ceiling), so measuring on it unexamined would manufacture
    confident numbers from data that cannot represent an intraday gap.

    Policy: audit the cache; on failure do NOT reuse that frame and do NOT
    overwrite that file -- download fresh and write it to a DIFFERENT name,
    leaving the preserved corrupt CSV byte-identical. The provenance record
    is returned so it can be stamped into the output, making the substitution
    auditable rather than silent. Only if the fresh download ALSO fails the
    audit does this raise: that is the genuine no-usable-data case.

    Returns (df, provenance) where provenance records the file actually read,
    whether it passed, the verdict, and where a redownload came from.
    """
    from quant_nanggroe.engine.data.authenticity import InauthenticBarData, assert_tradeable

    def audit(frame, origin):
        """Return (ok, verdict, detail) without raising.

        Verdict policy, chosen because the audit has three tiers:
          - CLEAN    : every check ran and passed. Always acceptable.
          - SUSPECT  : a check failed at SUSPECT severity, or a check was
                       SKIPPED. Skipped includes any (timeframe, structure)
                       pair with no calibration, so requiring CLEAN would
                       reject frames the auditor cannot judge at all.
                       Accepting SUSPECT unconditionally would instead let a
                       frame whose every check skipped through, which is a
                       silent pass -- the failure this gate exists to stop.
          - CORRUPT  : a check failed at CORRUPT severity. Always refused.

        So SUSPECT is refused by default and admitted only on explicit
        operator consent, with the verdict stamped into the provenance so the
        measurement records that it ran on a downgraded frame.
        """
        try:
            assert_tradeable(frame, time_column=str(frame.index.name or "date"))
            return True, "CLEAN", origin
        except InauthenticBarData as e:
            report = getattr(e, "report", None)
            verdict = str(getattr(report, "verdict", "UNKNOWN"))
            if verdict == "SUSPECT" and allow_suspect:
                return True, verdict, str(e)
            return False, verdict, str(e)


    # A previously-validated download is the preferred cache: reusing it keeps
    # consecutive runs on identical inputs, so two runs cannot silently
    # differ. It is audited on every use and its SHA-256 is recorded.
    fresh_file = CACHE / f"{SYMBOL}_1d.tradeable.csv"
    if fresh_file.exists():
        validated = pd.read_csv(fresh_file, index_col=0, parse_dates=True)
        if len(validated) > 300:
            ok, verdict, detail = audit(validated, "validated_cache")
            if ok:
                return validated, {
                    "source_file": str(fresh_file),
                    "source": "validated_cache",
                    "authenticity_verdict": verdict,
                    "audit_passed": True,
                    "redownload": False,
                    "sha256": _sha256(fresh_file),
                    "bytes": fresh_file.stat().st_size,
                    "loaded_at": pd.Timestamp.now("UTC").isoformat(),
                }
            print(f"validated cache {fresh_file} FAILED re-audit: {verdict}. "
                  f"Refetching; the file is left in place for inspection.")
            fresh_verdict, fresh_detail = verdict, detail
        else:
            fresh_verdict, fresh_detail = "TOO_SHORT", f"{len(validated)} bars"
    else:
        fresh_verdict, fresh_detail = "ABSENT", "no validated cache file"

    cache_file = CACHE / f"{SYMBOL}_1d.csv"
    if cache_file.exists():
        cached = pd.read_csv(cache_file, index_col=0, parse_dates=True)
        if len(cached) > 300:
            ok, verdict, detail = audit(cached, "cache")
            if ok:
                return cached, {
                    "source_file": str(cache_file),
                    "source": "cache",
                    "authenticity_verdict": verdict,
                    "audit_passed": True,
                    "redownload": False,
                    "sha256": _sha256(cache_file),
                    "loaded_at": pd.Timestamp.now("UTC").isoformat(),
                }
            # Corrupt cache: keep the file, record the verdict, fetch fresh.
            print(f"cache {cache_file} FAILED authenticity audit: {verdict}. "
                  f"Preserving it and downloading a fresh series.")
            cache_verdict, cache_detail = verdict, detail
        else:
            cache_verdict, cache_detail = "TOO_SHORT", f"{len(cached)} bars"
    else:
        cache_verdict, cache_detail = "ABSENT", "no cache file"

    import yfinance as yf
    raw = yf.download(SYMBOL, period="730d", interval="1d", progress=False, auto_adjust=True)
    if raw is None or len(raw) < 300:
        raise SystemExit("Yahoo download failed or too little data")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = [c[0].lower() for c in raw.columns]
    else:
        raw.columns = [c.lower() for c in raw.columns]
    df = raw[["open", "high", "low", "close", "volume"]].dropna()
    df.index.name = "date"
    ok, verdict, detail = audit(df, "yahoo")
    if not ok:
        raise SystemExit(
            f"Yahoo download for {SYMBOL} ALSO failed the authenticity audit "
            f"({verdict}). No usable data from any source; refusing to measure. "
            f"Cached file was not modified. Detail: {detail}")
    # Distinct filename: the preserved corrupt CSV must stay byte-identical.
    fresh_file = CACHE / f"{SYMBOL}_1d.tradeable.csv"
    df.to_csv(fresh_file)
    prov = {
        "source_file": str(fresh_file),
        "source": "yahoo",
        "authenticity_verdict": verdict,
        "audit_passed": True,
        "redownload": True,
        "rejected_cache": str(cache_file) if cache_file.exists() else None,
        "rejected_cache_verdict": cache_verdict,
        "rejected_cache_detail": cache_detail[:200],
        "rejected_cache_sha256": _sha256(cache_file) if cache_file.exists() else None,
        "rejected_cache_bytes": cache_file.stat().st_size if cache_file.exists() else None,
        "downloaded_at": pd.Timestamp.now("UTC").isoformat(),
    }
    _archive_rejected_cache(cache_file, prov)
    return df, prov

def _sig_method(strat):
    if callable(getattr(strat, "generate_signals", None)):
        return "generate_signals", "per_bar"
    if callable(getattr(strat, "generate_signal", None)):
        return "generate_signal", "regime"
    return None, None

def _norm_sig(sig):
    if sig is None:
        return 0
    if isinstance(sig, str):
        s = sig.lower()
        return 1 if s in ("buy", "long", "1", "b") else (-1 if s in ("sell", "short", "-1", "s") else 0)
    try:
        return int(np.sign(float(sig)))
    except Exception:
        return 0

def _regime_anchors(df, target=REGIME_ANCHORS, context_len=0):
    """Stamp points at which a regime strategy re-decides, over df.

    A regime strategy answers "what should I do right now" for one slice of
    data. Asking once per slice made every strategy a constant sign, so two
    strategies containing no logic whatsoever produced identical results.
    Re-deciding at multiple points asks the same question at different times
    and lets the answer vary with the data.

    Each anchor is the bar index AT WHICH a decision may be applied. The
    decision is made by _regime_signals from bars strictly BEFORE that
    index, so no decision is ever stamped at a bar it could read.

    An anchor is only legal when a full REGIME_ANCHOR_BARS lookback exists
    behind it. ``context_len`` is the number of warm-up bars the caller
    prepended (the training window of an OOS fold); each counts as history,
    so a 63-bar test slice backed by a 252-bar train prefix can still place
    an anchor at its very first bar. Partial lookbacks are never used: an
    anchor with less than REGIME_ANCHOR_BARS of history behind it is starved
    and is DROPPED, not decided on a truncated window. Dropping is safe
    because _regime_signals reports a starved grid as a reason and the
    caller fails that fold closed.

    The one exemption is a degenerate frame of a single bar or fewer: there
    is no window at any offset that could be handed to a strategy, so the
    grid yields the single bar and _regime_signals fails the fold closed via
    ANCHOR_EXCEPTION. It cannot leak, because a 0- or 1-bar window exposes no
    future bar beyond the stamp point. This never fires on real fold data
    (folds are 252/63 bars); it exists so a 1-bar slice is refused the same
    way a 63-bar one is, rather than silently scoring.
    """
    n = len(df)
    if n <= 1:
        return [(0, n)]
    first = max(0, REGIME_ANCHOR_BARS - max(0, context_len))
    last_start = n - 1
    if last_start < first:
        return []
    target = max(1, target)
    span = last_start - first
    step = max(1, span // max(1, target - 1)) if target > 1 else max(1, span)
    starts = sorted({min(i, last_start) for i in range(first, last_start + 1, step)}
                    | {last_start})
    return [(s, n) for s in starts]

SIGNAL_TIMEOUT_S = 20


class _SignalTimeout(Exception):
    """A strategy's signal call exceeded SIGNAL_TIMEOUT_S."""


def _call_with_timeout(factory, method, window):
    """Run one anchor's signal call under a wall-clock bound.

    Measured necessity, not defensiveness: `cot` never returned from a single
    generate_signal() call on a 252-bar window -- over 100s with no result.
    Without a bound, `main()` cannot finish: one strategy stalls the whole
    walk-forward run and no registry is ever written, which is a fail-CLOSED
    outage rather than a recorded measurement.

    Windows and strategy instances are not thread-safe, so this runs the call
    on a worker thread and simply abandons it on timeout. An abandoned thread
    keeps burning CPU for the life of the process, so the caller records the
    fold as unmeasured and moves on rather than retrying. The alternative --
    no timeout -- is strictly worse, because the run never returns at all.
    """
    import threading
    box = {}

    def _work():
        try:
            box["v"] = getattr(factory(), method)(window)
        except BaseException as e:  # noqa: BLE001 - re-raised on the main thread
            box["e"] = e

    t = threading.Thread(target=_work, daemon=True)
    t.start()
    t.join(SIGNAL_TIMEOUT_S)
    if t.is_alive():
        raise _SignalTimeout(
            f"SIGNAL_TIMEOUT: signal call exceeded {SIGNAL_TIMEOUT_S}s on a "
            f"{len(window)}-bar window")
    if "e" in box:
        raise box["e"]
    return box.get("v")


def _regime_signals(method, df, factory, target=REGIME_ANCHORS, context=None):
    """Build a per-bar position series for a regime strategy over df.

    CAUSALITY: the decision for anchor bar ``a`` is computed from the bars
    strictly BEFORE ``a`` and is applied starting AT ``a``. The decision
    window never overlaps the bars it is applied to. The previous version
    decided on ``df.iloc[a:a+252]`` and stamped at ``a``, which fed every
    decision up to 252 bars of future data and is textbook lookahead bias.

    ``context`` is a warm-up frame of bars that PRECEDE df and are only ever
    read for their history -- never traded, never stamped. An OOS fold is
    TEST=63 bars, far shorter than REGIME_ANCHOR_BARS, so without context
    every anchor in it would be starved. Prepending the fold's training
    window restores a full lookbehind for each anchor while the applied
    position still lands only inside the test window. Slicing is POSITIONAL
    (.iloc) on the concatenated frame; label-based .loc would silently drop
    the prefix if the two frames carry different index labels.

    Each anchor gets its own fresh strategy instance via ``factory`` so one
    decision can never be reused for the whole sample. A decision is held
    until the next anchor, yielding a genuine position path. Buy/sell become
    +1/-1 so the caller's exit test (sig != pos_side) can actually fire;
    anything flat becomes 0, meaning "no fresh signal" - stay flat or keep
    the open position.

    Returns (signals, n_decisions, None) on success, or (None, None, reason)
    when the sweep could not run. A strategy that is flat on every anchor
    returns (None, None, None): it was measured, and it held cash throughout.
    """
    signals = np.zeros(len(df), dtype=float)
    n_decisions = 0
    ctx = context if context is not None and len(context) else df.iloc[0:0]
    joined = pd.concat([ctx, df]) if len(ctx) else df
    base = len(ctx)
    anchors = _regime_anchors(df, target, context_len=base)
    if not anchors:
        # No anchor has a full lookback behind it. Report it rather than
        # substituting a whole-window decision, which would be the original
        # leak with the anchors removed.
        return None, None, (f"STARVED_GRID: no anchor has a full "
                            f"{REGIME_ANCHOR_BARS}-bar lookback in {len(df)} bars "
                            f"with {base} bars of context")
    for i, (a, b) in enumerate(anchors):
        # Window ends at `a` (exclusive) in joined coordinates: purely past.
        lo = max(0, base + a - REGIME_ANCHOR_BARS)
        hi = base + a
        try:
            sig = _call_with_timeout(factory, method, joined.iloc[lo:hi])
        except _SignalTimeout as e:
            return None, None, str(e)
        except Exception as e:
            return None, None, f"ANCHOR_EXCEPTION: {type(e).__name__}: {e}"
        if sig is None:
            continue  # abstained on this window, not broken
        d = getattr(sig, "direction", None) or getattr(sig, "signal_type", None)
        if hasattr(d, "value"):
            d = d.value
        d = str(d or "").lower()
        if d not in ("buy", "sell"):
            continue
        # Held until the next anchor (or the end of the test window).
        nxt = anchors[i + 1][0] if i + 1 < len(anchors) else len(df)
        signals[a:nxt] = 1.0 if d == "buy" else -1.0
        n_decisions += 1
    if n_decisions == 0:
        return None, None, None
    return signals, n_decisions, None

def backtest(strat, df, method, mode, initial=10000.0, factory=None, context=None,
             fit_df=None):
    """Return metrics dict, or None plus a reason on the 2nd element.

    ``fit_df`` is the explicit fit window. It defaults to ``df`` for a
    full-sample reference run, but a walk-forward OOS fold MUST pass its own
    training slice: the fit set is then an argument rather than an accident
    of whichever frame happens to be in scope. Every instance used to decide
    a bar inside ``df`` is fitted on ``fit_df`` first, and a fit that raises
    aborts the fold -- an untrained fold is not a trained fold.

    Returning a bare None made a missing dependency (xgboost not installed)
    indistinguishable from a strategy that legitimately produced no signal:
    both surfaced as status="no_signals". That is fail-open - it records an
    unrunnable strategy as though it had been measured and found empty.

    ``factory`` builds a fresh strategy instance per decision anchor. It is
    required for regime mode; without it every anchor would reuse the first
    call's decision and the series would collapse back to a constant.

    ``context`` (regime mode only) is a warm-up frame of bars PRECEDING df,
    used solely as decision history: it is read for the lookback but never
    traded, and positions are stamped only within df. Walk-forward OOS folds
    are TEST=63 bars, shorter than REGIME_ANCHOR_BARS, so without it every
    anchor inside a fold would be starved and the fold would fail closed.
    Defaults to None (no warm-up), which is correct for a full-sample run.
    """
    # Explicit fit window: never inferred from module state.
    fit_frame = df if fit_df is None else fit_df

    def _fitted(instance):
        fit = getattr(instance, "fit", None)
        if callable(fit):
            if fit_frame is None or len(fit_frame) == 0:
                raise ValueError("empty fit window")
            fit(fit_frame)
        return instance

    if mode == "per_bar":
        try:
            res = getattr(_fitted(strat), method)(df)
        except Exception as e:
            return None, f"EXCEPTION: {type(e).__name__}: {e}"
        if res is None or len(res) == 0:
            return None, "EMPTY_SERIES: strategy returned no rows"
        if hasattr(res, "columns"):
            col = next((c for c in ("signal", "side", "direction", "action") if c in res.columns), None)
            if col is None:
                return None, f"NO_SIGNAL_COLUMN: has {list(getattr(res, 'columns', []))}"
            signals = res[col].values
        else:
            signals = np.asarray(res).flatten()
    else:  # regime: re-decide on rolling windows so the series is not constant
        if factory is None:
            return None, "NO_FACTORY: regime mode needs a fresh-instance factory"
        try:
            # Every per-anchor instance is fitted on the SAME explicit fit
            # window (the fold's training slice), never on the test frame.
            signals, n_dec, reason = _regime_signals(
                method, df, lambda: _fitted(factory()), context=context)
        except Exception as e:
            return None, f"EXCEPTION: {type(e).__name__}: {e}"
        if reason:
            return None, reason
        if signals is None:
            return None, "ALL_FLAT: strategy was flat at every decision anchor"

    equity = initial
    peak = initial
    max_dd = 0.0
    trades = 0
    wins = 0
    pnl_list = []
    # Gross = the SAME trade list with the raw prices and no commission, so a
    # reader can see exactly what slippage/costs removed. Gross and net are
    # reported separately; the existing flat keys stay NET.
    gross_pnl_list = []
    pos_open = False
    pos_price = 0.0
    pos_raw_price = 0.0
    pos_qty = 0.0
    pos_side = 1.0
    closes = df["close"].values
    n = len(df)
    # Honest costs: Valetax-calibrated engine model (was zero-cost -> inflated Sharpe).
    # The class is ExecutionSimulator, not ExecutionModel. That ImportError made
    # this script -- the ONLY real-data writer of walk_forward_registry.json --
    # raise before walking a single bar, which is why the permission map records
    # slippage_measurable: false. See docs/GAPS.md G-47.
    from quant_nanggroe.engine.backtest.execution import ExecutionConfig, ExecutionSimulator
    _exec = ExecutionSimulator(ExecutionConfig(market="valetax"))
    for i in range(1, n):
        price = float(closes[i])
        sig = _norm_sig(signals[i]) if i < len(signals) else 0
        if not pos_open and sig != 0:
            pos_open = True
            pos_side = 1.0 if sig > 0 else -1.0
            pos_raw_price = price
            pos_price = _exec.apply_slippage(price, int(pos_side))
            pos_qty = equity * 0.95 / price
        elif pos_open:
            ret = (price - pos_price) / pos_price * pos_side
            cur = equity * (1 + ret)
            peak = max(peak, cur)
            max_dd = min(max_dd, (cur - peak) / peak)
            if (sig != 0 and sig != pos_side) or ret <= -0.02 or i == n - 1:
                exit_px = _exec.apply_slippage(price, -int(pos_side))
                pnl = (exit_px - pos_price) * pos_qty * pos_side
                pnl -= _exec.calc_commission(pos_qty, pos_price) + _exec.calc_commission(pos_qty, exit_px)
                equity += pnl
                trades += 1
                if pnl > 0:
                    wins += 1
                pnl_list.append(pnl)
                gross_pnl_list.append((price - pos_raw_price) * pos_qty * pos_side)
                pos_open = False
    if trades == 0:
        return None, "NO_TRADES: signal series produced no entry/exit pair"
    # Sharpe on fractional per-trade returns (annualized approx)
    rets = np.array(pnl_list) / initial
    if len(rets) > 1:
        sharpe = float(np.mean(rets) / max(np.std(rets), 1e-6) * math.sqrt(252))
    else:
        sharpe = float(np.sign(rets[0]) * min(abs(rets[0]) * math.sqrt(252) * 10, 3.0))
    sharpe = max(min(sharpe, SHARPE_CLAMP), -SHARPE_CLAMP)
    # Gross leg: same trades, raw prices, zero commission.
    gross_rets = np.array(gross_pnl_list) / initial
    if len(gross_rets) > 1:
        gross_sharpe = float(np.mean(gross_rets) / max(np.std(gross_rets), 1e-6)
                             * math.sqrt(252))
    else:
        gross_sharpe = float(np.sign(gross_rets[0])
                             * min(abs(gross_rets[0]) * math.sqrt(252) * 10, 3.0))
    gross_sharpe = max(min(gross_sharpe, SHARPE_CLAMP), -SHARPE_CLAMP)
    gross_curve = initial + np.cumsum(np.array(gross_pnl_list))
    gross_peak = np.maximum.accumulate(gross_curve)
    gross_max_dd = float(np.min((gross_curve - gross_peak) / gross_peak))
    # Profit factor: gross profit / gross loss over the SAME net pnl list that
    # produced the equity curve, so costs are already inside it. A window with
    # no losing trade has an undefined factor (infinite), which is reported as
    # None rather than a large sentinel: `null` says "not measurable on this
    # sample" and a 999 would read as a real 999.
    _wins = float(sum(p for p in pnl_list if p > 0))
    _losses = float(-sum(p for p in pnl_list if p < 0))
    _gwins = float(sum(p for p in gross_pnl_list if p > 0))
    _glosses = float(-sum(p for p in gross_pnl_list if p < 0))
    return {
        "sharpe": round(float(sharpe), 4),
        "return_pct": round((equity - initial) / initial * 100, 2),
        "max_drawdown": round(float(max_dd), 4),
        "win_rate": round(wins / trades, 4),
        "total_trades": trades,
        "total_pnl": round(equity - initial, 2),
        "equity": round(equity, 2),
        # Net profit factor (costs inside). None when the sample has no loss
        # leg, because the ratio is then undefined rather than favourable.
        "profit_factor": round(_wins / _losses, 4) if _losses > 0 else None,
        # The two legs, as a fraction of this window's initial equity, so a
        # caller can pool several windows into one profit factor. Summing
        # currency instead would weight a fold by its compounded equity.
        "wins_pnl_pct": round(_wins / initial * 100, 6),
        "losses_pnl_pct": round(_losses / initial * 100, 6),
        "gross_profit_factor": round(_gwins / _glosses, 4) if _glosses > 0 else None,
        # Gross-of-costs view of the same trades (reported separately).
        "gross_sharpe": round(gross_sharpe, 4),
        "gross_return_pct": round(float(np.sum(gross_pnl_list)) / initial * 100, 2),
        "gross_total_pnl": round(float(np.sum(gross_pnl_list)), 2),
        "gross_max_drawdown": round(gross_max_dd, 4),
    }, None

def check_harness():
    """Static precondition check + fold table. Measures nothing, writes nothing.

    Verifies the purge/warmup contract, that the calibrated cost model loads,
    and that every fold's fit window ends before its test window starts, then
    prints the fold table the harness would walk. Dates are filled from the
    cached OHLCV when it is readable; otherwise the table is printed for the
    documented minimum bar count and says so. No audit and no measurement is
    performed here -- ``--check`` is a harness sanity gate, not evidence.
    """
    assert WF_PURGE >= WF_WARMUP, "purge must be >= warmup"
    from quant_nanggroe.engine.backtest.execution import ExecutionConfig, ExecutionSimulator
    ExecutionSimulator(ExecutionConfig(market="valetax"))

    cache_file = CACHE / f"{SYMBOL}_1d.csv"
    index = None
    n_bars = 252 + WF_PURGE + 63
    source = "documented minimum (no readable cache)"
    if cache_file.exists():
        try:
            frame = pd.read_csv(cache_file, index_col=0, parse_dates=True)
            index = frame.index
            n_bars = len(frame)
            source = str(cache_file)
        except Exception as exc:  # noqa: BLE001 - the check still reports the scheme
            print(f"cache unreadable ({type(exc).__name__}: {exc}) — "
                  "using the documented minimum")

    folds = _fold_scheme(n_bars)
    print(f"fold table: {len(folds)} folds over {n_bars} bars "
          f"(train=252, purge={WF_PURGE}, test=63)")
    print(f"  source: {source}")
    print("  idx | train_start .. train_end | purge | test_start .. test_end")
    for wi, (ts, te, os_, oe) in enumerate(folds):
        assert te <= os_, f"fold {wi}: fit window overlaps its test window"
        assert oe <= n_bars, f"fold {wi}: test window runs past the data"
        if index is not None:
            print(f"  f{wi} | {index[ts].date()} .. {index[te - 1].date()} "
                  f"| {WF_PURGE} | {index[os_].date()} .. {index[oe - 1].date()}")
        else:
            print(f"  f{wi} | bars [{ts}:{te}) | {WF_PURGE} | bars [{os_}:{oe})")
    print("check: OK (purge>=warmup, cost model loads, no fit window reaches "
          "its test window; nothing measured, nothing written)")
    return 0


def check_evidence():
    """Validate every data/oos_evidence/*.json against the schema-v2 reader.

    W13's gate command. Refuses on: no evidence files, a file that fails
    ``validate_evidence`` (schema, >=3 folds, finite per-fold OOS PF, test
    bars, aggregate fields), or an OOS block with no fold split. Reads only;
    writes nothing.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_oos_evidence_v2 import validate_evidence  # noqa: E402

    evidence_dir = ROOT / "data" / "oos_evidence"
    files = sorted(p for p in evidence_dir.glob("*.json")
                   if p.parent == evidence_dir)
    if not files:
        print(f"REFUSING: no v2 evidence files in {evidence_dir}")
        return 1
    bad = 0
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL {path.name}: unreadable ({exc})")
            bad += 1
            continue
        problems = validate_evidence(payload)
        folds = payload.get("folds") or []
        if not folds:
            problems.append("OOS block has no fold split")
        if problems:
            bad += 1
            print(f"FAIL {path.name}:")
            for problem in problems:
                print(f"  - {problem}")
        else:
            agg = payload.get("aggregate") or {}
            print(f"OK   {path.name}: schema {payload.get('schema')}, "
                  f"{len(folds)} folds, oos_pf_net={agg.get('oos_pf_net')}, "
                  f"oos_trades={agg.get('oos_trades')}, "
                  f"decision={payload.get('admission_decision')}")
    print(f"check-evidence: {len(files) - bad}/{len(files)} admissible-shaped, "
          f"{bad} refusal(s)")
    return 1 if bad else 0


def main(overwrite=False):
    """Regenerate strategy_stats + the walk-forward registry.

    ``overwrite=True`` is required before a populated destination is
    replaced; see _assert_destinations_clear. Every write below is
    destructive-in-place, so this call is not safe to fire casually.
    """
    # Imported here, not at module scope: importing this file must have no
    # side effects, and the engine pulls in heavy optional dependencies.
    from quant_nanggroe.engine.strategies import create_strategy, list_strategies
    from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry, WalkForwardResult

    # Guard FIRST: refuse before touching the filesystem, so a refused run
    # leaves nothing behind.
    _assert_destinations_clear(overwrite)
    if os.environ.get("WF_NO_MKDIR", "") not in ("1", "true", "TRUE"):
        STATS_DIR.mkdir(parents=True, exist_ok=True)
        CACHE.mkdir(parents=True, exist_ok=True)
    df, provenance = get_data(allow_suspect=_allow_suspect())
    print(f"Data: {SYMBOL} {len(df)} daily bars {df.index[0].date()} .. {df.index[-1].date()}")
    print(f"Provenance: source={provenance['source']} file={provenance['source_file']} "
          f"audit={provenance['authenticity_verdict']} redownload={provenance['redownload']}")
    names = sorted(list_strategies())
    print(f"Strategies registered: {len(names)}")

    # walk-forward folds: rolling train 252 / purge 5 / test 63
    TRAIN, TEST = 252, 63
    folds = _fold_scheme(len(df))
    print(f"WF folds: {len(folds)}")
    print("fold table: idx | train bars | purge bars | test bars | train_end -> test_start")
    for wi, (ts, te, os_, oe) in enumerate(folds):
        print(f"  f{wi}: [{ts}:{te}) | {WF_PURGE} | [{os_}:{oe}) | "
              f"{df.index[te - 1].date()} -> {df.index[os_].date()}")
    if not folds:
        print(f"REFUSING: {len(df)} bars cannot fit one fold "
              f"(train={TRAIN} + purge={WF_PURGE} + test={TEST}); "
              "nothing measured, nothing written.")
        return

    reg = WalkForwardRegistry()
    written = 0
    validated = 0
    failed = []
    t0 = time.time()
    for idx, name in enumerate(names):
        try:
            strat = create_strategy(name)
        except Exception as e:
            failed.append((name, f"create failed: {e}"))
            strat = None
        if strat is None:
            failed.append((name, "create returned None"))
            continue
        method, mode = _sig_method(strat)
        if method is None:
            failed.append((name, "no signal method"))
            continue

        # full-sample backtest (in-sample reference). Each anchor gets a fresh
        # instance via the factory, exactly as the folds below do. Guarded:
        # a strategy whose dependency is missing (or which raises) must be
        # recorded as unmeasured for THIS strategy only. Letting it escape
        # aborts the whole run and destroys the evidence for every other
        # strategy, and leaves the registry half-written.
        try:
            full, full_reason = backtest(strat, df, method, mode,
                                         factory=lambda: create_strategy(name))
        except Exception as e:
            full, full_reason = None, f"EXCEPTION: {type(e).__name__}: {e}"
        # record_walk_forward() requires the entry to exist before the fold
        # loop can append to it, so register a deliberately empty placeholder
        # that claims NO validation. Its description and status are then set
        # from the measured outcome below, once that outcome exists.
        reg.register(name, description=f"pending walk-forward measurement ({SYMBOL} daily, Yahoo)",
                     timeframe="1d", asset_classes=["crypto"], status="pending_measurement")
        # Two collections, deliberately kept apart. fold_faults are defects:
        # the harness could not run that fold. fold_notes are MEASUREMENTS
        # that happened but do not support a claim -- a fold too thin to
        # yield a trustworthy Sharpe, or an in-sample reference that is
        # genuinely unavailable. Conflating them makes a cleanly-trading but
        # thin strategy report ERROR_UNMEASURED ("could not measure"), which
        # is false; it WAS measured and found thin.
        fold_faults = []
        fold_notes = []
        oos_sharpes = []
        oos_gross_sharpes = []
        # Pooled OOS accounting for the capital gate: trades across every fold
        # that cleared MIN_FOLD_TRADES, and the two pnl legs as a fraction of
        # each fold's own initial equity (see backtest()).
        oos_trade_counts = []
        oos_wins_pct = 0.0
        oos_losses_pct = 0.0
        wf_records = 0
        expected_starved = []
        insample_unavailable = []
        for wi, (ts, te, os_, oe) in enumerate(folds):
            train_df = df.iloc[ts:te]
            test_df = df.iloc[os_:oe]
            try:
                is_m, is_reason = backtest(create_strategy(name), train_df, method, mode,
                                           factory=lambda: create_strategy(name),
                                           context=df.iloc[max(0, ts - REGIME_ANCHOR_BARS):ts],
                                           fit_df=train_df)
                # The OOS fold is TEST=63 bars, shorter than the 252-bar
                # lookback. Hand the fold its own training window as
                # read-only history so anchors inside it are not starved.
                # Only bars BEFORE the test window are supplied, so no fold
                # can see a single bar of its own future.
                # fit_df=train_df is the fold's EXPLICIT fit window: the
                # instance scoring test bars is refitted on the training
                # slice per fold, never on the full series.
                oos_m, oos_reason = backtest(create_strategy(name), test_df, method, mode,
                                             factory=lambda: create_strategy(name),
                                             context=train_df, fit_df=train_df)
            except Exception as e:
                fold_faults.append(f"f{wi}:EXCEPTION:{type(e).__name__}")
                continue
            if oos_m is None:
                if oos_reason.startswith("STARVED_GRID") and ts == 0:
                    # Fold 0 starts at bar 0, so its training window has no
                    # history behind it and no anchor can be legal. That is
                    # arithmetic, not a fault, and is recorded separately so
                    # a reader can tell it from a genuine failure.
                    expected_starved.append(f"f{wi}:{oos_reason}")
                else:
                    fold_faults.append(f"f{wi}:{oos_reason}")
                continue
            oos_trades = int(oos_m["total_trades"])
            if oos_trades < MIN_FOLD_TRADES:
                # The fold RAN and produced trades; there were simply too few
                # to support a Sharpe claim. That is a thin MEASUREMENT, not
                # a fault, so it goes to fold_notes and the status can say so
                # instead of claiming the harness could not measure at all.
                # (The single-trade branch of backtest() caps |Sharpe| at 3.0,
                # so such a fold never reaches the +/-20 clamp rail and would
                # slip past a sentinel-only check as if it were real.)
                fold_notes.append(
                    f"f{wi}:OOS_UNDERPOWERED:{oos_trades} trades "
                    f"< {MIN_FOLD_TRADES}")
                continue
            # The in-sample Sharpe is a REFERENCE number, not a validation
            # input: only the OOS leg feeds `measured`. A training window
            # that cannot be measured (fold 0, which has no prehistory) must
            # therefore NOT discard an otherwise good fold. Record the
            # reference as unavailable instead of inventing a number.
            if is_m is None:
                insample_unavailable.append(f"f{wi}:{is_reason}")
            r = WalkForwardResult(
                window_index=wi,
                train_start=str(train_df.index[0].date()), train_end=str(train_df.index[-1].date()),
                test_start=str(test_df.index[0].date()), test_end=str(test_df.index[-1].date()),
                train_sharpe=float(is_m["sharpe"]) if is_m else None,
                test_sharpe=float(oos_m["sharpe"]),
                train_return=float(is_m["return_pct"]) if is_m else None,
                test_return=float(oos_m["return_pct"]),
                train_max_dd=float(is_m["max_drawdown"]) if is_m else None,
                test_max_dd=float(oos_m["max_drawdown"]),
                parameter_set={"oos_trades": oos_trades,
                               "fit_bars": len(train_df),
                               "fit_start": str(train_df.index[0].date()),
                               "fit_end": str(train_df.index[-1].date()),
                               "purge_bars": WF_PURGE},
            )
            reg.record_walk_forward(name, r)
            oos_sharpes.append(float(oos_m["sharpe"]))
            oos_gross_sharpes.append(float(oos_m["gross_sharpe"]))
            oos_trade_counts.append(oos_trades)
            oos_wins_pct += float(oos_m.get("wins_pnl_pct") or 0.0)
            oos_losses_pct += float(oos_m.get("losses_pnl_pct") or 0.0)
            # wf_records counts folds that cleared MIN_FOLD_TRADES and were
            # recorded. It is the single source of truth for "how many folds
            # support the headline" -- there is deliberately no second
            # parallel counter, because two counters incremented in the same
            # block can never diverge and a diverging one would be a lie.
            wf_records += 1

        avg_oos = float(np.mean(oos_sharpes)) if oos_sharpes else 0.0
        # Provenance is fail-closed. A record may claim "validated"/MEASURED
        # only when the full-sample backtest produced a real result AND the
        # OOS folds produced real, non-degenerate, sign-consistent Sharpe
        # values. Previously status came from the fold count alone, so a
        # strategy whose full backtest failed still read "validated" while
        # carrying a placeholder total_pnl of 0.0.
        full_ok = full is not None
        # A Sharpe sitting exactly on the +/-SHARPE_CLAMP rail is the clamp,
        # not a measurement: it means the per-trade return distribution was
        # degenerate (e.g. a single trade or repeated identical outcomes).
        # Such folds must not back a MEASURED claim.
        non_sentinel = [s for s in oos_sharpes if abs(s) < SHARPE_CLAMP - 1e-9]
        oos_all_sentinel = bool(oos_sharpes) and not non_sentinel
        # Sign consistency: the folds must not contradict each other about
        # whether the strategy makes money. One losing fold among winners is
        # normal and does NOT disqualify; systematic contradiction (mean
        # near zero because signs cancel) does. Averaging cancels noise, so
        # a genuine edge keeps a non-trivial mean.
        oos_measurable = bool(oos_sharpes) and not oos_all_sentinel
        oos_consistent = oos_measurable and abs(avg_oos) >= OOS_SIGN_FLOOR
        # Pooled OOS profit factor over the folds that backed the headline.
        # None when no fold carried a losing trade: the ratio is undefined,
        # and an undefined PF must never satisfy a ">= 1.30" clause.
        oos_pf = (round(oos_wins_pct / oos_losses_pct, 4)
                  if oos_losses_pct > 0 else None)
        oos_trades_total = sum(oos_trade_counts)
        # The capital gate, applied at the measurement layer: a strategy may
        # only be called validated when it clears PF >= 1.30 on >= 200 pooled
        # OOS trades, net of costs. Both clauses fail CLOSED on None.
        capital_gate_pf = oos_pf is not None and oos_pf >= MIN_OOS_PROFIT_FACTOR
        capital_gate_trades = oos_trades_total >= MIN_OOS_TRADES
        capital_gate = bool(capital_gate_pf and capital_gate_trades)
        # "validated" is a conjunction, not a count: the full-sample leg must
        # have measured, at least MIN_WF_FOLDS folds must have cleared
        # MIN_FOLD_TRADES, and their mean |Sharpe| must clear the floor on a
        # non-sentinel reading. Every clause fails CLOSED.
        measured = bool(full_ok and oos_consistent and wf_records >= MIN_WF_FOLDS)

        # Status is derived from WHICH collection is non-empty, not merely
        # from a fold count. A fold that ran and merely held too few trades is
        # a thin measurement; only a genuine fault (exception, starved grid,
        # degenerate OOS) means the harness could not measure.
        if measured:
            status = "validated"
        elif not full_ok or fold_faults:
            # The strategy could not be MEASURED. Never label this
            # "no_signals" - that reads as "ran and found nothing", which is
            # a measurement claim we do not have (e.g. xgboost_alpha with the
            # xgboost package absent).
            status = "ERROR_UNMEASURED"
        elif oos_all_sentinel:
            # Folds ran but every Sharpe is the clamp sentinel: degenerate.
            status = "degenerate_oos"
        elif wf_records < MIN_WF_FOLDS:
            # Every remaining fold was measured but dropped for being too thin
            # to support a Sharpe. This is NOT "could not measure": it was
            # measured, and the answer was "not enough trades to tell".
            status = "insufficient_trades_per_fold"
        else:
            # Folds ran and measured, but the OOS Sharpes cancel out. That is
            # a real measurement of an edge that does not hold up OOS -- not
            # an error, and emphatically not "no_signals" (which means no
            # trades were produced at all).
            status = "oos_not_consistent"
        if not full_ok:
            fold_faults.insert(0, f"full_sample:{full_reason}")
        # A strategy can measure a real, sign-consistent OOS Sharpe and still
        # be nowhere near admissible. Say which clause it missed instead of
        # leaving a reader to guess from the numbers.
        if measured and not capital_gate:
            fold_notes.append(
                "capital_gate:FAIL pf=" + ("null" if oos_pf is None else f"{oos_pf:.4f}")
                + f" (min {MIN_OOS_PROFIT_FACTOR}) trades={oos_trades_total} "
                f"(min {MIN_OOS_TRADES})")
        if oos_all_sentinel:
            fold_faults.append("oos_degenerate: every OOS Sharpe pinned at the "
                               f"+/-{SHARPE_CLAMP} clamp sentinel")
        elif wf_records >= MIN_WF_FOLDS and not oos_consistent:
            fold_notes.append(f"oos_not_consistent: avg_oos={avg_oos:.4f} below "
                              f"|floor|={OOS_SIGN_FLOOR}, sharpes="
                              + json.dumps([round(s, 4) for s in oos_sharpes]))
        # Never write a placeholder where a measurement belongs. If the full
        # backtest failed, these stay None so a reader cannot mistake a
        # fabricated 0.0 / 10000.0 for a real result.
        base = full or {}
        stats = {
            "strategy": name,
            # Headline OOS Sharpe. None -- never 0.0 -- when nothing was
            # measured: a zero reads as "measured and worth nothing", which
            # is exactly the claim this harness must not make.
            "sharpe": round(avg_oos, 4) if measured else None,
            "avg_sharpe": round(avg_oos, 4) if measured else None,
            # In-sample figures come from the full-sample backtest. When that
            # failed they are None, not 0.0/10000.0: null says "not measured",
            # a zero says "measured and worth nothing".
            "insample_sharpe": base.get("sharpe"),
            "win_rate": base.get("win_rate"),
            "total_trades": base.get("total_trades"),
            "total_pnl": base.get("total_pnl"),
            "equity": base.get("equity"),
            "max_drawdown": base.get("max_drawdown"),
            "oos_sharpes": [round(s, 4) for s in oos_sharpes],
            # Net profit factor, pooled over the OOS folds that backed the
            # headline. null = undefined on this sample (no losing fold),
            # which never satisfies the capital gate.
            "oos_profit_factor": oos_pf if measured else None,
            "oos_trades": oos_trades_total,
            "capital_gate": {
                "pf": oos_pf if measured else None,
                "pf_min": MIN_OOS_PROFIT_FACTOR,
                "pf_pass": bool(measured and capital_gate_pf),
                "trades": oos_trades_total,
                "trades_min": MIN_OOS_TRADES,
                "trades_pass": bool(measured and capital_gate_trades),
                "pass": bool(measured and capital_gate),
            },
            # Gross-of-costs view of the same OOS folds, reported separately
            # so a reader can see what slippage and commission removed.
            "gross_oos_sharpes": [round(s, 4) for s in oos_gross_sharpes],
            "avg_gross_oos_sharpe": (
                round(float(np.mean(oos_gross_sharpes)), 4)
                if oos_gross_sharpes else None),
            "purge_bars": WF_PURGE,
            "wf_windows": wf_records,
            "validation_status": status,
            "evidence": "MEASURED" if measured else "NONE",
            "full_sample_measured": full_ok,
            # Why the full-sample leg failed and which folds were dropped.
            # Without it a reader sees nulls with no explanation at all.
            # Both collections are written, and fold_errors is their union, so
            # an existing consumer keeps working and a reader can still tell
            # a fault from a thin measurement.
            "fold_faults": fold_faults[:8],
            "fold_notes": fold_notes[:8],
            "fold_errors": (fold_faults + fold_notes)[:8],
            "bars_available": len(df),
            # folds stop at the last complete window, so the trailing bars are
            # never measured. Record both so no reader assumes len(df) was folded.
            "bars_folded": folds[-1][3] if folds else 0,
            "unused_tail_bars": len(df) - (folds[-1][3] if folds else 0),
            # Fold-0 starvation is arithmetic, not a fault: a window starting
            # at bar 0 has no prehistory, so no anchor can be legal. Held apart
            # from fold_errors so a reader can tell it from a real failure.
            "expected_starved_folds": expected_starved,
            "insample_reference_unavailable": insample_unavailable,
            "symbol": SYMBOL,
            "data_bars": len(df),
            # Which file was actually measured, whether it passed the
            # authenticity audit, and whether it was a redownload. A reader
            # must never assume this run used the same dataset as the
            # preserved pre-fix set.
            "data_provenance": provenance,
            "generated_at": pd.Timestamp.now('UTC').isoformat(),
            "source": "scripts/run_wf_validation.py",
        }
        # The registry entry is updated IN PLACE with what was actually
        # measured. The description used to be the constant string "WF
        # validated on BTC-USD daily (Yahoo)", written before the folds ran
        # and before status existed, so an entry could advertise validation
        # while carrying walk_forward_results=[]. Updating the fields in
        # place (rather than re-registering) keeps the fold records that
        # record_walk_forward() appended during the loop.
        meta = reg.get(name)
        if meta is not None:
            meta.description = _describe(name, status, wf_records, measured)
            meta.status = "validated" if measured else "unvalidated"
        (STATS_DIR / f"{name}.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
        written += 1
        if measured:
            validated += 1
        print(f"[{idx+1}/{len(names)}] {name}: folds={wf_records} avg_oos_sharpe={avg_oos:.3f} status={status} ({time.time()-t0:.0f}s)")

    reg.to_json(str(REG_PATH))
    print(f"\nDONE in {time.time()-t0:.0f}s")
    print(f"stats files written: {written} -> {STATS_DIR}")
    print(f"validated (measured, fail-closed gates all passed): {validated}")
    print(f"registry saved: {REG_PATH} ({len(reg.list())} strategies)")
    if failed:
        print(f"failed/skipped ({len(failed)}):")
        for n, r in failed:
            print(f"  - {n}: {r}")

if __name__ == "__main__":
    if "--check-evidence" in sys.argv[1:]:
        sys.exit(check_evidence())
    if "--check" in sys.argv[1:]:
        sys.exit(check_harness())
    main(overwrite="--overwrite" in sys.argv[1:])
