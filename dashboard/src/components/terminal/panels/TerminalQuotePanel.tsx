"use client";

import { TerminalPanel } from "../TerminalPanel";

export interface Quote {
  symbol: string;
  bid?: string | number | null;
  ask?: string | number | null;
  last?: string | number | null;
  changePct?: number | null;
  volume?: string | number | null;
}

export interface TerminalQuotePanelProps {
  symbol: string;
  quote?: Quote | null;
  loading?: boolean;
  error?: string | null;
  onRefresh?: () => void;
}

export function TerminalQuotePanel({
  symbol,
  quote,
  loading,
  error,
  onRefresh,
}: TerminalQuotePanelProps) {
  const changeColor = quote?.changePct == null ? undefined : quote.changePct >= 0 ? "#00C805" : "#FF2F2F";
  return (
    <TerminalPanel
      title={`QUOTE — ${symbol}`}
      meta={loading ? "loading" : undefined}
      action={onRefresh ? (
        <button
          onClick={onRefresh}
          className="text-[10px] text-[#FFA500] hover:text-white border border-[#FFA500]/30 rounded px-1"
        >
          REFRESH
        </button>
      ) : undefined}
    >
      <div className="p-2 text-[11px] space-y-1">
        {error && <div className="text-red-400">ERROR: {error}</div>}
        {!quote && !error && !loading && (
          <div className="text-white/30">No quote loaded — bind adapter to /api/market/quote</div>
        )}
        {quote && (
          <>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>last</span>
              <span style={{ color: changeColor }}>{quote.last ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>bid</span>
              <span>{quote.bid ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>ask</span>
              <span>{quote.ask ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>chg%</span>
              <span style={{ color: changeColor }}>
                {quote.changePct == null ? "—" : `${quote.changePct.toFixed(2)}%`}
              </span>
            </div>
            <div className="flex justify-between py-1">
              <span>volume</span>
              <span>{quote.volume ?? "—"}</span>
            </div>
          </>
        )}
      </div>
    </TerminalPanel>
  );
}
