"""Today — gate verdict, exposure, P&L, exceptions, next action.

Honesty contract: a missing number is ``—``; an unreadable gate is UNKNOWN and
never rendered as GO.
"""
from __future__ import annotations

from gui.honesty import Provenance, as_dict, pick
from gui.screens.base import BaseScreen
from gui.widgets import MetricTile


class TodayScreen(BaseScreen):
    TITLE = "Today"

    def fetch(self):
        return {
            "readiness": self.client.readiness(),
            "summary": self.client.portfolio_summary(),
            "risk": self.client.portfolio_risk(),
            "status": self.client.status(),
        }

    def render(self, payload) -> None:
        self.clear_content()
        readiness = as_dict(payload.get("readiness"))
        summary = as_dict(payload.get("summary"))
        risk = as_dict(payload.get("risk"))
        status = as_dict(payload.get("status"))

        verdict = pick(readiness, "verdict")
        gate = MetricTile("Capital gate")
        gate.set_text(verdict, provenance=Provenance("/api/readiness", pick(readiness, "timestamp")))

        exposure = MetricTile("Exposure (total value)")
        exposure.set_value(
            pick(summary, "total_value"),
            provenance=Provenance("/api/portfolio/summary", pick(risk, "timestamp")),
        )

        pnl = MetricTile("Realized P&L")
        pnl.set_value(pick(summary, "realized_pnl"), provenance=Provenance("/api/portfolio/summary"))

        kill = as_dict(pick(status, "kill_switch"))
        active = pick(kill, "active")
        halt = MetricTile("Kill switch")
        if active is None:
            halt.set_value(None, provenance=Provenance("/api/qna-status", pick(status, "timestamp")))
        else:
            halt.set_text("HALTED" if active else "inactive",
                          provenance=Provenance("/api/qna-status", pick(status, "timestamp")))

        reasons = [
            f"{c.get('name')}: {c.get('detail')}"
            for c in (readiness.get("components") or [])
            if isinstance(c, dict) and c.get("hard") and not c.get("points")
        ]
        exceptions = MetricTile("Exceptions")
        if reasons:
            exceptions.set_text(f"{len(reasons)} hard gate(s)", provenance=Provenance("/api/readiness"))
            exceptions.setToolTip("\n".join(reasons))
        else:
            exceptions.set_empty(
                "No hard-gate failures reported" if readiness else "Gate report is unavailable",
                "open Risk for the reason codes" if readiness else "check /api/system/health",
            )

        next_action = MetricTile("Next action")
        if not verdict:
            next_action.set_empty("No verdict from the backend", "load Risk and Operations")
        elif "NO-GO" in str(verdict).upper():
            next_action.set_text("Clear hard gates before any capital", provenance=Provenance("/api/readiness"))
        else:
            next_action.set_text("Review exceptions", provenance=Provenance("/api/readiness"))

        for tile in (gate, exposure, pnl, halt, exceptions, next_action):
            self.content_layout.addWidget(tile)
