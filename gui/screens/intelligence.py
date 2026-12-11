"""Intelligence — feeds with provenance, macro calendar, market regime.

Honesty contract: every feed names its source and timestamp; a missing feed is
reported as missing, not as a neutral/zero reading.
"""
from __future__ import annotations

import os

from gui.honesty import Provenance, as_dict, as_list, format_number, format_timestamp, pick
from gui.screens.base import BaseScreen
from gui.widgets import MetricTile


class IntelligenceScreen(BaseScreen):
    TITLE = "Intelligence"

    def fetch(self):
        return {
            "regime": self.client.market_regime(),
            "signals": self.client.signals(),
            "macro": self.client.fomc_events(),
            "orderbook": self.client.orderbook(self._symbol()),
        }

    def _symbol(self) -> str:
        return os.environ.get("QNA_GUI_SYMBOL") or "EURUSD"

    def render(self, payload) -> None:
        self.clear_content()
        regime = as_dict(payload.get("regime"))
        signals_payload = as_dict(payload.get("signals"))
        macro = as_dict(payload.get("macro"))
        self.set_provenance(Provenance("/api/monitor/regime", pick(regime, "timestamp")).label())

        regime_tile = MetricTile("Market regime")
        regime_name = pick(regime, "regime")
        if regime_name is None:
            regime_tile.set_empty(
                "No regime_state.json behind /api/monitor/regime",
                "run the regime detector or verify the state directory",
            )
        else:
            regime_tile.set_text(str(regime_name),
                                 provenance=Provenance("/api/monitor/regime", pick(regime, "timestamp")))
        self.content_layout.addWidget(regime_tile)

        signals = as_list(pick(signals_payload, "signals"))
        if not signals:
            empty = MetricTile("Signals")
            empty.set_empty(
                "The autonomous pipeline reported no signal",
                "check /api/autonomous/status before assuming a quiet market",
            )
            self.content_layout.addWidget(empty)
        for signal in signals[:10]:
            if not isinstance(signal, dict):
                continue
            tile = MetricTile(str(pick(signal, "symbol") or "signal"))
            confidence = pick(signal, "confidence")
            tile.set_text(
                f"{pick(signal, 'signal') or '—'} · confidence {format_number(confidence)}",
                provenance=Provenance("/api/market/signals", pick(signal, "timestamp")),
            )
            self.content_layout.addWidget(tile)

        events = as_list(pick(macro, "events"))
        macro_tile = MetricTile("FOMC events")
        if events:
            macro_tile.set_text(f"{len(events)} scheduled", provenance=Provenance(
                str(pick(macro, "source") or "federalreserve.gov")))
            macro_tile.setToolTip("\n".join(
                f"{pick(e, 'date') or '—'} {pick(e, 'label') or ''}" for e in events if isinstance(e, dict)
            ))
        else:
            macro_tile.set_empty("The macro calendar returned no events", "retry or inspect the feed source")
        self.content_layout.addWidget(macro_tile)

        last = format_timestamp(pick(regime, "timestamp"))
        self.content_layout.addWidget(_text(f"Feed timestamp: {last}"))


def _text(message: str):
    from PyQt6.QtWidgets import QLabel
    label = QLabel(message)
    label.setWordWrap(True)
    return label
