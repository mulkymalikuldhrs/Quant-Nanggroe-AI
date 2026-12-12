"use client";
export const dynamic = "force-dynamic";

import { useState, useEffect, useMemo } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { StatusCard } from "@/components/shared/status-card";
import { DataTable } from "@/components/shared/data-table";
import { ChartCard } from "@/components/shared/chart-card";
import { RiskGauge } from "@/components/shared/risk-gauge";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { useAppStore } from "@/lib/store";
import { cn, formatCurrency, formatPercent, isMeasured } from "@/lib/utils";
import { apiRequest, portfolioApi, brokersApi } from "@/lib/api-client";
import type { PortfolioSummary, PerformanceMetrics, EquityCurveResponse, EquityCurvePoint, RiskData, AllocationBucket, BrokerAccount, StressTestResult } from "@/lib/api-client";
import { DEFAULT_PROFILE_ID, RISK_PROFILES, loadRiskProfileId, saveRiskProfileId } from "@/lib/risk-profiles";
import type { RiskProfileId } from "@/lib/risk-profiles";
import {
  Briefcase, TrendingUp, Activity, Shield,
} from "lucide-react";
import {
  AreaChart, Area, XAxis, YAxis, Tooltip as RechartsTooltip,
  ResponsiveContainer, CartesianGrid, LineChart, Line, PieChart, Pie, Cell,
} from "recharts";

// ── API state ──────────────────────────────────────────────────────

type PositionRow = PortfolioSummary["positions"][number];

// Raw shapes from quant_nanggroe/api/routes/backtest.py — /list (:306) sends
// {backtests, total} with NO metrics; /result/:id (:267) sends the metric
// block with .get(..., 0.0) defaults, so QUEUED/FAILED rows carry meaningless
// 0.0s. Only trust metrics when status === "COMPLETED" && !error.
interface BacktestListEntry {
  id: string;
  status: string;
  symbol: string;
  strategy: string;
}
interface BacktestRecord {
  status: string;
  symbol: string;
  strategy: string;
  error: string | null;
  profit_factor?: number;
  sharpe_ratio?: number;
  max_drawdown?: number;
  win_rate?: number;
  avg_trade_pnl?: number;
  equity_curve?: number[];
}

// Mirrors engine/backtest/metrics.py:126-129 (mean×252 / downside_std×√252)
// because the /result route does not expose the sortino_ratio the engine
// already computes. Curve = plain numbers, first 200 points (backtest.py:155).
function sortinoFromEquity(curve: unknown): number | undefined {
  if (!Array.isArray(curve) || curve.length < 2) return undefined;
  const vals = curve as number[];
  const rets: number[] = [];
  for (let i = 1; i < vals.length; i++) {
    if (vals[i - 1] > 0) rets.push(vals[i] / vals[i - 1] - 1);
  }
  const downs = rets.filter(r => r < 0);
  if (downs.length < 2) return undefined;
  const mean = rets.reduce((a, b) => a + b, 0) / rets.length;
  const dmean = downs.reduce((a, b) => a + b, 0) / downs.length;
  const dvar = downs.reduce((a, b) => a + (b - dmean) ** 2, 0) / (downs.length - 1);
  const downsideStd = Math.sqrt(dvar) * Math.sqrt(252);
  if (downsideStd < 1e-10) return undefined;
  return (mean * 252) / downsideStd;
}

