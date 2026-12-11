"""The post-fill engine snapshot must actually be written.

`_write_state_snapshot` read three `RiskState` attributes that the dataclass
does not declare -- `cash_balance`, `open_positions`, `max_drawdown`. The
first read raised AttributeError on line 2, before `_write_snap` was ever
called, and a bare `except Exception: pass` swallowed it.

Observable result: the engine snapshot was NEVER written after any fill, while
the monitor read drawdown from that file. A block that is never written and
always read as clean is the unmeasured-as-zero violation at its worst.

These tests drive the real method and assert the snapshot file actually
receives the numbers the risk manager holds.
"""
import json
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk.manager import RiskManager


@pytest.fixture(autouse=True)
def _isolated_state_dir(monkeypatch, tmp_path):
    """Point state_writer at a temp dir so the real snapshot is untouched."""
    import quant_nanggroe.engine.state_writer as sw

    monkeypatch.setattr(sw, "STATE_DIR", tmp_path, raising=False)
    monkeypatch.setattr(sw, "DATA_DIR", tmp_path, raising=False)
    return tmp_path


class _KillSwitch:
    def status(self):
        return {"is_active": False}


class _EM:
    """Minimal stand-in for ExecutionManager's risk surface."""

    def __init__(self, rm):
        self._risk_manager = rm
        self._kill_switch = _KillSwitch()


class _Fill:
    price = 100.0


def _pipeline():
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    return AutonomousPipeline.__new__(AutonomousPipeline)


def test_snapshot_is_actually_written_after_a_fill(monkeypatch, tmp_path):
    """THE defect: the writer never ran, so nothing was ever persisted."""
    rm = RiskManager(initial_equity=1_000.0)
    rm.state.current_equity = 1_000.0
    rm.state.daily_pnl = -25.0
    rm.state.weekly_pnl = -80.0

    written = {}

    def _fake_write(**kwargs):
        written.update(kwargs)
        path = tmp_path / "engine_state.json"
        path.write_text(json.dumps(kwargs.get("engine_state", {})), encoding="utf-8")
        return path

    monkeypatch.setattr(
        "quant_nanggroe.engine.state_writer.write_engine_snapshot", _fake_write
    )

    _pipeline()._write_state_snapshot(
        _EM(rm), "AAPL", "BUY", 1.0, _Fill(), "trending_up"
    )

    assert written, (
        "the engine snapshot was never written -- the AttributeError on an "
        "undeclared RiskState field is being swallowed"
    )
    assert written["engine_state"]["total_value"] == 1_000.0
    assert written["engine_state"]["daily_pnl"] == -25.0
    assert written["engine_state"]["weekly_pnl"] == -80.0


def test_snapshot_reports_drawdown_from_the_monitor(monkeypatch, tmp_path):
    """Drawdown must come from the monitor that owns the high-water mark.

    Defaulting it to 0.0 would render a 20%-under-water account as clean.
    """
    rm = RiskManager(initial_equity=1_000.0)
    rm.drawdown_monitor.update(1_000.0)
    rm.drawdown_monitor.update(800.0)

    written = {}
    monkeypatch.setattr(
        "quant_nanggroe.engine.state_writer.write_engine_snapshot",
        lambda **kw: written.update(kw),
    )

    _pipeline()._write_state_snapshot(
        _EM(rm), "AAPL", "BUY", 1.0, _Fill(), "trending_up"
    )

    # The monitor's `_peak` is PERSISTED and only ever raised, so a manager
    # built here may inherit a large high-water mark from a previous run and
    # report a ~99% drawdown. Pin it to this account's own equity so the
    # assertion measures the snapshot, not leftover state.
    rm.drawdown_monitor._peak = 1_000.0
    rm.drawdown_monitor.update(1_000.0)
    rm.drawdown_monitor.update(800.0)

    written = {}
    monkeypatch.setattr(
        "quant_nanggroe.engine.state_writer.write_engine_snapshot",
        lambda **kw: written.update(kw),
    )

    _pipeline()._write_state_snapshot(
        _EM(rm), "AAPL", "BUY", 1.0, _Fill(), "trending_up"
    )

    assert written, "no snapshot written"
    dd = written["engine_state"]["drawdown"]
    assert dd > 0.0, (
        "a 20% drawdown was reported as 0.0 -- an unmeasured drawdown must "
        "not render as a clean account"
    )
    assert abs(dd - 0.2) < 1e-9, f"expected ~0.2 drawdown fraction, got {dd}"


def test_snapshot_counts_positions_from_real_state(monkeypatch, tmp_path):
    """positions_count must be derived from active_positions, not a literal."""
    rm = RiskManager(initial_equity=1_000.0)
    rm.state.active_positions = ["AAPL", "EURUSD"]

    written = {}
    monkeypatch.setattr(
        "quant_nanggroe.engine.state_writer.write_engine_snapshot",
        lambda **kw: written.update(kw),
    )

    _pipeline()._write_state_snapshot(
        _EM(rm), "AAPL", "BUY", 1.0, _Fill(), "trending_up"
    )

    assert written, "no snapshot written"
    assert written["engine_state"]["positions_count"] == 2, (
        "position count must reflect the risk manager's real open positions; "
        f"got {written['engine_state']['positions_count']}"
    )


def test_a_broken_snapshot_is_logged_not_silently_dropped(monkeypatch, tmp_path, caplog):
    """A write failure must be visible.

    A bare `except: pass` is what let this defect hide: the snapshot writer
    could be fully disabled and nothing anywhere reported it.
    """
    import logging

    rm = RiskManager(initial_equity=1_000.0)

    def _boom(**kwargs):
        raise RuntimeError("snapshot writer exploded")

    monkeypatch.setattr(
        "quant_nanggroe.engine.state_writer.write_engine_snapshot", _boom
    )

    with caplog.at_level(logging.ERROR, logger="quant_nanggroe.engine.agentic.autonomous"):
        _pipeline()._write_state_snapshot(
            _EM(rm), "AAPL", "BUY", 1.0, _Fill(), "trending_up"
        )

    assert any("snapshot" in r.message.lower() for r in caplog.records), (
        "a failed snapshot write must be logged at ERROR; it was silently "
        "dropped, so a disabled writer looked identical to a healthy one"
    )


def test_risk_state_declares_every_field_the_snapshot_reads():
    """Guards the class of defect, not just this instance.

    Any future field read off RiskState that the dataclass does not declare
    is an AttributeError waiting to happen.
    """
    import dataclasses

    from quant_nanggroe.engine.risk.manager import RiskState

    declared = {f.name for f in dataclasses.fields(RiskState)}
    read_by_snapshot = {
        "current_equity",
        "daily_pnl",
        "weekly_pnl",
        "active_positions",
    }

    missing = read_by_snapshot - declared
    assert not missing, (
        f"_write_state_snapshot reads RiskState fields that do not exist: "
        f"{sorted(missing)}. Every one of these raises AttributeError and, "
        f"behind an except, silently disables the whole snapshot."
    )
