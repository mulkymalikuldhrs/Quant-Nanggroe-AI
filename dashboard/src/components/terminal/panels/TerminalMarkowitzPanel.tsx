"use client";

import { TerminalPanel } from "../TerminalPanel";

export interface MarkowitzResult {
  weights: Record<string, number>;
  expectedReturn?: number | null;
  volatility?: number | null;
  sharpe?: number | null;
}

export interface TerminalMarkowitzPanelProps {
  result?: MarkowitzResult | null;
  loading?: boolean;
  error?: string | null;
  onRun?: () => void;
}

export function TerminalMarkowitzPanel({
  result,
  loading,
  error,
  onRun,
}: TerminalMarkowitzPanelProps) {
  return (
    <TerminalPanel
      title="MARKOWITZ"
      meta={loading ? "running" : undefined}
      action={onRun ? (
        <button
          onClick={onRun}
          className="text-[10px] text-[#FFA500] hover:text-white border border-[#FFA500]/30 rounded px-1"
        >
          RUN
        </button>
      ) : undefined}
    >
      <div className="p-2 text-[11px]">
        {error && <div className="text-red-400">ERROR: {error}</div>}
        {!result && !error && !loading && (
          <div className="text-white/30">No optimization result — wire to /api/portfolio/markowitz</div>
        )}
        {result && (
          <div className="space-y-1">
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>exp return</span>
              <span>{result.expectedReturn == null ? "—" : `${result.expectedReturn.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>volatility</span>
              <span>{result.volatility == null ? "—" : `${result.volatility.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>sharpe</span>
              <span>{result.sharpe == null ? "—" : `${result.sharpe.toFixed(4)}`}</span>
            </div>
            <div className="pt-1">
              <div className="text-white/60 mb-1">weights</div>
              <div className="space-y-1">
                {Object.entries(result.weights).map(([asset, w]) => (
                  <div key={asset} className="flex justify-between">
                    <span>{asset}</span>
                    <span>{w.toFixed(4)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
