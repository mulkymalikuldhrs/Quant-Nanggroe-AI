#!/usr/bin/env python
"""QNA Autonomous Trading Cron — runs every 15 minutes.

Usage:
  python scripts/autonomous_cron.py                    # paper mode
  QNA_LIVE_TRADING=1 python scripts/autonomous_cron.py # live MT5

Output: JSON result to stdout. Empty if nothing to report.
"""
import asyncio
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QNA_LIVE_TRADING", "0")

# AutonomousPipeline lives in engine/agentic/autonomous.py and is exported from
# that module's __all__. It is NOT re-exported by the engine.agentic package
# __init__, and the previous fallback here pointed at
# engine.autonomous.pipeline, which does not exist in this tree at all -- so
# both arms of that try/except raised and this script could never run.
from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

DEFAULT_SYMBOLS = ["BTC-USD", "ETH-USD", "EURUSD=X", "AUDUSD=X"]


def run():
    pipeline = AutonomousPipeline()
    # The real entrypoint is run_batch(); there is no run_cycle(). run_batch
    # also performs the journal sync and the COT position guard once per
    # batch, so calling the per-symbol run() directly would skip both.
    results = asyncio.run(pipeline.run_batch(DEFAULT_SYMBOLS))
    errors = [r for r in results if not r.success]

    signals = [r for r in results if r.signal and r.signal != "hold"]
    trades = [r for r in results if (r.decision or {}).get("executed")]

    if not signals and not trades and not errors:
        # Silent — nothing to report
        return

    report = {
        "timestamp": datetime.utcnow().isoformat(),
        "cycle_id": int(time.time()),
        "summary": (
            f"{len(signals)} signals, {len(trades)} trades "
            f"across {len(results)} symbols"
        ),
        "details": [
            {
                "symbol": r.symbol,
                "signal": r.signal,
                "confidence": round(r.confidence, 4),
                "strategy": r.strategy,
                "executed": bool((r.decision or {}).get("executed")),
                "reason": r.reason,
            }
            for r in results
        ],
    }
    if errors:
        report["errors"] = [{"symbol": r.symbol, "error": r.reason} for r in errors]

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()