"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";

interface BookLevel {
  price: number;
  quantity: number;
}

interface BookSnapshot {
  bids: BookLevel[];
  asks: BookLevel[];
}

const BUFFER_LEN = 12;
const ROWS = 14;

// Cell colouring stays brightness-agnostic: divide by the max quantity EVER
// seen in the window, so a scale jump doesn't blank older frames.
export default function LiquidityHeatmap({ symbol }: { symbol: string }) {
  // ring of the last N snapshots (oldest first). Ref, not state — 2s writes
  // would re-render the grid for every snapshot; state carries only tick count.
  const buf = useRef<BookSnapshot[]>([]);
  const [bufLen, setBufLen] = useState(0);
  const [grid, setGrid] = useState<{ rows: GridRow[]; maxQty: number }>({ rows: [], maxQty: 1 });
  const [error, setError] = useState<string | null>(null);

  // ponytail: mirror OrderFlowMap unavailable-flag pattern — 503 goes quiet
  const unavailable = useRef(false);

  const poll = useCallback(async () => {
    if (unavailable.current) return;
    try {
      const apiSymbol = symbol.replace(/\//g, "-");
      const res = await fetch(`/api/market/orderbook/${encodeURIComponent(apiSymbol)}?limit=14`, { cache: "no-store" });
      if (res.status === 503) {
        unavailable.current = true;
        setError("No depth feed for this symbol (market closed or unsupported).");
        return;
      }
      if (!res.ok) throw new Error(`feed ${res.status}`);
      const json = (await res.json()) as BookSnapshot & Record<string, unknown>;
      if (!Array.isArray(json.bids) || !Array.isArray(json.asks)) throw new Error("malformed book");
      buf.current.push({ bids: json.bids, asks: json.asks });
      if (buf.current.length > BUFFER_LEN) buf.current.shift();
      setBufLen(buf.current.length);
      setGrid(buildGrid(buf.current, ROWS));
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "fetch failed");
    }
  }, [symbol]);

  useEffect(() => {
    unavailable.current = false;
    buf.current = [];
    setBufLen(0);
    setGrid({ rows: [], maxQty: 1 });
    poll();
    const iv = setInterval(poll, 2000);
    return () => clearInterval(iv);
  }, [poll]);

  const { rows: gridRows, maxQty } = grid;

  return (
    <ChartCard
      title="Liquidity Heatmap"
      subtitle={`${symbol} — depth over last ${BUFFER_LEN}s`}
      className="col-span-2"
      action={error ? (
        <button
          onClick={() => {
            unavailable.current = false;
            poll();
          }}
          className="px-2 py-0.5 text-[10px] bg-white/5 border border-white/10 rounded hover:bg-white/10 text-white/60">Retry</button>
      ) : bufLen === 0 ? (
        <span className="text-[10px] text-white/30">collecting…</span>
      ) : undefined}
    >
      {error && bufLen === 0 ? (
        <p className="text-sm text-red-300 py-6 text-center">{error}</p>
      ) : (
        <div className="overflow-x-auto">
          <div className="min-w-max text-[9px] font-mono">
            {gridRows.map((row, ri) => (
              <div key={ri} className="flex items-center gap-[1px]">
                <span className={`w-20 shrink-0 text-right pr-1 ${row.side === "bid" ? "text-emerald-500" : "text-rose-500"}`}>
                  {row.price != null ? row.price.toFixed(row.price >= 100 ? 1 : 4) : "—"}
                </span>
                {row.cells.map((q, ci) => (
                  <div
                    key={ci}
                    title={q != null && q > 0 ? `qty ${q.toFixed(2)}` : undefined}
                    className={`h-4 w-8 rounded-sm ${row.side === "bid" ? "bg-emerald-500" : "bg-rose-500"}`}
                    style={{ opacity: q != null && q > 0 ? 0.15 + (q / maxQty) * 0.85 : 0.05 }}
                  />
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </ChartCard>
  );
}

interface GridRow {
  price: number;
  side: "bid" | "ask";
  cells: (number | null)[];
}

function buildGrid(buf: BookSnapshot[], rowsWanted: number): { rows: GridRow[]; maxQty: number } {
  const levels = new Map<number, { bid: boolean; ask: boolean; qty: number }>();
  for (const snap of buf) {
    for (const l of snap.bids ?? []) levels.set(l.price, { bid: true, ask: levels.get(l.price)?.ask ?? false, qty: l.quantity });
    for (const l of snap.asks ?? []) levels.set(l.price, { bid: levels.get(l.price)?.bid ?? false, ask: true, qty: l.quantity });
  }
  const sorted = Array.from(levels.entries()).sort((a, b) => b[0] - a[0]);
  const half = Math.ceil(Math.min(sorted.length, rowsWanted) / 2);
  const picked = sorted.slice(0, half).concat(sorted.length > half ? sorted.slice(sorted.length - half) : []);

  // maxQty across ALL snapshots ever collected, not just this frame
  let maxQty = 0;
  for (const [, v] of levels) if (v.qty > maxQty) maxQty = v.qty;
  if (maxQty === 0) maxQty = 1;

  const rows: GridRow[] = picked.map(([price, meta]) => {
    const cells: (number | null)[] = buf.map((snap) => {
      const bid = snap.bids?.find((x) => x.price === price);
      if (bid) return bid.quantity;
      const ask = snap.asks?.find((x) => x.price === price);
      if (ask) return ask.quantity;
      return null;
    });
    return { price, side: meta.bid ? ("bid" as const) : ("ask" as const), cells };
  });
  return { rows, maxQty };
}
