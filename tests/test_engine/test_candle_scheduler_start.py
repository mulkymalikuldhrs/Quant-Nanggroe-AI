"""Startup contract for the default candle scheduler.

NEGATIVE CONTROL: a process that does not own the scheduler lock must get
``None`` back, not a scheduler object and not a "started" log line. Losing the
lock is normal when the API process already runs the trading cycle; pretending
to have started here is how duplicate execution used to be reported.
"""

from __future__ import annotations

import quant_nanggroe.engine.candle_scheduler as cs


def test_lock_held_returns_none(monkeypatch):
    monkeypatch.setattr(cs, "_default_scheduler", None)
    monkeypatch.setattr(
        "quant_nanggroe.utils.scheduler_lock.acquire_scheduler_lock",
        lambda: False,
    )

    assert cs.start_candle_scheduler() is None


def test_lock_acquired_starts_and_returns_instance(monkeypatch):
    started = []

    class _FakeScheduler:
        is_running = True

        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def start(self):
            started.append(True)

    monkeypatch.setattr(cs, "_default_scheduler", None)
    monkeypatch.setattr(cs, "CandleScheduler", _FakeScheduler)
    monkeypatch.setattr(
        "quant_nanggroe.utils.scheduler_lock.acquire_scheduler_lock",
        lambda: True,
    )

    sched = cs.start_candle_scheduler()

    assert isinstance(sched, _FakeScheduler)
    assert started == [True]
