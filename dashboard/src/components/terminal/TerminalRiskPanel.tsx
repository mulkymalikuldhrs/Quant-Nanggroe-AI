"use client";

import { TerminalPanel } from "./TerminalPanel";

export interface TerminalRiskPanelProps {
  var95: string | number | null;
  cvar95: string | number | null;
  drawdown: string | number | null;
  kill: string;
  isConnected: boolean;
  realtimeRisk: unknown;
  riskError: string | null;
}

export function TerminalRiskPanel({
  var95,
  cvar95,
  drawdown,
  kill,
  isConnected,
  realtimeRisk,
  riskError,
}: TerminalRiskPanelProps) {
  const mode = isConnected && realtimeRisk ? "(WS)" : "(REST)";

  return (
    <TerminalPanel title={`RISK — 9 GATE ${mode}`}>
      <div className="p-2 space-y-1">
        <div className="flex justify-between">
          <span>VaR95</span>
          <span>{var95 ?? "—"}</span>
        </div>
        <div className="flex justify-between">
          <span>CVaR95</span>
          <span>{cvar95 ?? "—"}</span>
        </div>
        <div className="flex justify-between">
          <span>DD</span>
          <span>{drawdown ?? "—"}</span>
        </div>
        <div className="text-[10px] text-white/30 mt-2">
          kill: {kill} — wired to /api/portfolio/risk (no mock)
        </div>
        {riskError && (
          <div className="text-[10px] text-red-400/80 mt-1">
            /api/portfolio/risk FAILED — {riskError}. Risk not measured.
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
