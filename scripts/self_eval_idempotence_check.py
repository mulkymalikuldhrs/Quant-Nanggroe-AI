#!/usr/bin/env python
"""Idempotence check for the self-eval cadence (task T2b.5 re-map).

The original acceptance was `python scripts/self_eval.py --twice`; that script
no longer exists (superseded by `scripts/self_eval_council.py`). The property
it tested survives: evaluating the same book at the same instant twice must
produce byte-identical records, otherwise a persisted cadence is not a cadence.

This check is in-memory only: fixed synthetic trades, fixed `now`, no journal
read, no file written. Exit 0 when both evaluations agree.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone

from quant_nanggroe.engine.analytics.self_eval import record

GOOD = [1.0, 0.5, -0.2, 0.8, 0.3, 1.2, -0.4, 0.6, 0.9, -0.1, 0.7, 0.4]
NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
TRADES = [
    {"strategy": "smc_guard", "symbol": "EURUSD", "pnl": pnl,
     "close_time": (NOW - timedelta(days=i + 1)).timestamp(),
     "magic": 1111, "entry": 100.0}
    for i, pnl in enumerate(GOOD)
]


def main() -> int:
    first = record(TRADES, path=None, now=NOW, min_samples=2)
    second = record(TRADES, path=None, now=NOW, min_samples=2)
    a = json.dumps(first, sort_keys=True)
    b = json.dumps(second, sort_keys=True)
    if a != b:
        for key in sorted(set(first) | set(second)):
            if first.get(key) != second.get(key):
                print(f"not idempotent: field {key!r} changed")
        print("SELF-EVAL IDEMPOTENCE: FAIL")
        return 1
    print(f"self-eval: repeat evaluation identical (state={first['state']}, "
          f"strategies={len(first['strategies'])}, sha256={__import__('hashlib').sha256(a.encode()).hexdigest()[:16]})")
    print("SELF-EVAL IDEMPOTENCE: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
