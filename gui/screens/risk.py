"""Risk — gate verdict + reason code, utilization, kill switch, limits.

Honesty contract: an unreadable kill-switch or limit is UNKNOWN, never
"inactive" and never a default number.
"""
from __future__ import annotations

from gui.honesty import Provenance, as_dict, format_pct, pick
from gui.screens.base import BaseScreen
from gui.widgets import MetricTile


class RiskScreen(BaseScreen):
    TITLE = "Risk"

    def fetch(self):
        return {
            "readiness": self.client.readiness(),
            "risk": self.client.portfolio_risk(),
            "kill": self.client.kill_switch(),
            "limits": self.client.risk_config(),
        }

    def render(self, payload) -> None:
        self.clear_content()
        readiness = as_dict(payload.get("readiness"))
        risk = as_dict(payload.get("risk"))
        kill = as_dict(payload.get("kill"))
        limits = as_dict(payload.get("limits"))
        self.set_provenance(Provenance("/api/readiness", pick(readiness, "timestamp")).label())

        verdict = MetricTile("Gate verdict")
        verdict.set_text(pick(readiness, "verdict"), provenance=Provenance("/api/readiness"))

        reason = MetricTile("Reason code")
        components = [c for c in (readiness.get("components") or []) if isinstance(c, dict)]
        failed = [c for c in components if c.get("hard") and not c.get("points")]
        if failed:
            reason.set_text(str(failed[0].get("detail") or failed[0].get("name")),
                            provenance=Provenance("/api/readiness"))
        elif components:
            reason.set_text("No hard failure reported", provenance=Provenance("/api/readiness"))
        else:
            reason.set_empty("Backend returned no gate components", "run /api/readiness and doctor")

        utilization = MetricTile("Current drawdown")
        utilization.set_value(
            pick(risk, "current_drawdown"),
            provenance=Provenance("/api/portfolio/risk", pick(risk, "timestamp")),
            decimals=4,
        )

        daily = MetricTile("Daily P&L %")
        daily.set_text(
            format_pct(pick(risk, "daily_pnl_pct"), fraction=False),
            provenance=Provenance("/api/portfolio/risk", pick(risk, "timestamp")),
        )

        active = pick(kill, "active", "is_active")
        level = pick(kill, "current_level", "level")
        halt = MetricTile("Kill switch")
        if active is None:
            halt.set_value(None, provenance=Provenance("/api/agents/kill-switch/status"))
        else:
            halt.set_text(
                f"{'HALTED' if active else 'inactive'} · level {level if level is not None else '—'}",
                provenance=Provenance("/api/agents/kill-switch/status"),
            )

        max_dd = MetricTile("Max drawdown limit")
        max_dd.set_value(
            pick(limits, "max_drawdown_pct"),
            provenance=Provenance("/api/risk-config"),
        )

        for tile in (verdict, reason, utilization, daily, halt, max_dd):
            self.content_layout.addWidget(tile)
