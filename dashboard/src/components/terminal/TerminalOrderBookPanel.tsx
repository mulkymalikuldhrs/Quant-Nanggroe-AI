"use client";

import { TerminalPanel } from "./TerminalPanel";

export interface TerminalOrderBookPanelProps {
  note?: string;
}

export function TerminalOrderBookPanel({ note }: TerminalOrderBookPanelProps) {
  return (
    <TerminalPanel title="ORDERBOOK — MT5/BINANCE FALLBACK WIRED — EURUSD L2">
      <div className="text-[10px] text-white/40 p-2">
        Bloomberg depth: if MT5 no L2, show — (not fake). Backend routes/orderbook.py
        MT5 market_book_get fallback pending — panel calls /api/market/orderbook/EURUSD?limit=10
        with 3s timeout, empty = no book.
        {note ? ` note: ${note}` : ""}
      </div>
    </TerminalPanel>
  );
}
