"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Badge } from "@/components/ui/badge";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { macroApi } from "@/lib/api-client";
import type { FedWatchSnapshot, FedWatchMeeting, FomcEvent } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { Calculator, TrendingUp, TrendingDown, Minus, AlertTriangle, Calendar, Globe } from "lucide-react";

const SYMBOLS = [
  { code: "EURUSD", label: "EUR/USD" },
  { code: "GBPUSD", label: "GBP/USD" },
  { code: "USDJPY", label: "USD/JPY" },
  { code: "XAUUSD", label: "Gold" },
  { code: "BTCUSDT", label: "BTC" },
  { code: "SPX500", label: "S&P 500" },
];

function ProbsBar({ probs }: { probs: Record<string, number> }) {
  const entries = Object.entries(probs).sort((a, b) => Number(a[0]) - Number(b[0]));
  return (
    <div className="flex h-4 w-full rounded overflow-hidden bg-white/5">
      {entries.map(([bp, p]) => (
        <div
          key={bp}
          className={cn(
            "h-full transition-[width]",
            Number(bp) > 0 ? "bg-emerald-500/70" : Number(bp) < 0 ? "bg-red-500/70" : "bg-white/20",
          )}
          style={{ width: `${p * 100}%` }}
          title={`${bp}bp: ${(p * 100).toFixed(1)}%`}
        />
      ))}
    </div>
  );
}

