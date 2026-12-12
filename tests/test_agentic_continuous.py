"""Continuous agentic mode (qna.py unified --mode agentic --continuous).

The autonomous stage was one-shot: ``run_agentic`` iterated symbols once and
exited, so a "continuous autonomous stage" required an external supervisor.
The loop is now opt-in and refuses a sub-10-second interval instead of busy
looping. Negative control: ``--interval 5`` exits 2 before touching the
pipeline.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import qna


class _FakePipeline:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def load_strategies(self) -> None:
        return None

    async def run(self, symbol: str) -> SimpleNamespace:
        self.calls.append(symbol)
        return SimpleNamespace(success=True, signal="HOLD", strategy="s", reason="ok")


def test_continuous_refuses_tight_interval_before_pipeline(capsys):
    args = SimpleNamespace(symbols=["EURUSD"], continuous=True, interval=5)
    assert qna.run_agentic(args) == 2
    assert "requires --interval >= 10" in capsys.readouterr().out


def test_continuous_loops_until_interrupt(monkeypatch, capsys):
    fake = _FakePipeline()
    monkeypatch.setattr(
        "quant_nanggroe.engine.agentic.get_autonomous_pipeline", lambda: fake
    )

    sleeps: list[int] = []

    def _sleep(seconds: int) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(qna.time, "sleep", _sleep)

    args = SimpleNamespace(symbols=["EURUSD"], continuous=True, interval=10)
    assert qna.run_agentic(args) == 0
    # Two cycles ran; the third sleep raised the interrupt before a third run.
    assert fake.calls == ["EURUSD", "EURUSD"]
    assert sleeps == [10, 10]
    assert "interrupted, exiting cleanly" in capsys.readouterr().out


def test_one_shot_is_the_default(monkeypatch):
    fake = _FakePipeline()
    monkeypatch.setattr(
        "quant_nanggroe.engine.agentic.get_autonomous_pipeline", lambda: fake
    )
    args = SimpleNamespace(symbols=["EURUSD"], continuous=False, interval=300)
    assert qna.run_agentic(args) == 0
    assert fake.calls == ["EURUSD"]
