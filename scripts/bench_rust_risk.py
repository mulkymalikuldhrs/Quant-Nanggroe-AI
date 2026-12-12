#!/usr/bin/env python3
"""Microbenchmark the Python and Rust drawdown kernels.

This is a contract/rollback benchmark, not a performance claim: Q6.1 records no
measured drawdown bottleneck. It exists so a later port decision has a
reproducible number for the measured call pattern instead of an assumption.

Usage:
    python scripts/bench_rust_risk.py
    python scripts/bench_rust_risk.py --iterations 500000 --repeats 7
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor
from quant_nanggroe.engine.risk.rust_drawdown import RustDrawdownMonitor, RustRiskUnavailable

MonitorFactory = Callable[[], object]


def _run(factory: MonitorFactory, iterations: int) -> float:
    monitor = factory()
    try:
        start = time.perf_counter()
        for i in range(iterations):
            # Stay below the peak so the hot loop measures update cost, not
            # logging or breach handling.
            monitor.update(1_000_000.0 - float(i % 500))  # type: ignore[attr-defined]
        return time.perf_counter() - start
    finally:
        close = getattr(monitor, "close", None)
        if callable(close):
            close()


def _measure(factory: MonitorFactory, iterations: int, repeats: int) -> float:
    return statistics.median(_run(factory, iterations) for _ in range(repeats))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=200_000)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.iterations < 1 or args.repeats < 1:
        parser.error("iterations and repeats must be positive")

    try:
        rust_monitor = RustDrawdownMonitor()
    except RustRiskUnavailable as exc:
        print(f"Rust backend unavailable: {exc}")
        return 2
    rust_monitor.close()

    py_seconds = _measure(lambda: DrawdownMonitor(), args.iterations, args.repeats)
    rs_seconds = _measure(lambda: RustDrawdownMonitor(), args.iterations, args.repeats)
    py_ns = py_seconds / args.iterations * 1e9
    rs_ns = rs_seconds / args.iterations * 1e9

    print(f"iterations={args.iterations} repeats={args.repeats}")
    print(f"python  {py_seconds:.6f}s  {py_ns:.1f} ns/update")
    print(f"rust    {rs_seconds:.6f}s  {rs_ns:.1f} ns/update")
    print(f"rust/python speed ratio: {rs_seconds / py_seconds:.3f}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
