"use client";

import { useEffect, useMemo, useState, useCallback } from "react";
import { ChartCard } from "@/components/shared/chart-card";

interface EconRow {
  date: string | undefined;
  time: string | undefined;
  currency: string | undefined;
  impact: string | undefined;
  event: string | undefined;
  forecast: string | undefined;
  previous: string | undefined;
}

const IMPACT_TONE: Record<string, string> = {
  High: "text-amber-400 border-amber-400/40",
  Medium: "text-white/60 border-white/20",
};

// FF calendar gives no timezone, no index; parse from today's local date so
// the countdown counts only future events of THIS week's feed.
// ponytail: assumes feed language is EN and date serials are `MMDD-YY` or ISO.
function eventUtcMs(date?: string, time?: string): number | null {
  if (!date || !time) return null;
  const d = new Date(`${date}T${time}Z`);
  const ms = d.getTime();
  return Number.isFinite(ms) ? ms : null;
}

export default function EconCalendar() {
  const [rows, setRows] = useState<EconRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [currency, setCurrency] = useState<string>("ALL");
  const [nowTs, setNowTs] = useState(() => Date.now());

  const fetchEvents = useCallback(async () => {
    try {
      const res = await fetch("/api/econcalendar", { cache: "no-store" });
      if (!res.ok) throw new Error(`feed ${res.status}`);
      const json = (await res.json()) as { data: EconRow[] | null; error?: string[] };
      if (!Array.isArray(json.data)) throw new Error(json.error?.[0] ?? "no data");
      setRows(json.data);
      setError(null);
    } catch (e: unknown) {
      setRows(null);
      setError(e instanceof Error ? e.message : "fetch failed");
    }
  }, []);

  useEffect(() => {
    fetchEvents();
    const iv = setInterval(fetchEvents, 10 * 60 * 1000);
    return () => clearInterval(iv);
  }, [fetchEvents]);

  // 1-minute re-render keeps the countdown live; no refetch.
  useEffect(() => {
    const iv = setInterval(() => setNowTs(Date.now()), 60000);
    return () => clearInterval(iv);
  }, []);

  const currencies = useMemo(
    () => Array.from(new Set(rows?.map((r) => r.currency).filter((c): c is string => !!c) ?? [])).sort(),
    [rows],
  );

  const visible = useMemo(
    () => (rows ?? []).filter((r) => currency === "ALL" || r.currency === currency),
    [rows, currency],
  );

// Next future event across ALL currencies — calendar delay never shifts the
// human alert, only the filtered list below. Computed per render so the
// countdown stays live without useMemo-freeze between fetches.
const now = nowTs;
const nextEvent =
  (rows ?? [])
    .map((r) => ({ r, ms: eventUtcMs(r.date, r.time) }))
    .filter((x): x is { r: EconRow; ms: number } => x.ms != null && x.ms > now)
    .sort((a, b) => a.ms - b.ms)[0] ?? null;

  const nextIn = nextEvent ? (() => {
    const mins = Math.round((nextEvent.ms - now) / 60000);
    if (mins < 60) return `in ${mins}m`;
    return `in ${Math.floor(mins / 60)}h ${mins % 60}m`;
  })() : "—";

  return (
    <ChartCard
      title="Economic Calendar"
      subtitle="This week — ForexFactory"
      className="h-full"
      action={error ? (
        <button onClick={fetchEvents} className="px-2 py-0.5 text-[10px] bg-white/5 border border-white/10 rounded hover:bg-white/10 text-white/60">Retry</button>
      ) : (
        <span className="text-[10px] font-mono text-amber-400/80">next {nextIn}</span>
      )}
    >
      {rows === null ? (
        <p className="text-sm text-red-300 py-6 text-center">Calendar feed unavailable{error ? ` — ${error}` : ""}.</p>
      ) : (
        <>
          <div className="flex items-center gap-2 mb-2">
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              aria-label="Filter by currency"
              className="bg-white/5 border border-white/10 rounded px-2 py-0.5 text-xs text-white/70 focus:outline-none focus:border-blue-500/50"
            >
              <option value="ALL">All currencies</option>
              {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="overflow-y-auto max-h-[26rem] space-y-0.5 pr-1">
            {visible.length === 0 && <p className="text-sm text-white/30 py-4 text-center">No events for this filter.</p>}
            {visible.map((r, i) => {
              const high = r.impact === "High";
              return (
                <div key={`${r.date}-${r.time}-${r.event}-${i}`}
                  className={`grid grid-cols-[3.5rem_3rem_2.5rem_1fr] gap-x-2 text-xs py-1 border-b border-white/[0.03] pl-2 ${high ? "border-l-2 border-l-amber-500/80 -ml-2" : ""}`}>
                  <span className="font-mono text-white/40">{r.date?.slice(0, 5)}</span>
                  <span className="font-mono text-white/40">{r.time ?? "—"}</span>
                  <span
                    className={`text-[10px] px-1 rounded border text-center h-fit ${IMPACT_TONE[r.impact ?? ""] ?? "text-white/30 border-white/10"}`}>
                    {r.impact ?? "—"}
                  </span>
                  <span className="text-white/70 truncate" title={r.event}>
                    <span className="font-bold text-white/90">{r.currency}</span> {r.event ?? "Unnamed event"}
                  </span>
                </div>
              );
            })}
          </div>
        </>
      )}
    </ChartCard>
  );
}
