"use client";

import { useCallback, useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";

interface FngPoint {
  value: number | undefined;
  timestamp: string | undefined;
}

function labelFor(v: number): string {
  return v > 60 ? "Greed" : v > 40 ? "Neutral" : "Fear";
}

function toneFor(v: number): string {
  return v > 60 ? "text-emerald-400" : v > 40 ? "text-white/50" : "text-red-400";
}

export default function FearGreedCard() {
  const [data, setData] = useState<FngPoint[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchFng = useCallback(async () => {
    try {
      // /api/feargreed never existed (no local route, no backend route).
      // /api/market/sentiment returns { fear_greed_index, overall, ... } and
      // only the current value, so history stays explicitly unknown.
      const res = await fetch("/api/market/sentiment", { cache: "no-store" });
      if (!res.ok) throw new Error(`feed ${res.status}`);
      const json = (await res.json()) as {
        fear_greed_index?: number | null;
        timestamp?: string;
      };
      if (typeof json.fear_greed_index !== "number") {
        throw new Error("fear & greed not reported");
      }
      setData([{ value: json.fear_greed_index, timestamp: json.timestamp }]);
      setError(null);
    } catch (e: unknown) {
      setData(null);
      setError(e instanceof Error ? e.message : "fetch failed");
    }
  }, []);

  useEffect(() => {
    fetchFng();
    const iv = setInterval(fetchFng, 5 * 60 * 1000);
    return () => clearInterval(iv);
  }, [fetchFng]);

  const current = data?.[0]?.value;
  const prev = data?.[1]?.value;

  return (
    <ChartCard title="Fear & Greed" subtitle="alternative.me index"
      action={error ? (
        <button onClick={fetchFng} className="px-2 py-0.5 text-[10px] bg-white/5 border border-white/10 rounded hover:bg-white/10 text-white/60">Retry</button>
      ) : undefined}
    >
      {current == null ? (
        <p className="text-sm text-red-300 py-6 text-center">Fear & Greed feed unavailable{error ? ` — ${error}` : ""}.</p>
      ) : (
        <div className="flex flex-col items-center gap-1 py-2">
          <span className="text-5xl font-mono font-bold text-amber-400">{current}</span>
          <span className={`text-sm ${toneFor(current)}`}>{labelFor(current)}</span>
          <span className="text-xs font-mono text-white/30">
            {prev != null ? `prev day: ${prev}` : "prev day: not reported"}
          </span>
        </div>
      )}
    </ChartCard>
  );
}
