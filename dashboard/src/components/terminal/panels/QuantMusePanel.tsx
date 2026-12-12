"use client";

import { TerminalPanel } from "../index";

interface QuantMuseSignal {
  timestamp: string;
  symbol: string;
  direction: string;
  confidence: number;
}

// No backend or proxy route exposes strategy signals. This panel previously
// fetched `/api/strategies/{name}/signals`, which 404s on every render and
// showed a permanent error instead of the truth.
export function QuantMusePanel({ strategyName = "quantmuse_adapter" } = {}) {
  const signals: QuantMuseSignal[] = [];

  return (
    <TerminalPanel title={`QuantMuse — ${strategyName}`}>
      <div className="p-2 space-y-1 text-[11px] max-h-48 overflow-y-auto">
        {signals.length === 0 && (
          <div className="text-white/30">
            Signal API not implemented — no endpoint exposes strategy signals.
          </div>
        )}
      </div>
    </TerminalPanel>
  );
}
