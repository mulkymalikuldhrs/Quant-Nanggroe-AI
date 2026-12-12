#!/usr/bin/env python
"""Build schema-v2 out-of-sample evidence with real walk-forward folds.

Why v2 exists
-------------
The v1 files in ``data/oos_evidence/`` are a single chronological split: one
in-sample block, one out-of-sample block, one profit factor. A single OOS block
cannot distinguish "the edge holds" from "this particular period was kind", and
T4.2 requires evidence that carries the fold structure the walk-forward actually
used. v2 records every fold, the bars each fold covered, and per-fold net
profits and losses, so the aggregate is recomputable from the file rather than
asserted by it.

What is measured
----------------
For each strategy, a signal series is generated once over the cached OHLCV, bar
by bar, each bar seeing only its own past (``df[:i+1]``). Signals are
parameterless for these strategies, so there is nothing to fit; the in-sample
block is recorded only to report walk-forward efficiency.

Trades are then simulated per fold with entry at the NEXT bar's open after the
signal bar (a signal computed at bar i can only be filled at i+1), and exit on
stop loss (2%), take profit (4%), signal flip, or the last bar of the fold's
test window. PnL is fractional return on the entry price. Costs are charged on both sides using the same valetax model as the
v1 producer. A trade belongs to the fold whose test window contains its *entry*
bar; a trade opened in train and still open when the test window starts is not
counted as OOS.

Verdict
-------
``GATE_PASSED`` only when the aggregate net profit factor is >= 1.30 and the
aggregate OOS trade count is >= 200 (``CANONICAL.md`` admission gates). Anything
else is ``GATE_FAILED``. Evidence is a measurement, not an admission: nothing
here edits ``trading_permission.json``.

Run:  .venv\\Scripts\\python.exe scripts/build_oos_evidence_v2.py [--write]
Without ``--write`` the files are measured and printed but not persisted.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv  # noqa: E402
from quant_nanggroe.engine.strategies.amihud_reversal import AmihudReversalStrategy  # noqa: E402
from quant_nanggroe.engine.strategies.hawkes_momentum import HawkesMomentumStrategy  # noqa: E402
from quant_nanggroe.engine.strategies.vol_managed_momentum import VolManagedMomentumStrategy  # noqa: E402

SCHEMA = "qna.oos_evidence.v2"
DATA_CSV = REPO / "data" / "cached_ohlcv" / "BTC-USD_1h.tradeable.csv"
EVIDENCE_DIR = REPO / "data" / "oos_evidence"

PROVENANCE_SUFFIX = ".provenance.json"

COMMISSION_RATE = 3e-05
SLIPPAGE_BPS = 1.0
PER_SIDE_COST = SLIPPAGE_BPS / 10_000.0 + COMMISSION_RATE
STOP_LOSS_PCT = 2.0
TAKE_PROFIT_PCT = 4.0

MIN_FOLDS = 3
MIN_OOS_PF = 1.30
MIN_OOS_TRADES = 200

STRATEGIES = {
    "vol_managed_momentum": VolManagedMomentumStrategy,
    "hawkes_momentum": HawkesMomentumStrategy,
    "amihud_reversal": AmihudReversalStrategy,
}


def _sha256_file(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def stamp_provenance(csv_path: Path) -> dict:
    """Write the identity sidecar for a cache file.

    This records what can be measured locally (sha256, rows, range, mtime).
    It does NOT claim a venue or an external source: `venue_provenance` stays
    UNVERIFIED until an ingest gate proves it, and such a dataset is marked
    inadmissible.
    """
    df = read_ohlcv_csv(csv_path, require_single_instrument=True)
    payload = {
        "schema": "qna.ohlcv_provenance.v1",
        "path": str(csv_path),
        "sha256": _sha256_file(csv_path),
        "rows": int(len(df)),
        "first_bar": str(df["date"].iloc[0]),
        "last_bar": str(df["date"].iloc[-1]),
        "venue_provenance": "UNVERIFIED",
        "synthetic_volume": "UNKNOWN",
        "admission_eligible": False,
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
    }
    csv_path.with_name(csv_path.name + PROVENANCE_SUFFIX).write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    return payload


def verify_provenance(csv_path: Path) -> dict:
    """Refuse a cache file whose identity sidecar is absent or mismatched."""
    sidecar = csv_path.with_name(csv_path.name + PROVENANCE_SUFFIX)
    if not sidecar.exists():
        raise SystemExit(f"REFUSED: no provenance sidecar for {csv_path}")
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"REFUSED: unreadable provenance sidecar {sidecar}: {exc}")
    if payload.get("sha256") != _sha256_file(csv_path):
        raise SystemExit(f"REFUSED: sha256 mismatch for {csv_path}")
    return payload


def apply_costs(price: float, side: str) -> float:
    return price * (1.0 + PER_SIDE_COST) if side.upper() == "BUY" else price * (1.0 - PER_SIDE_COST)


def warmup_bars(strategy) -> int:
    need = max(int(getattr(strategy, "lookback", 60)), 10)
    for attr in ("vol_lookback", "spike_lookback"):
        need = max(need, int(getattr(strategy, attr, 0)) + 5)
    return need + 10


def fold_layout(n_bars: int, warmup: int, folds: int = MIN_FOLDS) -> list[dict]:
    """Chronological folds with an expanding train block and a purge gap.

    The first fold's train ends where its test begins minus ``warmup`` bars.
    Every later fold keeps the same test width and grows its train window to
    the previous test block's end minus the purge, so a fold never sees bars
    from its own test window during training.
    """
    usable = n_bars - warmup
    if usable < (folds + 1) * 100:
        raise SystemExit(f"not enough bars for {folds} folds: usable={usable}")
    test_size = usable // (folds * 2)
    first_test = warmup + usable // 2
    layout = []
    for k in range(folds):
        test_start = first_test + k * test_size
        test_end = test_start + test_size if k < folds - 1 else n_bars
        if test_end - test_start < 50:
            raise SystemExit("fold test window too small")
        layout.append({
            "index": k,
            "train": {"start_bar": warmup, "end_bar": test_start - warmup},
            "test": {"start_bar": test_start, "end_bar": test_end},
        })
    return layout


def signals_for(strategy, df: pd.DataFrame, symbol: str) -> list[str]:
    """One direction per bar, each computed from that bar's own past only."""
    out: list[str] = []
    for i in range(len(df)):
        sig = strategy.generate_signal(df.iloc[max(0, i - 500): i + 1], symbol=symbol)
        out.append(getattr(sig.direction, "value", str(sig.direction)))
    return out


