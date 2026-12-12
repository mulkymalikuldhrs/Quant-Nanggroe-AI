"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { StatusCard } from "@/components/shared/status-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { backtestApi } from "@/lib/api-client";
import type { Strategy } from "@/lib/api-client";
import { cn, formatPercent } from "@/lib/utils";
import {
  FlaskConical,
  Play,
  RefreshCw,
  TrendingUp,
  Settings,
  Zap,
} from "lucide-react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";

import type { ChartDataTable } from "@/components/shared/chart-card";

function equityA11y(values: number[]): { summary: string; dataTable: ChartDataTable } {
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const value of values) {
    if (value < min) min = value;
    if (value > max) max = value;
  }
  const stride = Math.max(1, Math.ceil(values.length / 100));
  const rows: Array<[number, number]> = [];
  for (let i = 0; i < values.length; i += stride) rows.push([i, values[i]]);
  const last = values.length - 1;
  if (rows[rows.length - 1]?.[0] !== last) rows.push([last, values[last]]);
  const money = (value: number) => `$${value.toFixed(2)}`;
  return {
    summary: `Equity curve over ${values.length} points: ${money(values[0])} at the start, ${money(values[last])} at the end, low ${money(min)}, high ${money(max)}.`,
    dataTable: {
      columns: ["Point", "Equity"],
      rows,
      caption:
        rows.length < values.length
          ? `Equity curve downsampled to ${rows.length} of ${values.length} points; the first and last points are included.`
          : `Equity curve, all ${values.length} points.`,
    },
  };
}

// ponytail: BacktestResultResponse (schemas.py:217-234) is snake_case and does
// NOT send id/finalValue/initialCapital/drawdownCurve/monteCarlo/startDate/
// endDate. The run POST answers with `backtest_id` (schemas.py:206-214), not
// `id`. Every metric is declared with a 0.0 default, so a QUEUED/RUNNING poll
// looks identical to a completed run that genuinely returned zero — metrics are
// therefore only rendered for status === "COMPLETED".
type McSummary = {
  status: string;
  method?: string;
  num_simulations?: number;
  trade_count?: number;
  mean_return?: number | null;
  median_return?: number | null;
  p5_return?: number | null;
  p95_return?: number | null;
  probability_of_loss?: number | null;
  random_seed?: number | null;
  reason?: string | null;
};

type BacktestRun = {
  status: string;
  totalReturn?: number;
  sharpe?: number;
  maxDrawdown?: number;
  winRate?: number;
  totalTrades?: number;
  equityCurve: number[];
  monteCarlo?: McSummary;
  error?: string;
};

// A metric the backend has not measured renders as an em dash, never as 0.
const em = (v: number | undefined, fmt: (n: number) => string) =>
  v === undefined ? "—" : fmt(v);

// ponytail: runWalkForward answers HTTP 200 with {error, status:"failed"}
// (backtest.py:551-553) and returns per-fold rows under `windows`, not `folds`.
// tune does the same (backtest.py:631) and reports `n_combinations_tested` /
// `top_results` with `total_return`/`num_trades` per row (backtest.py:613-628)
// — `n_evaluated`, `results`, `return_pct`, `max_dd` and `win_rate` do not exist.
type BfRow = { rank?: number; params?: Record<string, unknown>; sharpe?: number; totalReturn?: number; numTrades?: number };
type BfTune = { evaluated?: number; results: BfRow[] };
type BfWfFold = { fold: number; isSharpe?: number; oosSharpe?: number; isReturn?: number; oosReturn?: number };
type BfWf = { nFolds?: number; meanIsSharpe?: number; meanOosSharpe?: number; folds: BfWfFold[] };

// A 200 response can still be an error body — narrow rather than assert a shape.
const btError = (v: unknown): string | null => {
  if (v && typeof v === "object" && "error" in v && typeof v.error === "string") return v.error;
  return null;
};

