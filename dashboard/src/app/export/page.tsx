"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api-client";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import {
  Download,
  FileSpreadsheet,
  FileText,
  FileType,
  Database,
  RefreshCw,
  Calendar,
} from "lucide-react";

type SummaryRow = {
  // All fields OPTIONAL at the type level on purpose: a missing field is unmeasured,
  // not zero. export.py:230-237 declares them, but the client must not assume the
  // wire actually carried them — a present-but-absent field has to render as "—".
  strategy: string;
  n_trades?: number;
  total_pnl?: number;
  win_rate?: number;
  avg_pnl?: number;
  best_trade?: number;
  worst_trade?: number;
};

type AwarenessItem = {
  ticket: string; strategy: string; symbol: string;
  what: string; why: string; how: string; lesson: string;
  severity: "good" | "bad" | "neutral";
};

type StrategyScorecard = {
  strategy: string;
  n_trades: number;
  not_measured?: boolean;
  total_pnl?: number | null;
  win_rate?: number | null;
  expectancy?: number | null;
  profit_factor?: number | null;
  sharpe?: number | null;
  max_drawdown?: number | null;
  t_statistic?: number | null;
  verdict: string;
  attributable?: boolean | null;
  attribution_reason?: string;
};

type ScorecardResponse = {
  strategies: Record<string, StrategyScorecard>;
  attribution: { attribution_reason?: string; measured_rows?: number; journal_total_trades?: number };
  portfolio: { measured_closed_trades?: number; total_pnl?: number };
};

function downloadUrl(params: Record<string, string>): string {
  const q = new URLSearchParams(params).toString();
  // Same-origin proxy: ApiKey injected server-side, binary passthrough.
  return `/api/export/trades?${q}`;
}

async function authedDownload(params: Record<string, string>) {
  const q = new URLSearchParams(params).toString();
  // Same-origin proxy: ApiKey injected server-side, binary passthrough.
  const res = await fetch(`/api/export/trades?${q}`);
  if (!res.ok) throw new Error(`${res.status}: ${await res.text().catch(() => "")}`);
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename="?([^"]+)"?/);
  const name = m?.[1] || `qna_export.${params.format}`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}

