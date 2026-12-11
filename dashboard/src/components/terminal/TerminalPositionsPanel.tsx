"use client";

import { TerminalPanel } from "./TerminalPanel";
import type { Position } from "@/lib/api-client";

export interface TerminalPositionsPanelProps {
  positions: Position[];
  positionsError: string | null;
}

export function TerminalPositionsPanel({
  positions,
  positionsError,
}: TerminalPositionsPanelProps) {
  const rows = positions.slice(0, 12);

  return (
    <TerminalPanel title="POSITIONS — LIVE BROKER TRUTH">
      <table className="w-full text-[11px] mt-2">
        <thead>
          <tr className="text-white/40 border-b border-[#FFA500]/20">
            <th className="text-left p-1">SYM</th>
            <th className="text-right">QTY</th>
            <th className="text-right">ENTRY</th>
            <th className="text-right">PNL</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p, i) => (
            <tr key={i} className="border-b border-white/5">
              <td className="p-1">{p.symbol}</td>
              <td className="text-right">{p.quantity}</td>
              <td className="text-right">{p.avgPrice}</td>
              <td
                className="text-right"
                style={{
                  color:
                    p.pnl == null
                      ? "#888"
                      : p.pnl >= 0
                        ? "#00C805"
                        : "#FF2F2F",
                }}
              >
                {p.pnl ?? "—"}
              </td>
            </tr>
          ))}
          {positionsError ? (
            <tr>
              <td colSpan={4} className="text-center py-6 text-red-400/80">
                /api/trading/positions FAILED — {positionsError}. Position state
                is NOT known; this is not an empty book.
              </td>
            </tr>
          ) : !rows.length ? (
            <tr>
              <td colSpan={4} className="text-center py-6 text-white/20">
                no open positions — /api/trading/positions responded with an
                empty list
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </TerminalPanel>
  );
}
