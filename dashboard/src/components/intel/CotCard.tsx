"use client";

import { useCallback, useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";

// Socrata genre names; these are the market labels the CFTC series use.
const MARKET_NAME: Record<string, string> = {
  EUR: "EURO FX Futures",
  BTC: "BITCOIN Futures",
  GC: "GOLD Futures",
  SI: "SILVER Futures",
  CL: "Light Crude Oil Futures",
  SPY: "S&P 500 Stock Index Futures",
  ES: "S&P 500 E-Mini Futures",
  NQ: "E-MINI NASDAQ-100 Futures",
  JPY: "JAPANESE YEN Futures",
  GBP: "BRITISH POUND Futures",
  CHF: "SWISS FRANC Futures",
  CAD: "CANADIAN DOLLAR Futures",
  AUD: "AUSTRALIAN DOLLAR Futures",
};

function resolveMarket(symbol: string): string | null {
  const s = symbol.toUpperCase();
  for (const k of Object.keys(MARKET_NAME)) {
    if (s.includes(k)) return MARKET_NAME[k];
  }
  return null;
}

interface CotStatus {
  signal: string;
  n_extreme_long: number;
  n_extreme_short: number;
  n_balanced: number;
  extreme_assets: Record<string, string>;
}

const STATUS_TONE: Record<string, string> = {
  EXTREME_LONG_OVERBOUGHT: "text-red-400",
  EXTREME_SHORT_OVERSOLD: "text-emerald-400",
  BALANCED: "text-white/60",
};

export default function CotCard({ symbol }: { symbol: string }) {
  const market = resolveMarket(symbol);
  const [status, setStatus] = useState<CotStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchCot = useCallback(async () => {
    try {
      // /api/cot and /api/cot-data never had a producer (the latter read a
      // file that does not exist). The only shipped COT route is the
      // aggregate /api/causal/cot; per-report long/short rows stay unknown.
      const res = await fetch("/api/causal/cot", { cache: "no-store" });
      if (!res.ok) throw new Error(`feed ${res.status}`);
      const json = (await res.json()) as Partial<CotStatus>;
      setStatus({
        signal: json.signal ?? "UNAVAILABLE",
        n_extreme_long: json.n_extreme_long ?? 0,
        n_extreme_short: json.n_extreme_short ?? 0,
        n_balanced: json.n_balanced ?? 0,
        extreme_assets: json.extreme_assets ?? {},
      });
      setError(null);
    } catch (e: unknown) {
      setStatus(null);
      setError(e instanceof Error ? e.message : "fetch failed");
    }
  }, []);

  useEffect(() => {
    fetchCot();
    const iv = setInterval(fetchCot, 30 * 60 * 1000);
    return () => clearInterval(iv);
  }, [fetchCot]);

  const instrumentStatus = market
    ? status?.extreme_assets[market] ??
      status?.extreme_assets[symbol.toUpperCase()] ??
      null
    : null;

  return (
    <ChartCard
      title="COT Positioning"
      subtitle="CFTC non-commercial, aggregate"
      action={
        error ? (
          <button
            onClick={fetchCot}
            className="px-2 py-0.5 text-[10px] bg-white/5 border border-white/10 rounded hover:bg-white/10 text-white/60"
          >
            Retry
          </button>
        ) : undefined
      }
    >
      {status === null ? (
        <p className="text-sm text-red-300 py-6 text-center">
          COT feed unavailable{error ? ` — ${error}` : ""}.
        </p>
      ) : status.signal === "UNAVAILABLE" ? (
        <p className="text-sm text-white/30 py-6 text-center">
          COT analyzer not connected — no positioning reported.
        </p>
      ) : (
        <div className="space-y-2 py-1">
          <div className="flex items-center justify-between text-xs">
            <span className="text-white/40 uppercase tracking-wider">{market ?? symbol}</span>
            <span className={instrumentStatus ? (STATUS_TONE[instrumentStatus] ?? "text-white/60") : "text-white/30"}>
              {instrumentStatus ?? "no per-instrument status reported"}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center font-mono">
            <div>
              <div className="text-lg text-red-400">{status.n_extreme_long}</div>
              <div className="text-[10px] uppercase tracking-wider text-white/30">extreme long</div>
            </div>
            <div>
              <div className="text-lg text-emerald-400">{status.n_extreme_short}</div>
              <div className="text-[10px] uppercase tracking-wider text-white/30">extreme short</div>
            </div>
            <div>
              <div className="text-lg text-white/60">{status.n_balanced}</div>
              <div className="text-[10px] uppercase tracking-wider text-white/30">balanced</div>
            </div>
          </div>
          <p className="text-[10px] text-white/25">
            Aggregate signal {status.signal}. Report-level long/short rows are
            not published by the backend.
          </p>
        </div>
      )}
    </ChartCard>
  );
}
