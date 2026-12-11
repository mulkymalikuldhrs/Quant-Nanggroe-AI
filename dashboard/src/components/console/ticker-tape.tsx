"use client";

import { ArrowDown, ArrowUp, Wifi } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { WSTicker } from "@/lib/websocket";
import { socketVerdict } from "@/lib/health-verdict";
import { cn, isMeasured } from "@/lib/utils";

/**
 * The tape and the price grid render the same three facts (symbol, price,
 * 24h change) but answer different questions: the tape is a glance, the grid
 * is a reading. Both are kept as one component so the "unmeasured change is
 * not a flat gain" rule is stated once — `null >= 0` is true in JavaScript,
 * and the original code painted an unreported change green before
 * `null.toFixed(2)` threw.
 */
export const TICKER_ROW_HEIGHT = 18;

export function TickerTape({ symbols }: { symbols: Array<[string, WSTicker]> }) {
  if (symbols.length === 0) return null;
  return (
    <div className="double-bezel p-2">
      <div className="ticker-tape">
        <div className="ticker-tape-inner">
          {[...symbols, ...symbols].map(([symbol, data], i) => {
            const change24h = data.change_24h;
            return (
              <div key={`${symbol}-${i}`} className="flex items-center gap-3 shrink-0">
                <span className="text-xs font-medium text-white/70">{symbol}</span>
                <span className="text-xs font-mono text-white">
                  {Number.isFinite(Number(data.price))
                    ? `$${Number(data.price).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                    : "—"}
                </span>
                {isMeasured(change24h) ? (
                  <span
                    className={cn(
                      "text-[10px] font-mono flex items-center gap-0.5",
                      change24h >= 0 ? "text-profit" : "text-loss",
                    )}
                  >
                    {change24h >= 0 ? <ArrowUp className="w-2.5 h-2.5" /> : <ArrowDown className="w-2.5 h-2.5" />}
                    {Math.abs(change24h).toFixed(2)}%
                  </span>
                ) : (
                  <span
                    className="text-[10px] font-mono text-white/25"
                    title="Backend reported no 24h change"
                  >
                    —
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function LivePriceGrid({
  symbols,
  wsConnected,
  connectionError,
}: {
  symbols: Array<[string, WSTicker]>;
  wsConnected: boolean;
  connectionError: string | null | undefined;
}) {
  const socket = socketVerdict(wsConnected, connectionError);
  if (symbols.length === 0) {
    return (
      <p className="text-xs text-white/30 py-6 text-center">
        No ticker has arrived on the feed yet. Prices appear here only after a
        live quote, never as a placeholder.
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-mono uppercase tracking-[0.1em] text-white/30">
          {symbols.length} instruments
        </span>
        <Badge variant={socket.variant} size="sm" pulse={wsConnected}>
          <Wifi className="w-3 h-3 mr-1" />
          {socket.label}
        </Badge>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-2">
        {symbols.map(([symbol, data]) => (
          <div key={symbol} className="bbg-cell flex items-center justify-between">
            <div>
              <p className="text-[11px] font-medium text-white/70">{symbol}</p>
              <p className="text-[10px] text-white/30">
                {typeof data.volume === "number" && data.volume > 0
                  ? `Vol ${data.volume.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
                  : "Vol —"}
              </p>
            </div>
            <div className="text-right">
              <p className="text-xs font-mono text-white font-medium">
                {isMeasured(data.price)
                  ? `$${data.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                  : "—"}
              </p>
              {isMeasured(data.change_24h) ? (
                <p
                  className={cn(
                    "text-[10px] font-mono",
                    data.change_24h >= 0 ? "text-profit" : "text-loss",
                  )}
                >
                  {data.change_24h >= 0 ? "+" : ""}
                  {data.change_24h.toFixed(2)}%
                </p>
              ) : (
                <p className="text-[10px] font-mono text-white/25">—</p>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