function PortfolioDashboardContent() {
  const { realtimePortfolio } = useAppStore();
  const [view, setView] = useState<"value" | "drawdown">("value");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [perf, setPerf] = useState<PerformanceMetrics | null>(null);
  const [equityCurve, setEquityCurve] = useState<EquityCurvePoint[]>([]);
  // The count of exits the broker never reported, so they are absent from
  // the curve above. `null` = the journal itself was missing, which is a
  // different fact and must not render as "0 exits lost".
  const [unresolvedExits, setUnresolvedExits] = useState<number | null>(null);
  const [risk, setRisk] = useState<RiskData | null>(null);
  const [brokerCount, setBrokerCount] = useState<number | null>(null);
  const [broker, setBroker] = useState<BrokerAccount | null>(null);
  // Latest completed backtest. `null` = none found / list unreachable — a
  // different fact from "found but FAILED", and neither renders as metrics.
  const [bt, setBt] = useState<BacktestRecord | null>(null);
  const [stress, setStress] = useState<StressTestResult | null>(null);
  const [stressLoading, setStressLoading] = useState(false);
  const [stressError, setStressError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function fetchAll() {
      setLoading(true);
      setError(null);
      try {
        const [summaryRes, perfRes, equityRes, riskRes, brokers, brokerAcct] = await Promise.all([
          portfolioApi.getSummary(),
          portfolioApi.getPerformance(),
          portfolioApi.getEquityCurve(),
          portfolioApi.getRisk(),
          brokersApi.list().catch(() => null),
          portfolioApi.getBrokerAccount().catch(() => null),
        ]);
        if (cancelled) return;
        setSummary(summaryRes);
        setPerf(perfRes);
        setEquityCurve(equityRes.points);
        setUnresolvedExits(equityRes.unresolvedExits);
        setRisk(riskRes);
        // ponytail: a rejected brokers fetch means "count not measured" — never
        // substitute 1, which renders "cross 1 brokers" for an unreachable API.
        setBrokerCount(brokers?.accounts?.length ?? null);
        setBroker(brokerAcct);
      } catch (e) {
        if (!cancelled) setError(`Portfolio data unavailable: ${(e as Error).message}`);
      } finally {
        if (!cancelled) setLoading(false);
      }
      // Backtest fetch is deliberately outside the try above: a missing
      // backtest must not flag the whole portfolio feed unavailable. File
      // order in /list = insertion order, so the last COMPLETED entry is
      // the latest run.
      try {
        const list = await apiRequest<{ backtests: BacktestListEntry[] }>("/api/backtest/list");
        const lastDone = [...list.backtests].reverse().find(b => b.status === "COMPLETED");
        if (lastDone) {
          const rec = await apiRequest<BacktestRecord>(`/api/backtest/result/${lastDone.id}`);
          if (!cancelled) setBt(rec);
        }
      } catch {
        // no backtest surface — tiles render "—", never 0
      }
    }
    fetchAll();
    return () => { cancelled = true; };
  }, []);

  const runStress = async () => {
    setStressLoading(true);
    setStressError(null);
    try {
      setStress(await portfolioApi.getStressTest());
    } catch (e) {
      // 503 is the honest answer when no broker is connected. Render the
      // backend's refusal verbatim; never substitute a zero-loss scenario.
      setStress(null);
      setStressError(e instanceof Error ? e.message : "stress test refused");
    } finally {
      setStressLoading(false);
    }
  };

  // Real-time portfolio value (from WebSocket if available, else API).
  //
  // `summary.total_value` is NOT a trustworthy zero. get_portfolio_summary wraps
  // the ExchangeManager call in a bare `except Exception` and returns an
  // empty PortfolioSummaryResponse() when it raises, so `total_value: 0.0` is
  // produced by two genuinely different worlds — a dead ExchangeManager and an
  // account that really is empty — and the response body cannot tell them
  // apart. Verified live on this host: /api/portfolio/summary returns
  // total_value 0.0 WHILE /api/portfolio/broker-account reports a live
  // $10,234.60 equity, because the summary path fails and the MT5 path does not.
  //
  // Previously `?? 0` collapsed that ambiguity into $0.00 via StatusCard's
  // currency formatter, so an unmeasured account rendered as an account worth
  // nothing. `heroValue` is therefore `number | undefined`: undefined means
  // "not measured" and StatusCard renders it as "—".
  const brokerLive = broker?.connected === true;
  const portfolioValue = summary?.totalValue;
  const heroValue: number | undefined = brokerLive ? broker?.equity : portfolioValue;
  const heroLabel = brokerLive
    // `connected: true` proves MT5 answered — NOT that it reported the
    // numerics. BrokerAccount declares balance/profit OPTIONAL (api-client.ts),
    // so `(broker?.balance ?? 0)` printed a confident "bal $0.00" for an
    // account whose balance was never sent. That reads as "this broker account
    // holds nothing" on the hero line of a live-trading screen.
    //
    // This is the same re-collapse the file avoided two lines above for
    // `heroValue`: `undefined` there correctly means "not measured" and reaches
    // StatusCard as "—", then the label undid it. Gate on the VALUES, never on
    // the connection flag — and note a real measured 0 still renders "$0.00",
    // because zero balance is a legitimate measurement, not an absence.
    ? `live MT5 ${broker?.login ?? ""} · bal ${isMeasured(broker?.balance) ? `$${broker.balance.toFixed(2)}` : "—"} · float ${isMeasured(broker?.profit) ? `$${broker.profit.toFixed(2)}` : "—"}`
    : heroValue === undefined
      // Both sources absent: say so, rather than implying a zero balance.
      ? "not measured — neither MT5 equity nor an engine summary answered"
      : "engine value (MT5 unreachable)";
  const dailyPnl = summary?.dayPnl;
  const dailyPnlPct = summary?.dayPnlPercent;
  const totalPnl = summary?.totalPnl;
  const totalPnlPct = summary?.totalPnlPercent;
  const allocations = summary?.allocation ?? [];
  const positions = summary?.positions ?? [];
  // `positions` falls back to `[]` when the summary has not loaded (or failed
  // to), so `length === 0` alone cannot tell "flat book" from "feed unreadable".
  // Only a summary we actually hold is evidence that the book is empty.
  const positionsMeasured = summary !== null && summary !== undefined;
  // ponytail: an absent backend field is NOT a zero. Every helper below returns
  // an em-dash for undefined so "not measured" can never render as 0.00 / 0.0%.
  const fixed = (v: number | undefined, d = 2) => (v === undefined ? "—" : v.toFixed(d));
  // `win_rate` is a FRACTION (portfolio.py:253 = wins/trades), not a percent:
  // 0.42 must read 42%, never 0.42%.
  const pct1 = (fraction: number | undefined, d = 1) =>
    fraction === undefined ? "—" : `${(fraction * 100).toFixed(d)}%`;

  // A FAILED or QUEUED record carries the route's 0.0 defaults, not
  // measurements — gating here keeps them out of every tile.
  const btMetrics = bt && bt.status === "COMPLETED" && !bt.error ? bt : null;
  const btSortino = useMemo(() => (btMetrics ? sortinoFromEquity(btMetrics.equity_curve) : undefined), [btMetrics]);

  // Monthly returns from the DATED portfolio curve (backtest equity_curve has
  // no dates). Month return = last/first − 1 within the group; a month with a
  // single point has no measurable delta and renders "—".
  const monthlyReturns = useMemo(() => {
    const byMonth = new Map<string, { first: number; last: number; n: number }>();
    for (const p of equityCurve) {
      const key = p.date.slice(0, 7);
      const e = byMonth.get(key);
      if (!e) byMonth.set(key, { first: p.value, last: p.value, n: 1 });
      else { e.last = p.value; e.n++; }
    }
    return [...byMonth.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-12)
      .map(([key, v]) => ({ key, ret: v.n > 1 ? v.last / v.first - 1 : undefined }));
  }, [equityCurve]);

  // Risk-profile selection — localStorage only. The engine never sees this
  // choice until the risk-config wave wires it; stated in the UI, not implied.
  const [profileId, setProfileId] = useState<RiskProfileId>(DEFAULT_PROFILE_ID);
  useEffect(() => { setProfileId(loadRiskProfileId()); }, []);
  const profile = RISK_PROFILES[profileId];


  const positionColumns = [
    { key: "symbol", label: "Symbol", render: (r: PositionRow) => (
      <div><p className="font-medium text-white">{r.symbol}</p><p className="text-[10px] text-white/30">{r.name}</p></div>
    )},
    { key: "side", label: "Side", render: (r: PositionRow) => (
      <Badge variant={r.side === "long" ? "success" : "danger"} size="sm">{r.side.toUpperCase()}</Badge>
    )},
    { key: "qty", label: "Qty", align: "right" as const, render: (r: PositionRow) => <span className="font-mono">{r.quantity}</span> },
    { key: "avg", label: "Avg Price", align: "right" as const, render: (r: PositionRow) => <span className="font-mono text-white/60">{formatCurrency(r.avgPrice)}</span> },
    { key: "curr", label: "Current", align: "right" as const, render: (r: PositionRow) => <span className="font-mono">{formatCurrency(r.currentPrice)}</span> },
    { key: "pnl", label: "P&L", align: "right" as const, sortable: true, render: (r: PositionRow) => (
      <span className={cn("font-mono font-medium", r.pnl >= 0 ? "text-profit" : "text-loss")}>{formatCurrency(r.pnl)}</span>
    )},
    { key: "pnl%", label: "P&L %", align: "right" as const, render: (r: PositionRow) => (
      // ponytail: PositionResponse sends no pnl_percent (schemas.py:108-116).
      // An em-dash is unmeasured; a green "0.00%" would read as a flat position.
      r.pnlPercent === undefined
        ? <span className="font-mono text-white/20">—</span>
        : <span className={cn("font-mono", r.pnlPercent >= 0 ? "text-profit" : "text-loss")}>{formatPercent(r.pnlPercent)}</span>
    )},
    { key: "weight", label: "Weight", align: "right" as const, render: (r: PositionRow) => (
      // ponytail: no `weight` in the response either — the 0-fill bar below used
      // to draw an empty track that reads as "measured at 0% of the book".
      r.weight === undefined ? (
        <span className="font-mono text-white/20 text-[10px]">—</span>
      ) : (
        <div className="flex items-center gap-2 justify-end">
          <div className="w-12 h-1.5 bg-white/5 rounded-full overflow-hidden">
            <div className="h-full bg-emerald-500/60 rounded-full" style={{ width: `${r.weight * 4}%` }} />
          </div>
          <span className="font-mono text-white/50 text-[10px] w-8 text-right">{r.weight}%</span>
        </div>
      )
    )},
  ];

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Briefcase className="w-5 h-5 text-emerald-400" />
          Portfolio Management
        </h2>
        <p className="text-sm text-white/40">Cross-broker aggregation • Real-time risk analytics • Multi-asset allocation</p>
      </div>
      {/* F19: `error` was written on every rejected fetch and NEVER rendered —
          a dead portfolio looked identical to a healthy one. */}
      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}


      {/* Summary Cards: asymmetric hero + pair */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatusCard title={brokerLive ? "MT5 Equity (live)" : "Portfolio Value"} value={heroValue} change={totalPnlPct} changeLabel="all time" variant="success" format="currency" loading={loading}
          subtitle={heroLabel}
          icon={<Briefcase className="w-4 h-4" />} className="col-span-2" />
        {/* An unmeasured day P&L gets no up/down colouring: `undefined >= 0` is
            false, which would paint a missing measurement red. Only a MEASURED
            value picks a variant; `value` itself renders "—" via StatusCard. */}
        <StatusCard title="Day P&L" value={dailyPnl} change={dailyPnlPct} changeLabel="today"
          variant={dailyPnl === undefined ? "default" : dailyPnl >= 0 ? "success" : "danger"}
          format="currency" loading={loading}
          icon={<TrendingUp className="w-4 h-4" />} />
        {/* Zero open positions is MEASURED and genuinely nothing — the flat,
            normal state of a book that is not in a trade. That is a real
            answer, distinct from "the positions feed could not be read", which
            renders "—" via the unmeasured path. */}
        <StatusCard title="Total Positions" value={positions.length} format="number"
          empty={positionsMeasured && positions.length === 0} emptyLabel="flat"
          subtitle={brokerCount === null ? "broker count not measured" : `cross ${brokerCount} broker${brokerCount === 1 ? "" : "s"}`} loading={loading}
          icon={<Activity className="w-4 h-4" />} />
        {/* ponytail: /portfolio/risk sends NO risk_score (schemas.py:311-324).
            An unmeasured score must not wear a green "Low" verdict — variant
            stays neutral and the subtitle names the missing field. */}
        <StatusCard title="Risk Score"
          value={risk?.riskScore === undefined ? "—" : risk.riskScore}
          format={risk?.riskScore === undefined ? "text" : "number"}
          subtitle={risk === null
            ? "unavailable — backend unreachable"
            : risk.riskScore === undefined
              ? "not reported by /portfolio/risk"
              : `${risk.riskScore <= 30 ? "Low" : risk.riskScore <= 60 ? "Moderate" : "High"} · ${risk.riskScore <= 30 ? "Conservative" : risk.riskScore <= 60 ? "Balanced" : "Aggressive"}`}
          variant={risk?.riskScore === undefined ? "info" : risk.riskScore <= 30 ? "success" : risk.riskScore <= 60 ? "warning" : "danger"} loading={loading}
          icon={<Shield className="w-4 h-4" />} />
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="holdings">Holdings</TabsTrigger>
          <TabsTrigger value="sizing">Position Sizing</TabsTrigger>
          <TabsTrigger value="metrics">Metrics</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mt-3">
            {/* Equity Curve */}
            <ChartCard title="Equity Curve" subtitle="Cross-broker aggregated" className="lg:col-span-2" fullscreen>
              <div className="flex items-center gap-1 mb-3">
                <button className={cn("px-2.5 py-1 rounded-lg text-[10px] font-medium transition-colors", view === "value" ? "bg-white/[0.08] text-white" : "text-white/30 hover:text-white/50")} onClick={() => setView("value")}>Value</button>
                <button className={cn("px-2.5 py-1 rounded-lg text-[10px] font-medium transition-colors", view === "drawdown" ? "bg-white/[0.08] text-white" : "text-white/30 hover:text-white/50")} onClick={() => setView("drawdown")}>Drawdown</button>
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  {view === "value" ? (
                    <AreaChart data={equityCurve}>
                      <defs><linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="var(--color-chart-primary)" stopOpacity={0.3} /><stop offset="95%" stopColor="var(--color-chart-primary)" stopOpacity={0} /></linearGradient></defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                      <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} tickFormatter={v => `$${(v / 1000).toFixed(0)}K`} />
                      <RechartsTooltip contentStyle={{ background: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px", fontSize: "12px" }} />
                      <Area type="monotone" dataKey="value" stroke="var(--color-chart-primary)" fill="url(#eqGrad)" strokeWidth={2} />
                    </AreaChart>
                  ) : (
                    <AreaChart data={equityCurve.map((d, i, arr) => {
                      const peak = Math.max(...arr.slice(0, i + 1).map(x => x.value));
                      return { ...d, dd: ((d.value - peak) / peak) * 100 };
                    })}>
                      <defs><linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="var(--color-chart-down)" stopOpacity={0.4} /><stop offset="95%" stopColor="var(--color-chart-down)" stopOpacity={0} /></linearGradient></defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                      <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} tickFormatter={v => `${v.toFixed(1)}%`} domain={["auto", 0]} />
                      <RechartsTooltip contentStyle={{ background: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px" }} formatter={v => `${Number(v).toFixed(2)}%`} />
                      <Area type="monotone" dataKey="dd" stroke="var(--color-chart-down)" fill="url(#ddGrad)" strokeWidth={1.5} />
                    </AreaChart>
                  )}
                </ResponsiveContainer>
              </div>
              {/* The curve above is NOT the whole book. The backend excludes
                  exits the broker never priced and names the count in the same
                  response; dropping it made a partial curve look complete. Only
                  shown when the count is genuinely non-zero -- a permanent
                  warning about 0 rows trains the eye to ignore it. */}
              {unresolvedExits != null && unresolvedExits > 0 && (
                <p className="mt-2 text-[10px] text-amber-400/80">
                  {unresolvedExits} exit{unresolvedExits === 1 ? "" : "s"} never
                  reported by the broker — excluded from this curve, so it covers
                  fewer trades than the book holds.
                </p>
              )}
            </ChartCard>

            {/* Allocation */}
            <ChartCard title="Asset Allocation" subtitle="Cross-broker breakdown">
              {allocations.length === 0 && !loading ? (
                <div className="h-52 flex flex-col items-center justify-center gap-1 text-center">
                  <p className="text-xs text-white/40">No holdings yet</p>
                  <p className="text-[10px] text-white/20">Open a position to populate allocation</p>
                </div>
              ) : (
              <>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={allocations} cx="50%" cy="50%" innerRadius={50} outerRadius={80} paddingAngle={3} dataKey="value">
                      {allocations.map((e, i) => <Cell key={i} fill={e.color} stroke="transparent" />)}
                    </Pie>
                    <RechartsTooltip contentStyle={{ background: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px", fontSize: "12px" }} formatter={v => `${v}%`} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-1.5 mt-2">
                {allocations.map(item => (
                  <div key={item.name} className="flex items-center justify-between p-1.5">
                    <div className="flex items-center gap-2">
                      <div className="w-2.5 h-2.5 rounded-full" style={{ background: item.color }} />
                      <span className="text-xs text-white/50">{item.name}</span>
                    </div>
                    <span className="text-xs font-mono text-white/70">{item.value}%</span>
                  </div>
                ))}
              </div>
              </>
              )}
            </ChartCard>
          </div>

          {/* Monthly returns — computed from the dated portfolio curve, NOT the
              backtest curve (which carries no dates). A single-point month has
              no measurable delta and renders "—", never 0%. */}
          <ChartCard title="Monthly Returns" subtitle={monthlyReturns.length < 2 ? "measured-empty — not enough dated equity points" : "per-calendar-month equity change"} className="mt-4">
            {monthlyReturns.length === 0 ? (
              <p className="text-xs text-white/30 py-4 text-center">No dated equity points — the curve feed returned nothing measured</p>
            ) : (
              <div className="grid grid-cols-4 sm:grid-cols-6 lg:grid-cols-12 gap-1.5">
                {monthlyReturns.map(m => {
                  const intensity = m.ret === undefined ? 0 : Math.min(Math.abs(m.ret) / 0.05, 1) * 0.6 + 0.15;
                  const bg = m.ret === undefined
                    ? undefined
                    : m.ret >= 0
                      ? `rgba(16,185,129,${intensity.toFixed(2)})`
                      : `rgba(239,68,68,${intensity.toFixed(2)})`;
                  return (
                    <div key={m.key} className="rounded-md border border-white/[0.06] px-1 py-2 text-center" style={{ background: bg }}>
                      <p className="text-[8px] text-white/30">{m.key.slice(5)}/{m.key.slice(2, 4)}</p>
                      <p className="text-[10px] font-mono font-bold text-white">
                        {m.ret === undefined ? "—" : `${(m.ret * 100).toFixed(1)}%`}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </ChartCard>
        </TabsContent>

        <TabsContent value="holdings">
          <ChartCard title="Holdings" subtitle="All positions across brokers" className="mt-3">
            {/* A failed summary must not say "No positions" — that renders the
                failure in the same shape as a measured-flat book. Same contract
                as positionsMeasured above. */}
            <DataTable columns={positionColumns} data={positions} keyExtractor={p => p.symbol} loading={loading} emptyMessage={positionsMeasured ? "No positions" : "positions feed unreachable — not measured"} />
          </ChartCard>
        </TabsContent>

        <TabsContent value="sizing">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
            {/* Kelly Criterion */}
            <ChartCard title="Kelly Criterion" subtitle="Optimal position sizing">
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  {[
                    // `win_rate` is a fraction (portfolio.py:253) — 0.42 must read 42%.
                    { label: "Win Rate", value: pct1(perf?.winRate), color: "text-profit" },
                    // ponytail: /portfolio/performance sends no profit_factor.
                    { label: "Win/Loss Ratio", value: fixed(perf?.profitFactor), color: "text-white" },
                    // ponytail: /portfolio/risk sends no kelly_fraction.
                    { label: "Kelly %", value: pct1(risk?.kellyFraction), color: "text-warning" },
                    { label: "Half-Kelly %", value: pct1(risk?.kellyFraction === undefined ? undefined : risk.kellyFraction * 0.5), color: "text-profit" },
                    { label: "Optimal f", value: fixed(risk?.kellyFraction), color: "text-info" },
                    // Edge = win_rate × (profit_factor − 1). Both operands must be
                    // MEASURED: a missing profit_factor makes this undefined, and
                    // the old code computed (0 × -1) and printed a confident 0.0%.
                    { label: "Edge", value: perf?.profitFactor === undefined ? "—" : pct1(perf.winRate * (perf.profitFactor - 1)), color: "text-profit" },
                  ].map(m => (
                    <div key={m.label} className="bbg-cell">
                      <p className="text-[9px] text-white/30 mb-0.5">{m.label}</p>
                      <p className={`text-sm font-mono font-bold ${m.color}`}>{m.value}</p>
                    </div>
                  ))}
                </div>
                <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.04]">
                  <p className="text-[10px] text-white/30 mb-2">Kelly Growth Curve</p>
                  <div className="flex items-end gap-1 h-16">
                    {[0, 0.05, 0.1, 0.15, 0.18, 0.2, 0.25, 0.3].map((f, i) => (
                      <div key={i} className="flex-1 flex flex-col items-center">
                        <div className={cn("w-full rounded-t-sm transition-[width]", f <= 0.18 ? "bg-profit" : "bg-loss")}
                          style={{ height: `${f * 200}px` }} />
                        <span className="text-[8px] text-white/20 mt-1">{(f * 100).toFixed(0)}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </ChartCard>

            {/* Risk Gauges */}
            <ChartCard title="Risk Metrics" subtitle="Portfolio risk assessment">
              {!risk ? (
                <div className="text-center py-6">
                  <p className="text-sm text-white/30">Risk metrics unavailable — backend unreachable</p>
                  <p className="text-xs text-white/20 mt-1">No risk status shown; do not trade on this page until data loads</p>
                </div>
              ) : (
              <>
              <div className="grid grid-cols-3 gap-2">
                {/* var_95 is a DOLLAR loss (var.py:213 = |percentile| × portfolio_value)
                    but RiskGauge draws a 0..1 fraction — unscaled, any real account
                    clamped to a full red arc. Normalize against measured value, and
                    only when that value exists. */}
                {/* `portfolioValue !== undefined &&` matters: without it a
                    missing value compared `undefined > 0` as false and fell
                    through to the same "—" branch, which happened to be right
                    for the wrong reason. Stated explicitly. */}
                {portfolioValue !== undefined && portfolioValue > 0 ? (
                  <RiskGauge value={risk.var95 / portfolioValue} maxValue={1} label="Var (95%)" size="sm" />
                ) : (
                  <div className="flex flex-col items-center justify-center h-[44px] text-center">
                    <p className="text-[10px] text-white/30">Var (95%)</p>
                    <p className="text-xs font-mono text-white/20">—</p>
                    <p className="text-[8px] text-white/20">no portfolio value</p>
                  </div>
                )}
                {/* ponytail: no risk_score in PortfolioRiskResponse, so there is
                    no arc to draw. RiskGauge requires a number, and feeding it 0
                    painted a GREEN "Low Risk" arc for a value never measured. */}
                {risk.riskScore === undefined ? (
                  <div className="flex flex-col items-center justify-center h-[44px] text-center">
                    <p className="text-[10px] text-white/30">Risk Score</p>
                    <p className="text-xs font-mono text-white/20">—</p>
                    <p className="text-[8px] text-white/20">not reported</p>
                  </div>
                ) : (
                  <RiskGauge value={risk.riskScore / 100} label="Risk Score" size="sm" />
                )}
                {/* current_drawdown is a FRACTION (drawdown.py:81 = dd/peak), so the
                    old `/100` understated every drawdown by 100×. */}
                <RiskGauge value={Math.abs(risk.currentDrawdown)} label="Drawdown" size="sm" />
              </div>
              <div className="mt-4 space-y-2">
                {(risk.checks ?? []).length === 0 ? (
                  <div className="text-center py-6">
                    <p className="text-sm text-white/30">Risk checks unavailable — backend returned no checks</p>
                    <p className="text-xs text-white/20 mt-1">No risk status shown; do not trade on this page until data loads</p>
                  </div>
                ) : (risk.checks ?? []).map(m => (
                  <div key={m.name} className="flex items-center justify-between px-2 py-1.5">
                    <span className="text-[11px] text-white/40">{m.name}</span>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-white/70">{m.value}</span>
                      <Badge variant={m.status === "pass" ? "success" : m.status === "warning" ? "warning" : "danger"} size="sm" className="text-[8px]">{m.status === "pass" ? "OK" : "WARN"}</Badge>
                    </div>
                  </div>
                ))}
              </div>
              </>
              )}
            </ChartCard>

            {/* Risk profile — selection persists to localStorage ONLY. The
                engine never sees this choice until the risk-config wave wires
                it to the risk-config endpoint; the note below says so instead
                of implying an active change. */}
            <ChartCard title="Risk Profile" subtitle="preset selection — local only">
              <div className="space-y-3">
                <Select
                  label="Profile"
                  value={profileId}
                  onChange={(e) => {
                    const next = e.target.value as RiskProfileId;
                    setProfileId(next);
                    saveRiskProfileId(next);
                  }}
                  options={(Object.keys(RISK_PROFILES) as RiskProfileId[]).map(id => ({
                    value: id,
                    label: RISK_PROFILES[id].name,
                  }))}
                />
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { label: "Risk / Trade", value: pct1(profile.riskPerTrade, 2) },
                    { label: "Daily Loss Cap", value: pct1(profile.dailyLoss, 0) },
                    { label: "Weekly Loss Cap", value: pct1(profile.weeklyLoss, 0) },
                    { label: "Max Positions", value: profile.maxPositions.toString() },
                    { label: "Min R:R", value: profile.minRr.toFixed(1) },
                  ].map(m => (
                    <div key={m.label} className="bbg-cell">
                      <p className="text-[9px] text-white/30 mb-0.5">{m.label}</p>
                      <p className="text-sm font-mono font-bold text-amber-400">{m.value}</p>
                    </div>
                  ))}
                </div>
                <p className="text-[10px] text-amber-400/70">
                  Stored in localStorage only — not yet applied to the live risk
                  engine. Wired via the risk-config endpoint in a later wave.
                </p>
              </div>
            </ChartCard>
            <ChartCard
              title="Historical Stress Test"
              subtitle="GET /api/portfolio/stress-test — position-aware, refuses without a broker read"
              className="lg:col-span-2"
            >
              <div className="flex items-center gap-3 mb-3">
                <Button size="sm" variant="outline" onClick={runStress} loading={stressLoading}>
                  Run stress test
                </Button>
                <span className="text-[10px] text-white/30">
                  {stress ? `${stress.summary.total_scenarios} scenarios · worst ${stress.summary.worst_scenario}` : "Not run — no scenario is shown until the backend answers."}
                </span>
              </div>
              {stressError ? (
                <p className="text-[11px] text-red-300 font-mono break-words">{stressError}</p>
              ) : stress ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-[11px]">
                    <thead className="text-white/30 text-left">
                      <tr className="border-b border-white/[0.06]">
                        <th className="py-1.5 pr-3 font-medium">Scenario</th>
                        <th className="py-1.5 pr-3 font-medium text-right">Estimated loss</th>
                        <th className="py-1.5 pr-3 font-medium text-right">Loss %</th>
                        <th className="py-1.5 pr-3 font-medium text-right">Post-shock</th>
                        <th className="py-1.5 font-medium text-right">p99 loss</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(stress.scenarios).map(([name, s]) => (
                        <tr key={name} className="border-b border-white/[0.03]">
                          <td className="py-1.5 pr-3 text-white/70">{s.description}</td>
                          <td className="py-1.5 pr-3 font-mono text-loss text-right">{formatCurrency(s.estimated_loss)}</td>
                          <td className="py-1.5 pr-3 font-mono text-right">{(s.loss_pct * 100).toFixed(2)}%</td>
                          <td className="py-1.5 pr-3 font-mono text-right">{formatCurrency(s.portfolio_value_post)}</td>
                          <td className="py-1.5 font-mono text-right">{formatCurrency(s.p99_loss)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-[11px] text-white/30">
                  Losses are computed from the actual broker positions. With no broker read this endpoint
                  returns 503 rather than pretending the book is cash.
                </p>
              )}
            </ChartCard>
            {/* ponytail: Position Calculator removed — hardcoded BTC/USDT + dead Calculate, no sizing endpoint */}
          </div>
        </TabsContent>

        <TabsContent value="metrics">
          {/* Tiles read the latest COMPLETED backtest (/api/backtest/list →
              /api/backtest/result). Profit factor, sharpe, max_drawdown,
              win_rate, avg_trade_pnl come straight from the route; Sortino is
              computed client-side (route omits the engine's sortino_ratio).
              A run in progress / failed run renders "—", never its 0.0
              defaults. Expectancy = avg_trade_pnl in dollars — no extra math. */}
          <ChartCard
            title="Latest Backtest"
            subtitle={btMetrics ? `${btMetrics.strategy} · ${btMetrics.symbol}` : bt ? `run ${bt.status.toLowerCase()}${bt.error ? ` — ${bt.error}` : ""} — metrics not measured` : "no backtest run found"}
            className="mb-4"
          >
            {btMetrics ? (
              <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
                {[
                  { label: "Profit Factor", value: btMetrics.profit_factor === undefined ? "—" : btMetrics.profit_factor.toFixed(2) },
                  { label: "Sharpe Ratio", value: btMetrics.sharpe_ratio === undefined ? "—" : btMetrics.sharpe_ratio.toFixed(2) },
                  { label: "Sortino Ratio", value: btSortino === undefined ? "—" : btSortino.toFixed(2) },
                  { label: "Expectancy / Trade", value: btMetrics.avg_trade_pnl === undefined ? "—" : formatCurrency(btMetrics.avg_trade_pnl) },
                  // max_drawdown is a negative FRACTION (metrics.py:116-117) —
                  // "-0.15" must read "-15.0%", never "-0.2%".
                  { label: "Max Drawdown", value: btMetrics.max_drawdown === undefined ? "—" : `${(btMetrics.max_drawdown * 100).toFixed(1)}%` },
                  { label: "Win Rate", value: pct1(btMetrics.win_rate) },
                ].map(m => (
                  <div key={m.label} className="bbg-cell text-center">
                    <p className="text-[10px] text-white/30 mb-1">{m.label}</p>
                    <p className="text-lg font-mono font-bold text-amber-400">{m.value}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-white/30 py-4 text-center">
                {bt ? `Backtest ${bt.status.toLowerCase()} — no metrics measured` : "No completed backtest run — metrics not measured (—)"}
              </p>
            )}
          </ChartCard>
          <ChartCard title="Performance Metrics" subtitle="Comprehensive portfolio analytics" className="mt-3">
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
              {[
                { label: "Sharpe Ratio", value: fixed(perf?.sharpe), color: "text-profit" },
                { label: "Sortino Ratio", value: fixed(perf?.sortino), color: "text-profit" },
                // ponytail: /portfolio/performance (portfolio.py:274-284) returns
                // sharpe/sortino/max_drawdown/win_rate/total_trades/status and NOT
                // calmar, profit_factor, avg_win or avg_loss. Each would need the
                // endpoint to compute and send it.
                { label: "Calmar Ratio", value: fixed(perf?.calmar), color: "text-info" },
                // max_drawdown here is a DOLLAR PnL decline (portfolio.py:269-272),
                // not a rate — label it as money instead of writing "%".
                { label: "Max Drawdown ($)", value: perf ? formatCurrency(perf.maxDrawdown) : "—", color: "text-loss" },
                // win_rate is a FRACTION (portfolio.py:253 = wins/trades): 0.42 → 42%.
                { label: "Win Rate", value: pct1(perf?.winRate), color: "text-profit" },
                { label: "Profit Factor", value: fixed(perf?.profitFactor), color: "text-profit" },
                { label: "Avg Win", value: perf?.avgWin === undefined ? "—" : formatCurrency(perf.avgWin), color: "text-profit" },
                { label: "Avg Loss", value: perf?.avgLoss === undefined ? "—" : formatCurrency(perf.avgLoss), color: "text-loss" },
                { label: "Total Trades", value: perf ? perf.totalTrades.toString() : "—", color: "text-white/70" },
                { label: "Avg Holding", value: perf ? perf.avgHoldingPeriod : "—", color: "text-white/50" },
              ].map(m => (
                <div key={m.label} className="bbg-cell text-center">
                  <p className="text-[10px] text-white/30 mb-1">{m.label}</p>
                  <p className={`text-lg font-mono font-bold ${m.color}`}>{m.value}</p>
                </div>
              ))}
            </div>
          </ChartCard>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function PortfolioPage() {
  return (
    <ErrorBoundary>
      <PortfolioDashboardContent />
    </ErrorBoundary>
  );
}
