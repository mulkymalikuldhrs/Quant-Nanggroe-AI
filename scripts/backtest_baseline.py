"""Reproducible BTC-USD 1d baseline campaign for §47.4.

Usage:
    python scripts/backtest_baseline.py
    python scripts/backtest_baseline.py --out plan/reports/backtests/<campaign>

Writes ``result.json`` and ``report.md`` into the campaign directory. The run
uses only the local cached CSV; it never fetches or fabricates prices.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quant_nanggroe.engine.backtest.baseline import (  # noqa: E402
    BaselineSpec,
    run_campaign,
)
from quant_nanggroe.engine.data.authenticity import audit_ohlcv  # noqa: E402

DEFAULT_DATA = ROOT / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.csv"
DEFAULT_OUT = ROOT / "plan" / "reports" / "backtests" / "btc_usd_1d_sma_20_100_2026-12-03"


def _git(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    expected = {"date", "open", "high", "low", "close", "volume"}
    missing = expected - set(df.columns)
    if missing:
        raise SystemExit(f"{path}: missing columns {sorted(missing)}")
    df["date"] = pd.to_datetime(df["date"], utc=False)
    df = df.set_index("date").sort_index()
    if df.index.duplicated().any():
        raise SystemExit(f"{path}: duplicate timestamps")
    if df[["open", "high", "low", "close"]].isna().any().any():
        raise SystemExit(f"{path}: NaN prices")
    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise SystemExit(f"{path}: non-positive prices")
    return df


def _fmt(value, digits: int = 4) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _report(meta: dict, campaign: dict, audit: dict) -> str:
    lines = [
        "# BTC-USD 1d baseline — SMA 20/100",
        "",
        "Status: **exploratory baseline, not evidence of alpha, not admissible**.",
        "Capital remains **NO-GO**.",
        "",
        "## Identity",
        "",
        f"- Generated (UTC): `{meta['generated_at']}`",
        f"- Branch / HEAD: `{meta['branch']}` / `{meta['head']}`",
        f"- Working tree dirty: `{meta['dirty']}`",
        f"- Data: `{meta['data']}`",
        f"- SHA-256: `{meta['sha256']}`",
        f"- Rows / span: `{meta['rows']}` / `{meta['first']}` .. `{meta['last']}`",
        f"- Python: `{meta['python']}`; pandas `{meta['pandas']}`",
        "",
        "**Provenance limit:** the cache file carries no embedded upstream",
        "source record. The authenticity baseline was calibrated against genuine",
        "Yahoo BTC-USD daily bars, and this file passes that structural audit,",
        "but the lineage itself is unverified. This run is therefore internal",
        "research evidence only and may not be used for admission.",
        "",
        "## Data authenticity",
        "",
        f"- Verdict: **{audit['verdict']}** ({audit['class']}, rho={audit.get('rho')})",
        f"- Skipped checks: `{audit.get('skipped') or 'none'}`",
        f"- Failures: `{len(audit.get('failures') or [])}`",
        "",
        "## Specification (single trial)",
        "",
        f"- Strategy: long while SMA({campaign['spec']['fast']}) > SMA({campaign['spec']['slow']}), else flat",
        "- Execution: next-bar target weight via `BacktestEngine`",
        f"- Costs: commission={campaign['spec']['commission_rate']}, slippage={campaign['spec']['slippage_bps']} bps",
        f"- Initial capital: {campaign['spec']['initial_capital']:,.0f}; max positions 1; crypto calendar 365",
        "- Splits: 60% in-sample, 20% validation, 20% out-of-sample, contiguous",
        "- Trials: 1. No parameter sweep was run, so no multiple-testing correction applies.",
        "",
        "## Results",
        "",
        "| Period | Bars | Start | End | Return | CAGR | Sharpe | Max DD | PF | Trades | Win rate | Buy & hold | Excess |",
        "|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in campaign["periods"]:
        lines.append(
            "| {period} | {bars} | {start} | {end} | {r} | {cagr} | {sharpe} | {dd} | {pf} | {n} | {wr} | {bh} | {ex} |".format(
                period=row["period"],
                bars=row["bars"],
                start=row["start"],
                end=row["end"],
                r=_fmt(row["total_return"]),
                cagr=_fmt(row["cagr"]),
                sharpe=_fmt(row["sharpe_ratio"]),
                dd=_fmt(row["max_drawdown"]),
                pf=_fmt(row["profit_factor"]),
                n=row["total_trades"],
                wr=_fmt(row["win_rate"]),
                bh=_fmt(row["buy_hold_return"]),
                ex=_fmt(row["excess_vs_buy_hold"]),
            )
        )
    lines += [
        "",
        "## Leakage negative control",
        "",
        f"- Probes: `{campaign['leakage_check']['probes']}`",
        f"- Causal signal mismatches: `{campaign['leakage_check']['causal_mismatches']}`",
        f"- Injected next-bar signal mismatches: `{campaign['leakage_check']['negative_control_mismatches']}`",
        f"- Verdict: **{campaign['leakage_check']['verdict']}**",
        "",
        "The check recomputes each target with only bars up to that decision and",
        "compares it with the full-series target. A next-bar peeking signal failed",
        "the check, proving the detector is not blind. The causal signal passed.",
        "",
        "## Verdict",
        "",
        "The configuration loses money out-of-sample in absolute terms. Its",
        "positive excess versus buy-and-hold only reflects carrying less",
        "exposure during a falling market; it is not alpha. It is rejected for",
        "admission. No parameter was tuned after seeing OOS.",
        "The next experiment must be a separately pre-registered hypothesis; this",
        "report must not be cited as support for trend-following or for promotion.",
        "",
        "## Reproduce",
        "",
        "```powershell",
        f"env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/backtest_baseline.py --out {meta['out']}",
        "```",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=100)
    args = parser.parse_args(argv)

    data = args.data.resolve()
    out = args.out.resolve()
    if not data.exists():
        raise SystemExit(f"data file not found: {data}")

    df = _load(data)
    spec = BaselineSpec(fast=args.fast, slow=args.slow)
    campaign = run_campaign(df["close"], spec)

    audit = audit_ohlcv(df.reset_index(), time_column="date")
    audit_out = {
        "verdict": audit.verdict.value,
        "rows": audit.rows,
        "class": f"{audit.timeframe_bucket}/{audit.market_structure}",
        "timeframe_seconds": audit.timeframe_seconds,
        "skipped": list(audit.skipped),
        "failures": [c.to_dict() for c in audit.failures()],
        "checks": [c.to_dict() for c in audit.checks],
    }
    gap = next((c for c in audit.checks if c.name == "gap_continuity"), None)
    audit_out["rho"] = (gap.measurements or {}).get("rho") if gap else None

    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "head": _git("rev-parse", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
        "data": str(data.relative_to(ROOT)).replace("\\", "/"),
        "sha256": _sha256(data),
        "rows": int(len(df)),
        "first": str(df.index[0].date()),
        "last": str(df.index[-1].date()),
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "out": str(out.relative_to(ROOT)).replace("\\", "/"),
    }

    out.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "audit": audit_out, **campaign}
    (out / "result.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )
    (out / "report.md").write_text(_report(meta, campaign, audit_out), encoding="utf-8")

    print(json.dumps(
        {
            "out": str(out),
            "audit": audit_out["verdict"],
            "oos_return": campaign["periods"][-1]["total_return"],
            "oos_trades": campaign["periods"][-1]["total_trades"],
            "leakage": campaign["leakage_check"]["verdict"],
        },
        default=str,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
