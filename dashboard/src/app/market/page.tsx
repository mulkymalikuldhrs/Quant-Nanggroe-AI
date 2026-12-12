"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect, useMemo, useRef } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { marketApi, brokersApi } from "@/lib/api-client";
import { useAppStore } from "@/lib/store";
import { useRealtimeData } from "@/lib/websocket";
import type { MarketSentiment, CandleStick, BrokerPosition, MarketPressure, OHLCVResult, MT5MarketData } from "@/lib/api-client";
import type { CandlestickData, LineData, Time } from "lightweight-charts";
import { ema } from "@/lib/indicators";
import { formatCurrency, cn } from "@/lib/utils";
import {
  BarChart3,
  TrendingUp,
  TrendingDown,
  Activity,
  Wifi,
  WifiOff,
} from "lucide-react";
import FearGreedCard from "@/components/intel/FearGreedCard";
import IndicatorBar from "@/components/intel/IndicatorBar";
import OrderFlowMap from "@/components/OrderFlowMap";
import CotCard from "@/components/intel/CotCard";
import EconCalendar from "@/components/intel/EconCalendar";
import LiquidityHeatmap from "@/components/intel/LiquidityHeatmap";
import CorrelationMatrix from "@/components/intel/CorrelationMatrix";
import NewsTape from "@/components/intel/NewsTape";
import {
  Area,
  ComposedChart,
  Bar,
  Line,
  XAxis,
  YAxis,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";

function MarketContent() {
  const { realtimePrices } = useAppStore();
  const { isConnected } = useRealtimeData();
  // ponytail: backend serves FX (MT5); crypto 503s with no exchange keys
  const [selectedSymbol, setSelectedSymbol] = useState("EURUSD");
  const [chartType, setChartType] = useState<"area" | "candle">("area");
  const [timeframe, setTimeframe] = useState("1D");
  const [sentiment, setSentiment] = useState<MarketSentiment | null>(null);
  const [candles, setCandles] = useState<CandleStick[]>([]);
  const [scanner, setScanner] = useState<{ symbol: string; price?: number; change?: number; volume: string; signal: string }[]>([]);
  const [candlesError, setCandlesError] = useState<string | null>(null);
  const [scannerError, setScannerError] = useState<string | null>(null);
  const [ohlcv, setOhlcv] = useState<OHLCVResult | null>(null);
  const [ohlcvError, setOhlcvError] = useState<string | null>(null);
  const [ohlcvLoading, setOhlcvLoading] = useState(false);
  const [pressure, setPressure] = useState<MarketPressure | null>(null);
  const [pressureError, setPressureError] = useState<string | null>(null);
  const [mt5, setMt5] = useState<MT5MarketData | null>(null);
  const [mt5Error, setMt5Error] = useState<string | null>(null);
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof import("lightweight-charts").createChart> | null>(null);
  const seriesRef = useRef<ReturnType<ReturnType<typeof import("lightweight-charts").createChart>["addSeries"]> | null>(null);
  const [activePos, setActivePos] = useState<(BrokerPosition & { brokerName: string }) | null>(null);
  const [dragSL, setDragSL] = useState<number | null>(null);
  const [dragTP, setDragTP] = useState<number | null>(null);
  const [modifyMsg, setModifyMsg] = useState<string | null>(null);
  // ponytail: overlay Y coords computed post-mount (effect), never read seriesRef during render
  const [overlay, setOverlay] = useState<{ entryY: number | null; slY: number | null; tpY: number | null }>({ entryY: null, slY: null, tpY: null });

  useEffect(() => {
    marketApi.getSentiment()
      .then(setSentiment)
      .catch(() => { /* fail-closed: keep null, sector UI shows backend unavailable */ });
    // ponytail: timeframe buttons refetch — backend ?timeframe= (15m/1h/4h/1d)
    marketApi.getCandles(selectedSymbol, timeframe.toLowerCase())
      .then((data) => { setCandles(data); setCandlesError(null); })
      .catch((err) => {
        setCandles([]);
        setCandlesError(
          err instanceof Error && err.message
            ? err.message
            : `Failed to load ${timeframe} candles — live data unavailable.`,
        );
      });
    marketApi.getSignals()
      .then((signals) => {
        setScanner(
          signals.map((s) => ({
            symbol: s.symbol || "UNKNOWN",
            price: typeof s.price === "number" ? s.price : undefined,
            change: typeof s.change_pct === "number" ? s.change_pct : undefined,
            volume: s.volume == null ? "—" : String(s.volume),
            signal: s.signal ?? "Neutral",
          }))
        );
        setScannerError(null);
      })
      .catch((err) => {
        setScanner([]);
        setScannerError(
          err instanceof Error && err.message
            ? err.message
            : "Failed to load scanner signals — live data unavailable.",
        );
      });
  }, [selectedSymbol, timeframe]);

  const loadOHLCV = async () => {
    setOhlcvLoading(true);
    setOhlcvError(null);
    try {
      const r = await marketApi.getOHLCV({
        symbol: selectedSymbol,
        timeframe: timeframe.toLowerCase(),
        limit: 60,
      });
      setOhlcv(r);
    } catch (e) {
      setOhlcv(null);
      setOhlcvError(e instanceof Error ? e.message : "POST /api/market/ohlcv failed");
    } finally {
      setOhlcvLoading(false);
    }
  };

  const loadPressure = async () => {
    setPressureError(null);
    try {
      setPressure(await marketApi.getPressure(selectedSymbol));
    } catch (e) {
      setPressure(null);
      setPressureError(e instanceof Error ? e.message : "GET /api/market/pressure failed");
    }
  };

  const loadMT5 = async () => {
    setMt5Error(null);
    try {
      setMt5(await marketApi.getMT5Market(selectedSymbol));
    } catch (e) {
      setMt5(null);
      setMt5Error(e instanceof Error ? e.message : "GET /api/market/mt5 failed");
    }
  };

  // Fetch open position for selectedSymbol (for drag SL/TP on chart)
  useEffect(() => {
    let cancelled = false;
    const norm = (s: string) => s.toUpperCase().replace(/[^A-Z0-9]/g, "");
    const target = norm(selectedSymbol);
    (async () => {
      try {
        const list = await brokersApi.list();
        for (const b of list.accounts || []) {
          try {
            const res = await brokersApi.positions(b.name);
            const found = (res.positions || []).find((p) => norm(p.symbol).includes(target) || target.includes(norm(p.symbol)));
            if (found && !cancelled) {
              setActivePos({ ...found, brokerName: b.name } as BrokerPosition & { brokerName: string });
              setDragSL(found.stop_loss ?? null);
              setDragTP(found.take_profit ?? null);
              return;
            }
          } catch { /* per-broker offline -> skip */ }
        }
        if (!cancelled) { setActivePos(null); setDragSL(null); setDragTP(null); }
      } catch { if (!cancelled) setActivePos(null); }
    })();
    return () => { cancelled = true; };
  }, [selectedSymbol]);

  const symbols = [
    { value: "EURUSD", label: "EUR/USD" },
    { value: "GBPUSD", label: "GBP/USD" },
    { value: "USDJPY", label: "USD/JPY" },
    { value: "XAUUSD", label: "Gold" },
    { value: "ETH", label: "ETH/USDT" },
    { value: "AAPL", label: "AAPL" },
    { value: "NVDA", label: "NVDA" },
    { value: "SPY", label: "SPY" },
    { value: "SOL", label: "SOL/USDT" },
  ];

  // ponytail: no fake volume — use real or omit
  const chartData = useMemo(() =>
    candles.slice(0, 30).map((c) => ({
      date: c.time.slice(5),
      open: c.open, high: c.high, low: c.low, close: c.close,
      volume: (c as CandleStick & { volume?: number }).volume ?? null,
    })), [candles]);

  // Live price ticker from WebSocket
  const wsPrice = selectedSymbol && realtimePrices[selectedSymbol]
    ? realtimePrices[selectedSymbol].price
    : null;
  const wsChange = selectedSymbol && realtimePrices[selectedSymbol]
    ? realtimePrices[selectedSymbol].change_24h
    : null;
  // fail-closed: livePrice = WS price or last candle close or null — never fabricated, no random
  const [livePrice, setLivePrice] = useState<number | null>(null);
  useEffect(() => {
    if (wsPrice != null) { setLivePrice(wsPrice); return; }
    const lastClose = candles.length ? candles[candles.length - 1].close : null;
    setLivePrice(lastClose ?? null);
  }, [wsPrice, candles]);

  // Lightweight chart — ponytail: ISO->YYYY-MM-DD for v5 Time, K-bug removed from YAxis
  useEffect(() => {
    if (chartType !== "candle" || !chartContainerRef.current) return;
    let chart: ReturnType<typeof import("lightweight-charts").createChart> | null = null;
    let ro: ResizeObserver | null = null;
    import("lightweight-charts").then(({ createChart, CandlestickSeries, LineSeries }) => {
      if (!chartContainerRef.current) return;
      chart = createChart(chartContainerRef.current, {
        layout: { background: { color: "transparent" }, textColor: "rgba(255,255,255,0.5)" },
        grid: { vertLines: { color: "rgba(255,255,255,0.04)" }, horzLines: { color: "rgba(255,255,255,0.04)" } },
        crosshair: { mode: 0 },
        timeScale: { borderColor: "rgba(255,255,255,0.08)" },
        rightPriceScale: { borderColor: "rgba(255,255,255,0.08)" },
      });
      chartRef.current = chart;
      const series = chart.addSeries(CandlestickSeries, {
        upColor: "#10b981", downColor: "#ef4444",
        borderUpColor: "#10b981", borderDownColor: "#ef4444",
        wickUpColor: "#10b981", wickDownColor: "#ef4444",
      });
      seriesRef.current = series as unknown as ReturnType<ReturnType<typeof import("lightweight-charts").createChart>["addSeries"]>;
      const toTime = (t: string): Time => (t.includes("T") ? t.split("T")[0] : t) as Time;
      const lwData: CandlestickData<Time>[] = candles
        .map((c) => ({ time: toTime(c.time), open: c.open, high: c.high, low: c.low, close: c.close }))
        .sort((a, b) => String(a.time).localeCompare(String(b.time)));
      try { series.setData(lwData); } catch { /* empty -> skip */ }
      // EMA overlays on the same TOP-of-day time axis lwData is sorted to; a
      // period-N EMA has output index k aligned to candle k+N-1. Silent skip
      // keeps short histories paintable without a line worth less than nothing.
      const addEmaLine = (period: number, color: string) => {
        if (lwData.length < period) return;
        const e = ema(lwData.map((d) => d.close), period);
        if (!e || !e.every(Number.isFinite)) return;
        const line = chart!.addSeries(LineSeries, {
          color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
        });
        const pts: LineData<Time>[] = e.map((v, k) => ({
          time: lwData[k + period - 1].time, value: v,
        }));
        try { line.setData(pts); } catch { /* misaligned -> skip */ }
      };
      addEmaLine(21, "rgba(255,165,0,0.9)");
      addEmaLine(50, "rgba(255,255,0,0.35)");
      chart.timeScale().fitContent();
      ro = new ResizeObserver(() => {
        if (chartContainerRef.current && chart) chart.applyOptions({ width: chartContainerRef.current.clientWidth });
      });
      ro.observe(chartContainerRef.current);
    });
    return () => { try { ro?.disconnect(); } catch {} chart?.remove(); chartRef.current = null; seriesRef.current = null; };
  }, [chartType, candles]);

  const handleDragEnd = async (kind: "sl" | "tp", price: number) => {
    if (!activePos || activePos.ticket == null) return;
    try {
      const sl = kind === "sl" ? price : (dragSL ?? activePos.stop_loss ?? null);
      const tp = kind === "tp" ? price : (dragTP ?? activePos.take_profit ?? null);
      await brokersApi.modifyPosition(activePos.brokerName, activePos.ticket, sl, tp);
      setModifyMsg(`✓ ${kind.toUpperCase()} → ${price.toFixed(5)}`);
      setActivePos((p) => p ? ({ ...p, stop_loss: sl, take_profit: tp } as typeof p) : p);
      if (kind === "sl") setDragSL(price); else setDragTP(price);
    } catch (e) {
      setModifyMsg(`✗ ${e instanceof Error ? e.message : "modify failed"}`);
    }
    setTimeout(() => setModifyMsg(null), 3000);
  };

  // Post-mount only: read series coords here, never during render. Re-run on
  // position/drag/candle changes; chart pan/zoom resyncs via visible-range subscription.
  useEffect(() => {
    const series = seriesRef.current as unknown as {
      priceToCoordinate?: (v: number) => number | null;
      coordinateToPrice?: (v: number) => number | null;
    } | null;
    const toY = (p: number | null | undefined) => {
      if (p == null || !series?.priceToCoordinate) return null;
      try { const y = series.priceToCoordinate(p); return typeof y === "number" ? y : null; } catch { return null; }
    };
    const sync = () => {
      if (chartType !== "candle" || !seriesRef.current || !activePos) {
        setOverlay({ entryY: null, slY: null, tpY: null });
        return;
      }
      setOverlay({
        entryY: toY(activePos.entry_price),
        slY: toY(dragSL ?? activePos.stop_loss ?? null),
        tpY: toY(dragTP ?? activePos.take_profit ?? null),
      });
    };
    sync();
    const chart = chartRef.current;
    const ts = chart?.timeScale?.();
    const handler = () => sync();
    try { (ts as { subscribeVisibleLogicalRangeChange?: (h: () => void) => void })?.subscribeVisibleLogicalRangeChange?.(handler); } catch { /* noop */ }
    return () => {
      try { (ts as { unsubscribeVisibleLogicalRangeChange?: (h: () => void) => void })?.unsubscribeVisibleLogicalRangeChange?.(handler); } catch { /* noop */ }
    };
  }, [chartType, candles, activePos, dragSL, dragTP]);

  const startDrag = (e: React.MouseEvent, kind: "sl" | "tp") => {
    e.preventDefault();
    const series = seriesRef.current as unknown as {
      priceToCoordinate?: (v: number) => number | null;
      coordinateToPrice?: (v: number) => number | null;
    } | null;
    if (!series || !activePos) return;
    const startY = e.clientY;
    const startPrice = kind === "sl" ? (dragSL ?? activePos.stop_loss ?? 0) : (dragTP ?? activePos.take_profit ?? 0);
    let startCoord: number | null = null;
    try { startCoord = series.priceToCoordinate?.(startPrice) ?? null; } catch { startCoord = null; }
    if (startCoord == null) return;
    const base = startCoord;
    const onMove = (ev: MouseEvent) => {
      try {
        const pr = series.coordinateToPrice?.(base + (ev.clientY - startY));
        if (typeof pr === "number") { if (kind === "sl") setDragSL(pr); else setDragTP(pr); }
      } catch { /* noop */ }
    };
    const onUp = (ev: MouseEvent) => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      try {
        const pr = series.coordinateToPrice?.(base + (ev.clientY - startY));
        if (typeof pr === "number") handleDragEnd(kind, pr);
      } catch { /* noop */ }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  // ── Keyboard + typed path for SL/TP ────────────────────────────────
  // The chart lines below are drag-only (onMouseDown), which meant SL/TP could
  // not be adjusted without a mouse on the only page that offers it. These two
  // entry points are the keyboard equivalent and they reuse handleDragEnd, so
  // both routes issue the identical brokersApi.modifyPosition call.

  // Arrow-key increment. Sized from the level's own magnitude so the step is an
  // increment in the instrument's quoted precision; it is an interaction step
  // size, not a measured or claimed price.
  const levelStep = (p: number) => (p >= 100 ? 0.1 : p >= 10 ? 0.01 : 0.001);

  const nudgeLevel = (kind: "sl" | "tp", dir: 1 | -1) => {
    const current = kind === "sl"
      ? (dragSL ?? activePos?.stop_loss ?? null)
      : (dragTP ?? activePos?.take_profit ?? null);
    // No level means no line to nudge: the broker sent none, so there is
    // nothing measured to step away from.
    if (current == null || !activePos) return;
    void handleDragEnd(kind, Math.max(0, current + dir * levelStep(current)));
  };

  const onLevelKeyDown = (kind: "sl" | "tp") => (e: React.KeyboardEvent) => {
    if (e.key === "ArrowUp") { e.preventDefault(); nudgeLevel(kind, 1); }
    else if (e.key === "ArrowDown") { e.preventDefault(); nudgeLevel(kind, -1); }
  };

  // Typed path: both fields commit in one broker call. Empty input means
  // "clear this level", which is sent as null — never as 0, which the backend
  // would read as a stop at the instrument's zero price.
  const commitTypedLevels = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activePos || activePos.ticket == null) return;
    const form = e.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const read = (k: string) => {
      const raw = String(data.get(k) ?? "").trim();
      if (raw === "") return null;
      const n = Number(raw);
      return Number.isFinite(n) ? n : null;
    };
    const sl = read("sl");
    const tp = read("tp");
    if (sl == null && tp == null) {
      setModifyMsg("✗ Enter an SL or TP price");
      setTimeout(() => setModifyMsg(null), 3000);
      return;
    }
    try {
      await brokersApi.modifyPosition(activePos.brokerName, activePos.ticket, sl, tp);
      setModifyMsg(`✓ SL ${sl == null ? "—" : sl.toFixed(5)}  TP ${tp == null ? "—" : tp.toFixed(5)}`);
      setActivePos((p) => p ? ({ ...p, stop_loss: sl, take_profit: tp } as typeof p) : p);
      setDragSL(sl);
      setDragTP(tp);
    } catch (err) {
      setModifyMsg(`✗ ${err instanceof Error ? err.message : "modify failed"}`);
    }
    setTimeout(() => setModifyMsg(null), 3000);
  };

  // Real slider bounds: the visible candle range. When no candles have loaded
  // there is no measured range, so the lines render with their overlay Y null
  // and no slider is exposed at all.
  const rangeLow = chartData.length ? Math.min(...chartData.map((c) => c.low)) : null;
  const rangeHigh = chartData.length ? Math.max(...chartData.map((c) => c.high)) : null;

  const fearGreed = sentiment?.fear_greed ?? null;

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-blue-400" />
            Market Data
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            {isConnected ? "Real-time via WebSocket" : "Market overview"}
            {!isConnected && (
              <span className="ml-2 text-xs text-amber-400/60">(offline mode)</span>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {/* role="status" so a feed drop is announced, not just repainted. The
              connection state changes on its own schedule; a screen-reader user
              has no other way to learn it flipped. */}
          <div role="status" className="flex items-center gap-1.5 px-2 py-1 rounded-lg bg-white/[0.03] border border-white/[0.06]">
            {isConnected ? (
              <><Wifi className="w-3 h-3 text-emerald-400" aria-hidden="true" /><span className="text-[10px] text-emerald-400 font-medium">LIVE</span></>
            ) : (
              <><WifiOff className="w-3 h-3 text-white/30" aria-hidden="true" /><span className="text-[10px] text-white/30 font-medium">OFFLINE</span></>
            )}
          </div>
          <select
            value={selectedSymbol}
            onChange={(e) => setSelectedSymbol(e.target.value)}
            aria-label="Select symbol"
            className="bg-white/5 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white/70 focus:outline-none focus:border-blue-500/50"
          >
            {symbols.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
      </div>

      {/* Fail-closed error banner — no mock data */}
      {(candlesError || scannerError) && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {candlesError && <p>{candlesError}</p>}
          {scannerError && <p>{scannerError}</p>}
        </div>
      )}

      {/* Price Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {symbols.slice(0, 4).map((item) => {
          const ws = realtimePrices[item.value];
          const price: number | null = ws?.price ?? null;
          const change: number | null = ws?.change_24h ?? null;
          return (
            <div key={item.value}
              role="button"
              tabIndex={0}
              aria-pressed={selectedSymbol === item.value}
              aria-label={`Select ${item.label}`}
              className={cn(
                "p-4 rounded-xl border cursor-pointer transition-[transform,background-color,border-color,color] hover:scale-[1.02] focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400/50",
                selectedSymbol === item.value
                  ? "bg-white/[0.06] border-blue-500/30 shadow-[0_0_20px_rgba(59,130,246,0.1)]"
                  : "bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.04]",
              )}
              onClick={() => setSelectedSymbol(item.value)}
              // A click-only card cannot be selected without a mouse; the
              // selector sits right above it, but the cards are the primary
              // affordance so they have to work from the keyboard too.
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelectedSymbol(item.value);
                }
              }}
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium text-white">{item.label}</span>
                {/* F14: `null >= 0` is true in JS, so the old unguarded
                    ternary painted a GREEN RISING ARROW on absent data. An
                    unmeasured change gets no arrow and no colour at all. */}
                {change == null ? (
                  <span className="text-[10px] text-white/25 font-mono" title="Change not reported by the feed">—</span>
                ) : change >= 0 ? (
                  <TrendingUp className="w-3.5 h-3.5 text-emerald-400" aria-label="Rising" />
                ) : (
                  <TrendingDown className="w-3.5 h-3.5 text-red-400" aria-label="Falling" />
                )}
              </div>
              {/* formatCurrency(null) returns "$0.00" (utils.ts:15 — isFinite(null)
                  is false), so an unquoted symbol would read as a real $0.00
                  quote. An absent price is an em dash, not a zero. */}
              <p className="text-xl font-mono font-bold text-white">
                {price != null ? formatCurrency(price) : "—"}
              </p>
              <p className={cn(
                "text-xs font-mono mt-1",
                change == null ? "text-white/30" : change >= 0 ? "text-emerald-400" : "text-red-400",
              )}>
                {change != null ? (change >= 0 ? "+" : "") + change.toFixed(2) + "%" : "N/A — not reported"}
              </p>
            </div>
          );
        })}
      </div>

      <Tabs defaultValue="chart">
        <TabsList>
          <TabsTrigger value="chart">Charts</TabsTrigger>
          <TabsTrigger value="sentiment">Sentiment</TabsTrigger>
          <TabsTrigger value="scanner">Scanner</TabsTrigger>
          <TabsTrigger value="radar">Radar</TabsTrigger>
        </TabsList>

        <TabsContent value="chart">
          <ChartCard title={`${selectedSymbol} Chart`} subtitle="Price action with volume" className="mt-3"
            action={
              <div className="flex items-center gap-2">
                <Button variant={chartType === "area" ? "default" : "ghost"} size="sm" onClick={() => setChartType("area")}>Area</Button>
                <Button variant={chartType === "candle" ? "default" : "ghost"} size="sm" onClick={() => setChartType("candle")}>OHLC</Button>
                <div className="w-px h-5 bg-white/10" />
                {["15m", "1h", "4h", "1D"].map((i) => (
                  <Button key={i} variant={timeframe === i ? "default" : "ghost"} size="sm" onClick={() => setTimeframe(i)}>{i}</Button>
                ))}
              </div>
            }
          >
            <div className="flex items-center gap-3 mb-4 p-3 rounded-lg bg-white/[0.03] border border-white/[0.04]">
              <span suppressHydrationWarning className="text-2xl font-mono font-bold text-white">{livePrice !== null ? formatCurrency(livePrice) : "—"}</span>
              <Badge variant={wsPrice != null ? "success" : "info"} className="text-xs">
                <Activity className="w-3 h-3 mr-1" />
                {wsPrice != null ? "WS LIVE" : livePrice != null ? "LAST CLOSE" : "NO DATA"}
              </Badge>
              <div className="ml-auto">
                <IndicatorBar symbol={selectedSymbol} />
              </div>
            </div>
            {!candlesError && chartData.length === 0 && (
              <p className="text-sm text-white/30 py-8 text-center">No candle data — waiting for live feed.</p>
            )}
            <div ref={chartContainerRef} className="h-80 relative select-none">
              {chartType === "area" && chartData.length > 0 && (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData}>
                    <defs>
                      <linearGradient id="marketGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="var(--color-chart-primary)" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="var(--color-chart-primary)" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                    <YAxis yAxisId="price" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} domain={["auto", "auto"]} tickFormatter={(v: number) => `$${v >= 10 ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : v.toFixed(4)}`} />
                    <YAxis yAxisId="vol" axisLine={false} tickLine={false} tick={false} orientation="right" domain={[0, "auto"]} />
                    <RechartsTooltip contentStyle={{ backgroundColor: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px", fontSize: "12px" }} />
                    <Bar yAxisId="vol" dataKey="volume" fill="rgba(59,130,246,0.15)" radius={[2, 2, 0, 0]} />
                    <Area yAxisId="price" type="monotone" dataKey="close" stroke="var(--color-chart-primary)" fill="url(#marketGrad)" strokeWidth={2} />
                    <Line yAxisId="price" type="monotone" dataKey="high" stroke="rgba(16,185,129,0.3)" strokeWidth={0.5} dot={false} strokeDasharray="3,3" />
                    <Line yAxisId="price" type="monotone" dataKey="low" stroke="rgba(239,68,68,0.3)" strokeWidth={0.5} dot={false} strokeDasharray="3,3" />
                  </ComposedChart>
                </ResponsiveContainer>
              )}
              {chartType === "candle" && activePos && (
                <>
                  {overlay.entryY != null && (
                    <div className="absolute left-0 right-0 h-px bg-blue-400/60 pointer-events-none" style={{ top: overlay.entryY }}>
                      <span className="absolute -top-3 right-1 text-[9px] font-mono bg-blue-500 text-white px-1.5 py-0.5 rounded">ENTRY {activePos.entry_price.toFixed(2)}</span>
                    </div>
                  )}
                  {overlay.slY != null && (dragSL ?? activePos.stop_loss) != null && (
                    <div className="absolute left-0 right-0 h-px bg-red-500 cursor-ns-resize group focus:outline-none focus-visible:ring-1 focus-visible:ring-red-400" style={{ top: overlay.slY }}
                      // The drag handler is mouse-only, so this line also had to
                      // become a real slider: focusable, named, and adjustable
                      // with ArrowUp/ArrowDown through the same handleDragEnd
                      // the mouse path uses. aria-valuemin/max are the loaded
                      // candle range, and the current value is the broker's
                      // level, never a placeholder.
                      role="slider"
                      tabIndex={0}
                      aria-label={`Stop loss, ${selectedSymbol} ${activePos.ticket ?? ""}`.trim()}
                      aria-valuenow={dragSL ?? activePos.stop_loss ?? undefined}
                      aria-valuemin={rangeLow ?? undefined}
                      aria-valuemax={rangeHigh ?? undefined}
                      aria-valuetext={`${(dragSL ?? activePos.stop_loss ?? 0).toFixed(5)} ${selectedSymbol}`}
                      onKeyDown={onLevelKeyDown("sl")}
                      onMouseDown={(e) => startDrag(e, "sl")}>
                      <div className="absolute inset-0 -top-2 -bottom-2" />
                      <span className="absolute -top-3 right-1 text-[9px] font-mono bg-red-500 text-white px-1.5 py-0.5 rounded flex items-center gap-1">SL {(dragSL ?? activePos.stop_loss ?? 0).toFixed(2)} <span className="hidden group-hover:inline">↕ drag or ↑/↓</span></span>
                    </div>
                  )}
                  {overlay.tpY != null && (dragTP ?? activePos.take_profit) != null && (
                    <div className="absolute left-0 right-0 h-px bg-emerald-500 cursor-ns-resize group focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-400" style={{ top: overlay.tpY }}
                      role="slider"
                      tabIndex={0}
                      aria-label={`Take profit, ${selectedSymbol} ${activePos.ticket ?? ""}`.trim()}
                      aria-valuenow={dragTP ?? activePos.take_profit ?? undefined}
                      aria-valuemin={rangeLow ?? undefined}
                      aria-valuemax={rangeHigh ?? undefined}
                      aria-valuetext={`${(dragTP ?? activePos.take_profit ?? 0).toFixed(5)} ${selectedSymbol}`}
                      onKeyDown={onLevelKeyDown("tp")}
                      onMouseDown={(e) => startDrag(e, "tp")}>
                      <div className="absolute inset-0 -top-2 -bottom-2" />
                      <span className="absolute -top-3 right-1 text-[9px] font-mono bg-emerald-500 text-white px-1.5 py-0.5 rounded flex items-center gap-1">TP {(dragTP ?? activePos.take_profit ?? 0).toFixed(2)} <span className="hidden group-hover:inline">↕ drag or ↑/↓</span></span>
                    </div>
                  )}
                    {modifyMsg && (
                      <div className="absolute top-2 left-2 text-[11px] font-mono bg-black/70 border border-white/10 rounded px-2 py-1 text-white/80">{modifyMsg}</div>
                    )}
                    {activePos.ticket != null && (
                      <div className="absolute bottom-1 left-1 text-[9px] font-mono text-white/30 bg-black/50 px-1.5 py-0.5 rounded">#{activePos.ticket} {activePos.symbol} {activePos.side.toUpperCase()} — drag SL/TP, or focus a line and use ↑/↓</div>
                    )}
                  </>
                )}
            </div>

            {/* Keyboard / typed equivalent of the drag lines above. The chart
                overlay is pointer-driven, so without this the only page that
                offers SL/TP modification offered it to mouse users only. Both
                fields commit through the same brokersApi.modifyPosition call,
                and an empty field means "clear this level" (sent as null, never
                as 0). The form only appears when the broker actually reported a
                position with a ticket — there is nothing to modify otherwise. */}
            {chartType === "candle" && activePos?.ticket != null && (
              <form
                onSubmit={commitTypedLevels}
                className="mt-3 flex flex-wrap items-end gap-3 p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]"
              >
                <div className="min-w-[120px] flex-1">
                  <Input
                    label="Stop loss"
                    name="sl"
                    type="number"
                    step="any"
                    inputMode="decimal"
                    placeholder="—"
                    defaultValue={dragSL ?? activePos.stop_loss ?? ""}
                    key={`sl-${dragSL ?? activePos.stop_loss ?? "none"}`}
                  />
                </div>
                <div className="min-w-[120px] flex-1">
                  <Input
                    label="Take profit"
                    name="tp"
                    type="number"
                    step="any"
                    inputMode="decimal"
                    placeholder="—"
                    defaultValue={dragTP ?? activePos.take_profit ?? ""}
                    key={`tp-${dragTP ?? activePos.take_profit ?? "none"}`}
                  />
                </div>
                <Button type="submit" size="sm" variant="glow">Apply to broker</Button>
                <p className="w-full text-[10px] text-white/30">
                  Leave a field blank to clear that level. Prices are sent to the broker
                  exactly as typed — a blank level is null, never 0.
                </p>
              </form>
            )}
          </ChartCard>
          {/* ponytail: coarse tick guesses for ladder grouping; FX uses pip
              granularity, crypto whole/unum. Broker's real tick size not exposed
              yet — refine when /api/market/price returns it. */}
          {(selectedSymbol.includes("JPY") || selectedSymbol.includes("USD") && !["BTC-USD", "ETH-USD", "SOL-USD"].includes(selectedSymbol)) ? (
            <OrderFlowMap symbol={selectedSymbol} tick={selectedSymbol.includes("JPY") ? 0.01 : 0.0001} />
          ) : (
            <OrderFlowMap symbol={selectedSymbol} tick={1} />
          )}
        </TabsContent>

        <TabsContent value="sentiment">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
            <ChartCard title="Market Sentiment" subtitle="Fear & Greed Index">
              <div className="flex flex-col items-center gap-4 py-4">
                <div className="relative w-48 h-24">
                  <svg viewBox="0 0 200 100" className="w-full h-full">
                    <path d="M 20 90 A 80 80 0 0 1 180 90" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth={12} strokeLinecap="round" />
                    {/* F14: an absent Fear&Greed must not draw a zero-fill arc —
                        `fearGreed ?? 0` rendered a real (empty) gauge that looks
                        like a measured index of 0, i.e. maximum fear. Only draw
                        the value arc when the backend actually sent a number. */}
                    {fearGreed != null && (
                      <path d="M 20 90 A 80 80 0 0 1 180 90" fill="none" stroke="url(#fearGreedGrad)" strokeWidth={12} strokeLinecap="round" strokeDasharray={`${(fearGreed / 100) * 251.2} 251.2`} />
                    )}
                    <defs>
                      <linearGradient id="fearGreedGrad" x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0%" stopColor="var(--color-loss)" /><stop offset="50%" stopColor="var(--color-warning)" /><stop offset="100%" stopColor="var(--color-profit)" />
                      </linearGradient>
                    </defs>
                  </svg>
                  <div className="absolute inset-0 flex flex-col items-center justify-end pb-2">
                    <span className={cn(
                      "text-3xl font-mono font-bold",
                      // emerald on a value the backend never sent reads as a
                      // healthy reading; unmeasured is grey.
                      fearGreed == null ? "text-white/25" : "text-emerald-400",
                    )}>{fearGreed ?? "—"}</span>
                    {fearGreed !== null && <span className="text-xs text-white/40">{fearGreed > 60 ? "Greed" : fearGreed > 40 ? "Neutral" : "Fear"}</span>}
                    {fearGreed == null && <span className="text-xs text-white/30">Not measured — index not reported</span>}
                  </div>
                </div>
              </div>
            </ChartCard>
            <ChartCard title="Sector Sentiment" subtitle="By sector analysis">
              {(sentiment?.sectors?.length ?? 0) > 0 ? (
               <div className="space-y-3">
                {(sentiment!.sectors ?? []).map((sector) => (
                  <div key={sector.name}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs text-white/50">{sector.name}</span>
                      <span className={cn("text-xs font-mono", sector.sentiment > 0.6 ? "text-emerald-400" : sector.sentiment > 0.4 ? "text-amber-400" : "text-red-400")}>
                        {(sector.sentiment * 100).toFixed(0)}%
                      </span>
                    </div>
                    <div className="h-2 bg-white/5 rounded-full overflow-hidden">
                      <div className={cn("h-full rounded-full transition-[width] duration-500", sector.sentiment > 0.6 ? "bg-emerald-400" : sector.sentiment > 0.4 ? "bg-amber-400" : "bg-red-400")}
                        style={{ width: `${sector.sentiment * 100}%` }} />
                    </div>
                  </div>
                 ))}
               </div>
              ) : (
                <p className="text-sm text-white/30 py-6 text-center">No sector sentiment data — backend unavailable.</p>
              )}
             </ChartCard>
          </div>
        </TabsContent>

        <TabsContent value="scanner">
          <ChartCard title="Market Scanner" subtitle="Top movers and signals" className="mt-3">
            {scannerError && (
              <p role="alert" className="text-xs text-red-300 mb-3">{scannerError}</p>
            )}
            {!scannerError && scanner.length === 0 && (
              <p className="text-sm text-white/30 py-6 text-center">No scanner data — waiting for live feed.</p>
            )}
            <div className="space-y-2">
              {scanner.map((item) => (
                <div key={item.symbol} className="flex items-center justify-between p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] hover:bg-white/[0.04] transition-colors cursor-pointer">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-white/5 flex items-center justify-center text-xs font-bold text-white/60">{item.symbol.slice(0, 2)}</div>
                    <div><p className="text-sm font-medium text-white">{item.symbol}</p><p className="text-xs text-white/30">Vol: {item.volume}</p></div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-mono text-white">{item.price == null ? "—" : item.price > 100 ? formatCurrency(item.price) : item.price.toFixed(4)}</p>
                    <div className="flex items-center justify-end gap-2">
                      {/* Same F14 class: `(item.change ?? 0) >= 0` painted an absent
                          change green. An unreported change is neutral grey. */}
                      <span className={cn(
                        "text-xs font-mono",
                        item.change == null ? "text-white/30" : item.change >= 0 ? "text-emerald-400" : "text-red-400",
                      )}>{item.change == null ? "—" : `${item.change >= 0 ? "+" : ""}${item.change}%`}</span>
                      <Badge variant={item.signal === "Breakout" || item.signal === "Momentum" ? "success" : item.signal === "Oversold" ? "danger" : "info"} className="text-[10px]">{item.signal}</Badge>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </ChartCard>
        </TabsContent>

        {/* Radar — external market-intel widgets. Each polls its own proxy API
            route and renders "—" / "unavailable" on failure; nothing here can
            fake a green reading out of a failed fetch. */}
        <TabsContent value="radar">
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-4 mt-3">
            <div className="lg:col-span-2">
              <FearGreedCard />
            </div>
            <div className="lg:col-span-3">
              <CotCard symbol={selectedSymbol} />
            </div>
            <div className="lg:col-span-2">
              <EconCalendar />
            </div>
            <div className="lg:col-span-3">
              <LiquidityHeatmap symbol={selectedSymbol} />
            </div>
            <div className="lg:col-span-5">
              <NewsTape />
            </div>
            <div className="lg:col-span-5">
              <CorrelationMatrix />
            </div>
          </div>
        </TabsContent>
      </Tabs>

      <ChartCard
        title="Market data operations"
        subtitle={`Backend contracts for ${selectedSymbol} — each fetched on demand`}
        className="mt-4"
      >
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* POST /api/market/ohlcv — ExchangeManager failover chain. */}
          <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-semibold text-white/70 uppercase tracking-wide">OHLCV failover</h3>
              <Button size="sm" variant="ghost" disabled={ohlcvLoading} onClick={() => void loadOHLCV()}>
                {ohlcvLoading ? "Fetching…" : "Fetch"}
              </Button>
            </div>
            {ohlcvError && <p role="alert" className="text-xs text-red-300 mb-2">{ohlcvError}</p>}
            {!ohlcv && !ohlcvError && <p className="text-xs text-white/30">Not fetched.</p>}
            {ohlcv && (
              <>
                <p className="text-xs text-white/50 mb-2">
                  {ohlcv.count === 0
                    ? "No candles — the failover chain returned an empty history."
                    : `${ohlcv.count} candle(s) · ${ohlcv.timeframe}`}
                </p>
                {ohlcv.data.length > 0 && (
                  <div className="max-h-40 overflow-y-auto">
                    <table className="w-full text-[10px] font-mono">
                      <thead className="text-white/40">
                        <tr><th className="text-left">time</th><th className="text-right">O</th><th className="text-right">H</th><th className="text-right">L</th><th className="text-right">C</th><th className="text-right">V</th></tr>
                      </thead>
                      <tbody className="text-white/70">
                        {ohlcv.data.slice(-5).map((c) => (
                          <tr key={c.timestamp}>
                            <td className="text-left">{c.timestamp.slice(0, 16).replace("T", " ")}</td>
                            <td className="text-right">{c.open}</td>
                            <td className="text-right">{c.high}</td>
                            <td className="text-right">{c.low}</td>
                            <td className="text-right">{c.close}</td>
                            <td className="text-right">{c.volume}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </div>

          {/* GET /api/market/pressure — null until 20 candles exist; 503 on crash. */}
          <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-semibold text-white/70 uppercase tracking-wide">Buy / sell pressure</h3>
              <Button size="sm" variant="ghost" onClick={() => void loadPressure()}>Measure</Button>
            </div>
            {pressureError && <p role="alert" className="text-xs text-red-300 mb-2">{pressureError}</p>}
            {!pressure && !pressureError && <p className="text-xs text-white/30">Not measured.</p>}
            {pressure && (
              <div className="space-y-1 text-xs">
                <div className="flex justify-between"><span className="text-white/40">Status</span><span className="text-white/70">{pressure.status}</span></div>
                <div className="flex justify-between"><span className="text-white/40">Verdict</span><span className="text-white/70">{pressure.verdict}</span></div>
                {pressure.buy_pressure == null ? (
                  <p className="text-white/40 pt-1">{pressure.detail ?? "No pressure reading — the backend returned null."}</p>
                ) : (
                  <>
                    <div className="flex justify-between"><span className="text-white/40">Buy</span><span className="text-emerald-400 font-mono">{(pressure.buy_pressure * 100).toFixed(1)}%</span></div>
                    <div className="flex justify-between"><span className="text-white/40">Sell</span><span className="text-red-400 font-mono">{pressure.sell_pressure == null ? "—" : `${(pressure.sell_pressure * 100).toFixed(1)}%`}</span></div>
                    {pressure.confidence != null && <div className="flex justify-between"><span className="text-white/40">Confidence</span><span className="text-white/70 font-mono">{pressure.confidence.toFixed(2)}</span></div>}
                  </>
                )}
              </div>
            )}
          </div>

          {/* GET /api/market/mt5 — raw fallback, disabled unless opted in. */}
          <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-semibold text-white/70 uppercase tracking-wide">Raw MT5 fallback</h3>
              <Button size="sm" variant="ghost" onClick={() => void loadMT5()}>Probe</Button>
            </div>
            {mt5Error && <p role="alert" className="text-xs text-red-300 mb-2">{mt5Error}</p>}
            {!mt5 && !mt5Error && <p className="text-xs text-white/30">Not probed.</p>}
            {mt5 && mt5.error && (
              <div className="text-xs">
                <Badge variant="info" className="mb-2">DISABLED / UNREACHABLE</Badge>
                <p className="text-white/50">{mt5.error}</p>
              </div>
            )}
            {mt5 && !mt5.error && (
              <div className="space-y-1 text-xs">
                <div className="flex justify-between"><span className="text-white/40">Price</span><span className="text-white/70 font-mono">{mt5.price == null ? "—" : formatCurrency(mt5.price)}</span></div>
                <div className="flex justify-between"><span className="text-white/40">Bid / Ask</span><span className="text-white/70 font-mono">{mt5.bid == null ? "—" : mt5.bid} / {mt5.ask == null ? "—" : mt5.ask}</span></div>
                <div className="flex justify-between"><span className="text-white/40">Candles</span><span className="text-white/70 font-mono">{mt5.candles?.length ?? "—"}</span></div>
              </div>
            )}
          </div>
        </div>
      </ChartCard>
    </div>
  );
}

export default function MarketPage() {
  return (
    <ErrorBoundary>
      <MarketContent />
    </ErrorBoundary>
  );
}
