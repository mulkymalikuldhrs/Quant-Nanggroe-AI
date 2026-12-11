"""Activity — trades, pending orders, execution audit.

Honesty contract: an empty activity list states the query window and the next
action; null prices stay ``—``.
"""
from __future__ import annotations

from gui.honesty import Provenance, as_dict, as_list, format_number, pick
from gui.screens.base import BaseScreen
from gui.widgets import DataTable


class ActivityScreen(BaseScreen):
    TITLE = "Activity"

    def fetch(self):
        return {
            "history": self.client.trade_history(limit=100),
            "orders": self.client.pending_orders(),
            "audit": self.client.monitor_audit(limit=50),
        }

    def render(self, payload) -> None:
        self.clear_content()
        history = as_dict(payload.get("history"))
        orders = as_dict(payload.get("orders"))
        self.set_provenance(Provenance("/api/trading/history").label())

        trades = as_list(pick(history, "trades"))
        self.content_layout.addWidget(_label(f"Trades (last {pick(history, 'limit') or '—'})"))
        trade_table = DataTable(["Time", "Symbol", "Side", "Qty", "Price", "P&L"])
        trade_table.set_rows([
            [
                pick(row, "timestamp", "time", "created_at"),
                pick(row, "symbol", "ticker"),
                pick(row, "side", "direction"),
                format_number(pick(row, "quantity", "amount")),
                format_number(pick(row, "price")),
                format_number(pick(row, "pnl")),
            ]
            for row in trades if isinstance(row, dict)
        ])
        self.content_layout.addWidget(trade_table)
        if not trades:
            self.content_layout.addWidget(_empty(
                "The backend reported no trades in this window",
                "widen the window or verify the journal under Operations",
            ))

        pending = as_list(pick(orders, "orders"))
        self.content_layout.addWidget(_label("Pending orders"))
        order_table = DataTable(["ID", "Symbol", "Side", "Qty", "Status"])
        order_table.set_rows([
            [
                pick(row, "id", "order_id"),
                pick(row, "symbol", "ticker"),
                pick(row, "side", "direction"),
                format_number(pick(row, "quantity", "amount")),
                pick(row, "status"),
            ]
            for row in pending if isinstance(row, dict)
        ])
        self.content_layout.addWidget(order_table)

        audit = as_list(pick(payload, "audit"))
        self.content_layout.addWidget(_label("Execution audit"))
        audit_table = DataTable(["Time", "Severity", "Layer", "Message"])
        audit_table.set_rows([
            [
                pick(row, "timestamp", "time"),
                pick(row, "severity"),
                pick(row, "layer"),
                pick(row, "message"),
            ]
            for row in audit if isinstance(row, dict)
        ])
        self.content_layout.addWidget(audit_table)
        if not pending:
            self.content_layout.addWidget(_empty(
                "No pending orders reported",
                "confirm the execution manager is connected under Operations",
            ))


def _label(text: str):
    from PyQt6.QtWidgets import QLabel
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label


def _empty(cause: str, action: str):
    from PyQt6.QtWidgets import QLabel

    from gui.honesty import empty_message
    label = QLabel(empty_message(cause, action))
    label.setWordWrap(True)
    return label
