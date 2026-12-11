"""Report-only authenticity audit of the cached bar data.

Deliberately report-only. It never deletes, rewrites, or re-fetches anything
under ``data/``: this repo's cached CSVs are gitignored, so there is no way to
recover a file this script overwrites. It also does not enforce -- it prints a
verdict and exits 0. Enforcement is a separate, deliberate step once the
verdicts have been reviewed by a human who can act on them.

What it reports, per file:
  * the audit verdict (CLEAN / SUSPECT / CORRUPT) and its reason,
  * the inferred (timeframe, market structure) class the verdict was
    measured against,
  * the raw rho = mean(|open[i]-close[i-1]|) / mean(|close[i]-open[i]|)
    alongside P(open == prior_close), so the number behind each call is
    visible rather than asserted.

Usage
-----
    python scripts/audit_ohlcv_authenticity.py
    python scripts/audit_ohlcv_authenticity.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quant_nanggroe.engine.data.authenticity import (  # noqa: E402
    Status,
    Verdict,
    audit_ohlcv,
)

DEFAULT_TARGETS = (
    'data/cached_ohlcv/BTC-USD_1d.csv',
    'data/eurusd_h1_730d_cache.csv',
    'data/eurusd_m15_mt5.csv',
)


def _time_column(df: pd.DataFrame) -> str | None:
    for cand in ('date', 'Date', 'datetime', 'Datetime', 'timestamp', 'time'):
        if cand in df.columns:
            return cand
    return None


def _parse_time(df: pd.DataFrame, col: str | None) -> pd.DataFrame:
    """Parse the time column to real datetimes without touching the source."""
    out = df.copy()
    if col is None:
        return out
    try:
        out[col] = pd.to_datetime(out[col], format='mixed', utc=True)
    except Exception:
        pass
    return out


def audit_file(path: Path) -> dict:
    df = pd.read_csv(path)
    col = _time_column(df)
    report = audit_ohlcv(_parse_time(df, col), time_column=col)
    gap = next((c for c in report.checks if c.name == 'gap_continuity'), None)
    return {
        'file': str(path.relative_to(ROOT)).replace('\\', '/'),
        'verdict': report.verdict.value,
        'rows': report.rows,
        'class': f'{report.timeframe_bucket}/{report.market_structure}',
        'timeframe_seconds': report.timeframe_seconds,
        'rho': (gap.measurements or {}).get('rho') if gap else None,
        'zero_gap_rate': (gap.measurements or {}).get('zero_gap_rate') if gap else None,
        'skipped': list(report.skipped),
        'failures': [c.to_dict() for c in report.failures()],
        'checks': [c.to_dict() for c in report.checks],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('files', nargs='*', help='CSV paths; defaults to the three cached files')
    ap.add_argument('--json', action='store_true', help='emit JSON instead of a table')
    args = ap.parse_args(argv)

    targets = [Path(a) if Path(a).is_absolute() else ROOT / a
               for a in (args.files or DEFAULT_TARGETS)]
    missing = [t for t in targets if not t.exists()]
    if missing:
        for m in missing:
            print(f'skipped (absent): {m}', file=sys.stderr)

    results = []
    for t in targets:
        if not t.exists():
            continue
        try:
            results.append(audit_file(t))
        except Exception as exc:
            results.append({'file': str(t), 'verdict': Verdict.SUSPECT.value,
                            'rows': 0, 'class': None, 'timeframe_seconds': None,
                            'rho': None, 'zero_gap_rate': None,
                            'skipped': ['read'], 'failures': [], 'checks': [],
                            'error': f'{type(exc).__name__}: {exc}'})

    if args.json:
        print(json.dumps(results, indent=2, default=str))
        return 0

    print('OHLCV authenticity audit (report-only; nothing under data/ is modified)')
    print('=' * 100)
    for r in results:
        print(f"\n{r['file']}")
        print(f"  verdict   : {r['verdict']}   rows={r['rows']}   class={r['class']}")
        if r['timeframe_seconds']:
            print(f"  timeframe : {r['timeframe_seconds']:g}s")
        if r['rho'] is not None:
            print(f"  rho       : {r['rho']:.6g}   P(open==prior_close)="
                  f"{r['zero_gap_rate']*100:.3f}%")
        if r.get('error'):
            print(f"  error     : {r['error']}")
        if r['skipped']:
            print(f"  skipped   : {', '.join(r['skipped'])}")
        for c in r['checks']:
            if c['status'] != Status.PASS.value:
                print(f"    [{c['status']:7s}] {c['name']}: {c['detail']}")
    print()
    counts = {}
    for r in results:
        counts[r['verdict']] = counts.get(r['verdict'], 0) + 1
    print('SUMMARY: ' + ', '.join(f'{k}={v}' for k, v in sorted(counts.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())