def simulate(df: pd.DataFrame, signals: list[str], name: str, start: int, end: int,
             warm: int) -> list[dict]:
    """Bar-by-bar simulation over [warm, end); returns closed trades.

    A signal computed at bar ``i``'s close is executable no earlier than bar
    ``i+1``'s open. Entering at bar ``i``'s close while the signal used that
    same bar's close is look-ahead: the decision and the fill would share the
    price that produced the decision. So the loop carries a one-bar pending
    signal and enters at the next bar's open.
    """
    trades: list[dict] = []
    position: dict | None = None
    pending: str | None = None
    for i in range(warm, end):
        bar = df.iloc[i]
        close, high, low = float(bar["close"]), float(bar["high"]), float(bar["low"])
        sig = signals[i]
        if position is None:
            if pending in ("BUY", "SELL"):
                exec_entry = apply_costs(float(bar["open"]), pending)
                long = pending == "BUY"
                position = {
                    "entry_bar": i, "entry_price": float(bar["open"]), "exec_entry": exec_entry,
                    "side": "LONG" if long else "SHORT",
                    "sl": exec_entry * (1 - STOP_LOSS_PCT / 100 if long else 1 + STOP_LOSS_PCT / 100),
                    "tp": exec_entry * (1 + TAKE_PROFIT_PCT / 100 if long else 1 - TAKE_PROFIT_PCT / 100),
                }
            pending = sig if sig in ("BUY", "SELL") else None
            if position is None:
                continue
        long = position["side"] == "LONG"
        exit_price = None
        if long and low <= position["sl"]:
            exit_price = position["sl"]
        elif not long and high >= position["sl"]:
            exit_price = position["sl"]
        elif long and high >= position["tp"]:
            exit_price = position["tp"]
        elif not long and low <= position["tp"]:
            exit_price = position["tp"]
        elif (long and sig == "SELL") or (not long and sig == "BUY"):
            exit_price = close
        if exit_price is None and i == end - 1:
            exit_price = close
        if exit_price is not None:
            close_side = "SELL" if long else "BUY"
            exec_exit = apply_costs(exit_price, close_side)
            gross = (exit_price / position["entry_price"] - 1.0) if long \
                else (1.0 - exit_price / position["entry_price"])
            net = (exec_exit / position["exec_entry"] - 1.0) if long \
                else (1.0 - exec_exit / position["exec_entry"])
            trades.append({**position, "exit_bar": i, "gross_pnl": float(gross), "net_pnl": float(net)})
            position = None
            pending = sig if sig in ("BUY", "SELL") else None
    if position is not None:
        last = df.iloc[end - 1]
        close_side = "SELL" if position["side"] == "LONG" else "BUY"
        exec_exit = apply_costs(float(last["close"]), close_side)
        long = position["side"] == "LONG"
        gross = (float(last["close"]) / position["entry_price"] - 1.0) if long \
            else (1.0 - float(last["close"]) / position["entry_price"])
        net = (exec_exit / position["exec_entry"] - 1.0) if long \
            else (1.0 - exec_exit / position["exec_entry"])
        trades.append({**position, "exit_bar": end - 1, "gross_pnl": float(gross), "net_pnl": float(net)})
    return [t for t in trades if t["entry_bar"] >= start]


