"use client";

import { TerminalPanel } from "../TerminalPanel";

export interface ChartPoint {
  t: string | number;
  v: number;
}

export interface TerminalChartPanelProps {
  symbol: string;
  series?: ChartPoint[];
  loading?: boolean;
  error?: string | null;
  onRefresh?: () => void;
}

export function TerminalChartPanel({
  symbol,
  series,
  loading,
  error,
  onRefresh,
}: TerminalChartPanelProps) {
  return (
    <TerminalPanel
      title={`CHART — ${symbol}`}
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
        {!series && !error && !loading && (
          <div className="text-white/30">No series — wire to /api/market/kline or chart adapter</div>
        )}
        {series && series.length > 0 && (
          <div className="space-y-1">
            <div className="text-white/60">points: {series.length}</div>
            <div className="flex flex-wrap gap-1">
              {series.slice(-8).map((p, i) => (
                <span key={i} className="border border-[#FFA500]/20 rounded px-1">
                  {p.t}: {p.v}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
