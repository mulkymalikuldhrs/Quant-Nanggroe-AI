"""OPS-001: the daemon must acquire a scheduler that failed to start at boot."""

from __future__ import annotations

from types import SimpleNamespace

import qna


def test_watchdog_starts_absent_scheduler(monkeypatch) -> None:
    daemon = qna.DaemonRunner({})
    started = SimpleNamespace(is_running=True)
    calls: list[int] = []

    def factory():
        calls.append(1)
        return started

    daemon._scheduler_ref = None
    daemon._scheduler_factory = factory
    monkeypatch.setattr(qna.time, "monotonic", lambda: 1000.0)

    daemon._check_health()

    assert daemon._scheduler_ref is started
    assert calls == [1]


def test_watchdog_replaces_dead_scheduler(monkeypatch) -> None:
    daemon = qna.DaemonRunner({})
    dead = SimpleNamespace(is_running=False)
    replacement = SimpleNamespace(is_running=True)

    daemon._scheduler_ref = dead
    daemon._scheduler_factory = lambda: replacement
    monkeypatch.setattr(qna.time, "monotonic", lambda: 1000.0)

    daemon._check_health()

    assert daemon._scheduler_ref is replacement


def test_watchdog_retry_is_throttled(monkeypatch) -> None:
    daemon = qna.DaemonRunner({})
    attempts: list[int] = []

    def failing_factory():
        attempts.append(1)
        raise RuntimeError("MT5 terminal absent")

    daemon._scheduler_ref = None
    daemon._scheduler_factory = failing_factory
    monkeypatch.setattr(qna.time, "monotonic", lambda: 1000.0)
    daemon._check_health()
    daemon._check_health()  # same tick: must not retry

    assert len(attempts) == 1
    assert daemon._scheduler_ref is None
