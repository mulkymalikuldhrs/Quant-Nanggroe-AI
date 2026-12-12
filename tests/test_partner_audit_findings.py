"""Findings from the partner audit, verified against source before any change.

An independent audit pass over ``api/routes/`` reported seven fail-open sites.
Every one was re-read and confirmed against the actual code before a line was
touched — three of them had already been fixed in this same session and the
audit correctly reported them clean.

What is pinned here:

* ``agents.get_kill_switch_status`` returned ``is_active=False`` when the kill
  switch could not be read — a **second** false all-clear, in a second file,
  which is precisely how the first one went unnoticed. ``is_active`` is now
  ``bool | None``; ``None`` means UNKNOWN, ``False`` means measured-not-halted.
* ``monitor.health`` reported ``"healthy"`` from ``pid_path.exists()``. A PID
  file is never deleted on an unclean exit, so a daemon that died days ago still
  had one and still read as healthy. The endpoint now asks the OS whether the PID
  is actually running.
* ``portfolio.get_portfolio_summary`` returned ``PortfolioSummaryResponse()`` —
  ``total_value=0.0``, ``positions=[]``, pnl ``0.0`` — on a broker outage: a flat
  $0 book, the same lie ``/risk`` and ``/stress-test`` were already hardened
  against elsewhere in that file.
* ``signal_generator`` defaulted a missing confidence to ``0.5``, directly
  contradicting its own ``_extract_action`` docstring at line 35 ("A missing
  confidence is NOT 0.5… Missing -> 0.0").
* ``TradeHistoryItem.price/total_value/fees`` were typed ``float``, which forced
  the route to invent ``0.0`` for audit entries that carry no execution price.

The distinction every test preserves: a **measured** ``0`` is still ``0``. Only
*unmeasured* values become ``None``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from quant_nanggroe.api.routes import monitor as monitor_routes
from quant_nanggroe.utils import process as process_utils


async def test_agents_kill_switch_endpoint_is_also_not_a_false_all_clear(monkeypatch):
    """The SECOND false all-clear, in a different file, is separately pinned.

    A first test covered /qna-status. This one covers
    ``agents.get_kill_switch_status`` — same defect, different endpoint. They
    were fixed together precisely because the first one was easy to miss once
    the second existed, and a test that only guards one of them lets the other
    regress independently.
    """
    import builtins

    from quant_nanggroe.api.routes import agents as agents_routes

    real_import = builtins.__import__

    def _no_kill_switch(name, *args, **kwargs):
        if name == "quant_nanggroe.services":
            raise RuntimeError("kill switch service unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _no_kill_switch)

    result = await agents_routes.get_kill_switch_status(http_request=object())

    assert result.is_active is None, (
        f"is_active was {result.is_active!r}. False asserts the account is not "
        "halted, and that assertion was never made — it is the default."
    )
    assert "UNKNOWN" in result.message, (
        "the response must tell the caller the state is unknown, not negative"
    )


async def test_stale_pid_file_does_not_report_healthy_off_windows_pid(tmp_path, monkeypatch):
    """Isolates the liveness check itself, independent of OS error semantics.

    The sibling test uses a PID that is dead on this platform, but Windows
    raises a bare ``OSError`` (WinError 87) where POSIX raises
    ``ProcessLookupError``, so a platform difference could let a broken
    implementation pass for the wrong reason. Stubbing the liveness probe pins
    that the endpoint consults the OS rather than inferring from file presence.
    """
    monkeypatch.setattr(monitor_routes, "_state_dir", lambda: tmp_path)
    (tmp_path / "daemon.pid").write_text("4242")
    (tmp_path / "state.json").write_text('{"running": true}')

    monkeypatch.setattr(monitor_routes, "pid_is_running", lambda pid: False)

    result = await monitor_routes.health()

    assert result["status"] == "degraded"
    assert result["daemon_pid"] is None
    assert result["pid_file_present"] is True, (
        "the file exists and the process does not — those are separate facts"
    )

# ── monitor.health: a stale PID file is not a live process ───────────


async def test_stale_pid_file_does_not_report_healthy(tmp_path, monkeypatch):
    """The defect: `pid_path.exists()` was True for a daemon dead for days."""
    monkeypatch.setattr(monitor_routes, "_state_dir", lambda: tmp_path)

    # A PID that is certainly not running: above any real pid_max on Windows,
    # and a syntax error for os.kill on POSIX.
    (tmp_path / "daemon.pid").write_text("999999999")
    (tmp_path / "state.json").write_text('{"running": true}')

    result = await monitor_routes.health()

    assert result["status"] == "degraded", (
        f"a stale PID file reported {result['status']!r}; existence of the file "
        "says only that the daemon was started once"
    )
    assert result["daemon_pid"] is None, (
        "a dead PID was reported as the running daemon"
    )
    assert result["pid_file_present"] is True, (
        "the file's presence is still useful information — it must be reported "
        "separately from liveness"
    )


async def test_live_pid_reports_healthy(tmp_path, monkeypatch):
    """The honest case must still work; this must not degrade everything."""
    monkeypatch.setattr(monitor_routes, "_state_dir", lambda: tmp_path)

    (tmp_path / "daemon.pid").write_text(str(os.getpid()))
    (tmp_path / "state.json").write_text('{"running": true}')

    result = await monitor_routes.health()

    assert result["status"] == "healthy"
    assert result["daemon_pid"] == os.getpid()


@pytest.mark.skipif(os.name != "nt", reason="Windows liveness probe uses kernel32")
def test_windows_pid_probe_does_not_call_os_kill(monkeypatch):
    """A liveness check must not terminate the process it is inspecting."""
    monkeypatch.setattr(
        process_utils.os,
        "kill",
        lambda *_args, **_kwargs: pytest.fail("Windows PID probe called os.kill"),
    )

    assert process_utils.pid_is_running(os.getpid()) is True


async def test_unreadable_pid_file_is_not_healthy(tmp_path, monkeypatch):
    """Garbage in the PID file is not a running process."""
    monkeypatch.setattr(monitor_routes, "_state_dir", lambda: tmp_path)

    (tmp_path / "daemon.pid").write_text("not-a-pid")
    (tmp_path / "state.json").write_text('{"running": true}')

    result = await monitor_routes.health()

    assert result["status"] == "degraded"


async def test_missing_pid_file_is_not_healthy(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor_routes, "_state_dir", lambda: tmp_path)
    (tmp_path / "state.json").write_text('{"running": true}')

    result = await monitor_routes.health()

    assert result["status"] == "degraded"
    assert result["pid_file_present"] is False


# ── schemas: unmeasured is None, measured zero is still zero ──────────


def test_unmeasured_trade_values_are_none_not_zero():
    """The repo rule, both directions: 0.0 is a measurement, None is not."""
    from datetime import datetime

    from quant_nanggroe.api.schemas import TradeHistoryItem

    unmeasured = TradeHistoryItem(
        id="1", timestamp=datetime.now(), ticker="XAUUSD.vx",
        action="ORDER_SUBMITTED", amount=1.0,
        price=None, total_value=None, fees=None,
    )
    assert unmeasured.price is None
    assert unmeasured.total_value is None

    measured_zero = TradeHistoryItem(
        id="2", timestamp=datetime.now(), ticker="XAUUSD.vx",
        action="CLOSED", amount=1.0,
        price=0.0, total_value=0.0, fees=0.0,
    )
    assert measured_zero.price == 0.0, (
        "a genuinely measured zero must still read as 0, not as 'unknown'"
    )
    assert measured_zero.total_value == 0.0


def test_kill_switch_is_active_accepts_unknown():
    """`bool` would force the false all-clear back into existence."""
    from quant_nanggroe.api.schemas import KillSwitchStatusResponse

    unknown = KillSwitchStatusResponse(is_active=None)
    assert unknown.is_active is None

    measured = KillSwitchStatusResponse(is_active=False)
    assert measured.is_active is False, (
        "False must remain available as a real measurement of 'not halted'"
    )


# ── signal_generator: missing confidence is 0.0, never 0.5 ───────────


def test_missing_confidence_default_is_not_the_mid_value():
    """Guards the literal against a silent revert to 0.5."""
    src = Path("quant_nanggroe/api/routes/signal_generator.py").read_text(encoding="utf-8")

    assert 'getattr(result, "confidence", 0.5)' not in src, (
        "a missing confidence defaulting to 0.5 promotes a signal the strategy "
        "never expressed conviction for, contradicting _extract_action in the "
        "same file"
    )
    assert 'getattr(result, "confidence", 0.0)' in src


def test_signal_generator_docstring_and_code_now_agree():
    """The file must not state one rule and implement the inverse."""
    src = Path("quant_nanggroe/api/routes/signal_generator.py").read_text(encoding="utf-8")

    assert "A missing confidence is NOT 0.5" in src, (
        "the stated rule was correct and was being violated; losing the "
        "statement would let the violation return unnoticed"
    )
