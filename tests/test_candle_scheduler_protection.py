"""CandleScheduler protection paths that must not silently disable."""

from __future__ import annotations

import time

from quant_nanggroe.engine import candle_scheduler as cs


def test_session_flatten_runs_on_a_sync_thread(monkeypatch):
    """The flatten bridges with asyncio.run, so it must not run on the loop."""
    sched = cs.CandleScheduler()
    calls: list[str] = []
    monkeypatch.setattr(cs, "_SESSION_FLATTEN_INTERVAL_S", 0.01)
    sched._session_kill_switch.run_session_flatten = lambda: calls.append("flatten")
    sched._session_kill_switch.retry_flatten_if_needed = lambda: calls.append("retry")

    sched._start_session_flatten_thread()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and "retry" not in calls:
        time.sleep(0.01)
    sched._session_flatten_stop.set()
    sched._session_flatten_thread.join(timeout=2.0)

    assert calls[:2] == ["flatten", "retry"]
    assert not sched._session_flatten_thread.is_alive()


def test_session_flatten_thread_is_idempotent():
    sched = cs.CandleScheduler()
    sched._start_session_flatten_thread()
    first = sched._session_flatten_thread
    sched._start_session_flatten_thread()
    sched._session_flatten_stop.set()
    first.join(timeout=2.0)

    assert sched._session_flatten_thread is first


def test_pipeline_failure_is_not_reported_as_a_hold(monkeypatch):
    """A broken pipeline is an error, not a neutral strategy decision."""
    import asyncio

    import pytest

    from quant_nanggroe.engine import agentic

    class _Boom:
        def list_available_strategies(self):
            return ["any"]

        async def run(self, **_kwargs):
            raise RuntimeError("pipeline exploded")

    monkeypatch.setattr(agentic, "get_autonomous_pipeline", lambda: _Boom())

    sched = cs.CandleScheduler()
    with pytest.raises(RuntimeError, match="pipeline exploded"):
        asyncio.run(sched._run_analysis("EURUSD", "M15"))
