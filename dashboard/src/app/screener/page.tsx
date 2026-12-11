"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { RefreshCw, Table2, Unplug } from "lucide-react";

// Server-side indicator pass: GET /api/market/screener returns one row per
// symbol using the same Wilder RSI/ATR helpers the agent tools use. This page
// no longer downloads candles or holds a second indicator implementation.

interface ScreenerRow {
  symbol: string;
  price: number | null;
  change: number | null;
  rsi: number | null;
  atr: number | null;
  measured?: boolean;
}

type Sym = { symbol: string; cls: "FX" | "Crypto" | "Metal" | "Other" };

const SYMBOLS: Sym[] = [
  { symbol: "BTC-USD", cls: "Crypto" },
  { symbol: "ETH-USD", cls: "Crypto" },
  { symbol: "SOL-USD", cls: "Crypto" },
  { symbol: "EURUSD", cls: "FX" },
  { symbol: "GBPUSD", cls: "FX" },
  { symbol: "USDJPY", cls: "FX" },
];

type SortKey = "symbol" | "change" | "price" | "rsi" | "atr";
type Row = {
  symbol: string;
  cls: Sym["cls"];
  price: number | null;
  change: number | null;
  rsi: number | null;
  atr: number | null;
};

function num(n: number | null, digits = 2): string {
  return n === null || Number.isNaN(n) ? "—" : n.toFixed(digits);
}

type Feed = "loading" | "ok" | "down";

const PRESET_KEY = "qna.scan.default";
type Preset = { cls: Sym["cls"] | "All"; q: string; sort: SortKey; dir: "asc" | "desc" };

