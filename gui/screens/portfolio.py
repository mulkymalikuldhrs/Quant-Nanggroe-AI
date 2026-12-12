"""Portfolio — positions, P&L, unresolved exits bucket.

Honesty contract: an empty position list is reported with cause+action; an
unresolved exit is never folded into a loss or a zero.
"""
from __future__ import annotations

from gui.honesty import Provenance, as_dict, as_list, format_number, pick
from gui.screens.base import BaseScreen
from gui.widgets import DataTable, MetricTile


class PortfolioScreen(BaseScreen):
    TITLE = "Portfolio"

    def fetch(self):
        return {
            "summary": self.client.portfolio_summary(),
            "positions": self.client.positions(),
            "risk": self.client.portfolio_risk(),
        }

    def render(self, payload) -> None:
        self.clear_content()
        summary = as_dict(payload.get("summary"))
        positions_payload = as_dict(payload.get("positions"))
        risk = as_dict(payload.get("risk"))
        self.set_provenance(Provenance("/api/portfolio/summary", pick(risk, "timestamp")).label())

        for title, key, suffix in (
            ("Total value", "total_value", ""),
            ("Cash", "cash_balance", ""),
            ("Unrealized P&L", "unrealized_pnl", ""),
            ("Realized P&L", "realized_pnl", ""),
        ):
            tile = MetricTile(title)
            tile.set_value(
                pick(summary, key),
                provenance=Provenance("/api/portfolio/summary", pick(risk, "timestamp")),
                suffix=suffix,
            )
            self.content_layout.addWidget(tile)

        positions = as_list(pick(positions_payload, "positions"))
        table = DataTable(["Symbol", "Qty", "Avg price", "Current", "P&L"])
        table.set_rows([
            [
                pick(row, "ticker", "symbol"),
                format_number(pick(row, "amount", "quantity")),
                format_number(pick(row, "avg_price", "entry_price")),
                format_number(pick(row, "current_price")),
                format_number(pick(row, "pnl")),
            ]
            for row in positions if isinstance(row, dict)
        ])
        self.content_layout.addWidget(table)

        unresolved = MetricTile("Unresolved exits")
        # The summary endpoint does not publish an unresolved-exit bucket. Say
        # so instead of rendering a confident 0.
        bucket = pick(summary, "unresolved_exits")
        if bucket is None:
            unresolved.set_empty(
                "This backend response has no unresolved-exit field",
                "inspect the journal via /api/trading/history; do not read this as zero",
            )
        else:
            unresolved.set_value(bucket, provenance=Provenance("/api/portfolio/summary"))
        self.content_layout.addWidget(unresolved)

        if not positions:
            empty = MetricTile("Open positions")
            empty.set_empty(
                "No open positions reported by the execution manager",
                "verify the broker connection under Operations",
            )
            self.content_layout.addWidget(empty)
