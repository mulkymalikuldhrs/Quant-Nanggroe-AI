"use client";

import { TerminalPanel } from "../TerminalPanel";

export interface CAPMResult {
  beta?: number | null;
  alpha?: number | null;
  expectedReturn?: number | null;
  riskFreeRate?: number | null;
  marketReturn?: number | null;
}

export interface TerminalCAPMPanelProps {
  result?: CAPMResult | null;
  loading?: boolean;
  error?: string | null;
  onRun?: () => void;
}

export function TerminalCAPMPanel({
  result,
  loading,
  error,
  onRun,
}: TerminalCAPMPanelProps) {
  return (
    <TerminalPanel
      title="CAPM"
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
          <div className="text-white/30">No CAPM result — wire to /api/analytics/capm</div>
        )}
        {result && (
          <div className="space-y-1">
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>risk free</span>
              <span>{result.riskFreeRate == null ? "—" : `${result.riskFreeRate.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>market</span>
              <span>{result.marketReturn == null ? "—" : `${result.marketReturn.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>beta</span>
              <span>{result.beta == null ? "—" : `${result.beta.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between border-b border-[#FFA500]/10 py-1">
              <span>alpha</span>
              <span>{result.alpha == null ? "—" : `${result.alpha.toFixed(4)}`}</span>
            </div>
            <div className="flex justify-between py-1">
              <span>exp return</span>
              <span>{result.expectedReturn == null ? "—" : `${result.expectedReturn.toFixed(4)}`}</span>
            </div>
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
