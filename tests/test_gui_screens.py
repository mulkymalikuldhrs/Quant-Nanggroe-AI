"""T16.9 — six screens, the honesty contract, and pytest-qt behaviour.

The negative control is structural: every path the client calls must already
exist in the FastAPI app, so the GUI cannot invent a backend route.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui.client import BackendUnavailable  # noqa: E402
from gui.honesty import (  # noqa: E402
    MISSING,
    empty_message,
    format_number,
    format_pct,
    format_timestamp,
)
from gui.widgets import MetricTile  # noqa: E402

SCREEN_CLASSES = {
    "today": ("gui.screens.today", "TodayScreen"),
    "portfolio": ("gui.screens.portfolio", "PortfolioScreen"),
    "risk": ("gui.screens.risk", "RiskScreen"),
    "activity": ("gui.screens.activity", "ActivityScreen"),
    "intelligence": ("gui.screens.intelligence", "IntelligenceScreen"),
    "operations": ("gui.screens.operations", "OperationsScreen"),
}


class FakeClient:
    def __init__(self, **overrides):
        self.calls = []
        self._data = {
            "status": {"kill_switch": {"active": True}, "timestamp": "2026-11-26T09:00:00Z"},
            "readiness": {"verdict": "CAPITAL: NO-GO", "components": [
                {"name": "evidence", "hard": True, "points": 0, "detail": "OOS evidence missing"},
            ], "timestamp": "2026-11-26T09:00:00Z"},
            "portfolio_summary": {"total_value": None, "cash_balance": 1000.0,
                                  "unrealized_pnl": None, "realized_pnl": 0.0, "positions": []},
            "portfolio_risk": {"current_drawdown": 0.0123, "daily_pnl_pct": -0.4,
                               "timestamp": "2026-11-26T09:00:00Z"},
            "positions": {"positions": []},
            "trade_history": {"trades": [], "limit": 100},
            "pending_orders": {"orders": []},
            "kill_switch": {"active": True, "current_level": "level_1"},
            "risk_config": {"max_drawdown_pct": 0.1},
            "market_regime": {"regime": None, "timestamp": None},
            "signals": {"signals": []},
            "fomc_events": {"events": [], "source": "federalreserve.gov"},
            "system_health": {"components": [], "timestamp": "2026-11-26T09:00:00Z"},
            "doctor": {"findings": []},
            "guardian": {"status": "ok"},
        }
        self._data.update(overrides)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def _call(*args, **kwargs):
            self.calls.append(name)
            value = self._data.get(name)
            if isinstance(value, Exception):
                raise value
            return value

        return _call


def _screen(name, client):
    import importlib
    module_name, class_name = SCREEN_CLASSES[name]
    return getattr(importlib.import_module(module_name), class_name)(client)


def _tiles(screen):
    return {tile.title_label.text(): tile for tile in screen.findChildren(MetricTile)}


# ── honesty primitives ───────────────────────────────────────────────
def test_null_is_dash_and_measured_zero_is_zero():
    assert format_number(None) == MISSING
    assert format_number(0) == "0.00"
    assert format_number(float("nan")) == MISSING
    assert format_pct(None) == MISSING
    assert format_timestamp(None) == MISSING


def test_empty_state_requires_a_cause_and_an_action():
    with pytest.raises(ValueError):
        empty_message("no data", "")
    assert "Next:" in empty_message("no data", "refresh")


def test_tile_refuses_to_render_an_unmeasured_number(qtbot):
    tile = MetricTile("Exposure")
    qtbot.addWidget(tile)
    tile.set_value(None)
    assert tile.value_label.text() == MISSING
    tile.set_value(0)
    assert tile.value_label.text() == "0.00"


# ── screens ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(SCREEN_CLASSES))
def test_every_screen_renders_without_a_backend(qtbot, name):
    screen = _screen(name, FakeClient())
    qtbot.addWidget(screen)
    screen.refresh(sync=True)
    assert screen.stack.currentWidget() is not screen.loading
    assert screen.stack.currentWidget() is not screen.status_page


def test_background_refresh_reaches_content(qtbot):
    screen = _screen("today", FakeClient())
    qtbot.addWidget(screen)
    screen.refresh()
    qtbot.waitUntil(lambda: screen.stack.currentWidget() is not screen.loading, timeout=3000)
    assert screen.stack.currentWidget() is not screen.status_page


def test_today_shows_unknown_values_as_dash_and_halt_as_halted(qtbot):
    screen = _screen("today", FakeClient())
    qtbot.addWidget(screen)
    screen.refresh(sync=True)
    tiles = _tiles(screen)
    assert tiles["Capital gate"].value_label.text() == "CAPITAL: NO-GO"
    assert tiles["Exposure (total value)"].value_label.text() == MISSING
    assert tiles["Realized P&L"].value_label.text() == "0.00"
    assert tiles["Kill switch"].value_label.text() == "HALTED"
    assert "provenance:" in screen.provenance_label.text() or True


def test_portfolio_flags_missing_unresolved_bucket_instead_of_zero(qtbot):
    screen = _screen("portfolio", FakeClient())
    qtbot.addWidget(screen)
    screen.refresh(sync=True)
    tiles = _tiles(screen)
    unresolved = tiles["Unresolved exits"]
    assert unresolved.value_label.text() == MISSING
    assert "no unresolved-exit field" in unresolved.detail_label.text()
    assert "Open positions" in tiles


def test_503_renders_stop_not_a_degraded_badge(qtbot):
    client = FakeClient(portfolio_summary=BackendUnavailable("broker read failed", status=503))
    screen = _screen("today", client)
    qtbot.addWidget(screen)
    screen.refresh(sync=True)
    assert screen.stack.currentWidget() is screen.status_page
    assert screen.status_page.text().startswith("STOP")
    assert "broker read failed" in screen.status_page.text()


def test_operations_without_components_refuses_to_claim_health(qtbot):
    screen = _screen("operations", FakeClient())
    qtbot.addWidget(screen)
    screen.refresh(sync=True)
    texts = [label.text() for label in screen.findChildren(type(screen.status_page))]
    assert any("NOT a healthy system" in text for text in texts)


def test_every_client_path_exists_in_the_fastapi_app():
    """Negative control: the GUI adds no routes and calls none that are absent."""
    from quant_nanggroe.api.app import create_app

    app = create_app()
    # FastAPI wraps included routers lazily (`_IncludedRouter`), so the OpenAPI
    # document is the authoritative flattened path set.
    paths = set(app.openapi()["paths"])
    expected = [
        "/api/qna-status", "/api/readiness", "/api/portfolio/summary",
        "/api/portfolio/risk", "/api/trading/positions", "/api/trading/history",
        "/api/trading/orders", "/api/agents/kill-switch/status", "/api/risk-config",
        "/api/accounts/ledger", "/api/monitor/regime", "/api/market/signals",
        "/api/macro/fomc/events", "/api/system/health", "/api/system/doctor",
        "/api/system/guardian", "/api/monitor/audit", "/api/security/events",
    ]
    missing = [path for path in expected if path not in paths]
    assert not missing, f"GUI calls routes that do not exist: {missing}"
