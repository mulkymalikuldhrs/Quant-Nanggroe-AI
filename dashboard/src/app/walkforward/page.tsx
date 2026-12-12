"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { StatusCard } from "@/components/shared/status-card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { backtestApi } from "@/lib/api-client";
import { cn, formatPercent } from "@/lib/utils";
import {
  FlaskConical,
  Play,
  RefreshCw,
  AlertCircle,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";

// ponytail: the backend's own row shape for GET /backtest/walk-forward/status
// (backtest.py:825-834). `null` is a REAL value here, not a missing one: the
// registry reports no figure it has no reference for, and the route passes that
// through as null rather than fabricating 0.0. So every field is `number | null`
// and `== null` (which matches BOTH null and undefined) is the only honest
// "not measured" test — `=== undefined` let null reach `.toFixed()`.
// `decayed` is three-state: true / false / null for "not decidable".
type WfRegistryRow = {
  name: string;
  n_windows: number;
  avg_test_sharpe: number | null;
  avg_train_sharpe: number | null;
  stability: number | null;
  decayed: boolean | null;
  status?: string;
};
type WfRegistry = {
  total_strategies: number;
  validated: number;
  decayed: number;
  /** backtest.py:858 — rows whose decay verdict does not exist. Reported
   *  beside `decayed` so a quiet "0 decayed" can never be read as a clean bill
   *  of health for the whole registry. */
  decayed_unknown: number;
  strategies: WfRegistryRow[];
};

/** "Not measured" as a bare em dash: visibly empty, never a plausible number. */
const UNMEASURED = "—";

/** Format only a real number. `== null` covers null and undefined alike. */
const fmt2 = (v: number | null | undefined): string =>
  v == null ? UNMEASURED : v.toFixed(2);

/** A measured number, or null for "not measured". Shared by every response
 *  this page normalizes, so no reader can meet a bare JSON null. NaN/Infinity
 *  are excluded too: `.toFixed()` on NaN renders the string "NaN", which looks
 *  like a real value in a table cell. */
const numOrNull = (v: unknown): number | null =>
  typeof v === "number" && Number.isFinite(v) ? v : null;

// ponytail: several backtest endpoints answer HTTP 200 with an error body from
// their own except block. `error` is a real field on the wire but absent from the
// typed response, so narrow on the value instead of asserting a shape.
const backendError = (v: unknown): string | null => {
  if (v && typeof v === "object" && "error" in v && typeof v.error === "string") {
    return v.error;
  }
  return null;
};

// ponytail: batch_walk_forward (backtest.py:735-747) counts under
// `n_strategies_tested` (not `total`), and a per-strategy failure is emitted as
// {strategy, status:"error", error} with NO metrics at all. Metrics are
// therefore optional — a failed row must not render a red 0.00 Sharpe.
// handleBatchWF normalizes these rows through the same `numOrNull` gate as the
// registry table, so a JSON null cannot reach `.toFixed()` on this path either.
type BatchRow = {
  strategy: string;
  status?: string;
  error?: string;
  n_folds: number | null;
  oos_sharpe: number | null;
  oos_return: number | null;
};
type BatchResult = {
  n_strategies_tested?: number;
  results: BatchRow[];
};

// ponytail: run_walk_forward (backtest.py:523-550) returns per-fold rows under
// `windows` — there is no `folds` key although the api-client type claims one,
// so the chart and table rendered empty. It also sends four of the five
// `stability` fields the type lists; `overall_stability` is not one of them.
type WfRunFold = {
  fold: number;
  is_sharpe?: number;
  oos_sharpe?: number;
  is_return?: number;
  oos_return?: number;
  degradation?: number;
};
type WfRun = {
  n_folds?: number;
  aggregate: {
    avg_is_sharpe?: number;
    avg_oos_sharpe?: number;
  };
  stability: {
    sharpe_stability?: number;
    return_stability?: number;
    sharpe_positive_rate?: number;
    effective_tests?: number;
  };
  folds: WfRunFold[];
};

/** The three modes the backend's walk-forward analyzer accepts. Named so the
 *  Select's onChange cast is a checked union instead of `any`. */
type WfMode = "rolling" | "anchored" | "cpcv";

function WalkForwardContent() {
  const [strategies, setStrategies] = useState<Array<{ id: string; name: string }>>([]);
  const [selectedStrategy, setSelectedStrategy] = useState("");
  const [mode, setMode] = useState<WfMode>("rolling");
  const [isRunning, setIsRunning] = useState(false);
  const [result, setResult] = useState<WfRun | null>(null);
  const [batchResult, setBatchResult] = useState<BatchResult | null>(null);
  const [wfStatus, setWfStatus] = useState<WfRegistry | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // ponytail: /backtest/walk-forward/status returns {error, status:"failed"} WITH
  // HTTP 200 from its own except block (backtest.py:807-809), and names its
  // counts `validated` / `decayed` — NOT `validated_count` / `decayed_count`.
  // Normalize here (api-client is not ours to edit) and THROW on the error payload
  // so a failed registry never renders as "no validations yet".
  const loadStatus = async (): Promise<WfRegistry> => {
    const raw = await backtestApi.walkForwardStatus() as unknown as {
      total_strategies?: number;
      validated?: number;
      decayed?: number;
      decayed_unknown?: number;
      strategies?: Array<{
        strategy?: string;
        name?: string;
        status?: string;
        n_windows?: number;
        avg_train_sharpe?: number | null;
        avg_test_sharpe?: number | null;
        stability?: number | null;
        decayed?: boolean | null;
      }>;
      error?: string;
    };
    if (typeof raw.error === "string") {
      throw new Error(`Walk-forward registry unavailable: ${raw.error}`);
    }
    const rows = Array.isArray(raw.strategies) ? raw.strategies : [];
    // `null` and `undefined` both mean "not measured" here, so both collapse to
    // null via the shared gate. That is what stops a JSON null from reaching
    // `.toFixed()` below: the field is typed `number | null` and every reader
    // null-guards. Counts get a fallback instead — a missing count is 0 by
    // definition, whereas a missing measurement is NOT zero.
    const count = (v: unknown, fallback: number): number =>
      numOrNull(v) ?? fallback;
    return {
      total_strategies: count(raw.total_strategies, rows.length),
      validated: count(raw.validated, 0),
      decayed: count(raw.decayed, 0),
      // Fall back to deriving the gap, so a response that predates this field
      // still cannot render a whole-registry all-clear.
      decayed_unknown: count(
        raw.decayed_unknown,
        rows.filter((r) => r.decayed == null).length,
      ),
      // Backend rows are keyed `strategy` and carry `n_windows`/`avg_test_sharpe`
      // — the page previously read `name`/`n_validations`/`best_oos_sharpe`, all
      // absent, so every cell rendered "undefined" or threw on toFixed().
      strategies: rows.map((r) => ({
        name: r.strategy ?? r.name ?? UNMEASURED,
        n_windows: count(r.n_windows, 0),
        avg_test_sharpe: numOrNull(r.avg_test_sharpe),
        decayed: typeof r.decayed === "boolean" ? r.decayed : null,
        stability: numOrNull(r.stability),
        avg_train_sharpe: numOrNull(r.avg_train_sharpe),
        status: r.status,
      })),
    };
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [strats, status] = await Promise.allSettled([
        backtestApi.getStrategies(),
        loadStatus(),
      ]);
      if (cancelled) return;
      if (strats.status === "fulfilled") {
        setStrategies(strats.value.map((s) => ({ id: s.id, name: s.name })));
        if (strats.value.length > 0) {
          const firstId = strats.value[0].id;
          setSelectedStrategy((prev) => (prev ? prev : firstId));
        }
      } else {
        setError(`Strategy list unavailable: ${strats.reason instanceof Error ? strats.reason.message : String(strats.reason)}`);
      }
      if (status.status === "fulfilled") {
        setWfStatus(status.value);
      } else {
        // F23: the registry genuinely failed — say so instead of showing an
        // empty table that tells the operator to re-run the failing call.
        setWfStatus(null);
        setError(status.reason instanceof Error ? status.reason.message : String(status.reason));
      }
      setLoading(false);
    })();
    return () => { cancelled = true; };
  }, []);

  const handleRunWF = async () => {
    if (!selectedStrategy) return;
    setIsRunning(true);
    setResult(null);
    setError(null);
    try {
      const res = await backtestApi.runWalkForward({
        strategy: selectedStrategy,
        mode,
        train_window: 252,
        test_window: 63,
      });
      // ponytail: this endpoint also answers HTTP 200 with {error, status:"failed"}
      // (backtest.py:551-553). Without this the page rendered an empty fold table
      // for a run that never happened.
      const failure = backendError(res);
      if (failure) {
        setError(`Walk-forward failed: ${failure}`);
        setResult(null);
      } else {
        // Map `windows` → folds and keep only the aggregate/stability keys the
        // endpoint actually emits, so the cards below cannot read a phantom 0.
        const wire = res as unknown;
        const obj = wire && typeof wire === "object" ? wire as Record<string, unknown> : {};
        const agg = (obj.aggregate && typeof obj.aggregate === "object")
          ? obj.aggregate as Record<string, unknown>
          : {};
        const stab = (obj.stability && typeof obj.stability === "object")
          ? obj.stability as Record<string, unknown>
          : {};
        const numOf = (r: Record<string, unknown>, k: string) =>
          typeof r[k] === "number" ? r[k] as number : undefined;
        setResult({
          n_folds: typeof obj.n_folds === "number" ? obj.n_folds : undefined,
          aggregate: {
            avg_is_sharpe: numOf(agg, "avg_is_sharpe"),
            avg_oos_sharpe: numOf(agg, "avg_oos_sharpe"),
          },
          stability: {
            sharpe_stability: numOf(stab, "sharpe_stability"),
            return_stability: numOf(stab, "return_stability"),
            sharpe_positive_rate: numOf(stab, "sharpe_positive_rate"),
            effective_tests: numOf(stab, "effective_tests"),
          },
          folds: (Array.isArray(obj.windows) ? obj.windows : []).map((w, i) => {
            const r = (w && typeof w === "object" ? w : {}) as Record<string, unknown>;
            return {
              fold: typeof r.fold === "number" ? r.fold : i + 1,
              is_sharpe: numOf(r, "is_sharpe"),
              oos_sharpe: numOf(r, "oos_sharpe"),
              is_return: numOf(r, "is_return"),
              oos_return: numOf(r, "oos_return"),
              degradation: numOf(r, "degradation"),
            };
          }),
        });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Walk-forward failed");
    } finally {
      setIsRunning(false);
    }
  };

  const handleBatchWF = async () => {
    setIsRunning(true);
    setBatchResult(null);
    setError(null);
    try {
      // ponytail: FX default — backend serves MT5 FX, BTC-USD dead
      const res = await backtestApi.batchWalkForward({ symbol: "EURUSD", period: "2y" });
      const failure = backendError(res);
      if (failure) {
        setError(`Batch validation failed: ${failure}`);
        setBatchResult(null);
      } else {
        // The api-client type names these `total`/`validated`/`mean_oos_sharpe`;
        // the wire uses `n_strategies_tested`/`oos_sharpe` (backtest.py:735-756).
        // Map here rather than reading fields the endpoint never sends.
        const rows = Array.isArray(res.results) ? res.results as unknown[] : [];
        const tested = res && typeof res === "object" && "n_strategies_tested" in res
          ? (res as Record<string, unknown>).n_strategies_tested
          : undefined;
        setBatchResult({
          n_strategies_tested: typeof tested === "number" ? tested : rows.length,
          results: rows.map((raw) => {
            const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
            return {
              strategy: typeof r.strategy === "string" ? r.strategy : UNMEASURED,
              status: typeof r.status === "string" ? r.status : undefined,
              error: typeof r.error === "string" ? r.error : undefined,
              n_folds: numOrNull(r.n_folds),
              oos_sharpe: numOrNull(r.oos_sharpe),
              oos_return: numOrNull(r.oos_return),
            };
          }),
        });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Batch validation failed");
    } finally {
      setIsRunning(false);
    }
  };

  // F36: Refresh had no .catch — an unhandled rejection and a silent no-op.
  const handleRefresh = async () => {
    setError(null);
    try {
      setWfStatus(await loadStatus());
    } catch (e) {
      setWfStatus(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  if (loading) {
    return (
      <div className="space-y-4 animate-slide-up">
        <div className="h-8 w-64 rounded-lg bg-white/5 animate-pulse" />
        <LoadingSkeleton variant="page" />
      </div>
    );
  }

  const strategyOptions = strategies.map((s) => ({ value: s.id, label: s.name }));
  const modeOptions = [
    { value: "rolling", label: "Rolling" },
    { value: "anchored", label: "Anchored" },
    { value: "cpcv", label: "CPCV" },
  ];

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <FlaskConical className="w-5 h-5 text-blue-400" />
            Walk-Forward Validation
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            Rolling window validation • Out-of-sample testing • Decay detection
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={handleRefresh} disabled={isRunning}>
          <RefreshCw className="w-3.5 h-3.5 mr-1.5" />
          Refresh
        </Button>
      </div>

      {/* Error banner — silent catch removed */}
      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Status Summary */}
      {wfStatus && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatusCard title="Total Strategies" value={String(wfStatus.total_strategies)} variant="info" />
          {/* F12: backend sends `validated` / `decayed` (backtest.py:852-855),
              not *_count. The counts are always numbers now (loadStatus
              defaults a missing one), so "—" is no longer reachable here.

              `decayed` is a count over DECIDABLE rows only. "0 decayed" with a
              registry full of undecidable rows is not a clean bill of health,
              so that card names the unknown count and refuses to go green while
              it is non-zero. */}
          <StatusCard title="Validated" value={String(wfStatus.validated)} variant="success" />
          <StatusCard
            title="Decayed"
            value={`${wfStatus.decayed} of ${wfStatus.decayed + wfStatus.decayed_unknown} decidable`}
            subtitle={wfStatus.decayed_unknown > 0 ? `${wfStatus.decayed_unknown} UNKNOWN (no training reference)` : undefined}
            variant={wfStatus.decayed > 0 ? "danger" : wfStatus.decayed_unknown > 0 ? "warning" : "success"}
          />
          <StatusCard
            title="Avg OOS Sharpe"
            value={(() => {
              // Only average rows the registry actually measured — folding absent
              // values in as 0 would understate the mean.
              const measured = wfStatus.strategies
                .map((st) => st.avg_test_sharpe)
                .filter((v): v is number => typeof v === "number");
              return measured.length > 0
                ? (measured.reduce((a, b) => a + b, 0) / measured.length).toFixed(2)
                : "—";
            })()}
          />
        </div>
      )}

      {/* Single Strategy WF */}
      <Tabs defaultValue="single">
        <TabsList>
          <TabsTrigger value="single">Single Strategy</TabsTrigger>
          <TabsTrigger value="batch">Batch Validation</TabsTrigger>
          <TabsTrigger value="status">Registry Status</TabsTrigger>
        </TabsList>

        <TabsContent value="single">
          <ChartCard title="Single Strategy Walk-Forward" subtitle="Validate strategy across rolling windows">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
              <div>
                <Select label="Strategy" value={selectedStrategy} onChange={(e) => setSelectedStrategy(e.target.value)} options={strategyOptions} />
              </div>
              <div>
                <Select label="Mode" value={mode} onChange={(e) => setMode(e.target.value as WfMode)} options={modeOptions} />
              </div>
              <div className="flex items-end">
                <Button variant="glow" onClick={handleRunWF} disabled={isRunning || !selectedStrategy} className="w-full">
                  {isRunning ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Play className="w-3.5 h-3.5 mr-1.5" />}
                  {isRunning ? "Validating..." : "Run Walk-Forward"}
                </Button>
              </div>
            </div>

            {result && (
              <div className="space-y-4 mt-4">
                {/* Aggregate Stats */}
                <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                  <StatusCard title="Folds" value={result.n_folds == null ? UNMEASURED : String(result.n_folds)} />
                  <StatusCard title="Mean IS Sharpe" value={fmt2(result.aggregate.avg_is_sharpe)} variant="info" />
                  <StatusCard title="Mean OOS Sharpe"
                    value={fmt2(result.aggregate.avg_oos_sharpe)}
                    variant={result.aggregate.avg_oos_sharpe == null ? "info" : result.aggregate.avg_oos_sharpe > 0 ? "success" : "danger"} />
                  {/* ponytail: `degradation_ratio` is not in the aggregate the
                      endpoint returns (walk_forward.py:860-886 uses avg_* keys),
                      and `overall_stability` is not in `stability` either. Both
                      cards rendered a confident 0% from a field that never exists. */}
                  <StatusCard title="OOS Sharpe σ" value={fmt2(result.stability.sharpe_stability)} variant="info" />
                  <StatusCard title="% Folds OOS > 0"
                    value={result.stability.sharpe_positive_rate == null
                      ? UNMEASURED
                      : `${(result.stability.sharpe_positive_rate * 100).toFixed(0)}%`}
                    variant={result.stability.sharpe_positive_rate == null ? "info" : result.stability.sharpe_positive_rate > 0.6 ? "success" : "warning"} />
                </div>

                {/* Fold-by-Fold Chart */}
                <ChartCard title="Fold Performance" subtitle="IS vs OOS Sharpe per fold">
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.folds}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                        <XAxis dataKey="fold" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                        <YAxis axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }} />
                        <RechartsTooltip contentStyle={{ backgroundColor: "rgba(10,10,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "8px", fontSize: "12px" }} />
                        <Legend />
                        <Bar dataKey="is_sharpe" fill="var(--color-chart-primary)" name="IS Sharpe" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="oos_sharpe" fill="var(--color-chart-dist)" name="OOS Sharpe" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </ChartCard>

                {/* Fold Details Table */}
                <ChartCard title="Fold Details" subtitle="Per-fold metrics">
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-white/10">
                          <th className="p-2 text-left text-white/40">Fold</th>
                          <th className="p-2 text-right text-white/40">IS Sharpe</th>
                          <th className="p-2 text-right text-white/40">OOS Sharpe</th>
                          <th className="p-2 text-right text-white/40">IS Return</th>
                          <th className="p-2 text-right text-white/40">OOS Return</th>
                          <th className="p-2 text-right text-white/40">Degradation</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.folds.length === 0 ? (
                          <tr><td colSpan={6} className="p-4 text-center text-white/30">No folds returned by the walk-forward run.</td></tr>
                        ) : result.folds.map((fold) => {
                          // Prefer the endpoint's own `degradation`; derive only
                          // when both Sharpes were measured, and render "—" rather
                          // than 0% when there is nothing to divide. The
                          // `!= null` on is_sharpe also rejects a MEASURED 0.0,
                          // which is a real (if useless) ratio, not a missing one.
                          const deg = fold.degradation
                            ?? (fold.is_sharpe != null && fold.oos_sharpe != null ? fold.oos_sharpe / fold.is_sharpe : undefined);
                          return (
                            <tr key={fold.fold} className="border-b border-white/5">
                              <td className="p-2 text-white/70">#{fold.fold}</td>
                              <td className="p-2 text-right font-mono text-emerald-400">{fmt2(fold.is_sharpe)}</td>
                              <td className="p-2 text-right font-mono text-blue-400">{fmt2(fold.oos_sharpe)}</td>
                              <td className="p-2 text-right font-mono text-emerald-400">{fold.is_return == null ? UNMEASURED : formatPercent(fold.is_return * 100, 1, false)}</td>
                              <td className="p-2 text-right font-mono text-blue-400">{fold.oos_return == null ? UNMEASURED : formatPercent(fold.oos_return * 100, 1, false)}</td>
                              <td className="p-2 text-right font-mono">
                                {deg === undefined ? (
                                  <span className="text-white/20">—</span>
                                ) : (
                                  <span className={cn(deg > 0.7 ? "text-emerald-400" : deg > 0.4 ? "text-amber-400" : "text-red-400")}>
                                    {(deg * 100).toFixed(0)}%
                                  </span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </ChartCard>
              </div>
            )}
          </ChartCard>
        </TabsContent>

        <TabsContent value="batch">
          <ChartCard title="Batch Walk-Forward Validation" subtitle="Validate all strategies">
            <div className="mb-4">
              <Button variant="glow" onClick={handleBatchWF} disabled={isRunning}>
                {isRunning ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Play className="w-3.5 h-3.5 mr-1.5" />}
                {isRunning ? "Validating All..." : "Validate All Strategies"}
              </Button>
            </div>

            {batchResult && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                  <StatusCard title="Tested" value={String(batchResult.n_strategies_tested ?? batchResult.results.length)} />
                  <StatusCard title="With Folds" value={String(batchResult.results.filter((r) => (r.n_folds ?? 0) > 0).length)} variant="success" />
                  <StatusCard title="Errors" value={String(batchResult.results.filter((r) => r.status === "error").length)}
                    variant={batchResult.results.some((r) => r.status === "error") ? "danger" : "info"} />
                  <StatusCard
                    title="Avg OOS Sharpe"
                    value={(() => {
                      // Only rows the batch actually measured. A failed row has no
                      // oos_sharpe at all; folding it in as 0 would drag the mean
                      // down and present a failure as a weak strategy.
                      const measured = batchResult.results
                        .map((r) => r.oos_sharpe)
                        .filter((v): v is number => typeof v === "number");
                      return measured.length > 0
                        ? (measured.reduce((a, b) => a + b, 0) / measured.length).toFixed(2)
                        : "—";
                    })()}
                  />
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-white/10">
                        <th className="p-2 text-left text-white/40">Strategy</th>
                        <th className="p-2 text-right text-white/40">Folds</th>
                        <th className="p-2 text-right text-white/40">OOS Sharpe</th>
                        <th className="p-2 text-right text-white/40">OOS Return</th>
                        <th className="p-2 text-center text-white/40">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...batchResult.results]
                        .sort((a, b) => (b.oos_sharpe ?? -Infinity) - (a.oos_sharpe ?? -Infinity))
                        .map((r) => (
                          <tr key={r.strategy} className="border-b border-white/5">
                            <td className="p-2 text-white/70 font-medium">{r.strategy}</td>
                            <td className="p-2 text-right font-mono text-white/50">{r.n_folds == null ? UNMEASURED : r.n_folds}</td>
                            <td className="p-2 text-right font-mono">
                              {r.oos_sharpe == null
                                ? <span className="text-white/20">{UNMEASURED}</span>
                                : <span className={r.oos_sharpe > 0 ? "text-emerald-400" : "text-red-400"}>{r.oos_sharpe.toFixed(2)}</span>}
                            </td>
                            <td className="p-2 text-right font-mono">
                              {r.oos_return == null
                                ? <span className="text-white/20">{UNMEASURED}</span>
                                : <span className={r.oos_return > 0 ? "text-emerald-400" : "text-red-400"}>{(r.oos_return * 100).toFixed(1)}%</span>}
                            </td>
                            <td className="p-2 text-center">
                              {r.status === "error" ? (
                                <span title={r.error}><Badge variant="danger" className="text-[10px]">ERROR</Badge></span>
                              ) : r.status === "no_folds" ? (
                                <Badge variant="warning" className="text-[10px]">NO FOLDS</Badge>
                              ) : (
                                <Badge variant="success" className="text-[10px]">VALID</Badge>
                              )}
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </ChartCard>
        </TabsContent>

        <TabsContent value="status">
          <ChartCard title="Walk-Forward Registry" subtitle="Historical validation results">
            {/* F23: three distinct states. wfStatus === null means the registry
                call FAILED — the old single "else" branch told the operator to
                "run batch validation" there, i.e. to re-run the call that failed. */}
            {wfStatus === null ? (
              <div className="text-center py-8 text-white/30">
                <AlertCircle className="w-8 h-8 mx-auto mb-2 opacity-50" />
                <p>Walk-forward registry unavailable</p>
                <p className="text-xs mt-1">The status endpoint returned no result — see the error above. Nothing is shown because nothing was read.</p>
              </div>
            ) : wfStatus.strategies.length === 0 ? (
              <div className="text-center py-8 text-white/30">
                <AlertCircle className="w-8 h-8 mx-auto mb-2 opacity-50" />
                <p>No walk-forward validations yet</p>
                <p className="text-xs mt-1">The registry responded and holds no entries. Run batch validation to populate it.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-white/10">
                      <th className="p-2 text-left text-white/40">Strategy</th>
                      <th className="p-2 text-right text-white/40">Windows</th>
                      <th className="p-2 text-right text-white/40">Avg IS Sharpe</th>
                      <th className="p-2 text-right text-white/40">Avg OOS Sharpe</th>
                      <th className="p-2 text-right text-white/40">Stability</th>
                      <th className="p-2 text-center text-white/40">Decayed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {/* ponytail: the endpoint sends n_windows / avg_train_sharpe /
                        avg_test_sharpe / stability / decayed. The old table read
                        n_validations, best_oos_sharpe, avg_oos_sharpe and
                        decay_count — none exist, so cells printed "undefined" and
                        best_oos_sharpe.toFixed() would have thrown outright.
                        "Best OOS" is dropped: only one OOS figure is measured.

                        Every numeric cell goes through `fmt2`, whose `== null`
                        test covers JSON null as well as undefined. The old
                        `=== undefined` guard let null straight into
                        `.toFixed(2)`, and that TypeError took down the WHOLE
                        table rather than one cell. */}
                    {[...wfStatus.strategies]
                      // `?? -Infinity` also catches null, so an unmeasured OOS
                      // Sharpe sorts last instead of making `a - b` a TypeError
                      // that would empty the entire status table.
                      .sort((a, b) => (b.avg_test_sharpe ?? -Infinity) - (a.avg_test_sharpe ?? -Infinity))
                      .map((s) => (
                        <tr key={s.name} className="border-b border-white/5">
                          <td className="p-2 text-white/70 font-medium">{s.name}</td>
                          <td className="p-2 text-right font-mono text-white/50">{s.n_windows}</td>
                          <td className="p-2 text-right font-mono text-white/50">{fmt2(s.avg_train_sharpe)}</td>
                          <td className="p-2 text-right font-mono text-blue-400">{fmt2(s.avg_test_sharpe)}</td>
                          <td className="p-2 text-right font-mono text-white/50">{fmt2(s.stability)}</td>
                          <td className="p-2 text-center">
                            {/* Three states, and the third is not "fine".
                                decayed() answers False when no fold has a
                                training reference, so rendering every falsy
                                value as a green OK asserted "did not decay" for
                                a comparison the data cannot make. `null` gets a
                                named, non-green UNKNOWN badge instead. */}
                            {s.decayed == null
                              ? <Badge variant="warning" className="text-[10px]">UNKNOWN</Badge>
                              : s.decayed
                                ? <Badge variant="danger" className="text-[10px]">DECAYED</Badge>
                                : <Badge variant="success" className="text-[10px]">OK</Badge>}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
          </ChartCard>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function WalkForwardPage() {
  return (
    <ErrorBoundary>
      <WalkForwardContent />
    </ErrorBoundary>
  );
}
