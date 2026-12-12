"""Risk surfaces must fail LOUD, not report a healthy-looking zero.

Two distinct fail-open shapes were live in the read-only risk views:

1. `GET /api/portfolio/risk` caught every exception and returned
   `PortfolioRiskResponse()`. That object's defaults (api/schemas.py:323) are
   `risk_status="OK"`, `max_drawdown=0.0`, `var_95=0.0`. So a RiskManager
   crash rendered as "risk OK, no drawdown" - byte-for-byte the healthy case.

2. `GET /api/monitor/risk` read `QNAI_STATE_DIR`, which is set nowhere and
   defaulted to the POSIX path "/root/qna-state". The daemon writes
   `paper_state/`. A missing file then defaulted to 0.0 drawdown and
   kill_switch_active=false, i.e. "flat account, switch off" - the exact shape
   of a healthy account, produced by never having measured anything.
"""

from __future__ import annotations

import asyncio
import types

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import monitor
from quant_nanggroe.api.routes.portfolio import get_portfolio_risk
from quant_nanggroe.engine.state_writer import DEFAULT_STATE_DIR


def _req():
    return types.SimpleNamespace(app=object())


# ── /api/portfolio/risk ─────────────────────────────────────────────


def test_portfolio_risk_reports_503_when_the_risk_manager_fails(monkeypatch):
    """A crash must not come back as risk_status OK with zero drawdown."""
    import quant_nanggroe.services as services

    def _boom(app):
        raise RuntimeError("RiskManager exploded")

    monkeypatch.setattr(services, "get_risk_manager", _boom)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(get_portfolio_risk(_req()))

    assert exc.value.status_code == 503, (
        "a failed risk read must surface as 503, not a 200 full of zeros"
    )


def test_portfolio_risk_schema_default_is_not_silently_reachable(monkeypatch):
    """The bare default object is what produced the fake-OK response. It must
    not be what the endpoint hands back on failure."""
    from quant_nanggroe.api.schemas import PortfolioRiskResponse

    default = PortfolioRiskResponse()
    assert default.risk_status == "OK"
    assert default.max_drawdown == 0.0

    # With a healthy manager the endpoint still returns a real payload; the
    # point is that the failure path above is what changed, not this.
    import quant_nanggroe.services as services

    class _RM:
        def status(self):
            # Key name from DrawdownMonitor.get_status(): the monitor emits
            # "max_drawdown_observed", never "max_drawdown".
            return {"drawdown": {"max_drawdown_observed": -12.5, "current_drawdown": -3.0},
                    "overall_status": "TRADING_HALT"}

    monkeypatch.setattr(services, "get_risk_manager", lambda app: _RM())
    out = asyncio.run(get_portfolio_risk(_req()))
    assert out.risk_status == "HALT"
    assert out.max_drawdown == -12.5


# ── /api/monitor/risk ───────────────────────────────────────────────


def test_monitor_reads_the_directory_the_daemon_actually_writes(monkeypatch):
    """Reader and writer must meet. This resolved to a nonexistent POSIX path
    while the real state file sat in paper_state/."""
    monkeypatch.delenv("QNAI_STATE_DIR", raising=False)
    assert monitor._state_dir() == DEFAULT_STATE_DIR
    assert monitor._state_dir().exists(), (
        f"{DEFAULT_STATE_DIR} does not exist; the monitor would read nothing"
    )
    assert "root" not in str(monitor._state_dir()).split("\\")[0].lower()


def test_monitor_respects_an_explicit_override(monkeypatch, tmp_path):
    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    assert monitor._state_dir() == tmp_path


def test_monitor_reports_missing_state_as_unavailable_not_zero(monkeypatch, tmp_path):
    """The dangerous shape is 0.0 drawdown + kill switch false. Absent state
    must be nulls and an explicit status."""
    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    out = asyncio.run(monitor.risk())

    assert out["overall_status"] == "state_unavailable"
    assert out["drawdown"]["current"] is None, (
        "a missing state file reported 0.0 drawdown, which reads as measured"
    )
    assert out["drawdown"]["max"] is None
    assert out["kill_switch_active"] is None, (
        "kill switch reported inactive without ever being read"
    )


def test_monitor_reports_real_state_when_present(monkeypatch, tmp_path):
    import json

    (tmp_path / "state.json").write_text(json.dumps({
        "drawdown": -4.25, "max_drawdown": -40.0,
        "kill_switch": False, "status": "RUNNING",
    }), encoding="utf-8")
    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))

    out = asyncio.run(monitor.risk())
    assert out["overall_status"] == "RUNNING"
    assert out["drawdown"]["current"] == -4.25
    assert out["drawdown"]["max"] == -40.0
    assert out["kill_switch_active"] is False
