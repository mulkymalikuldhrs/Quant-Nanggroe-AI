"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect, useCallback } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { StatusCard } from "@/components/shared/status-card";
import { DataTable } from "@/components/shared/data-table";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api-client";
import { cn, formatDateTime, timeAgo } from "@/lib/utils";
import {
  Activity, RefreshCw, Search, AlertTriangle, Inbox, Radio, Zap, Layers,
} from "lucide-react";

// REAL-ONLY: field names below are the literal keys built by the backend in
// quant_nanggroe/api/routes/signal_generator.py — not inferred from a sample.
//   envelope : { items, count, symbol, module, timestamp }
//   item     : { strategy, symbol, signal, confidence, generated }
// `confidence` is round(x, 3) in [0, 1]. `signal` is already UPPERCASE (the
// route uppercases it in _extract_action). We never re-case it for display.

// Only symbols the backend actually maps (signal_generator.py ticker_map).
// Offering anything else would just produce a failed yfinance lookup.
const SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD", "EURUSD", "GBPUSD", "USDJPY"];

interface SignalItem {
  strategy: string;
  symbol: string;
  signal: string;
  confidence: number;
  generated: string;
}

interface SignalListResponse {
  items?: SignalItem[];
  count?: number;
  symbol?: string;
  module?: string;
  timestamp?: string;
}

interface GeneratedSignal {
  strategy?: string;
  symbol?: string;
  timeframe?: string;
  signal?: string;
  confidence?: number;
  generated?: string;
  data_bars?: number;
  reason?: string;
  error?: string;
}

interface BatchSignalResponse {
  signals?: SignalItem[];
  total?: number;
  buy_count?: number;
  sell_count?: number;
  symbols_scanned?: number;
  strategies_scanned?: number;
  generated?: string;
}

interface ActiveSignalResponse {
  items?: SignalItem[];
  count?: number;
}
type Direction = "BUY" | "SELL" | "HOLD" | "EXIT";

// Only used to pick a badge colour. The *displayed* string is always the raw
// backend value; this map is never used to rewrite what a strategy emitted.
const DIRECTION_VARIANT: Record<string, "success" | "danger" | "warning" | "info"> = {
  BUY: "success",
  SELL: "danger",
  HOLD: "warning",
  EXIT: "info",
};

// A confidence of 0.0 is a real measured "no conviction" value and must render
// as 0.00 — NOT as the em dash, which is reserved for an absent field.
function formatConfidence(value: number): string {
  return value.toFixed(2);
}

// Missing or unparseable `generated` renders "—". We never substitute "now":
// that would present a fabricated measurement as a real one.
function formatGenerated(value: string): { when: string; ago: string } {
  return { when: formatDateTime(value), ago: timeAgo(value) };
}

function text(value: unknown): string {
  return typeof value === "string" && value.trim() !== "" ? value : "—";
}

// Counting is case-insensitive so a lowercase "buy" is still counted as a buy,
// but the table below always prints the backend's bytes untouched.
function directionOf(signal: unknown): Direction | "OTHER" {
  const s = typeof signal === "string" ? signal.trim().toUpperCase() : "";
  if (s === "BUY" || s === "SELL" || s === "HOLD" || s === "EXIT") return s;
  return "OTHER";
}

