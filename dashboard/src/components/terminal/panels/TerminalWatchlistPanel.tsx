"use client";

import { TerminalPanel } from "../TerminalPanel";

export interface WatchlistItem {
  symbol: string;
  price?: string | number | null;
  changePct?: number | null;
}

export interface TerminalWatchlistPanelProps {
  items?: WatchlistItem[];
  loading?: boolean;
  error?: string | null;
  onRefresh?: () => void;
}

export function TerminalWatchlistPanel({
  items,
  loading,
  error,
  onRefresh,
}: TerminalWatchlistPanelProps) {
  return (
    <TerminalPanel
      title="WATCHLIST"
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
      <div className="p-2 text-[11px]">
        {error && <div className="text-red-400">ERROR: {error}</div>}
        {!items && !error && !loading && (
          <div className="text-white/30">No watchlist — wire to /api/market/watchlist</div>
        )}
        {items && items.length === 0 && (
          <div className="text-white/30">Watchlist empty</div>
        )}
        {items && items.length > 0 && (
          <div className="space-y-1">
            {items.map((it) => {
              const color = it.changePct == null ? undefined : it.changePct >= 0 ? "#00C805" : "#FF2F2F";
              return (
                <div
                  key={it.symbol}
                  className="flex justify-between border-b border-[#FFA500]/10 py-1"
                >
                  <span>{it.symbol}</span>
                  <span>
                    <span style={{ color }}>{it.price ?? "—"}</span>
                    {it.changePct != null && (
                      <span className="ml-2 text-white/50">{it.changePct.toFixed(2)}%</span>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