def pf(wins: float, losses: float) -> float:
    return round(wins / losses, 6) if losses > 0 else float("inf")


def stats(trades: list[dict]) -> dict:
    gp = sum(max(0.0, t["net_pnl"]) for t in trades)
    gl = abs(sum(min(0.0, t["net_pnl"]) for t in trades))
    ggp = sum(max(0.0, t["gross_pnl"]) for t in trades)
    ggl = abs(sum(min(0.0, t["gross_pnl"]) for t in trades))
    wins = sum(1 for t in trades if t["net_pnl"] > 0)
    return {
        "trades": len(trades),
        "net_gross_profit": round(gp, 10),
        "net_gross_loss": round(gl, 10),
        "gross_gross_profit": round(ggp, 10),
        "gross_gross_loss": round(ggl, 10),
        "pf_net": pf(gp, gl),
        "pf_gross": pf(ggp, ggl),
        "net_pnl": round(gp - gl, 10),
        "win_rate": round(wins / len(trades), 6) if trades else 0.0,
    }


def permission_entry(name: str, agg: dict, is_agg: dict, all_oos: list[dict],
                     warm: int, measured_at: str) -> dict:
    """Flat schema-v2 entry the admission gate (promote_strategy.py) consumes.

    The report payload (folds/aggregate) is reader evidence; the permission
    gate wants a flat entry with ``evidence_schema == "v2"``. Emitting both
    closes the T13.4 wiring gap where this builder's files were refused with
    EVIDENCE_SCHEMA_V2_REQUIRED before any number was evaluated.

    Honesty constraints, deliberate:
    - ``wf_refit_per_fold`` is False. These strategies are parameterless, so
      nothing is fitted per fold. The gate requires True; the resulting
      WF_REFIT_PER_FOLD_REQUIRED refusal is the correct fail-closed outcome
      until the owner decides vacuous-refit semantics for parameterless
      strategies. Never flip this to True to make the file pass.
    - ``pbo`` is typed as NOT_MEASURED here and replaced in ``main`` by the
      family CSCV result: the three parameterless strategies are configurations
      of one research search, so the matrix ranks them as columns. If that
      matrix cannot support a split, the field stays NOT_MEASURED and the gate
      refuses PBO_REQUIRED rather than accepting a fabricated number.
    - ``deflated_sharpe_ratio`` is computed from per-trade net returns with
      num_trials = the size of THIS builder's sweep (len(STRATEGIES)), via
      engine/backtest/psr.py. If scipy/numpy are unavailable it is omitted
      and the gate refuses DSR_REQUIRED.
    """
    from quant_nanggroe.engine.risk.trading_permission import trade_list_sha256

    trade_list = [
        {
            "entry_bar": int(t["entry_bar"]),
            "exit_bar": int(t["exit_bar"]),
            "side": str(t["side"]),
            "net_pnl": round(float(t["net_pnl"]), 6),
        }
        for t in all_oos
    ]
    entry = {
        "evidence_schema": "v2",
        "oos_profit_factor": agg["pf_net"],
        "oos_profit_factor_gross": agg["pf_gross"],
        "oos_profit_factor_basis": "net",
        "oos_trades": agg["trades"],
        "wf_refit_per_fold": False,
        "wf_warmup_bars": int(warm),
        "wf_purge_bars": int(warm),
        "wf_embargo_bars": int(warm),
        "symbols": ["BTCUSD"],
        "measured_at": measured_at,
        "trade_list": trade_list,
        "trade_list_sha256": trade_list_sha256(trade_list),
        "source": "scripts/build_oos_evidence_v2.py",
        "pbo": {
            "status": "NOT_MEASURED",
            "reason": "family CSCV is assigned in main(); build_one does not rank configurations",
        },
    }
    try:
        import numpy as np

        from quant_nanggroe.engine.backtest.psr import deflated_sharpe_ratio

        returns = np.array(
            [float(t["net_pnl"]) for t in all_oos],
            dtype=float,
        )
        if len(returns) >= 3:
            entry["deflated_sharpe_ratio"] = float(
                deflated_sharpe_ratio(
                    returns,
                    num_trials=len(STRATEGIES),
                    num_independent_trials=len(STRATEGIES),
                ).dsr
            )
    except Exception:
        pass  # omitted -> DSR_REQUIRED refusal at the gate; never fabricated
    return entry


