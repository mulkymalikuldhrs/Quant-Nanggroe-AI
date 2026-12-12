"use client";

import { TerminalPanel } from "./TerminalPanel";

export interface TerminalPricesPanelProps {
  prices: Record<string, { price?: string | number | null; change_24h?: number | null }>;
  isConnected: boolean;
  priceError: string | null;
}

export function TerminalPricesPanel({
  prices,
  isConnected,
  priceError,
}: TerminalPricesPanelProps) {
  const keys = Object.keys(prices);
  const status = isConnected ? "WS CONNECTED" : "WS DOWN — REST SEED";
  const meta = keys.length === 0 && !priceError && isConnected ? "waiting" : undefined;

  return (
    <TerminalPanel title={`PRICES — ${status}`} meta={meta}>
      <div className="p-2 space-y-1 text-[11px]">
        {keys.map((k) => {
          const v = prices[k];
          const price = v?.price ?? "—";
          const change = v?.change_24h;
          const color =
            change == null
              ? undefined
              : change >= 0
                ? "#00C805"
                : "#FF2F2F";
          return (
            <div
              key={k}
              className="flex justify-between border-b border-[#FFA500]/10 py-1"
            >
              <span>{k}</span>
              <span style={{ color: color }}>{price}</span>
            </div>
          );
        })}
        {keys.length === 0 && (
          <div className="text-white/30">
            {priceError
              ? `REST seed FAILED (/api/market/price: ${priceError}) — no prices measured`
              : isConnected
                ? "WS connected, no quotes received yet — waiting"
                : "no feed — WS down and /api/market/price not attempted or empty"}
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