function ExportCenterContent() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [strategy, setStrategy] = useState("");
  const [symbol, setSymbol] = useState("");
  const [rows, setRows] = useState<SummaryRow[]>([]);
  const [totalTrades, setTotalTrades] = useState(0);
  const [awareness, setAwareness] = useState<AwarenessItem[]>([]);
  const [scorecard, setScorecard] = useState<ScorecardResponse | null>(null);
  const [scorecardError, setScorecardError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const p = new URLSearchParams();
      if (dateFrom) p.set("date_from", dateFrom);
      if (dateTo) p.set("date_to", dateTo);
      const d = await apiRequest<{ rows: SummaryRow[]; total_trades: number }>(
        `/api/export/summary?${p.toString()}`);
      setRows(d.rows); setTotalTrades(d.total_trades);
      try {
        const a = await apiRequest<{ items: AwarenessItem[] }>(
          `/api/export/awareness?${p.toString()}&limit=25`);
        setAwareness(a.items);
      } catch { /* awareness optional */ }
      // Scorecard is journal-wide, not range-filtered; its own attribution
      // block says how much of the journal it could measure.
      try {
        setScorecard(await apiRequest<ScorecardResponse>("/api/export/scorecard"));
        setScorecardError(null);
      } catch (e) {
        setScorecard(null);
        setScorecardError(e instanceof Error ? e.message : "Scorecard unavailable");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Summary unavailable");
    } finally { setLoading(false); }
  }, [dateFrom, dateTo]);

  useEffect(() => { loadSummary(); }, [loadSummary]);

  const doExport = async (format: string) => {
    setDownloading(format); setError(null);
    try {
      const params: Record<string, string> = { format };
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      if (strategy) params.strategy = strategy;
      if (symbol) params.symbol = symbol;
      await authedDownload(params);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally { setDownloading(null); }
  };

  return (
    <div className="space-y-4 animate-slide-up">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Download className="w-5 h-5 text-cyan-400" />
          Export Center
        </h2>
        <p className="text-sm text-white/40 mt-0.5">
          Trades &amp; strategy stats — custom date range, multiple formats.
        </p>
      </div>

      <ChartCard title="Filters" subtitle="Empty fields = all time">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-3">
          <div>
            <Input label="From" type="datetime-local" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </div>
          <div>
            <Input label="To" type="datetime-local" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </div>
          <div>
            <Input label="Strategy" placeholder="all strategies" value={strategy}
              onChange={(e) => setStrategy(e.target.value)} />
          </div>
          <div>
            <Input label="Symbol contains" placeholder="XAUUSD" value={symbol}
              onChange={(e) => setSymbol(e.target.value)} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" onClick={loadSummary} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 mr-1 ${loading ? "animate-spin" : ""}`} /> Refresh stats
          </Button>
          {[
            { f: "xlsx", label: "Excel", icon: FileSpreadsheet },
            { f: "csv", label: "CSV", icon: Database },
            { f: "md", label: "Markdown", icon: FileText },
            { f: "json", label: "JSON", icon: FileType },
            { f: "pdf", label: "PDF", icon: FileType },
            { f: "docx", label: "Word", icon: FileText },
          ].map(({ f, label, icon: Icon }) => (
            <Button key={f} variant="glow" size="sm"
              onClick={() => doExport(f)}
              disabled={downloading !== null}>
              {downloading === f
                ? <RefreshCw className="w-3.5 h-3.5 mr-1 animate-spin" />
                : <Download className="w-3.5 h-3.5 mr-1" />}
              {label}
            </Button>
          ))}
        </div>
        {error && (
          <p className="mt-3 text-xs text-red-400/80">{error}</p>
        )}
      </ChartCard>

      <ChartCard title="Strategy Summary"
        subtitle={`${totalTrades} trades in range`}>
        {rows.length === 0 ? (
          <p className="text-sm text-white/30 py-6 text-center">
            No closed trades in this range.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-[#0A0A0E]">
                <tr className="text-left text-[10px] uppercase tracking-wider text-white/30">
                  <th className="px-3 py-2">Strategy</th>
                  <th className="px-3 py-2">Trades</th>
                  <th className="px-3 py-2">Total PnL</th>
                  <th className="px-3 py-2">Win Rate</th>
                  <th className="px-3 py-2">Avg PnL</th>
                  <th className="px-3 py-2">Best</th>
                  <th className="px-3 py-2">Worst</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.strategy} className="border-t border-white/[0.04] hover:bg-white/[0.02]">
                    <td className="px-3 py-2 font-medium text-white/70">{r.strategy}</td>
                    <td className="px-3 py-2 font-mono tabular-nums text-white/60">
                      {r.n_trades ?? "—"}
                    </td>
                    <td className={`px-3 py-2 font-mono tabular-nums ${
                      r.total_pnl == null
                        ? "text-white/30"
                        : r.total_pnl >= 0 ? "text-emerald-400" : "text-red-400"
                    }`}>
                      {r.total_pnl == null ? "—" : `${r.total_pnl >= 0 ? "+" : ""}${r.total_pnl.toFixed(2)}`}
                    </td>
                    <td className="px-3 py-2 font-mono tabular-nums text-white/60">
                      {r.win_rate == null ? "—" : `${(r.win_rate * 100).toFixed(1)}%`}
                    </td>
                    <td className="px-3 py-2 font-mono tabular-nums text-white/60">
                      {r.avg_pnl == null ? "—" : r.avg_pnl.toFixed(2)}
                    </td>
                    {/* `+{(r.best_trade ?? 0).toFixed(2)}` printed a confident green
                        "+0.00" best trade for EVERY strategy when the field was absent
                        — a fabricated best, and a fabricated sign. An absent best_trade
                        / worst_trade renders "—". */}
                    <td className="px-3 py-2 font-mono tabular-nums text-emerald-400/70">
                      {r.best_trade == null ? "—" : `+${r.best_trade.toFixed(2)}`}
                    </td>
                    <td className="px-3 py-2 font-mono tabular-nums text-red-400/70">
                      {r.worst_trade == null ? "—" : r.worst_trade.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-[10px] text-white/20 flex items-center gap-1.5">
          <Calendar className="w-3 h-3" />
          PDF requires reportlab and Word(.docx) requires python-docx on the backend — other formats always available.
        </p>
      </ChartCard>

      <ChartCard title="Strategy Scorecard"
        subtitle="GET /api/export/scorecard — journal-wide, attribution-aware">
        {scorecardError && (
          <div role="alert" className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            {scorecardError}
          </div>
        )}
        {!scorecard && !scorecardError && (
          <p className="text-sm text-white/30 py-6 text-center">Scorecard not loaded.</p>
        )}
        {scorecard && (
          <>
            <div className="mb-3 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="rounded-lg bg-white/[0.02] border border-white/[0.05] p-2">
                <p className="text-white/30">Measured rows</p>
                <p className="text-white/70 font-mono">{scorecard.attribution.measured_rows ?? "—"}</p>
              </div>
              <div className="rounded-lg bg-white/[0.02] border border-white/[0.05] p-2">
                <p className="text-white/30">Journal rows</p>
                <p className="text-white/70 font-mono">{scorecard.attribution.journal_total_trades ?? "—"}</p>
              </div>
              <div className="rounded-lg bg-white/[0.02] border border-white/[0.05] p-2">
                <p className="text-white/30">Measured P&amp;L</p>
                <p className="text-white/70 font-mono">{scorecard.portfolio.total_pnl == null ? "—" : scorecard.portfolio.total_pnl.toFixed(2)}</p>
              </div>
              <div className="rounded-lg bg-white/[0.02] border border-white/[0.05] p-2">
                <p className="text-white/30">Attribution</p>
                <p className="text-white/70">{scorecard.attribution.attribution_reason ?? "—"}</p>
              </div>
            </div>
            {Object.keys(scorecard.strategies).length === 0 ? (
              <p className="text-sm text-white/30 py-6 text-center">
                Every strategy is unmeasured — the scorecard has no closed rows.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
                <table className="w-full text-xs">
                  <thead className="bg-[#0A0A0E]">
                    <tr className="text-left text-[10px] uppercase tracking-wider text-white/30">
                      <th className="px-3 py-2">Strategy</th>
                      <th className="px-3 py-2">N</th>
                      <th className="px-3 py-2">PnL</th>
                      <th className="px-3 py-2">PF</th>
                      <th className="px-3 py-2">Sharpe</th>
                      <th className="px-3 py-2">Max DD</th>
                      <th className="px-3 py-2">Verdict</th>
                      <th className="px-3 py-2">Attribution</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.values(scorecard.strategies).map((s) => (
                      <tr key={s.strategy} className="border-t border-white/[0.04]">
                        <td className="px-3 py-2 font-medium text-white/70">{s.strategy}</td>
                        <td className="px-3 py-2 font-mono text-white/60">{s.n_trades}</td>
                        <td className={`px-3 py-2 font-mono ${s.total_pnl == null ? "text-white/30" : s.total_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {s.total_pnl == null ? "—" : `${s.total_pnl >= 0 ? "+" : ""}${s.total_pnl.toFixed(2)}`}
                        </td>
                        <td className="px-3 py-2 font-mono text-white/60">{s.profit_factor == null ? "—" : s.profit_factor.toFixed(2)}</td>
                        <td className="px-3 py-2 font-mono text-white/60">{s.sharpe == null ? "—" : s.sharpe.toFixed(2)}</td>
                        <td className="px-3 py-2 font-mono text-white/60">{s.max_drawdown == null ? "—" : `${(s.max_drawdown * 100).toFixed(1)}%`}</td>
                        <td className="px-3 py-2 font-mono text-white/70">{s.verdict}</td>
                        <td className="px-3 py-2 text-white/40" title={s.attribution_reason ?? ""}>
                          {s.attributable == null ? "—" : s.attributable ? "attributable" : "not attributable"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </ChartCard>

      <ChartCard title="Trade Awareness"
        subtitle="What / Why / How / Lesson — deterministic post-trade analysis">
        {awareness.length === 0 ? (
          <p className="text-sm text-white/30 py-6 text-center">
            No closed trades in this range.
          </p>
        ) : (
          <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
            {awareness.map((a) => (
              <div key={`${a.ticket}-${a.symbol}`}
                className={`p-3 rounded-lg border ${
                  a.severity === "good"
                    ? "bg-emerald-500/[0.04] border-emerald-500/15"
                    : a.severity === "bad"
                    ? "bg-red-500/[0.04] border-red-500/15"
                    : "bg-white/[0.02] border-white/[0.06]"
                }`}>
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-xs font-medium text-white/70">
                    {a.what}
                  </span>
                  <Badge variant={a.severity === "good" ? "success" : a.severity === "bad" ? "danger" : "default"}
                    className="text-[10px] shrink-0 font-mono">
                    {a.ticket}
                  </Badge>
                </div>
                <p className="text-[11px] text-white/40"><span className="text-cyan-400/60">Why:</span> {a.why}</p>
                <p className="text-[11px] text-white/40"><span className="text-cyan-400/60">How:</span> {a.how}</p>
                <p className="text-[11px] text-amber-300/50 mt-0.5"><span className="text-amber-400/60">Lesson:</span> {a.lesson}</p>
              </div>
            ))}
          </div>
        )}
      </ChartCard>
    </div>
  );
}

export default function ExportCenterPage() {
  return (
    <ErrorBoundary>
      <ExportCenterContent />
    </ErrorBoundary>
  );
}