def build_one(name: str, cls, df: pd.DataFrame, provenance: dict,
              authenticity: str) -> dict:
    strategy = cls(parameters=None)
    warm = warmup_bars(strategy)
    signals = signals_for(strategy, df, "BTC-USD")
    layout = fold_layout(len(df), warm)

    folds = []
    all_oos: list[dict] = []
    all_is: list[dict] = []
    for fold in layout:
        ts, te = fold["test"]["start_bar"], fold["test"]["end_bar"]
        oos_trades = simulate(df, signals, name, ts, te, warm)
        is_trades = simulate(df, signals, name, warm, ts - warm, warm)
        oos = stats(oos_trades)
        ins = stats(is_trades)
        folds.append({
            "index": fold["index"],
            "train": {**fold["train"], "bars": fold["train"]["end_bar"] - fold["train"]["start_bar"],
                      "is_pf_net": ins["pf_net"], "is_trades": ins["trades"]},
            "test": {**fold["test"], "bars": te - ts, "oos_pf_net": oos["pf_net"],
                     "oos_trades": oos["trades"], "oos_net_pnl": oos["net_pnl"],
                     "oos_gross_profit": oos["net_gross_profit"],
                     "oos_gross_loss": oos["net_gross_loss"]},
        })
        all_oos.extend(oos_trades)
        all_is.extend(is_trades)

    agg = stats(all_oos)
    is_agg = stats(all_is)
    wfe = round(agg["pf_net"] / is_agg["pf_net"], 4) if is_agg["pf_net"] not in (0, math.inf) else None
    fold_pfs = [f["test"]["oos_pf_net"] for f in folds]
    finite_pfs = [p for p in fold_pfs if math.isfinite(p)]
    passed = (
        len(folds) >= MIN_FOLDS
        and math.isfinite(agg["pf_net"])
        and agg["pf_net"] >= MIN_OOS_PF
        and agg["trades"] >= MIN_OOS_TRADES
        and len(finite_pfs) == len(fold_pfs)
    )
    measured_at = datetime.now(timezone.utc).isoformat()

    return {
        "schema": SCHEMA,
        "generated_utc": measured_at,
        "permission_entry": permission_entry(
            name, agg, is_agg, all_oos, warm, measured_at
        ),
        "produced_by": "scripts/build_oos_evidence_v2.py",
        "strategy": name,
        "symbol": "BTC-USD",
        "data_source": {
            "path": str(DATA_CSV),
            "bars": len(df),
            "first_bar": str(df["date"].iloc[0]),
            "last_bar": str(df["date"].iloc[-1]),
            "sha256": provenance["sha256"],
            "venue_provenance": provenance.get("venue_provenance"),
            "authenticity_verdict": authenticity,
            "admission_eligible": bool(
                provenance.get("admission_eligible") and authenticity == "CLEAN"
            ),
        },
        "execution_model": {
            "market": "valetax",
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "per_side_cost": round(PER_SIDE_COST, 6),
            "stop_loss_pct": STOP_LOSS_PCT,
            "take_profit_pct": TAKE_PROFIT_PCT,
            "cost_model_source": "scripts/paper_trade_new_quant.py constants (valetax defaults)",
            "cost_model_calibrated": False,
            "signal_bar": "close_of_bar_i",
            "entry_convention": "next_bar_open",
            "pnl_basis": "fraction_of_entry",
            "lookahead_guard": True,
        },
        "walk_forward": {
            "mode": "anchored-expanding-train",
            "purge_bars": warm,
            "refit_per_fold": False,
            "refit_note": "strategies are parameterless; nothing is fitted, train block is reported for WFE only",
            "folds_requested": MIN_FOLDS,
            "folds_built": len(folds),
        },
        "folds": folds,
        "aggregate": {
            "oos_pf_net": agg["pf_net"],
            "oos_pf_gross": agg["pf_gross"],
            "oos_trades": agg["trades"],
            "oos_net_pnl": agg["net_pnl"],
            "oos_gross_profit": agg["net_gross_profit"],
            "oos_gross_loss": agg["net_gross_loss"],
            "win_rate": agg["win_rate"],
            "is_pf_net": is_agg["pf_net"],
            "is_trades": is_agg["trades"],
            "walk_forward_efficiency": wfe,
            "min_fold_pf_net": min(finite_pfs) if finite_pfs else None,
            "max_fold_pf_net": max(finite_pfs) if finite_pfs else None,
        },
        "net_of_costs": True,
        "pbo": {
            "status": "NOT_MEASURED",
            "reason": "family CSCV is assigned in main()",
        },
        "dsr_trials": {"num_trials": len(STRATEGIES), "num_independent_trials": len(STRATEGIES)},
        "admission_decision": "GATE_PASSED" if passed else "GATE_FAILED",
        "verdict": "GATE_PASSED" if passed else "GATE_FAILED",
        "gate_reference": {
            "min_oos_profit_factor": MIN_OOS_PF,
            "min_oos_trades": MIN_OOS_TRADES,
            "required_basis": "net",
            "min_folds": MIN_FOLDS,
        },
    }