function BacktestContent() {
  const [symbol, setSymbol] = useState("EURUSD");
  const [strategy, setStrategy] = useState("momentum_alpha");
  const [startDate, setStartDate] = useState("2023-01-01");
  const [endDate, setEndDate] = useState("2024-01-01");
  const [isRunning, setIsRunning] = useState(false);
  // ponytail: the backend reports run STATUS, never a percentage. The old
  // `progress` state was a setInterval adding 2% every 60ms — pure fiction.
  const [runStatus, setRunStatus] = useState<string | null>(null);
  const [result, setResult] = useState<BacktestRun | null>(null);
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [loading, setLoading] = useState(true);
  const [engines, setEngines] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  
  // Walk-Forward state
  const [wfResult, setWfResult] = useState<BfWf | null>(null);
  const [isRunningWF, setIsRunningWF] = useState(false);
  
  // Tune state
  const [tuneResult, setTuneResult] = useState<BfTune | null>(null);
  const [isRunningTune, setIsRunningTune] = useState(false);
  const [paramGrid, setParamGrid] = useState('{"lookback": [10, 20, 30], "threshold": [0.02, 0.05, 0.1]}');

  useEffect(() => {
    Promise.allSettled([
      backtestApi.getStrategies(),
      backtestApi.getEngines(),
    ]).then(([s, e]) => {
      if (s.status === "fulfilled") setStrategies(s.value);
      // `null` = the call failed. The header previously rendered
      // `{engines.length || 3}` which printed "3 engines" for a dead API.
      setEngines(e.status === "fulfilled" ? e.value : null);
      setLoading(false);
    });
  }, []);

  const strategyOptions = strategies.length > 0
    ? strategies.map((s) => ({ value: s.id, label: s.name }))
    : [
        { value: "smc", label: "SMC" },
        { value: "wyckoff", label: "Wyckoff" },
        { value: "msnr", label: "MSNR" },
        { value: "dhaher_system", label: "Dhaher System" },
        { value: "ict", label: "ICT" },
        { value: "mean_rev", label: "Mean Reversion" },
      ];

  // F33: GET /backtest/engines (backtest.py:355-383) lists engine NAMES for
  // introspection — it is not a selectable menu. BacktestRequest
  // (schemas.py:193-203) has no `engine` field and _run_backtest hardcodes
  // MarketType.EQUITY (backtest.py:166), so any selection would be discarded.
  // The inert Select was removed rather than wired to a lie.

  const handleRunBacktest = async () => {
    setIsRunning(true);
    setResult(null);
    setRunStatus("QUEUED");
    setError(null);
    try {
      const data = await backtestApi.run({
        strategy, symbol, startDate, endDate, initialCapital: 100000,
      });
      // The submit response is `backtest_id` (schemas.py:206-214); the api-client
      // types it as `id`, which was always undefined — getResult(undefined).
      const wire: unknown = data;
      const id = wire !== null && typeof wire === "object" && "backtest_id" in wire && typeof wire.backtest_id === "string"
        ? wire.backtest_id
        : wire !== null && typeof wire === "object" && "id" in wire && typeof wire.id === "string" ? wire.id : null;
      if (!id) {
        setRunStatus(null);
        setError("Backtest submitted but the API returned no run id — cannot track the run.");
        return;
      }
      // The engine runs in a thread executor (backtest.py:228), so the result is
      // QUEUED/RUNNING right after submit. Poll status until it settles; the
      // old code fetched once and rendered that empty stub as a finished backtest.
      const deadline = Date.now() + 120_000;
      let settled: BacktestRun | null = null;
      while (Date.now() < deadline) {
        const res = await backtestApi.getResult(id) as unknown;
        const r = (res && typeof res === "object" ? res : {}) as Record<string, unknown>;
        const status = typeof r.status === "string" ? r.status : "UNKNOWN";
        setRunStatus(status);
        if (status === "COMPLETED" || status === "FAILED" || status === "NOT_FOUND") {
          const num = (k: string) => (typeof r[k] === "number" ? r[k] as number : undefined);
          settled = {
            status,
            // Only read metrics for a completed run. BacktestResultResponse
            // defaults every metric to 0.0, so a QUEUED poll rendered as a
            // confident "+0.00% return / 0.00 Sharpe" result.
            totalReturn: status === "COMPLETED" ? num("total_return") : undefined,
            sharpe: status === "COMPLETED" ? num("sharpe_ratio") : undefined,
            maxDrawdown: status === "COMPLETED" ? num("max_drawdown") : undefined,
            winRate: status === "COMPLETED" ? num("win_rate") : undefined,
            totalTrades: status === "COMPLETED" ? num("total_trades") : undefined,
            equityCurve: Array.isArray(r.equity_curve)
              ? (r.equity_curve as unknown[]).filter((v): v is number => typeof v === "number")
              : [],
            monteCarlo: status === "COMPLETED" && r.monte_carlo && typeof r.monte_carlo === "object"
              ? (r.monte_carlo as McSummary)
              : undefined,
            error: typeof r.error === "string" ? r.error : undefined,
          };
          break;
        }
        const { promise, resolve } = Promise.withResolvers<void>();
        setTimeout(resolve, 1000);
        await promise;
      }
      if (!settled) {
        setError("Backtest still running after 2 minutes — the run id is " + id + ". Refresh to check its status.");
        return;
      }
      if (settled.status === "FAILED") {
        setError(`Backtest failed: ${settled.error ?? "backend reported FAILED with no message"}`);
        return;
      }
      if (settled.status === "NOT_FOUND") {
        setError(`Backtest ${id} not found on the backend.`);
        return;
      }
      setResult(settled);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Backtest failed");
    } finally {
      setIsRunning(false);
    }
  };

  const handleRunWF = async () => {
    setIsRunningWF(true);
    setWfResult(null);
    setError(null);
    try {
      const res = await backtestApi.runWalkForward({
        strategy,
        symbol,
        mode: "rolling",
        train_window: 252,
        test_window: 63,
      });
      const failure = btError(res);
      if (failure) {
        setError(`Walk-forward failed: ${failure}`);
        setWfResult(null);
        return;
      }
      const o = (res as unknown) as Record<string, unknown>;
      const agg = (o.aggregate && typeof o.aggregate === "object") ? o.aggregate as Record<string, unknown> : {};
      const num = (r: Record<string, unknown>, k: string) => (typeof r[k] === "number" ? r[k] as number : undefined);
      setWfResult({
        nFolds: num(o, "n_folds"),
        meanIsSharpe: num(agg, "avg_is_sharpe"),
        meanOosSharpe: num(agg, "avg_oos_sharpe"),
        folds: (Array.isArray(o.windows) ? o.windows : []).map((w, i) => {
          const r = (w && typeof w === "object" ? w : {}) as Record<string, unknown>;
          return {
            fold: num(r, "fold") ?? i + 1,
            isSharpe: num(r, "is_sharpe"),
            oosSharpe: num(r, "oos_sharpe"),
            isReturn: num(r, "is_return"),
            oosReturn: num(r, "oos_return"),
          };
        }),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Walk-forward failed");
    } finally {
      setIsRunningWF(false);
    }
  };

  const handleRunTune = async () => {
    setIsRunningTune(true);
    setTuneResult(null);
    setError(null);
    try {
      let parsedGrid: Record<string, unknown> = {};
      try {
        parsedGrid = JSON.parse(paramGrid);
      } catch {
        alert("Invalid parameter grid JSON");
        setIsRunningTune(false);
        return;
      }
      const res = await backtestApi.tune({
        strategy,
        symbol,
        param_grid: parsedGrid,
        n_windows: 3,
        top_n: 5,
      });
      const failure = btError(res);
      if (failure) {
        setError(`Auto-tune failed: ${failure}`);
        setTuneResult(null);
        return;
      }
      const o = (res as unknown) as Record<string, unknown>;
      const num = (r: Record<string, unknown>, k: string) => (typeof r[k] === "number" ? r[k] as number : undefined);
      const rows = (Array.isArray(o.top_results) ? o.top_results : []).map((t) => {
        const r = (t && typeof t === "object" ? t : {}) as Record<string, unknown>;
        return {
          rank: num(r, "rank"),
          params: (r.params && typeof r.params === "object") ? r.params as Record<string, unknown> : {},
          sharpe: num(r, "sharpe"),
          totalReturn: num(r, "total_return"),
          numTrades: num(r, "num_trades"),
        };
      });
      setTuneResult({ evaluated: num(o, "n_combinations_tested") ?? rows.length, results: rows });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Auto-tune failed");
    } finally {
      setIsRunningTune(false);
    }
  };

  if (loading) return (
    <div className="space-y-4 animate-slide-up">
      <div className="h-8 w-64 rounded-lg bg-white/5 animate-pulse" />
      <LoadingSkeleton variant="page" />
    </div>
  );

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <FlaskConical className="w-5 h-5 text-blue-400" />
          Backtesting Engine
        </h2>
        <p className="text-sm text-white/40 mt-0.5">
          {engines === null
            ? "engine count not measured"
            : `${engines.length} engine${engines.length === 1 ? "" : "s"}`} &bull; Walk-Forward &amp; Auto-Tune
        </p>
      </div>

      {/* Error banner — silent catch removed */}
      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Configuration */}
      <ChartCard title="Backtest Configuration" subtitle="Configure and run backtests">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
          <div>
            <label className="text-xs text-white/40 mb-1 block">Symbol</label>
            <Input value={symbol} onChange={(e) => setSymbol(e.target.value)} placeholder="e.g. EURUSD" />
          </div>
          <div>
            <label className="text-xs text-white/40 mb-1 block">Strategy</label>
            <Select value={strategy} onChange={(e) => setStrategy(e.target.value)} options={strategyOptions} />
          </div>
          {/* F33: the Engine Select was inert (`onChange={() => {}}`) and
              unsendable — BacktestRequest (schemas.py:193-203) has no `engine`
              field and _run_backtest hardcodes MarketType.EQUITY. Removed rather
              than wired, so no control here looks live and is not. */}
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-xs text-white/40 mb-1 block">Start</label>
              <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div>
              <label className="text-xs text-white/40 mb-1 block">End</label>
              <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
          </div>
        </div>

        {/* Run Button + Progress */}
        <div className="flex items-center gap-4">
          <Button variant="glow" onClick={handleRunBacktest} disabled={isRunning}>
            {isRunning ? (
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5 mr-1.5" />
            )}
            {isRunning ? "Running..." : "Run Backtest"}
          </Button>
          {isRunning && (
            /* F24: the backend exposes run STATUS, never a percentage. This
               renders the status the API actually reported plus an indeterminate
               bar — a fabricated "%" would be the defect, not the fix. */
            <div className="flex-1">
              <div className="h-2 bg-white/5 rounded-full overflow-hidden">
                <div className="h-full w-1/3 bg-blue-500/60 rounded-full animate-pulse" />
              </div>
              <p className="text-xs text-white/30 mt-1">
                {runStatus ? `Backend reports: ${runStatus} — progress not reported` : "Submitting…"}
              </p>
            </div>
          )}
        </div>
      </ChartCard>

      {/* Results — the run only exists once the backend reports COMPLETED */}
      {result && (
      <Tabs defaultValue="equity">
        <TabsList>
          <TabsTrigger value="equity">Equity Curve</TabsTrigger>
          <TabsTrigger value="drawdown">Drawdown</TabsTrigger>
          <TabsTrigger value="metrics">Metrics</TabsTrigger>
          <TabsTrigger value="montecarlo">Monte Carlo</TabsTrigger>
        </TabsList>

        <TabsContent value="equity">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3">
            {/* ponytail: total_return and win_rate arrive as FRACTIONS
                (backtest.py:672, 681 → agents/tools/backtest.py:672-682) and
                max_drawdown is a NEGATIVE fraction. The page wrote each with a
                bare "%" suffix, so a 5% return printed "5.00%" from 0.05 —
                a 100x understatement — and drawdown printed "-0.0300%". */}
            <StatusCard title="Total Return" value={em(result.totalReturn, (v) => formatPercent(v * 100, 2, false))} variant="success" />
            <StatusCard title="Sharpe Ratio" value={em(result.sharpe, (v) => v.toFixed(2))} />
            <StatusCard title="Max Drawdown" value={em(result.maxDrawdown, (v) => formatPercent(Math.abs(v) * 100, 2, false))} variant="danger" />
            <StatusCard title="Win Rate" value={em(result.winRate, (v) => formatPercent(v * 100, 1, false))} />
          </div>
          {result.equityCurve.length > 0 ? (
            <ChartCard {...equityA11y(result.equityCurve)} title="Equity Curve" className="mt-3">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  {/* equity_curve is a flat float[] (schemas.py:233) — indexed
                      positionally, not by a date key the backend never sends. */}
                  <AreaChart data={result.equityCurve.map((v, i) => ({ i, value: v }))}>
                    <defs>
                      <linearGradient id="btEquityGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="var(--color-chart-primary)" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="var(--color-chart-primary)" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                    <XAxis dataKey="i" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} tickFormatter={(v) => `$${(v / 1000).toFixed(0)}K`} />
                    <RechartsTooltip contentStyle={{ backgroundColor: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px", fontSize: "12px" }} />
                    <Area type="monotone" dataKey="value" stroke="var(--color-chart-primary)" fill="url(#btEquityGrad)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          ) : (
            <div className="text-center py-8 text-white/30 mt-3">
              <p>No equity curve returned</p>
              <p className="text-xs mt-1">The run completed without an equity curve — GET /backtest/result returns equity_curve: [] for this run.</p>
            </div>
          )}
        </TabsContent>

        <TabsContent value="drawdown">
          {/* No backend source: BacktestResultResponse (schemas.py:217-234) does
              not send a drawdown series. The backend would have to add a
              `drawdown_curve: list[float]` to the response to populate this. */}
          <div className="text-center py-12 text-white/30">
            <p>Drawdown curve not measured</p>
            <p className="text-xs mt-1">GET /backtest/result/{"{id}"} returns no drawdown series. Max drawdown above is the one figure the engine does compute.</p>
          </div>
        </TabsContent>

        <TabsContent value="metrics">
          <ChartCard title="Performance Metrics" subtitle="Detailed backtest statistics">
            <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
              {[
                { label: "Total Return", value: em(result.totalReturn, (v) => `${(v * 100).toFixed(2)}%`), color: "text-emerald-400" },
                { label: "Sharpe Ratio", value: em(result.sharpe, (v) => v.toFixed(2)), color: "text-blue-400" },
                { label: "Max Drawdown", value: em(result.maxDrawdown, (v) => `${(Math.abs(v) * 100).toFixed(2)}%`), color: "text-red-400" },
                { label: "Win Rate", value: em(result.winRate, (v) => `${(v * 100).toFixed(1)}%`), color: "text-emerald-400" },
                { label: "Total Trades", value: em(result.totalTrades, (v) => v.toFixed(0)), color: "text-white/70" },
                // ponytail: initial_capital and final_value are NOT in
                // BacktestResultResponse — the page read them off a client type
                // describing a response shape the backend never returns.
                { label: "Initial Capital", value: "—", color: "text-white/30" },
                { label: "Final Value", value: "—", color: "text-white/30" },
              ].map((metric, i) => (
                <div key={i} className="bbg-cell">
                  <p className="text-[10px] text-white/30 mb-0.5">{metric.label}</p>
                  <p className={`text-base font-mono font-bold ${metric.color}`}>{metric.value}</p>
                </div>
              ))}
            </div>
          </ChartCard>
        </TabsContent>

        <TabsContent value="montecarlo">
          {/* The API now sends a measured bootstrap block, or an explicit
              NOT_MEASURED block when the run has too few priced trades. */}
          {result.monteCarlo?.status === "MEASURED" ? (
            <ChartCard title="Monte Carlo" subtitle={`${result.monteCarlo.num_simulations ?? 0} bootstrap resamples of ${result.monteCarlo.trade_count ?? 0} priced trades`} className="mt-3">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <StatusCard title="Mean Return" value={em(result.monteCarlo.mean_return ?? undefined, (v) => formatPercent(v * 100, 2, false))} variant="success" />
                <StatusCard title="5th Percentile" value={em(result.monteCarlo.p5_return ?? undefined, (v) => formatPercent(v * 100, 2, false))} variant="danger" />
                <StatusCard title="95th Percentile" value={em(result.monteCarlo.p95_return ?? undefined, (v) => formatPercent(v * 100, 2, false))} />
                <StatusCard title="P(Loss)" value={em(result.monteCarlo.probability_of_loss ?? undefined, (v) => formatPercent(v * 100, 1, false))} variant="danger" />
              </div>
              <p className="text-[10px] text-white/30 mt-3">
                Returns are fractions of initial capital, bootstrapped with replacement (seed {result.monteCarlo.random_seed ?? "not recorded"}). This estimates sampling error, not future performance.
              </p>
            </ChartCard>
          ) : (
            <div className="text-center py-12 text-white/30">
              <p>Monte Carlo not measured</p>
              <p className="text-xs mt-1">
                {result.monteCarlo?.reason ?? "GET /backtest/result/{id} returned no simulation block for this run."}
              </p>
            </div>
          )}
        </TabsContent>
      </Tabs>
      )}

      {/* Walk-Forward Tab */}
      <Tabs defaultValue="backtest">
        <TabsList>
          <TabsTrigger value="backtest">Backtest</TabsTrigger>
          <TabsTrigger value="walkforward">Walk-Forward</TabsTrigger>
          <TabsTrigger value="tune">Auto-Tune</TabsTrigger>
        </TabsList>

        <TabsContent value="walkforward">
          <ChartCard title="Walk-Forward Validation" subtitle="Rolling window out-of-sample testing">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
              <div>
                <label className="text-xs text-white/40 mb-1 block">Strategy</label>
                <Select value={strategy} onChange={(e) => setStrategy(e.target.value)} options={strategyOptions} />
              </div>
              <div>
                <label className="text-xs text-white/40 mb-1 block">Symbol</label>
                <Input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
              </div>
              <div className="flex items-end">
                <Button variant="glow" onClick={handleRunWF} disabled={isRunningWF} className="w-full">
                  {isRunningWF ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Play className="w-3.5 h-3.5 mr-1.5" />}
                  {isRunningWF ? "Validating..." : "Run Walk-Forward"}
                </Button>
              </div>
            </div>

            {wfResult && (
              <div className="space-y-4 mt-4">
                <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                  <StatusCard title="Folds" value={em(wfResult.nFolds, (v) => v.toFixed(0))} />
                  <StatusCard title="Mean IS Sharpe" value={em(wfResult.meanIsSharpe, (v) => v.toFixed(2))} variant="info" />
                  <StatusCard title="Mean OOS Sharpe" value={em(wfResult.meanOosSharpe, (v) => v.toFixed(2))}
                    variant={wfResult.meanOosSharpe === undefined ? "info" : wfResult.meanOosSharpe > 0 ? "success" : "danger"} />
                  {/* ponytail: degradation_ratio and overall_stability are not in
                      the response — these two cards rendered a confident 0%
                      from fields the endpoint has never sent. */}
                  <StatusCard title="Degradation" value="—" variant="info" />
                  <StatusCard title="Stability" value="—" variant="info" />
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-white/10">
                        <th className="p-2 text-left text-white/40">Fold</th>
                        <th className="p-2 text-right text-white/40">IS Sharpe</th>
                        <th className="p-2 text-right text-white/40">OOS Sharpe</th>
                        <th className="p-2 text-right text-white/40">IS Return</th>
                        <th className="p-2 text-right text-white/40">OOS Return</th>
                      </tr>
                    </thead>
                    <tbody>
                      {wfResult.folds.length === 0 ? (
                        <tr><td colSpan={5} className="p-4 text-center text-white/30">No folds returned by this walk-forward run.</td></tr>
                      ) : wfResult.folds.map((fold) => (
                        <tr key={fold.fold} className="border-b border-white/5">
                          <td className="p-2 text-white/70">#{fold.fold}</td>
                          <td className="p-2 text-right font-mono text-emerald-400">{em(fold.isSharpe, (v) => v.toFixed(2))}</td>
                          <td className="p-2 text-right font-mono text-blue-400">{em(fold.oosSharpe, (v) => v.toFixed(2))}</td>
                          <td className="p-2 text-right font-mono text-emerald-400">{em(fold.isReturn, (v) => `${(v * 100).toFixed(1)}%`)}</td>
                          <td className="p-2 text-right font-mono text-blue-400">{em(fold.oosReturn, (v) => `${(v * 100).toFixed(1)}%`)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </ChartCard>
        </TabsContent>

        <TabsContent value="tune">
          <ChartCard title="Auto-Tune" subtitle="Grid search + walk-forward optimization">
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
                <div>
                  <label className="text-xs text-white/40 mb-1 block">Strategy</label>
                  <Select value={strategy} onChange={(e) => setStrategy(e.target.value)} options={strategyOptions} />
                </div>
                <div>
                  <label className="text-xs text-white/40 mb-1 block">Symbol</label>
                  <Input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
                </div>
              </div>

              <div>
                <label className="text-xs text-white/40 mb-1 block">Parameter Grid (JSON)</label>
                <textarea
                  value={paramGrid}
                  onChange={(e) => setParamGrid(e.target.value)}
                  className="w-full h-24 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/70 font-mono outline-none resize-none"
                  placeholder='{"lookback": [10, 20, 30], "threshold": [0.02, 0.05]}'
                />
              </div>

              <Button variant="glow" onClick={handleRunTune} disabled={isRunningTune}>
                {isRunningTune ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Zap className="w-3.5 h-3.5 mr-1.5" />}
                {isRunningTune ? "Tuning..." : "Run Auto-Tune"}
              </Button>

              {tuneResult && (
                <div className="space-y-4 mt-4">
                  <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
                    <StatusCard title="Combinations" value={em(tuneResult.evaluated, (v) => v.toFixed(0))} />
                    {/* No backend source: /backtest/tune never reports a window
                        count. It would have to add one to report this. */}
                    <StatusCard title="Windows" value="—" variant="info" />
                    <StatusCard title="Best Sharpe" value={em(tuneResult.results[0]?.sharpe, (v) => v.toFixed(2))} variant="success" />
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-white/10">
                      <th className="p-2 text-left text-white/40">Rank</th>
                      <th className="p-2 text-left text-white/40">Parameters</th>
                      <th className="p-2 text-right text-white/40">Sharpe</th>
                      <th className="p-2 text-right text-white/40">Return</th>
                      <th className="p-2 text-right text-white/40">Trades</th>
                      <th className="p-2 text-right text-white/40">Max DD</th>
                      <th className="p-2 text-right text-white/40">Win Rate</th>
                    </tr>
                    </thead>
                      <tbody>
                        {tuneResult.results.length === 0 ? (
                          <tr><td colSpan={6} className="p-4 text-center text-white/30">No combinations returned by this tune run.</td></tr>
                        ) : tuneResult.results.map((r, i) => (
                          <tr key={i} className="border-b border-white/5">
                            <td className="p-2 text-white/70">#{r.rank ?? i + 1}</td>
                            <td className="p-2 font-mono text-xs text-white/60">
                              {Object.entries(r.params ?? {}).map(([k, v]) => `${k}=${v}`).join(", ")}
                            </td>
                            <td className="p-2 text-right font-mono text-emerald-400">{em(r.sharpe, (v) => v.toFixed(2))}</td>
                            {/* ponytail: top_results carries total_return and
                                num_trades (backtest.py:619-624). return_pct,
                                max_dd and win_rate are not in the payload — the
                                old table multiplied undefined and printed NaN. */}
                            <td className="p-2 text-right font-mono text-blue-400">{em(r.totalReturn, (v) => `${(v * 100).toFixed(1)}%`)}</td>
                            <td className="p-2 text-right font-mono text-white/70">{em(r.numTrades, (v) => v.toFixed(0))}</td>
                            <td className="p-2 text-right font-mono text-white/20">—</td>
                            <td className="p-2 text-right font-mono text-white/20">—</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </ChartCard>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function BacktestPage() {
  return (
    <ErrorBoundary>
      <BacktestContent />
    </ErrorBoundary>
  );
}
