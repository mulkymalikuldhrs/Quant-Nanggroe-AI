"""Signal generation must not run on the event loop's own thread.

Signal generation is synchronous and genuinely blocking: it fans out
across the strategy registry and, on the ensemble path, calls
``agg.aggregate()``, which resolves ~95 providers through a
ThreadPoolExecutor (measured ~12s for the registry alone).

It is reached from ``AutonomousPipeline.run()``, which is ``async``. Called
directly it stalls the entire event loop for the duration. That is not
theoretical: the COT position guard runs once per completed cycle, so a
blocked signal path delays the risk overlay too, not just the signal.

The assertion is about *which thread* the work happens on, not about
latency. A timing assertion would be flaky and would pass or fail for
reasons unrelated to the defect. Thread identity is exact and
deterministic.

If the direct blocking call is restored, the calling thread equals the loop
thread and this fails. If it is offloaded with ``asyncio.to_thread``, the
threads differ and this passes.
"""

import asyncio
import threading

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.agentic.self_correction import SelfCorrection


def _pipeline():
    """Enough of a pipeline for `run()` to reach signal generation.

    `run()` fails at Step 1 (data fetch) when no broker is present. This
    returns real bars so it gets PAST that guard and actually reaches the
    call under test — without this the test would never exercise it, which
    is precisely how a first attempt at this test failed while claiming the
    event loop was blocked.

    Nothing here touches MT5, the network, or the kill switch.
    """
    import pandas as pd

    pipe = AutonomousPipeline.__new__(AutonomousPipeline)
    pipe._run_lock = asyncio.Lock()
    pipe.correction = SelfCorrection()
    # `__init__` normally derives this from the timeframe; the time-stop
    # block reads it unconditionally.
    pipe._max_hold_enabled = 0.0
    # `run()` reads these instance attributes before signal generation; a
    # bare `__new__` leaves them unset, and the resulting AttributeError
    # would fire before the call under test.
    pipe._trailing_stop = False
    pipe._strategies = {}
    pipe._positions_past_max_hold = {}
    pipe._aihf_bridge = None
    pipe._hf_bridge = None
    pipe._cot_guard_invocations = 0
    pipe._cot_guard_failures = 0
    pipe._regime_filter = None
    pipe._gene_loader = None
    pipe._em = None

    n = 60
    idx = pd.date_range("2026-01-01", periods=n, freq="D")
    frame = pd.DataFrame(
        {
            "open": [1.10] * n,
            "high": [1.11] * n,
            "low": [1.09] * n,
            "close": [1.105] * n,
            "volume": [1000] * n,
        },
        index=idx,
    )

    async def _data(*a, **kw):
        return frame

    pipe._fetch_data = _data
    return pipe


@pytest.mark.asyncio
async def test_signal_generation_runs_off_the_event_loop_thread():
    """The call must be offloaded, or the loop stalls for its duration."""
    pipe = _pipeline()
    loop_thread = threading.get_ident()

    seen: list[int] = []

    def _generate_signal(*args, **kwargs):
        seen.append(threading.get_ident())
        return "hold", 0.0, "test"

    pipe._generate_signal = _generate_signal

    # Everything past signal generation is irrelevant here; this only
    # asserts on how the call was made.
    try:
        await asyncio.wait_for(
            pipe.run("EURUSD", strategy_name="strategy_that_does_not_exist"),
            timeout=30,
        )
    except Exception:
        pass

    assert seen, (
        "_generate_signal was never reached, so this test asserted nothing — "
        "the scaffolding must let run() get past the data-fetch guard"
    )
    assert seen[0] != loop_thread, (
        "signal generation ran on the event loop thread. It is synchronous "
        "and blocks for ~12s resolving the provider registry, so it must be "
        "offloaded with asyncio.to_thread — otherwise it stalls the loop, "
        "including the COT position guard that runs once per cycle."
    )