def validate_evidence(payload: dict) -> list[str]:
    """Return the list of reasons ``payload`` is not admissible v2 evidence.

    Empty list = admissible. This is the reader-side contract: any consumer
    that wants to act on evidence must call it, so a malformed or under-folded
    file is refused instead of being trusted for having the right filename.
    """
    problems: list[str] = []
    if payload.get("schema") != SCHEMA:
        problems.append(f"schema is {payload.get('schema')!r}, expected {SCHEMA!r}")
    execution = payload.get("execution_model")
    if not isinstance(execution, dict) or execution.get("entry_convention") != "next_bar_open":
        problems.append(
            "execution_model.entry_convention must be 'next_bar_open'; "
            "a same-bar fill is look-ahead and makes the evidence inadmissible"
        )
    source = payload.get("data_source") or {}
    if not source.get("sha256"):
        problems.append("data_source has no sha256; the dataset identity is unproven")
    if source.get("admission_eligible") is not True:
        problems.append(
            "data_source is not admission eligible "
            f"(venue_provenance={source.get('venue_provenance')!r}, "
            f"authenticity={source.get('authenticity_verdict')!r})"
        )
    folds = payload.get("folds")
    if not isinstance(folds, list) or len(folds) < MIN_FOLDS:
        problems.append(f"needs >= {MIN_FOLDS} folds, got {len(folds) if isinstance(folds, list) else 'none'}")
    else:
        for f in folds:
            p = f.get("test", {}).get("oos_pf_net")
            if p is None or not math.isfinite(float(p)):
                problems.append(f"fold {f.get('index')} oos_pf_net is not finite")
            bars = f.get("test", {}).get("bars")
            if not isinstance(bars, int) or bars <= 0:
                problems.append(f"fold {f.get('index')} has no test bars")
    agg = payload.get("aggregate") or {}
    need = ("oos_pf_net", "oos_trades", "oos_gross_profit", "oos_gross_loss",
            "is_pf_net", "walk_forward_efficiency")
    missing = [k for k in need if k not in agg]
    if missing:
        problems.append(f"aggregate missing {missing}")
    else:
        wins, losses = agg["oos_gross_profit"], agg["oos_gross_loss"]
        recomputed = pf(wins, losses)
        if not isinstance(recomputed, float) or abs(recomputed - agg["oos_pf_net"]) > 1e-5:
            problems.append(
                f"aggregate pf {agg['oos_pf_net']} is not recomputable from "
                f"{wins}/{losses} ({recomputed})")
        fold_trades = sum(f.get("test", {}).get("oos_trades", 0) for f in folds) if isinstance(folds, list) else 0
        if fold_trades != agg["oos_trades"]:
            problems.append(f"aggregate trades {agg['oos_trades']} != sum of folds {fold_trades}")
    verdict = payload.get("admission_decision")
    if verdict not in ("GATE_PASSED", "GATE_FAILED"):
        problems.append(f"admission_decision {verdict!r} is not a gate outcome")
    elif "aggregate" in payload and "oos_pf_net" in agg:
        should_pass = (
            len(folds or []) >= MIN_FOLDS
            and agg["oos_pf_net"] >= MIN_OOS_PF
            and agg["oos_trades"] >= MIN_OOS_TRADES
        )
        if verdict == "GATE_PASSED" and not should_pass:
            problems.append("claims GATE_PASSED but the numbers do not clear the gate")
    return problems