export default function ScreenerPage() {
  const router = useRouter();
  const [feed, setFeed] = useState<Feed>("loading");
  const [rows, setRows] = useState<Row[]>([]);
  const [cls, setCls] = useState<Sym["cls"] | "All">("All");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<SortKey>("change");
  const [dir, setDir] = useState<"asc" | "desc">("desc");
  const [tick, setTick] = useState(0);

  const load = useCallback(async () => {
    setFeed("loading");
    try {
      const rowsIn = await apiRequest<ScreenerRow[]>("/api/market/screener?timeframe=1h&limit=100");
      if (!Array.isArray(rowsIn) || rowsIn.length === 0) throw new Error("no rows");
      const bySymbol = new Map(SYMBOLS.map((s) => [s.symbol, s.cls]));
      setRows(
        rowsIn.map((r) => ({
          symbol: r.symbol,
          cls: bySymbol.get(r.symbol) ?? "Other",
          price: r.measured === false ? null : r.price,
          change: r.measured === false ? null : r.change,
          rsi: r.measured === false ? null : r.rsi,
          atr: r.measured === false ? null : r.atr,
        })),
      );
      setFeed(rowsIn.some((r) => r.measured !== false && r.price !== null) ? "ok" : "down");
    } catch {
      // One failed request is feed-down; the backend already returns null
      // metrics for a per-symbol failure rather than dropping the symbol.
      setRows([]);
      setFeed("down");
    }
  }, []);

  useEffect(() => { load(); }, [load, tick]);
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 30_000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(PRESET_KEY);
      if (raw) {
        const p = JSON.parse(raw) as Partial<Preset>;
        if (p.cls) setCls(p.cls);
        if (typeof p.q === "string") setQ(p.q);
        if (p.sort) setSort(p.sort);
        if (p.dir) setDir(p.dir);
      }
    } catch { /* bad preset = default, not an error screen */ }
  }, []);

  const savePreset = () => {
    const p: Preset = { cls, q, sort, dir };
    localStorage.setItem(PRESET_KEY, JSON.stringify(p));
  };

  const visible = useMemo(() => {
    let out = rows.filter(
      (r) => (cls === "All" || r.cls === cls) && (q === "" || r.symbol.toLowerCase().includes(q.toLowerCase())),
    );
    const get = (r: Row): number | string | null =>
      sort === "symbol" ? r.symbol : r[sort];
    out = [...out].sort((a, b) => {
      const av = get(a);
      const bv = get(b);
      if (a[sort as keyof Omit<Row, "symbol" | "cls">] === null) return 1;
      if (b[sort as keyof Omit<Row, "symbol" | "cls">] === null) return -1;
      if (typeof av === "string" || typeof bv === "string") {
        return dir === "asc"
          ? String(av).localeCompare(String(bv))
          : String(bv).localeCompare(String(av));
      }
      return dir === "asc" ? (av ?? 0) - (bv ?? 0) : (bv ?? 0) - (av ?? 0);
    });
    return out;
  }, [rows, cls, q, sort, dir]);

  const exportCsv = () => {
    const header = "symbol,class,price,change_pct,rsi14,atr14\n";
    const body = visible
      .map((r) =>
        [r.symbol, r.cls, num(r.price, 5), num(r.change), num(r.rsi), num(r.rsi === null ? null : r.atr)]
          .join(","),
      )
      .join("\n");
    const url = URL.createObjectURL(new Blob([header + body], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `qna-screener.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const th = (label: string, key: SortKey) => (
    <th
      key={key}
      scope="col"
      aria-sort={sort === key ? (dir === "asc" ? "ascending" : "descending") : "none"}
      className={cn(
        "cursor-pointer select-none px-2 py-1.5 text-right font-mono text-xs font-normal text-amber-200/70 hover:text-amber-200",
        key === "symbol" && "text-left",
      )}
      onClick={() => {
        if (sort === key) setDir(dir === "asc" ? "desc" : "asc");
        else { setSort(key); setDir(key === "symbol" ? "asc" : "desc"); }
      }}
    >
      {label}
      {sort === key ? (dir === "asc" ? " ↑" : " ↓") : ""}
    </th>
  );

  return (
    <main className="p-4 lg:p-6 max-w-5xl mx-auto font-mono">
      <div className="flex items-center gap-3 mb-4">
        <h2 className="text-lg text-amber-200">Screener</h2>
        <span aria-live="polite" className="text-xs text-amber-200/60">
          {feed === "ok" ? `${visible.length} of ${rows.length} researched` : ""}
        </span>
        <div className="ml-auto flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={savePreset}>Save view</Button>
          <Button variant="outline" size="sm" onClick={exportCsv}>
            <Table2 size={12} /> CSV
          </Button>
          <Button variant="outline" size="sm" onClick={() => setTick((t) => t + 1)}>
            <RefreshCw size={12} /> {feed === "loading" ? "…" : ""}
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 mb-3">
        {(["All", "FX", "Crypto"] as const).map((c) => (
          <button
            key={c}
            onClick={() => setCls(c)}
            className={cn(
              "rounded border px-2 py-0.5 text-xs",
              cls === c
                ? "border-amber-500 bg-amber-500/10 text-amber-300"
                : "border-neutral-800 text-neutral-400 hover:text-amber-200",
            )}
          >
            {c}
          </button>
        ))}
        <label className="sr-only" htmlFor="scan-q">Search symbol</label>
        <input
          id="scan-q"
          placeholder="symbol…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="rounded border border-neutral-800 bg-black px-2 py-0.5 text-xs text-amber-100 placeholder:text-neutral-600 focus:border-amber-500 focus:outline-none"
        />
      </div>

      {feed === "down" ? (
        <div className="mt-8 flex flex-col items-center gap-3 text-center">
          <Unplug className="text-red-400" size={24} />
          <p className="text-sm text-red-300">Market feed unreachable — metrics not measured.</p>
          <Button variant="outline" size="sm" onClick={() => setTick((t) => t + 1)}>Retry</Button>
        </div>
      ) : (
        <div className="overflow-x-auto rounded border border-neutral-800">
          <table className="w-full text-xs">
            <thead className="bg-neutral-950 text-left">
              <tr>
                {th("SYMBOL", "symbol")}
                {th("CLASS", "symbol" as SortKey)}
                {th("PRICE", "price")}
                {th("CHG %", "change")}
                {th("RSI14", "rsi")}
                {th("ATR14", "atr")}
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr
                  key={r.symbol}
                  tabIndex={0}
                  onClick={() => router.push(`/market?symbol=${encodeURIComponent(r.symbol)}`)}
                  onKeyDown={(e) => e.key === "Enter" && router.push(`/market?symbol=${encodeURIComponent(r.symbol)}`)}
                  className="cursor-pointer border-t border-neutral-900 hover:bg-amber-500/5 focus:bg-amber-500/10 focus:outline-none"
                >
                  <td className="px-2 py-1.5 text-amber-100">{r.symbol}</td>
                  <td className="px-2 py-1.5 text-neutral-500">{r.cls}</td>
                  <td className="px-2 py-1.5 text-right text-neutral-200">{num(r.price, 5)}</td>
                  <td
                    className={cn(
                      "px-2 py-1.5 text-right tabular-nums",
                      r.change === null ? "text-amber-400/60" : r.change >= 0 ? "text-green-400" : "text-red-400",
                    )}
                  >
                    {num(r.change)}
                  </td>
                  <td className="px-2 py-1.5 text-right tabular-nums text-neutral-300">
                    {r.rsi === null
                      ? "—"
                      : r.rsi > 70
                        ? <span className="text-red-400">{r.rsi.toFixed(1)}</span>
                        : r.rsi < 30
                          ? <span className="text-green-400">{r.rsi.toFixed(1)}</span>
                          : r.rsi.toFixed(1)}
                  </td>
                  <td className="px-2 py-1.5 text-right tabular-nums text-neutral-300">{num(r.atr, 5)}</td>
                </tr>
              ))}
              {visible.length === 0 && feed === "ok" && (
                <tr>
                  <td colSpan={6} className="px-2 py-6 text-center text-neutral-500">
                    0 assets matched filter (researched {rows.length})
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
