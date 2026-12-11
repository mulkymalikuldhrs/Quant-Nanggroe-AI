"""Operations — health, doctor findings, guardian, event stream entry point.

Honesty contract: HTTP 503 is rendered as STOP (``show_stopped``), not as a
degraded badge. A component with no message shows its status only.
"""
from __future__ import annotations

from gui.honesty import Provenance, as_dict, as_list, format_number, pick
from gui.screens.base import BaseScreen
from gui.widgets import DataTable


def _text(message: str):
    from PyQt6.QtWidgets import QLabel
    label = QLabel(message)
    label.setWordWrap(True)
    return label

def _label(text: str):
    from PyQt6.QtWidgets import QLabel
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label

class OperationsScreen(BaseScreen):
    TITLE = "Operations"

    def fetch(self):
        return {
            "health": self.client.system_health(),
            "doctor": self.client.doctor(),
            "guardian": self.client.guardian(),
            "events": self.client.security_events(limit=50),
        }

    def render(self, payload) -> None:
        self.clear_content()
        health = as_dict(payload.get("health"))
        doctor = as_dict(payload.get("doctor"))
        guardian = as_dict(payload.get("guardian"))
        self.set_provenance(Provenance("/api/system/health", pick(health, "timestamp")).label())

        components = [c for c in (health.get("components") or []) if isinstance(c, dict)]
        table = DataTable(["Component", "Status", "Latency ms", "Message"])
        table.set_rows([
            [
                pick(c, "name"),
                pick(c, "status"),
                format_number(pick(c, "latency_ms"), decimals=1),
                pick(c, "message"),
            ]
            for c in components
        ])
        self.content_layout.addWidget(table)
        if not components:
            self.content_layout.addWidget(_text(
                "The health endpoint returned no components. This is NOT a healthy system.\n"
                "Next: run /api/system/doctor and inspect the server log."
            ))

        findings = as_list(pick(doctor, "findings"))
        finding_table = DataTable(["ID", "Severity", "Detail", "Fix"])
        finding_table.set_rows([
            [
                pick(f, "id"),
                pick(f, "severity"),
                pick(f, "message", "detail"),
                "auto" if pick(f, "fixable") else "manual",
            ]
            for f in findings if isinstance(f, dict)
        ])
        self.content_layout.addWidget(_text(f"Doctor findings: {len(findings)}"))
        self.content_layout.addWidget(finding_table)

        guardian_status = pick(guardian, "status")
        self.content_layout.addWidget(_text(
            f"Guardian: {guardian_status if guardian_status is not None else '—'}"
        ))

        events = as_list(pick(payload, "events"))
        self.content_layout.addWidget(_label("Event stream"))
        ev_table = DataTable(["Time", "Type", "Severity", "Agent", "Message"])
        ev_table.set_rows([
            [
                pick(row, "timestamp"),
                pick(row, "type"),
                pick(row, "severity"),
                pick(row, "agent"),
                pick(row, "message"),
            ]
            for row in events if isinstance(row, dict)
        ])
        self.content_layout.addWidget(ev_table)
        if not events:
            self.content_layout.addWidget(_text(
                "No security/audit events in the last 50 entries"
            ))