def pbo_across_strategies(payloads: dict[str, dict], n_blocks: int = 8) -> dict:
    """Measure PBO over the strategy family as the CSCV configuration matrix.

    The three strategies are parameterless, so there is no parameter grid to
    rank per strategy. They are still three configurations of one research
    search, and the admission gate asks whether selecting the best of them
    generalizes. Each column is a per-bar net-return series built by placing
    each closed trade's net PnL on its exit bar; the matrix is common-range
    aligned and fed to ``engine.backtest.pbo.compute_pbo`` (CSCV).

    A measured PBO is returned only when the matrix can support a symmetric
    split. Otherwise the field stays NOT_MEASURED with the reason; it is never
    replaced by a guessed number.
    """
    try:
        import numpy as np

        from quant_nanggroe.engine.backtest.pbo import compute_pbo
    except Exception as exc:  # omitted -> PBO_REQUIRED refusal at the gate
        return {"status": "NOT_MEASURED", "reason": f"pbo unavailable: {exc}"}

    trade_lists = [p.get("trade_list") or [] for p in payloads.values()]
    if any(not trades for trades in trade_lists):
        return {
            "status": "NOT_MEASURED",
            "reason": "at least one strategy produced no OOS trades",
        }
    start = min(int(t["entry_bar"]) for trades in trade_lists for t in trades)
    end = max(int(t["exit_bar"]) for trades in trade_lists for t in trades)
    n_obs = end - start + 1
    matrix = np.zeros((n_obs, len(trade_lists)), dtype=float)
    for col, trades in enumerate(trade_lists):
        for t in trades:
            row = int(t["exit_bar"]) - start
            if 0 <= row < n_obs:
                matrix[row, col] += float(t["net_pnl"])
    try:
        result = compute_pbo(matrix, n_blocks=n_blocks)
    except ValueError as exc:
        return {"status": "NOT_MEASURED", "reason": str(exc)}
    return {
        "status": "MEASURED",
        "pbo": round(result.pbo, 6),
        "n_splits": result.n_splits,
        "n_configs": result.n_configs,
        "n_blocks": result.n_blocks,
        "n_observations": n_obs,
        "method": "CSCV over strategy-family net returns, PnL booked on exit bar",
    }


