import { NextRequest, NextResponse } from "next/server";
import { readFileSync, existsSync } from "fs";
import { join } from "path";

import { readProvenance } from "@/lib/provenance";

export const dynamic = "force-dynamic";

interface CandleEvent {
  symbol: string;
  timeframe: string;
  timestamp: string;
  signal: string;
  confidence: number;
  traded: boolean;
  notified: boolean;
  error: string | null;
  duration_ms: number;
}

interface SymbolPerf {
  total: number;
  traded: number;
  signals: { buy: number; sell: number; hold: number };
  avg_confidence: number;
}

interface TfPerf {
  total: number;
  traded: number;
  avg_confidence: number;
  signals: { buy: number; sell: number; hold: number };
}

interface SchedulerState {
  running: boolean;
  symbols: string[];
  timeframes: string[];
  total_events: number;
  last_event: string | null;
  uptime_seconds: number;
  events: CandleEvent[];
}

export async function GET(request: NextRequest) {
  const sp = request.nextUrl.searchParams;
  const page = parseInt(sp.get("page") || "1", 10);
  const limit = Math.min(parseInt(sp.get("limit") || "50", 10), 200);
  const filterSymbol = (sp.get("symbol") || "").trim();
  const filterTf = (sp.get("timeframe") || "").trim();

  const statePath = join(process.cwd(), "..", "data", "candle_scheduler_state.json");
  const empty = {
    status: {
      running: false,
      symbols: [],
      timeframes: [],
      total_events: 0,
      last_event: null,
      uptime_seconds: 0,
    },
    events: [] as CandleEvent[],
    tf_performance: {} as Record<string, TfPerf>,
    symbol_performance: {} as Record<string, SymbolPerf>,
    pagination: { page, limit, total: 0, pages: 0 },
  };

  // Every response below reports `provenance`, including the empty ones. A
  // missing or unreadable state file previously returned a well-formed payload
  // with total_events 0 and running false — indistinguishable from a scheduler
  // that had never run. `provenance.stale` is what separates "no events yet"
  // from "we cannot see the scheduler at all".
  const provenance = readProvenance(statePath);

  if (!existsSync(statePath)) {
    return NextResponse.json({ ...empty, provenance });
  }

  let raw: SchedulerState;
  try {
    raw = JSON.parse(readFileSync(statePath, "utf-8"));
  } catch {
    return NextResponse.json({ ...empty, provenance });
  }

  let events = raw.events || [];
  if (filterSymbol) events = events.filter((e) => e.symbol === filterSymbol);
  if (filterTf) events = events.filter((e) => e.timeframe === filterTf);

  const total = events.length;
  const start = (page - 1) * limit;
  const paged = events.slice(start, start + limit);

  const tfPerf: Record<string, TfPerf> = {};
  const symPerf: Record<string, SymbolPerf> = {};
  for (const ev of events) {
    if (!tfPerf[ev.timeframe]) {
      tfPerf[ev.timeframe] = { total: 0, traded: 0, avg_confidence: 0, signals: { buy: 0, sell: 0, hold: 0 } };
    }
    if (!symPerf[ev.symbol]) {
      symPerf[ev.symbol] = { total: 0, traded: 0, signals: { buy: 0, sell: 0, hold: 0 }, avg_confidence: 0 };
    }
    const tf = tfPerf[ev.timeframe];
    const sy = symPerf[ev.symbol];
    tf.total++;
    sy.total++;
    if (ev.traded) { tf.traded++; sy.traded++; }
    if (ev.signal === "buy") { tf.signals.buy++; sy.signals.buy++; }
    else if (ev.signal === "sell") { tf.signals.sell++; sy.signals.sell++; }
    else { tf.signals.hold++; sy.signals.hold++; }
  }
  const tfConfSums: Record<string, { sum: number; n: number }> = {};
  const symConfSums: Record<string, { sum: number; n: number }> = {};
  for (const ev of events) {
    tfConfSums[ev.timeframe] = tfConfSums[ev.timeframe] || { sum: 0, n: 0 };
    symConfSums[ev.symbol] = symConfSums[ev.symbol] || { sum: 0, n: 0 };
    tfConfSums[ev.timeframe].sum += ev.confidence;
    tfConfSums[ev.timeframe].n++;
    symConfSums[ev.symbol].sum += ev.confidence;
    symConfSums[ev.symbol].n++;
  }
  for (const [k, v] of Object.entries(tfConfSums)) {
    if (tfPerf[k]) tfPerf[k].avg_confidence = v.n > 0 ? v.sum / v.n : 0;
  }
  for (const [k, v] of Object.entries(symConfSums)) {
    if (symPerf[k]) symPerf[k].avg_confidence = v.n > 0 ? v.sum / v.n : 0;
  }

  return NextResponse.json({
    status: {
      running: raw.running,
      symbols: raw.symbols,
      timeframes: raw.timeframes,
      total_events: raw.total_events,
      last_event: raw.last_event,
      uptime_seconds: raw.uptime_seconds,
    },
    events: paged,
    tf_performance: tfPerf,
    symbol_performance: symPerf,
    pagination: { page, limit, total, pages: Math.max(1, Math.ceil(total / limit)) },
    provenance,
  });
}