function SignalsContent() {
  const [symbol, setSymbol] = useState(SYMBOLS[0]);
  const [signals, setSignals] = useState<SignalItem[]>([]);
  const [meta, setMeta] = useState<{ symbol?: string; timestamp?: string; module?: string }>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Operations are zero-order: /generate and /batch-generate run real market
  // data through strategies and return signals. They never place orders, but
  // both take seconds and hit an upstream data provider, so each requires a
  // second click (armed -> run) instead of firing on first touch.
  const [strategyName, setStrategyName] = useState("dhaher_system");
  const [timeframe, setTimeframe] = useState("1d");
  const [maxStrategies, setMaxStrategies] = useState("20");
  const [activeSignals, setActiveSignals] = useState<SignalItem[] | null>(null);
  const [activeError, setActiveError] = useState<string | null>(null);
  const [activeLoading, setActiveLoading] = useState(false);
  const [armed, setArmed] = useState<"generate" | "batch" | null>(null);
  const [opLoading, setOpLoading] = useState<"generate" | "batch" | null>(null);
  const [generated, setGenerated] = useState<GeneratedSignal | null>(null);
  const [batch, setBatch] = useState<BatchSignalResponse | null>(null);
  const [opError, setOpError] = useState<string | null>(null);

  const loadSignals = useCallback(async (scanSymbol: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiRequest<SignalListResponse>(
        `/api/signals/list?symbol=${encodeURIComponent(scanSymbol)}&limit=100`,
      );
      // HTTP 200 with an empty (or absent) `items` array is a healthy answer:
      // strategies ran and none of them crossed the confidence threshold.
      setSignals(Array.isArray(data?.items) ? data.items : []);
      setMeta({
        symbol: typeof data?.symbol === "string" ? data.symbol : undefined,
        timestamp: typeof data?.timestamp === "string" ? data.timestamp : undefined,
        module: typeof data?.module === "string" ? data.module : undefined,
      });
    } catch (e) {
      setSignals([]);
      setMeta({});
      setError(e instanceof Error ? e.message : "Failed to load signals");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadSignals(symbol); }, [symbol, loadSignals]);

  const loadActive = useCallback(async () => {
    setActiveLoading(true);
    setActiveError(null);
    try {
      const data = await apiRequest<ActiveSignalResponse>(
        `/api/signals/active?symbol=${encodeURIComponent(symbol)}`,
      );
      setActiveSignals(Array.isArray(data?.items) ? data.items : []);
    } catch (e) {
      setActiveSignals(null);
      setActiveError(e instanceof Error ? e.message : "Failed to load active signals");
    } finally {
      setActiveLoading(false);
    }
  }, [symbol]);

  const runGenerate = async () => {
    if (armed !== "generate") { setArmed("generate"); return; }
    setArmed(null);
    setOpLoading("generate");
    setOpError(null);
    setGenerated(null);
    try {
      const data = await apiRequest<GeneratedSignal>("/api/signals/generate", {
        method: "POST",
        body: { strategy: strategyName.trim(), symbol, timeframe },
      });
      setGenerated(data);
      // A backend-level strategy failure comes back as HTTP 200 with
      // signal="error" and an `error` string. That is a refusal, not a signal.
      if (data?.signal === "error" && data.error) setOpError(data.error);
    } catch (e) {
      setOpError(e instanceof Error ? e.message : "Generate request failed");
    } finally {
      setOpLoading(null);
    }
  };

  const runBatch = async () => {
    if (armed !== "batch") { setArmed("batch"); return; }
    setArmed(null);
    setOpLoading("batch");
    setOpError(null);
    setBatch(null);
    const cap = Number.parseInt(maxStrategies, 10);
    try {
      const data = await apiRequest<BatchSignalResponse>(
        `/api/signals/batch-generate?max_strategies=${Number.isFinite(cap) ? Math.min(100, Math.max(1, cap)) : 20}`,
        { method: "POST" },
      );
      setBatch(data);
    } catch (e) {
      setOpError(e instanceof Error ? e.message : "Batch request failed");
    } finally {
      setOpLoading(null);
    }
  };

  const counts = signals.reduce(
    (acc, s) => { acc[directionOf(s.signal)] += 1; return acc; },
    { BUY: 0, SELL: 0, HOLD: 0, EXIT: 0, OTHER: 0 } as Record<Direction | "OTHER", number>,
  );

  const columns = [
    {
      key: "strategy",
      header: "Strategy",
      render: (row: SignalItem) => (
        <div>
          <p className="font-medium text-white text-sm">{text(row?.strategy)}</p>
          <p className="text-[10px] text-white/30">{text(row?.symbol)}</p>
        </div>
      ),
    },
    {
      key: "signal",
      header: "Direction",
      render: (row: SignalItem) => {
        const raw = text(row?.signal);
        const key = directionOf(row?.signal);
        return (
          <Badge variant={DIRECTION_VARIANT[key] ?? "default"} className="font-mono text-[11px]">
            {raw}
          </Badge>
        );
      },
      width: "100px",
    },
    {
      key: "confidence",
      header: "Confidence",
      render: (row: SignalItem) => {
        const c = row?.confidence;
        if (typeof c !== "number" || !Number.isFinite(c)) {
          return <span className="font-mono text-white/20" title="Backend reported no confidence value">—</span>;
        }
        const n = c;
        return (
          <div className="flex items-center gap-2">
            <span className={cn("font-mono", n === 0 ? "text-white/40" : "text-white/80")}>
              {formatConfidence(n)}
            </span>
            <div className="w-14 h-1 rounded-full bg-white/[0.08] overflow-hidden">
              <div
                className={cn("h-full rounded-full", n === 0 ? "bg-white/20" : "bg-emerald-400")}
                style={{ width: `${Math.max(0, Math.min(1, n)) * 100}%` }}
              />
            </div>
          </div>
        );
      },
      width: "150px",
    },
    {
      key: "generated",
      header: "Generated",
      render: (row: SignalItem) => {
        const raw = row?.generated;
        if (typeof raw !== "string" || Number.isNaN(Date.parse(raw))) {
          return <span className="font-mono text-[10px] text-white/20" title="No timestamp in the backend response">—</span>;
        }
        const { when, ago } = formatGenerated(raw);
        return (
          <div>
            <p className="font-mono text-[10px] text-white/60">{when}</p>
            <p className="text-[10px] text-white/30">{ago}</p>
          </div>
        );
      },
      width: "170px",
    },
  ];

  if (loading) {
    return (
      <div className="space-y-4 p-6">
        <LoadingSkeleton variant="dashboard" />
        <LoadingSkeleton variant="table" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] gap-4 p-6 text-center">
        <AlertTriangle className="w-12 h-12 text-amber-400" />
        <div>
          <p className="text-white/80 font-medium">Could not load signals</p>
          <p className="text-sm text-white/50 mt-1 max-w-lg break-words">{error}</p>
          <p className="text-[11px] text-white/30 mt-1">
            GET /api/signals/list?symbol={meta.symbol ?? symbol}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={() => loadSignals(symbol)}>
          <RefreshCw className="w-3.5 h-3.5 mr-1.5" />Retry
        </Button>
      </div>
    );
  }

  const isEmpty = signals.length === 0;

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Radio className="w-5 h-5 text-cyan-400" />
            Trading Signals
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            Live strategy scan
            {meta.symbol ? ` · ${meta.symbol}` : ""}
            {meta.timestamp ? ` · generated ${formatDateTime(meta.timestamp)}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => loadSignals(symbol)} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />Refresh
          </Button>
        </div>
      </div>

      {/* Symbol scope */}
      <div className="flex flex-col sm:flex-row items-center gap-3">
        <div className="relative flex-1 sm:max-w-xs">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-white/30" />
          <select
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            disabled={loading}
            className="w-full pl-9 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/70 outline-none"
          >
            {SYMBOLS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Count summary — every number derived from the fetched items only */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {/* No signals for this filter is MEASURED and genuinely nothing — the
            strategy ran and declined to fire. That is a quiet, healthy state,
            and calling it "none" says so. It must not be confused with the
            feed being unreadable, which renders "—". */}
        <StatusCard title="Signals" value={String(signals.length)} variant="info" format="text"
          empty={signals.length === 0} emptyLabel="none" />
        <StatusCard title="Buy" value={String(counts.BUY)} variant="success" format="text" />
        <StatusCard title="Sell" value={String(counts.SELL)} variant="danger" format="text" />
        <StatusCard title="Hold" value={String(counts.HOLD)} variant="warning" format="text" />
        <StatusCard title="Exit" value={String(counts.EXIT)} variant="info" format="text" />
        <StatusCard
          title="Other"
          value={String(counts.OTHER)}
          subtitle={counts.OTHER > 0 ? "direction outside BUY/SELL/HOLD/EXIT" : undefined}
          format="text"
        />
      </div>

      {/* Results */}
      <ChartCard
        title="Emitted Signals"
        subtitle={
          isEmpty
            ? `No strategies emitted a signal for ${meta.symbol ?? symbol}`
            : `${signals.length} signal${signals.length === 1 ? "" : "s"} · ${counts.BUY} buy · ${counts.SELL} sell · ${counts.HOLD} hold · ${counts.EXIT} exit`
        }
        className="mt-3"
      >
        {isEmpty ? (
          <div className="flex flex-col items-center justify-center py-12 gap-3 text-center">
            <Inbox className="w-10 h-10 text-white/20" />
            <p className="text-sm text-white/60">No signals emitted</p>
            <p className="text-xs text-white/30 max-w-md">
              Every registered strategy was scanned and none crossed the
              confidence threshold. This is a healthy empty result, not a failure —
              try another symbol or refresh.
            </p>
          </div>
        ) : (
          <DataTable
            columns={columns}
            data={signals}
            keyExtractor={(row) => `${row.strategy}-${row.symbol}-${row.generated}`}
            compact
          />
        )}
      </ChartCard>

      {/* Operations — each returns signals only. None of these routes can
          place an order, size a position, or change a permission. */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <ChartCard
          title="Active Signals"
          subtitle="Actionable BUY/SELL only — HOLD and EXIT are excluded by the backend"
        >
          <div className="flex items-center gap-2 mb-3">
            <Button variant="ghost" size="sm" onClick={loadActive} disabled={activeLoading}>
              <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", activeLoading && "animate-spin")} />
              {activeLoading ? "Scanning…" : "Load active"}
            </Button>
            <span className="text-[11px] text-white/30">GET /api/signals/active · {symbol}</span>
          </div>
          {activeError ? (
            <p className="text-xs text-red-400 break-words">{activeError}</p>
          ) : activeSignals === null ? (
            <p className="text-xs text-white/30">Not requested yet. Nothing is asserted.</p>
          ) : activeSignals.length === 0 ? (
            <p className="text-xs text-white/40">No actionable signals for {symbol}.</p>
          ) : (
            <div className="space-y-2">
              <p className="text-xs text-white/50">
                {activeSignals.length} actionable
                {activeSignals.length > 8 ? ` · showing first 8` : ""}
              </p>
              {activeSignals.slice(0, 8).map((s, i) => (
                <div key={`${s.strategy}-${s.symbol}-${i}`} className="flex items-center justify-between gap-3 text-xs">
                  <span className="text-white/70 truncate">{s.strategy}</span>
                  <span className="flex items-center gap-2 shrink-0">
                    <Badge variant={DIRECTION_VARIANT[directionOf(s.signal)] ?? "default"} className="font-mono text-[10px]">
                      {text(s.signal)}
                    </Badge>
                    <span className="font-mono text-white/40">
                      {typeof s.confidence === "number" ? formatConfidence(s.confidence) : "—"}
                    </span>
                  </span>
                </div>
              ))}
            </div>
          )}
        </ChartCard>

        <ChartCard
          title="Signal Operations"
          subtitle="Runs real market data through strategies. Signals only — no order is sent."
        >
          <div className="space-y-4">
            <div>
              <p className="text-[11px] text-white/40 mb-2">Single strategy</p>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  value={strategyName}
                  onChange={(e) => { setStrategyName(e.target.value); setArmed(null); }}
                  placeholder="strategy name"
                  className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/80 outline-none"
                />
                <select
                  value={timeframe}
                  onChange={(e) => { setTimeframe(e.target.value); setArmed(null); }}
                  className="px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/70 outline-none"
                >
                  {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                    <option key={tf} value={tf}>{tf}</option>
                  ))}
                </select>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={runGenerate}
                  disabled={opLoading !== null || strategyName.trim() === ""}
                >
                  <Zap className="w-3.5 h-3.5 mr-1.5" />
                  {opLoading === "generate" ? "Running…" : armed === "generate" ? "Confirm generate" : "Generate"}
                </Button>
              </div>
              {armed === "generate" && (
                <p className="text-[11px] text-amber-400 mt-2">
                  Click again to run {strategyName.trim()} on {symbol} ({timeframe}). This fetches live history.
                </p>
              )}
            </div>

            <div className="border-t border-white/[0.06] pt-3">
              <p className="text-[11px] text-white/40 mb-2">Batch across symbols</p>
              <div className="flex flex-col sm:flex-row gap-2">
                <label className="flex items-center gap-2 text-xs text-white/40">
                  Max strategies
                  <input
                    value={maxStrategies}
                    onChange={(e) => { setMaxStrategies(e.target.value); setArmed(null); }}
                    inputMode="numeric"
                    className="w-20 px-2 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white/80 outline-none"
                  />
                </label>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={runBatch}
                  disabled={opLoading !== null}
                >
                  <Layers className="w-3.5 h-3.5 mr-1.5" />
                  {opLoading === "batch" ? "Running…" : armed === "batch" ? "Confirm batch" : "Batch generate"}
                </Button>
              </div>
              {armed === "batch" && (
                <p className="text-[11px] text-amber-400 mt-2">
                  Click again to scan the backend&apos;s default symbol set with up to {maxStrategies} strategies. May take a minute.
                </p>
              )}
            </div>

            {opError && (
              <div className="rounded-lg border border-red-500/20 bg-red-500/10 p-3">
                <p className="text-xs text-red-400 break-words">{opError}</p>
              </div>
            )}

            {generated && (
              <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3 space-y-1">
                <p className="text-[11px] text-white/40">Generate result</p>
                <div className="flex items-center gap-2">
                  <Badge variant={DIRECTION_VARIANT[directionOf(generated.signal)] ?? "default"} className="font-mono text-[10px]">
                    {text(generated.signal)}
                  </Badge>
                  <span className="text-xs text-white/60">
                    {text(generated.strategy)} · {text(generated.symbol)} · {text(generated.timeframe)}
                  </span>
                </div>
                <p className="text-[11px] text-white/40 font-mono">
                  confidence {typeof generated.confidence === "number" ? formatConfidence(generated.confidence) : "—"}
                  {" · "}bars {typeof generated.data_bars === "number" ? generated.data_bars : "—"}
                </p>
                {generated.reason && <p className="text-[11px] text-amber-400">{generated.reason}</p>}
              </div>
            )}

            {batch && (
              <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3">
                <p className="text-[11px] text-white/40 mb-1">Batch result</p>
                <p className="text-xs text-white/70">
                  {batch.total ?? 0} signals · {batch.buy_count ?? 0} buy · {batch.sell_count ?? 0} sell
                </p>
                <p className="text-[11px] text-white/40">
                  {batch.symbols_scanned ?? "—"} symbols · {batch.strategies_scanned ?? "—"} strategies scanned
                </p>
                {batch.signals && batch.signals.length > 0 && (
                  <div className="mt-2 space-y-1 max-h-40 overflow-y-auto">
                    {batch.signals.slice(0, 10).map((s, i) => (
                      <div key={`${s.strategy}-${s.symbol}-${i}`} className="flex items-center justify-between text-[11px]">
                        <span className="text-white/60 truncate">{s.strategy} · {s.symbol}</span>
                        <Badge variant={DIRECTION_VARIANT[directionOf(s.signal)] ?? "default"} className="font-mono text-[10px]">
                          {text(s.signal)}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </ChartCard>
      </div>

      <p className="text-[11px] text-white/25 flex items-center gap-1.5">
        <Activity className="w-3 h-3" />
        Sources: GET /api/signals/list (table), GET /api/signals/active,
        POST /api/signals/generate, POST /api/signals/batch-generate. Every row,
        count and timestamp above comes from one of those responses — nothing is
        inferred or filled in. These routes emit signals only; no order is sent.
      </p>
    </div>
  );
}

export default function SignalsPage() {
  return (
    <ErrorBoundary>
      <SignalsContent />
    </ErrorBoundary>
  );
}