def admission_allows(payload: dict) -> bool:
    """True only for admissible v2 evidence whose own verdict is GATE_PASSED."""
    return payload.get("admission_decision") == "GATE_PASSED" and not validate_evidence(payload)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="persist to data/oos_evidence/")
    parser.add_argument("--csv", default=str(DATA_CSV))
    parser.add_argument("--stamp-provenance", action="store_true", help="record the cache identity sidecar")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if args.stamp_provenance:
        stamp_provenance(csv_path)
    provenance = verify_provenance(csv_path)
    df = read_ohlcv_csv(csv_path, require_single_instrument=True)
    from quant_nanggroe.engine.data.authenticity import audit_ohlcv

    report = audit_ohlcv(df, time_column="date", asset_class="crypto")
    authenticity = getattr(getattr(report, "verdict", None), "value", str(report.verdict))
    print(f"[DATA] {len(df)} bars from {Path(args.csv).name} authenticity={authenticity}")
    if authenticity == "CORRUPT":
        print("[REFUSED] authenticity audit returned CORRUPT; no OOS evidence may be built "
              "from this dataset. Re-ingest with provenance before measuring.")
        return 2

    failures = 0
    built: dict[str, dict] = {}
    for name, cls in STRATEGIES.items():
        built[name] = build_one(name, cls, df, provenance, authenticity)
    family_pbo = pbo_across_strategies(
        {name: payload["permission_entry"] for name, payload in built.items()}
    )
    for name, payload in built.items():
        payload["pbo"] = family_pbo
        entry = payload["permission_entry"]
        if family_pbo["status"] == "MEASURED":
            entry["pbo"] = family_pbo["pbo"]
        else:
            entry["pbo"] = {
                "status": family_pbo["status"],
                "reason": family_pbo.get("reason", "PBO not measured"),
            }
        agg = payload["aggregate"]
        print(f"[{name}] folds={len(payload['folds'])} trades={agg['oos_trades']} "
              f"pf_net={agg['oos_pf_net']} min_fold_pf={agg['min_fold_pf_net']} "
              f"wfe={agg['walk_forward_efficiency']} pbo={family_pbo} -> {payload['verdict']}")
        if payload["verdict"] == "GATE_FAILED":
            failures += 1
        if args.write:
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            path = EVIDENCE_DIR / f"{name}.json"
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"[EVIDENCE] {path.relative_to(REPO)}")

    if args.write:
        print("[PERMISSION] not modified — evidence only; admission is a separate gate")
    print(f"[SUMMARY] {len(STRATEGIES) - failures}/{len(STRATEGIES)} passed the admission gate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
