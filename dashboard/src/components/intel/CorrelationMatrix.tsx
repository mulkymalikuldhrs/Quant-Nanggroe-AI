"use client";

import { useState, useEffect, useCallback } from "react";

interface CorrResponse {
  symbols: string[];
  timeframe: string;
  matrix: Record<string, Record<string, number | null>>;
}

// ponytail: fixed default basket — the 6 canonical QNA symbols; no
// symbol picker until someone asks to correlate arbitrary pairs.
const DEFAULT_SYMBOLS = "BTC-USD,ETH-USD,SOL-USD,EURUSD,GBPUSD,USDJPY";

function corrColor(v: number | null): string {
  if (v == null) return "bg-white/[0.03] text-white/20";
  const a = Math.min(1, Math.abs(v));
  if (v >= 0) return `bg-emerald-500/${Math.round(a * 25) + 5} text-emerald-300`;
  return `bg-red-500/${Math.round(a * 25) + 5} text-red-300`;
}

export default function CorrelationMatrix() {
  const [data, setData] = useState<CorrResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState<string | null>(null);

  const fetchCorr = useCallback(async () => {
    setLoading(true);
    setDown(null);
    try {
      const res = await fetch(`/api/market/correlation?symbols=${DEFAULT_SYMBOLS}&timeframe=1d&limit=90`);
      if (!res.ok) {
        const d = await res.json().catch(() => null);
        setDown(d?.detail || `HTTP ${res.status}`);
        setData(null);
        return;
      }
      setData(await res.json());
    } catch {
      setDown("Backend unreachable");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchCorr(); }, [fetchCorr]);

  return (
    <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-4">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h3 className="text-sm font-medium text-white">Correlation Matrix</h3>
          <p className="text-[10px] text-white/30">Pearson r · daily returns · 90 bars</p>
        </div>
        <button
          onClick={fetchCorr}
          disabled={loading}
          className="text-[10px] px-2 py-1 rounded border border-white/10 text-white/50 hover:text-white/80 hover:border-amber-500/40 disabled:opacity-40"
        >
          {loading ? "…" : "Refresh"}
        </button>
      </div>
      {down && (
        <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded p-3">
          Unavailable — {down}
        </div>
      )}
      {!down && data && (
        <div className="overflow-x-auto">
          <table className="text-[10px] font-mono border-collapse">
            <thead>
              <tr>
                <th className="p-1.5 text-left text-white/30" />
                {data.symbols.map((s) => (
                  <th key={s} className="p-1.5 text-white/40">{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.symbols.map((row) => (
                <tr key={row}>
                  <td className="p-1.5 text-white/40 whitespace-nowrap">{row}</td>
                  {data.symbols.map((col) => {
                    const v = data.matrix[row]?.[col];
                    return (
                      <td key={col} className={`p-1.5 text-center ${corrColor(v)}`}>
                        {v == null ? "—" : v.toFixed(2)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!down && loading && !data && (
        <p className="text-xs text-white/30">Measuring…</p>
      )}
    </div>
  );
}