function MeetingRow({ m, isNext }: { m: FedWatchMeeting; isNext: boolean }) {
  const modalIcon =
    m.modal_bp > 0 ? <TrendingUp className="w-3.5 h-3.5 text-emerald-400" /> :
    m.modal_bp < 0 ? <TrendingDown className="w-3.5 h-3.5 text-red-400" /> :
    <Minus className="w-3.5 h-3.5 text-white/40" />;
  return (
    <div className={cn(
      "p-4 rounded-xl border transition-[color,background-color,border-color,opacity]",
      isNext ? "bg-blue-500/[0.06] border-blue-500/30" : "bg-white/[0.02] border-white/[0.06]",
    )}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-white">{m.meeting}</span>
          {isNext && <Badge variant="info" className="text-[10px]">NEXT</Badge>}
        </div>
        <div className="flex items-center gap-1.5">
          {modalIcon}
          <span className="text-xs font-mono text-white/70">
            {m.modal_bp > 0 ? "+" : ""}{m.modal_bp}bp @ {(m.modal_prob * 100).toFixed(1)}%
          </span>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-3 mb-3 text-xs">
        <div><span className="text-white/40">Start</span><p className="font-mono text-white">{m.effr_start.toFixed(3)}%</p></div>
        <div><span className="text-white/40">End</span><p className="font-mono text-white">{m.effr_end.toFixed(3)}%</p></div>
        <div><span className="text-white/40">Exp Δ</span><p className={cn("font-mono", m.expected_bp >= 0 ? "text-emerald-400" : "text-red-400")}>{m.expected_bp >= 0 ? "+" : ""}{m.expected_bp.toFixed(1)}bp</p></div>
      </div>
      <ProbsBar probs={m.probs} />
      <div className="flex flex-wrap gap-2 mt-2">
        {Object.entries(m.probs).sort((a, b) => Number(a[0]) - Number(b[0])).map(([bp, p]) => (
          <span key={bp} className="text-[10px] font-mono text-white/50">
            {Number(bp) > 0 ? "+" : ""}{bp}bp: {(p * 100).toFixed(1)}%
          </span>
        ))}
      </div>
      {Object.keys(m.cumulative).length > 0 && (
        <div className="mt-3 pt-3 border-t border-white/[0.06]">
          <span className="text-[10px] text-white/40 uppercase tracking-wider">Cumulative (through this meeting)</span>
          <div className="flex flex-wrap gap-3 mt-1">
            {Object.entries(m.cumulative).sort((a, b) => Number(a[0]) - Number(b[0])).map(([bp, p]) => (
              <span key={bp} className="text-xs font-mono text-white/60">
                {Number(bp) > 0 ? "+" : ""}{bp}bp: <span className="text-white">{(p * 100).toFixed(1)}%</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function MacroContent() {
  const [snap, setSnap] = useState<FedWatchSnapshot | null>(null);
  const [fomcEvents, setFomcEvents] = useState<FomcEvent[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState<string>("EURUSD");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([
      macroApi.getFedWatch(selectedSymbol),
      macroApi.getFomcEvents(),
    ])
      .then(([s, ev]) => {
        if (!cancelled) {
          setSnap(s);
          setFomcEvents(ev.events ?? []);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setSnap(null);
          setError(e instanceof Error ? e.message : "FedWatch unavailable — live prices failed.");
        }
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [selectedSymbol]);

  const nextMeeting = snap?.next_meeting ?? null;
  const impact = snap?.symbol_impact;

  return (
    <div className="space-y-4 animate-slide-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Calculator className="w-5 h-5 text-blue-400" />
            FedWatch — FOMC Probabilities
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            CME FedWatch methodology · Fed Funds futures (ZQ) · fail-closed, no mock data
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {snap && (
            <div className="text-right text-xs text-white/40">
              <p>Anchor: <span className="font-mono text-white/60">{snap.anchor_month}</span></p>
              <p>Generated: <span className="font-mono text-white/60">{snap.generated_at.slice(0, 19).replace("T", " ")}</span></p>
            </div>
          )}
          <div className="flex items-center gap-2">
            <Globe className="w-4 h-4 text-white/40" />
            <div className="flex flex-wrap gap-1">
              {SYMBOLS.map((s) => (
                <button
                  key={s.code}
                  onClick={() => setSelectedSymbol(s.code)}
                  className={cn(
                    "px-2.5 py-1 rounded-md text-xs font-medium transition-[color,background-color,border-color,opacity]",
                    selectedSymbol === s.code
                      ? "bg-blue-500/20 text-blue-300 border border-blue-500/40"
                      : "bg-white/[0.04] text-white/50 border border-white/[0.08] hover:text-white/80",
                  )}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {loading && (
        <div className="p-8 rounded-xl border border-white/[0.06] bg-white/[0.02] text-center text-sm text-white/40">
          Loading FedWatch…
        </div>
      )}

      {!loading && error && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-300 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
          <div>
            <p className="font-medium">FedWatch unavailable</p>
            <p className="text-amber-300/70 mt-0.5">{error}</p>
            <p className="text-amber-300/50 text-xs mt-1">Fail-closed: no mock probabilities shown. Check ZQ futures data or data/fedwatch_prices.json cache.</p>
          </div>
        </div>
      )}

      {!loading && !error && impact && (
        <ChartCard
          title={`Symbol Impact — ${impact.symbol}`}
          subtitle={`${impact.asset_class} · next FOMC ${impact.next_meeting}`}
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-2xl font-bold text-white">{impact.bias.replace("_", " ").toUpperCase()}</p>
              <p className="text-sm text-white/50 mt-1">Strength: {impact.strength}</p>
            </div>
            <div className="text-right">
              <p className="text-lg font-mono text-white">
                {impact.modal_bp > 0 ? "+" : ""}{impact.modal_bp}bp @ {(impact.modal_prob * 100).toFixed(1)}%
              </p>
              <p className="text-xs text-white/40">modal rate move</p>
            </div>
          </div>
          <p className="text-xs text-white/50 mt-3 font-mono">{impact.evidence}</p>
        </ChartCard>
      )}

      {!loading && !error && snap && nextMeeting && (
        <ChartCard
          title="Next FOMC Meeting"
          subtitle={`Decision: ${nextMeeting.meeting}`}
        >
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
            <div className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]">
              <span className="text-xs text-white/40">Modal outcome</span>
              <p className="text-xl font-mono font-bold text-white mt-1">
                {nextMeeting.modal_bp > 0 ? "+" : ""}{nextMeeting.modal_bp}bp
              </p>
              <p className="text-xs text-white/50">{(nextMeeting.modal_prob * 100).toFixed(1)}% probability</p>
            </div>
            <div className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]">
              <span className="text-xs text-white/40">EFFR start → end</span>
              <p className="text-xl font-mono font-bold text-white mt-1">
                {nextMeeting.effr_start.toFixed(3)}% → {nextMeeting.effr_end.toFixed(3)}%
              </p>
            </div>
            <div className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]">
              <span className="text-xs text-white/40">Expected change</span>
              <p className={cn("text-xl font-mono font-bold mt-1", nextMeeting.expected_bp >= 0 ? "text-emerald-400" : "text-red-400")}>
                {nextMeeting.expected_bp >= 0 ? "+" : ""}{nextMeeting.expected_bp.toFixed(1)}bp
              </p>
            </div>
            <div className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]">
              <span className="text-xs text-white/40">Prices used</span>
              <p className="text-xl font-mono font-bold text-white mt-1">{Object.keys(snap.prices_used).length}</p>
              <p className="text-xs text-white/50">ZQ futures months</p>
            </div>
          </div>
          <ProbsBar probs={nextMeeting.probs} />
        </ChartCard>
      )}

      {!loading && fomcEvents.length > 0 && (
        <ChartCard
          title="FOMC Schedule"
          subtitle="2026 + 2027 tentative · federalreserve.gov"
        >
          <div className="flex flex-wrap gap-2">
            {fomcEvents.map((ev) => (
              <div
                key={ev.date}
                className={cn(
                  "px-3 py-2 rounded-lg border text-xs font-mono",
                  ev.is_future
                    ? "bg-blue-500/[0.08] border-blue-500/30 text-blue-200"
                    : "bg-white/[0.03] border-white/[0.06] text-white/40",
                )}
                title={ev.is_future ? `in ${ev.days_until} days` : "past"}
              >
                <Calendar className="w-3 h-3 inline mr-1.5 opacity-60" />
                {ev.date}
                {ev.is_future && ev.days_until !== null && (
                  <span className="ml-2 text-[10px] text-blue-300/70">{ev.days_until}d</span>
                )}
              </div>
            ))}
          </div>
        </ChartCard>
      )}

      {!loading && !error && snap && snap.meetings.length > 0 && (
        <ChartCard title="FOMC Meeting Probabilities" subtitle="Chronological · per-meeting + cumulative tree">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {snap.meetings.map((m, i) => (
              <MeetingRow key={m.meeting} m={m} isNext={m.meeting === nextMeeting?.meeting} />
            ))}
          </div>
        </ChartCard>
      )}

      {!loading && !error && snap && (
        <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] text-xs text-white/40">
          Methodology: CME Group FedWatch (Lobão, 2025). Sources:{" "}
          {Object.entries(snap.prices_used).map(([k, v]) => (
            <span key={k} className="font-mono text-white/50 mr-3">{k}: {v.toFixed(4)}</span>
          ))}
        </div>
      )}
    </div>
  );
}

export default function MacroPage() {
  return (
    <ErrorBoundary>
      <MacroContent />
    </ErrorBoundary>
  );
}
