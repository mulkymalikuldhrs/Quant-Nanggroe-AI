"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { StatusCard } from "@/components/shared/status-card";
import { DataTable } from "@/components/shared/data-table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { apiRequest, backtestApi, strategiesApi, healthApi, agentsApi } from "@/lib/api-client";
import type {
  Strategy, WalkForwardStatus, StrategyPerformance, StrategyComparison,
  SystemHealthResponse, KillSwitchStatusResponse, StrategyToggleState,
  StrategySelectorResult, StrategyBacktestResults,
} from "@/lib/api-client";
import { cn, formatPercent, formatCurrency, pnlColor } from "@/lib/utils";
import {
  Zap, Play, Pause, RefreshCw, Search, GitCompare, AlertTriangle,
  Ban, ShieldAlert, ShieldCheck, CircleSlash,
} from "lucide-react";

// ── SOURCE OF TRUTH ─────────────────────────────────────────────────
//   GET /health                        -> app.py::health_check(), ROOT path
//     (NOT /api/health — that route does not exist and always 404s)
//     { trading_permitted, trading_permission_reason, kill_switch_active, ... }
//   GET /api/agents/kill-switch/status -> routes/agents.py, kill_switch.py:407
//     { is_active, current_level, ... }
//
// `s.enabled` below is a REGISTRY flag (api-client.ts:1120) and is never
// consulted by the trading_permission gate. Counting it as "Active" while
// `trading_permission.json` holds `strategies: {}` is exactly the false
// all-clear this page is being fixed for, so the gate is read from the only
// two endpoints that report it.
// ─────────────────────────────────────────────────────────────────────

type BacktestSummary = {
  return_pct?: number; sharpe?: number; max_dd_pct?: number;
  gate?: string; gateDerived?: boolean;
};
type WalkForwardSummary = {
  validated?: boolean; oos_sharpe?: number; decayed?: boolean; n_windows?: number;
};
const EMPTY_BACKTEST: BacktestSummary = {};
const EMPTY_WALK_FORWARD: WalkForwardSummary = {};

function StrategiesContent() {
  const [selectedStrategy, setSelectedStrategy] = useState<string | null>(null);
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterCategory, setFilterCategory] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [wfStatus, setWfStatus] = useState<WalkForwardStatus | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [weightDraft, setWeightDraft] = useState<Record<string, string>>({});
  const [savingWeightId, setSavingWeightId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [perfData, setPerfData] = useState<Record<string, StrategyPerformance>>({});
  const [loadingPerf, setLoadingPerf] = useState<Record<string, boolean>>({});
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<StrategyComparison | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  // CANONICAL 15.6: per-symbol CPCV specialists
  const [allocationMap, setAllocationMap] = useState<Record<string, string[]>>({});
  // Reconciliation: registry membership, persisted operator toggles, and the
  // generated backtest artifact are three different sources. Counting any one
  // of them as "active strategies" is the false all-clear this panel exists to
  // prevent.
  const [toggleStates, setToggleStates] = useState<Record<string, StrategyToggleState> | null>(null);
  const [toggleError, setToggleError] = useState<string | null>(null);
  const [backtestResults, setBacktestResults] = useState<StrategyBacktestResults | null>(null);
  const [backtestError, setBacktestError] = useState<string | null>(null);
  const [selectorRegime, setSelectorRegime] = useState("ranging");
  const [selector, setSelector] = useState<StrategySelectorResult | null>(null);
  const [selectorError, setSelectorError] = useState<string | null>(null);
  const [selectorLoading, setSelectorLoading] = useState(false);

  // Each gate keeps its OWN error. One combined flag would let a healthy
  // /health mask a failed kill-switch read — the same class of bug
  // monitor/page.tsx:107-112 was written to prevent.
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [killSwitch, setKillSwitch] = useState<KillSwitchStatusResponse | null>(null);
  const [killSwitchError, setKillSwitchError] = useState<string | null>(null);

  const loadGates = async () => {
    setHealthError(null);
    setKillSwitchError(null);
    await Promise.all([
      // A failure here must NOT read as "not permitted". It is reported as a
      // failure, and the verdict below stays UNKNOWN.
      healthApi
        .getSystemHealth()
        .then(setHealth)
        .catch(() => {
          setHealth(null);
          setHealthError("GET /health failed — trading permission is UNKNOWN, not permitted.");
        }),
      // The status endpoint, not agentsApi.getStatus(): only this one carries
      // `current_level` (agents.py:335), and it reports is_active as null when
      // the switch cannot be read. agentsApi.getStatus() returns a bare
      // boolean, which cannot express that third state at all.
      agentsApi
        .getKillSwitchStatus()
        .then(setKillSwitch)
        .catch(() => {
          setKillSwitch(null);
          setKillSwitchError("Kill-switch status unavailable — UNKNOWN, not 'not halted'.");
        }),
    ]);
  };

  useEffect(() => { loadGates(); }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [toggles, backtests] = await Promise.allSettled([
        strategiesApi.toggleStates(),
        strategiesApi.backtestResults(),
      ]);
      if (cancelled) return;
      if (toggles.status === "fulfilled") {
        setToggleStates(toggles.value);
        // The persisted config is the only place a weight can be READ back
        // from: GET /api/strategies does not send one. Seed both the measured
        // weight and an editable draft so the operator sees the stored value.
        const measured: Record<string, number> = {};
        const drafts: Record<string, string> = {};
        for (const [id, st] of Object.entries(toggles.value)) {
          const w = st.params?.weight;
          if (typeof w === "number" && Number.isFinite(w)) {
            measured[id] = w;
            drafts[id] = String(w);
          }
        }
        setWeights(measured);
        setWeightDraft(drafts);
      } else setToggleError("GET /api/strategies/toggles failed — operator toggle state is UNKNOWN.");
      if (backtests.status === "fulfilled") setBacktestResults(backtests.value);
      else setBacktestError("GET /api/strategies/backtest-results failed — artifact state is UNKNOWN.");
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setSelectorLoading(true);
    setSelectorError(null);
    strategiesApi
      .selectorStrategies(selectorRegime)
      .then((data) => { if (!cancelled) setSelector(data); })
      .catch(() => {
        if (!cancelled) {
          setSelector(null);
          setSelectorError(`GET /api/strategies/selector/strategies?regime=${selectorRegime} failed — selection is UNKNOWN.`);
        }
      })
      .finally(() => { if (!cancelled) setSelectorLoading(false); });
    return () => { cancelled = true; };
  }, [selectorRegime]);

  useEffect(() => {
    apiRequest<{ allocation_map: Record<string, string[]> }>("/api/export/allocation")
      .then((d) => setAllocationMap(d.allocation_map || {}))
      .catch(() => { /* allocation optional */ });
  }, []);

  const loadStrategies = async () => {
    setLoading(true);
    setError(null);
    try {
      const [strats, wf] = await Promise.allSettled([
        backtestApi.getStrategies(),
        backtestApi.walkForwardStatus(),
      ]);
      if (strats.status === "fulfilled") {
        setStrategies(strats.value);
        // No fake equal weights: leave unset until backend or user provides.
        // (Old code set every strategy to 50 and pushed it back — fabricated.)
        setWeights({});
      }
      if (wf.status === "fulfilled") setWfStatus(wf.value);
    } catch {
      // Was "Backend unavailable -- showing cached data". Nothing is cached
      // here: there is no persisted copy to fall back on, so the page would go
      // blank with no explanation at all. Say what actually happened.
      setError("Backend unavailable — no strategy list was retrieved. Nothing is shown because nothing was measured.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadStrategies(); }, []);

  const handleToggle = async (id: string) => {
    setTogglingId(id);
    setActionError(null);
    setActionNotice(null);
    const prior = strategies.find((s) => s.id === id)?.enabled;
    const next = !prior;
    try {
      await strategiesApi.toggle(id, next);
      setStrategies(prev => prev.map(s => s.id === id ? { ...s, enabled: next } : s));
      // Registry flag and persisted operator state disagreeing is the exact
      // condition this page reconciles; re-read instead of assuming the write
      // implies the persisted record.
      const fresh = await strategiesApi.toggleStates();
      setToggleStates(fresh);
      setActionNotice(`${id} registry flag → ${next ? "on" : "off"}.`);
    } catch (e) {
      setActionError(
        `/api/strategies/${id}/toggle failed — registry state is UNKNOWN. ${e instanceof Error ? e.message : String(e)}`,
      );
    }
    setTogglingId(null);
  };

  const saveWeight = async (id: string) => {
    const raw = weightDraft[id];
    const value = Number(raw);
    setActionError(null);
    setActionNotice(null);
    if (raw === undefined || raw.trim() === "" || !Number.isFinite(value) || value < 0 || value > 100) {
      setActionError("Weight must be a number from 0 to 100.");
      return;
    }
    setSavingWeightId(id);
    try {
      await strategiesApi.updateParams(id, { weight: value });
      setWeights(prev => ({ ...prev, [id]: value }));
      setToggleStates(prev => prev ? {
        ...prev,
        [id]: { enabled: prev[id]?.enabled ?? false, params: { ...(prev[id]?.params ?? {}), weight: value } },
      } : prev);
      setActionNotice(`${id} weight → ${value}%.`);
    } catch (e) {
      setActionError(
        `/api/strategies/${id}/params failed — weight is UNKNOWN. ${e instanceof Error ? e.message : String(e)}`,
      );
    }
    setSavingWeightId(null);
  };

  const loadPerf = async (id: string) => {
    if (perfData[id]) return;
    setLoadingPerf(prev => ({ ...prev, [id]: true }));
    try {
      const data = await strategiesApi.performance(id);
      setPerfData(prev => ({ ...prev, [id]: data }));
    } catch { /* ignore */ }
    setLoadingPerf(prev => ({ ...prev, [id]: false }));
  };

  // ponytail: single batch call, never per-row — 180 parallel reqs tripped 429.
  // Per-id loadPerf stays only as fallback for rows missing from batch.
  useEffect(() => {
    if (strategies.length === 0) return;
    let cancelled = false;
    (async () => {
      try {
        const all = await strategiesApi.performanceAll();
        if (cancelled) return;
        const next: Record<string, StrategyPerformance> = {};
        for (const [id, p] of Object.entries(all)) if (p) next[id] = p;
        setPerfData(next);
      } catch { /* batch unavailable; rows lazy-load individually */ }
    })();
    return () => { cancelled = true; };
  }, [strategies]);

  const runCompare = async () => {
    if (compareIds.length < 2) return;
    setCompareLoading(true);
    try {
      const data = await strategiesApi.compare(compareIds);
      setComparison(data);
    } catch { /* ignore */ }
    setCompareLoading(false);
  };

  // Evidence, not metadata. `run_wf_validation.py:203` stamps
  // status="active" and a "WF validated" description BEFORE the fold loop,
  // so 53 of 83 registry entries read "active" with oos_sharpes: [].
  // `n_windows` (backtest.py:785) is the backend's own count of OOS windows
  // and is 0 when there is nothing to show, so it is the only field here that
  // can distinguish measured from unmeasured. An absent entry is NOT evidence
  // and must not be treated as a pass.
  const hasOosEvidence = (id: string): boolean => {
    const row = wfStatus?.strategies?.find((w) => w.strategy === id);
    return typeof row?.n_windows === "number" && row.n_windows > 0;
  };
  const wfEvidenceCount = wfStatus?.strategies?.filter((w) =>
    typeof w.n_windows === "number" && w.n_windows > 0).length;
  // Null-safe up front: `wfStatus` is null until /walk-forward/status answers,
  // and "not yet read" must never render as a measured zero.
  const wfTotalCount = wfStatus?.strategies?.length;
  const wfNoEvidenceCount = wfEvidenceCount === undefined || wfTotalCount === undefined
    ? undefined
    : wfTotalCount - wfEvidenceCount;

  const filteredStrategies = strategies.filter((s) => {
    const matchesSearch = searchQuery === "" ||
      s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      s.description?.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = filterCategory === "all" || s.category === filterCategory;
    // "validated" here means the backend reported OOS windows for it
    // (n_windows > 0, backtest.py:801). It deliberately does NOT read
    // `status`, which the registry stamps "active" on all 83 entries
    // including the 53 whose evidence arrays are empty.
    const matchesStatus = filterStatus === "all" ||
      (filterStatus === "active" && s.enabled) ||
      (filterStatus === "inactive" && !s.enabled) ||
      (filterStatus === "keep" && s.backtest?.verdict === "KEEP") ||
      (filterStatus === "validated" && hasOosEvidence(s.id));
    return matchesSearch && matchesCategory && matchesStatus;
  });

  const categories = Array.from(new Set(strategies.map((s) => s.category).filter(Boolean))).sort();

  const toggleCompare = (id: string) => {
    setCompareIds(prev =>
      prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id].slice(0, 5),
    );
  };

  const strategyColumns = [
    {
      key: "compare",
      header: "",
      render: (row: Record<string, unknown>) => (
        <input type="checkbox" checked={compareIds.includes(row.id as string)}
          onChange={() => toggleCompare(row.id as string)}
          className="w-3.5 h-3.5 rounded border-white/20 bg-transparent accent-emerald-500 cursor-pointer" />
      ),
      width: "30px",
    },
    {
      key: "name", header: "Strategy",
      render: (row: Record<string, unknown>) => (
        <div>
          <p className="font-medium text-white text-sm">{row.name as string}</p>
          <p className="text-[10px] text-white/30">{row.category as string}</p>
        </div>
      ),
    },
    {
      key: "enabled",
      header: "Registry",
      render: (row: Record<string, unknown>) => (
        <Switch
          checked={row.enabled as boolean}
          onCheckedChange={() => handleToggle(row.id as string)}
          disabled={togglingId === row.id}
          className="scale-75"
        />
      ),
      width: "60px",
    },
    {
      key: "weight",
      header: "Weight",
      render: (row: Record<string, unknown>) => {
        const id = row.id as string;
        const saved = weights[id];
        return (
          <div className="flex items-center gap-1 w-40">
            <input
              type="number"
              min={0}
              max={100}
              value={weightDraft[id] ?? ""}
              onChange={e => setWeightDraft(prev => ({ ...prev, [id]: e.target.value }))}
              placeholder="—"
              aria-label={`Weight for ${id}`}
              className="w-14 px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-[11px] font-mono text-white focus:outline-none focus:border-emerald-500/50"
            />
            <span className="text-[10px] text-white/30">%</span>
            <Button
              variant="ghost"
              size="sm"
              className="h-6 px-1.5 text-[10px]"
              onClick={() => saveWeight(id)}
              disabled={savingWeightId === id}
            >
              {savingWeightId === id ? "…" : "Save"}
            </Button>
            <span className="font-mono text-[10px] text-white/40" title="persisted weight">
              {saved == null ? "—" : saved}
            </span>
          </div>
        );
      },
      width: "170px",
    },
    {
      key: "live",
      header: "30d Perf",
      render: (row: Record<string, unknown>) => {
        const id = row.id as string;
        const perf = perfData[id];
        if (!perf && loadingPerf[id]) return <span className="text-[10px] text-white/20">loading...</span>;
        if (!perf) {
          return <span className="text-[10px] text-white/20">—</span>;
        }
        return (
          <div className="text-[10px] font-mono space-y-0.5">
            <span className={cn("block", pnlColor(perf.sharpe))}>S:{perf.sharpe.toFixed(2)}</span>
            <span className={cn("block", pnlColor(perf.winRate - 50))}>W:{perf.winRate.toFixed(1)}%</span>
            <span className={cn("block", pnlColor(perf.totalPnl))}>{formatCurrency(perf.totalPnl)}</span>
          </div>
        );
      },
      width: "100px",
    },
    {
      key: "performance",
      header: "Return %",
      render: (row: Record<string, unknown>) => {

const bt = (row.backtest as BacktestSummary) || EMPTY_BACKTEST;
        const ret = bt.return_pct;
        if (typeof ret !== "number") return <span className="font-mono text-white/20">—</span>;
        return <span className={cn("font-mono font-medium", pnlColor(ret))}>{ret.toFixed(2)}%</span>;
      },
    },
    {
      key: "sharpe", header: "Sharpe",
      render: (row: Record<string, unknown>) => {
        const bt = (row.backtest as BacktestSummary) || EMPTY_BACKTEST;
        const sharpe = bt.sharpe;
        if (typeof sharpe !== "number") return <span className="font-mono text-white/20">—</span>;
        return <span className="font-mono text-blue-400">{sharpe.toFixed(2)}</span>;
      },
    },
    {
      key: "dd", header: "Max DD %",
      render: (row: Record<string, unknown>) => {
        const bt = (row.backtest as BacktestSummary) || EMPTY_BACKTEST;
        const dd = bt.max_dd_pct;
        if (typeof dd !== "number") return <span className="font-mono text-white/20">—</span>;
        return <span className="font-mono text-orange-400">{dd.toFixed(2)}%</span>;
      },
    },
    {
      key: "wf", header: "Walk-Fwd",
      render: (row: Record<string, unknown>) => {
        const id = row.id as string;
        // The registry's `validated` flag and its "WF validated" description
        // are stamped BEFORE the fold loop runs (run_wf_validation.py:203), so
        // neither is evidence. OOS windows are. A row with none says so,
        // instead of rendering "—" which read the same as a strategy the
        // backend simply has not measured yet.
        //
        // Read from /walk-forward/status rather than the per-strategy
        // `walk_forward` blob: that blob is not populated for every row, so a
        // row present in the registry but absent from the status feed has
        // genuinely never been measured.
        const wf = wfStatus?.strategies?.find((w) => w.strategy === id);
        const nWindows = typeof wf?.n_windows === "number" ? wf.n_windows : 0;
        if (nWindows === 0) {
          return (
            <span className="text-amber-400/70 text-[10px]"
              title="No out-of-sample windows. The registry lists this strategy as active, but nothing has been validated.">
              NO EVIDENCE
            </span>
          );
        }
        const sharp = typeof wf?.avg_test_sharpe === "number" ? wf.avg_test_sharpe : undefined;
        // Tri-state, matching walkforward/page.tsx:685. `wf?.decayed === true`
        // made an undecidable decay read as "did not decay", so a strategy
        // nobody could adjudicate rendered emerald S=1.25 (3w) with no unknown
        // marker at all — a green Sharpe implying clean evidence.
        const decayed: boolean | null =
          typeof wf?.decayed === "boolean" ? wf.decayed : null;
        if (sharp === undefined) return <span className="text-white/20 text-[10px]">{`${nWindows}w`}</span>;
        return (
          <span className={cn("font-mono text-[10px]",
            decayed === true ? "text-red-400"
            : decayed === null ? "text-amber-400/80"
            : sharp >= 0 ? "text-emerald-400" : "text-red-400")}>
            {decayed === true ? "DECAY" : decayed === null ? "S=?" : `S=${sharp.toFixed(2)}`}
            {` (${nWindows}w)`}
          </span>
        );
      },
    },
    {
      key: "gate", header: "Audit",
      render: (row: Record<string, unknown>) => {
        const bt = (row.backtest as BacktestSummary) || EMPTY_BACKTEST;
        const gate = bt.gate ?? "HOLD";
        const color = gate === "PASS" ? "success" : gate === "REJECT" ? "danger" : "warning";
        const derived = bt.gateDerived === true;
        return <span title={derived ? "derived client-side from walk-forward (not backend)" : "backend"}><Badge variant={color} className="text-[10px]">{(gate as string).toUpperCase()}{derived ? "~" : ""}</Badge></span>;
      },
    },
    {
      key: "actions", header: "",
      render: (row: Record<string, unknown>) => (
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" className="h-7 px-2" onClick={() => handleToggle(row.id as string)} disabled={togglingId === row.id}>
            {(row.enabled as boolean) ? <Pause className="w-3 h-3 text-amber-400" /> : <Play className="w-3 h-3 text-emerald-400" />}
          </Button>
        </div>
      ),
      width: "70px",
    },
  ];

  // ponytail: the endpoint names this count `validated` (backtest.py:801), but
  // that total cannot tell a caller HOW MANY entries were left unevidenced.
  // `wfEvidenceCount` below derives both figures from the per-entry rows, so
  // the page can name the gap instead of showing only the successes.

  // ── The trading gate, read from the endpoints that actually report it ──
  // Fail-closed on absence (same rule as components/control/HealthPanel.tsx
  // and monitor/page.tsx:139-141): a payload that cannot prove permission
  // must never read as permission.
  const permissionKnown =
    healthError === null && health !== null && typeof health.trading_permitted === "boolean";
  const permitted = permissionKnown && health.trading_permitted === true;
  const permissionReason = permissionKnown && typeof health.trading_permission_reason === "string"
    ? health.trading_permission_reason
    : "—";

  // Three states, never two: the backend answers is_active: null when the
  // switch cannot be read (agents.py:353), and that is UNKNOWN, not "clear".
  type Tri = true | false | "unknown";
  const ksVerdict: Tri = killSwitchError !== null
    ? "unknown"
    : killSwitch === null || typeof killSwitch.is_active !== "boolean"
      ? "unknown"
      : killSwitch.is_active;
  // Level_1 and level_3 are different events. Rendering only the boolean is
  // what made them indistinguishable.
  const ksLevel = ksVerdict === true && typeof killSwitch?.current_level === "string" && killSwitch.current_level.trim() !== ""
    ? killSwitch.current_level
    : null;
  const registryEnabled = strategies.filter((s) => s.enabled).length;

  // "Walk-forward validated" was a bare string literal in the header: it
  // asserted a validation status no endpoint had measured. The third state is
  // kept distinct on purpose — NOT MEASURED is not "0 validated", and neither
  // is "validated".
  //
  // The count is derived from the per-entry `n_windows`, NOT from the registry
  // `status`, which run_wf_validation.py:203 stamps "active" unconditionally.
  // Entries with no OOS windows are named as such rather than folded into a
  // reassuring total.
  const wfPhrase = (() => {
    if (wfStatus === null) return "Walk-forward NOT MEASURED";
    if (!Array.isArray(wfStatus.strategies)) return "Walk-forward status UNREPORTED";
    if (wfEvidenceCount === undefined) return "Walk-forward evidence UNREPORTED";
    const total = wfStatus.strategies.length;
    const unevidenced = total - wfEvidenceCount;
    if (unevidenced === 0) return `${wfEvidenceCount} walk-forward validated`;
    return `${wfEvidenceCount} walk-forward validated • ${unevidenced} NOT VALIDATED (no OOS evidence)`;
  })();

  return (
    <div className="space-y-4 animate-slide-up">
      {/* `error` was assigned when a load failed and never rendered anywhere,
          so a dead backend left the page silently empty with no explanation. */}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={loadStrategies}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Zap className="w-5 h-5 text-amber-400" />
            Strategy Management
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            {strategies.length} registered strategies • {wfPhrase}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={loadStrategies} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />Refresh
          </Button>
        </div>
      </div>

      {(actionError || actionNotice) && (
        <div
          role={actionError ? "alert" : "status"}
          className={
            actionError
              ? "rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-200"
              : "rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-xs text-emerald-200"
          }
        >
          {actionError ?? actionNotice}
        </div>
      )}

      {/* ── Reconciliation: three sources, never one total ─────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        <ChartCard
          title="Strategy state reconciliation"
          subtitle="registry ≠ operator toggle ≠ measured artifact"
        >
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-white/45">Registered (API)</span>
              <span className="font-mono text-white/80">{strategies.length}</span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-white/45">Persisted toggle records</span>
              <span className="font-mono text-white/80">
                {toggleStates === null ? (toggleError ? "UNKNOWN" : "…") : Object.keys(toggleStates).length}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-white/45">Registry-enabled (default included)</span>
              <span className="font-mono text-white/80">
                {toggleStates === null ? "…" : `${registryEnabled} (${strategies.filter((s) => s.enabled && !(s.id in toggleStates)).length} by default)`}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-white/45">Backtest artifact rows</span>
              <span className="font-mono text-white/80">
                {backtestResults === null ? (backtestError ? "UNKNOWN" : "…") : backtestResults.strategies.length}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-white/45">Lifecycle stages</span>
              <span className="font-mono text-amber-400/80">not exposed</span>
            </div>
            {(toggleError || backtestError) && (
              <p className="pt-1 text-[10px] text-red-300">{toggleError ?? backtestError}</p>
            )}
            <p className="pt-1 text-[10px] text-white/25 leading-relaxed">
              Enabled here is a registry/default flag, not admission. Lifecycle ACTIVE, validation,
              admission, paper, and live remain separate gates and are not inferred from this count.
            </p>
          </div>
        </ChartCard>

        <ChartCard title="Regime selector" subtitle="GET /api/strategies/selector/strategies">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-[10px] text-white/35">Regime</span>
            <select
              value={selectorRegime}
              onChange={(e) => setSelectorRegime(e.target.value)}
              className="h-7 rounded-md border border-white/10 bg-black/30 px-2 text-xs text-white/80"
            >
              {["trending", "ranging", "volatile", "quiet", "unknown"].map((regime) => (
                <option key={regime} value={regime}>{regime}</option>
              ))}
            </select>
            <span className="text-[10px] text-white/30 ml-auto">
              {selectorLoading ? "loading…" : selector ? `${selector.compatible_count ?? 0}/${selector.strategies_considered ?? 0} compatible` : "—"}
            </span>
          </div>
          {selectorError ? (
            <p className="text-[11px] text-red-300">{selectorError}</p>
          ) : selector === null ? (
            <p className="text-[11px] text-white/25">Selection not loaded.</p>
          ) : selector.selected.length === 0 ? (
            <p className="text-[11px] text-amber-300/80">{selector.note ?? "No strategy cleared the compatibility floor for this regime."}</p>
          ) : (
            <ol className="space-y-1.5">
              {selector.selected.map((row, index) => (
                <li key={row.name} className="flex items-center justify-between gap-3 text-xs">
                  <span className="text-white/60">
                    <span className="font-mono text-white/30 mr-1.5">{index + 1}.</span>
                    {row.name}
                  </span>
                  <span className="font-mono text-emerald-400">{row.score.toFixed(2)}</span>
                </li>
              ))}
            </ol>
          )}
          {selector?.note && selector.selected.length > 0 && (
            <p className="mt-2 text-[10px] text-amber-300/70">{selector.note}</p>
          )}
        </ChartCard>

        <ChartCard title="Backtest artifact" subtitle="GET /api/strategies/backtest-results">
          {backtestError ? (
            <p className="text-[11px] text-red-300">{backtestError}</p>
          ) : backtestResults === null ? (
            <p className="text-[11px] text-white/25">Artifact state not loaded.</p>
          ) : (
            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-white/45">Availability</span>
                <Badge variant={backtestResults.available ? "success" : "warning"} size="sm">
                  {backtestResults.available ? "PRESENT" : "NOT WRITTEN"}
                </Badge>
              </div>
              {backtestResults.available ? (
                <div className="flex items-center justify-between">
                  <span className="text-white/45">Rows</span>
                  <span className="font-mono text-white/80">{backtestResults.strategies.length}</span>
                </div>
              ) : (
                <p className="text-[10px] text-white/35 leading-relaxed">
                  {backtestResults.note ?? "No backtest campaign has produced the artifact on this checkout."}
                </p>
              )}
              {backtestResults.path && (
                <p className="break-all font-mono text-[9px] text-white/25">{backtestResults.path}</p>
              )}
            </div>
          )}
        </ChartCard>
      </div>

      {/* ── GATE — /strategies never consulted either fact ──────────── */}
      {/* This page listed strategies and toggled them while saying nothing
          about whether any order could be placed. `s.enabled` is a REGISTRY
          flag (api-client.ts:1120) that the trading_permission gate never
          reads, so a green "Active" card sat above a gate that refuses every
          order. Both facts are now read from the endpoints that report them. */}
   <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div
          data-testid="permission-gate"
       className={cn(
            "flex items-center gap-3 rounded-lg border px-4 py-3",
    permitted
 ? "border-emerald-500/30 bg-emerald-500/10"
       : !permissionKnown
   ? "border-amber-500/30 bg-amber-500/10"
            : "border-red-500/40 bg-red-500/15",
   )}
  >
     {permitted ? (
            <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0" />
     ) : !permissionKnown ? (
        <CircleSlash className="w-5 h-5 text-amber-400 shrink-0" />
  ) : (
          <Ban className="w-5 h-5 text-red-400 shrink-0" />
        )}
            <div className="min-w-0">
    <p
            className={cn(
   "font-mono text-sm font-bold",
       permitted
      ? "text-emerald-400"
             : !permissionKnown
         ? "text-amber-400"
            : "text-red-400",
            )}
         >
         {!permissionKnown
  ? "PERMISSION UNKNOWN"
 : permitted
   ? "TRADING PERMITTED"
       : "TRADING NOT PERMITTED"}
     </p>
           <p className="text-[11px] text-white/40 font-mono">
    reason: {permissionReason}
         </p>
 </div>
     <Badge
            className="ml-auto shrink-0"
            live
            pulse={!permitted}
            variant={permitted ? "success" : !permissionKnown ? "warning" : "danger"}
          >
          {permitted ? "OPEN" : !permissionKnown ? "UNKNOWN" : "SHUT"}
  </Badge>
        </div>

        <div
 data-testid="kill-switch"
        className={cn(
            "flex items-center gap-3 rounded-lg border px-4 py-3",
         ksVerdict === true
              ? "border-red-500/40 bg-red-500/15"
      : ksVerdict === false
           ? "border-white/[0.08] bg-white/[0.02]"
         : "border-amber-500/30 bg-amber-500/10",
    )}
        >
      {ksVerdict === true ? (
      <Ban className="w-5 h-5 text-red-400 shrink-0" />
       ) : (
         <ShieldCheck className={cn("w-5 h-5 shrink-0", ksVerdict === false ? "text-emerald-400" : "text-amber-400")} />
    )}
  <div className="min-w-0">
      <p
  className={cn(
  "font-mono text-sm font-bold",
 ksVerdict === true
   ? "text-red-400"
          : ksVerdict === false
   ? "text-emerald-400"
      : "text-amber-400",
       )}
       >
      KILL SWITCH{" "}
              {ksVerdict === true ? "ACTIVE" : ksVerdict === false ? "NOT ACTIVE" : "UNKNOWN"}
   {ksLevel && <span className="ml-1.5 text-white/50">· {ksLevel}</span>}
 </p>
   <p className="text-[11px] text-white/40 font-mono">
     {ksLevel
    ? `level ${ksLevel.replace(/^level_/, "")} — the escalation depth, from kill-switch/status`
      : `level: ${ksVerdict === true ? "not reported by the backend" : "—"}`}
            </p>
     </div>
          <Badge
            className="ml-auto shrink-0"
            live
  pulse={ksVerdict === true}
       variant={ksVerdict === true ? "danger" : ksVerdict === false ? "success" : "warning"}
          >
            {ksVerdict === true ? "HALT" : ksVerdict === false ? "OFF" : "UNKNOWN"}
       </Badge>
        </div>
      </div>

      {healthError && (
        <p className="text-xs text-amber-400/90">{healthError}</p>
      )}
      {killSwitchError && (
        <p className="text-xs text-amber-400/90">{killSwitchError}</p>
      )}
      {permissionKnown && !permitted && (
        <p className="text-xs text-red-300/90">
          The gate is closed. No strategy on this page can open a position — the
          toggles below change registry state only, not the permission to trade.
        </p>
      )}

      {/* Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-3">
        {/* REGISTRY count, not admission. "Total" read as "usable" beside a
            green Active card while `trading_permission.json` held
            `strategies: {}`. No endpoint reports which strategies are admitted
            (searched: /health, kill-switch, /export/allocation, risk-config),
            so the admission card renders the gate's own verdict — measured
            where available, and NOT REPORTED when the gate cannot be read,
            matching the settings page convention. It is never a number
            derived from `s.enabled`. */}
        <StatusCard title="Registered" value={String(strategies.length)} variant="info" />
        <StatusCard
          title="Admitted To Trade"
          value={permissionKnown ? (permitted ? "YES" : "NO") : "NOT REPORTED"}
          variant={!permissionKnown ? "warning" : permitted ? "success" : "danger"}
          subtitle={permissionKnown
            ? (permitted
              ? "gate open — backend verified"
              : "gate closed — backend verified")
            : "no endpoint reports admission"}
        />
        <StatusCard title="Registry-Enabled" value={String(registryEnabled)}
          variant={registryEnabled > 0 ? "info" : "warning"}
          subtitle="registry flag only — not trading admission" />
        <StatusCard title="KEEP" value={String(strategies.filter((s) => { const bt = s.backtest; return bt && bt.verdict === "KEEP"; }).length)} variant="success" />
        {/* F12-class fix: the backend sends `validated` (backtest.py:801), not
            `validated_count`. The old `|| 0` printed a confident "0 validated"
            for a registry the page had never successfully read. `undefined`
            (registry not loaded) and a measured 0 now render differently. */}
        <StatusCard title="WF Validated"
          value={wfEvidenceCount === undefined ? "—" : String(wfEvidenceCount)}
          variant={wfEvidenceCount ? "info" : "warning"}
          subtitle="entries with OOS windows (n_windows > 0)" />
        <StatusCard title="WF No Evidence"
          value={wfNoEvidenceCount === undefined ? "—" : String(wfNoEvidenceCount)}
          variant={wfNoEvidenceCount === undefined ? "warning"
            : wfNoEvidenceCount > 0 ? "danger" : "info"}
          subtitle="registry says active, no OOS windows" />
        <StatusCard title="Avg Sharpe" value={(() => { const vals = strategies.map((st) => st.backtest?.btc_sharpe).filter((v): v is number => typeof v === "number"); if (!vals.length) return "—"; return (vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(2); })()} />
      </div>

      {/* CANONICAL 15.6: per-symbol CPCV specialists */}
      {Object.keys(allocationMap).length > 0 && (
        <ChartCard title="Per-Symbol Specialists"
          subtitle="CPCV-proven allocation — only these strategies trade each asset class (combo-profit-share ≥ 50%)">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {[
              { key: "BTC-USD", label: "Crypto (BTC/ETH/SOL)", icon: "₿" },
              { key: "EURUSD=X", label: "Forex Majors", icon: "$" },
              { key: "GC=F", label: "Gold / Metals", icon: "Au" },
            ].map(({ key, label, icon }) => (
              <div key={key} className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.06]">
                <div className="flex items-center gap-2 mb-2">
                  <span className="w-6 h-6 rounded-full bg-amber-500/15 text-amber-400 flex items-center justify-center text-[10px] font-bold">{icon}</span>
                  <span className="text-xs font-medium text-white/70">{label}</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(allocationMap[key] || []).map((s) => (
                    <Badge key={s} variant="info" className="text-[10px] font-mono">{s}</Badge>
                  ))}
                  {!(allocationMap[key] || []).length && (
                    <span className="text-[10px] text-white/25">No proven specialists</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </ChartCard>
      )}

      {/* Search & Filter */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="flex-1 relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-white/30" />
          <Input value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} placeholder="Search strategies..." className="pl-9" />
        </div>
        <div className="flex gap-2">
          <select value={filterCategory} onChange={(e) => setFilterCategory(e.target.value)}
            className="px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/70 outline-none">
            <option value="all">All Categories</option>
            {categories.map((cat) => (<option key={cat} value={cat}>{cat}</option>))}
          </select>
          <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}
            className="px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white/70 outline-none">
            <option value="all">All Status</option>
            <option value="active">Registry On</option>
            <option value="inactive">Registry Off</option>
            <option value="keep">KEEP</option>
            <option value="validated">WF Validated</option>
          </select>
        </div>
      </div>

      <Tabs defaultValue="list">
        <TabsList>
          <TabsTrigger value="list">Strategy List</TabsTrigger>
          <TabsTrigger value="compare"><GitCompare className="w-3.5 h-3.5 mr-1.5" />Compare ({compareIds.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="list">
          <ChartCard title="Strategies" subtitle={`${filteredStrategies.length} of ${strategies.length} registered strategies`} className="mt-3">
            <DataTable columns={strategyColumns} data={filteredStrategies as unknown as Record<string, unknown>[]}
              onRowClick={(row) => setSelectedStrategy(row.id as string)} />
          </ChartCard>

          {selectedStrategy && (
            <ChartCard title="Strategy Detail" subtitle={strategies.find((s) => s.id === selectedStrategy)?.name} className="mt-3">
              {(() => {
                const strat = strategies.find((s) => s.id === selectedStrategy);
                if (!strat) return null;
                return (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <div className="space-y-3">
                      <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                        <p className="text-xs text-white/40 mb-2">Configuration</p>
                        <div className="space-y-1.5">
                          <div className="flex justify-between">
                            <span className="text-xs text-white/30">Type</span>
                            <span className="text-xs text-white/70">{strat.category || "N/A"}</span>
                          </div>
                          <div className="flex justify-between items-center">
                            <span className="text-xs text-white/30">Registry On</span>
                            <Switch checked={strat.enabled} onCheckedChange={() => handleToggle(strat.id)} />
                          </div>
                          <div className="flex justify-between items-center">
                            <span className="text-xs text-white/30">Weight</span>
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                min={0}
                                max={100}
                                value={weightDraft[strat.id] ?? ""}
                                onChange={e => setWeightDraft(prev => ({ ...prev, [strat.id]: e.target.value }))}
                                placeholder="—"
                                aria-label={`Weight for ${strat.id}`}
                                className="w-16 px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-xs font-mono text-white focus:outline-none focus:border-emerald-500/50"
                              />
                              <span className="text-xs text-white/30">%</span>
                              <Button variant="ghost" size="sm" className="h-6 px-2 text-[10px]" onClick={() => saveWeight(strat.id)} disabled={savingWeightId === strat.id}>
                                {savingWeightId === strat.id ? "…" : "Save"}
                              </Button>
                              <span className="font-mono text-xs text-white/50 w-8 text-right" title="persisted weight">
                                {weights[strat.id] == null ? "—" : weights[strat.id]}
                              </span>
                            </div>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-xs text-white/30">Verdict</span>
                            {/* UNKNOWN is not a warning verdict — it is the
                                absence of one. `variant="warning"` alone
                                would read the same whether the backend said
                                REJECT or could not decide, so an undecidable
                                decay must carry its own non-green, non-red
                                treatment. `default` is neutral grey and
                                matches the vocabulary walkforward:685 uses. */}
                            <span title={strat.backtest?.verdictDerived ? "derived client-side from walk-forward (not backend)" : "backend"}><Badge variant={strat.backtest?.verdict === "KEEP" ? "success" : strat.backtest?.verdict === "REJECT" ? "danger" : strat.backtest?.verdict === "UNKNOWN" ? "default" : "warning"} className="text-[10px]">
                              {strat.backtest?.verdict || "UNTESTED"}{strat.backtest?.verdictDerived ? "~" : ""}
                            </Badge></span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-xs text-white/30">Total Return</span>
                            {/* Same defect one line below: an absent return
                                rendered "—" in green. `?? 0` made the
                                unmeasured case compare 0 >= 0, i.e. a
                                profitable backtest nobody ran. */}
                            <span className={cn("text-xs font-mono", typeof strat.backtest?.btc_return === "number" ? (strat.backtest.btc_return >= 0 ? "text-emerald-400" : "text-red-400") : "text-white/20")}>
                              {typeof strat.backtest?.btc_return === "number" ? formatPercent(strat.backtest.btc_return) : <span className="text-white/20">—</span>}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-xs text-white/30">Sharpe Ratio</span>
                            <span className="text-xs font-mono text-blue-400">{typeof strat.backtest?.btc_sharpe === "number" ? strat.backtest.btc_sharpe.toFixed(2) : <span className="text-white/20">—</span>}</span>
                          </div>
                          {(() => {
                            const perf = perfData[strat.id];
                            if (!perf) return null;
                            return (
                              <>
                                <div className="flex justify-between">
                                  <span className="text-xs text-white/30">30d Win Rate</span>
                                  <span className={cn("text-xs font-mono", pnlColor(perf.winRate - 50))}>{perf.winRate.toFixed(1)}%</span>
                                </div>
                                <div className="flex justify-between">
                                  <span className="text-xs text-white/30">30d P&L</span>
                                  <span className={cn("text-xs font-mono", pnlColor(perf.totalPnl))}>{formatCurrency(perf.totalPnl)}</span>
                                </div>
                              </>
                            );
                          })()}
                        </div>
                      </div>
                      {/* ponytail: Backtest/Edit removed — no handlers, dead buttons */}
                    </div>
                    <div className="space-y-3">
                      <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                        <p className="text-xs text-white/40 mb-2">Performance History</p>
                        <div className="h-32 flex items-center justify-center">
                          <p className="text-[10px] text-white/20">
                            Monthly history — requires backtest run (fail-closed, no synthetic data)
                          </p>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })()}
            </ChartCard>
          )}
        </TabsContent>

        {/* Strategy Comparison Tab */}
        <TabsContent value="compare">
          <ChartCard title="Strategy Comparison" subtitle={`${compareIds.length} strategies selected`} action={
            <Button variant="glow" size="sm" className="h-7 text-[10px]" onClick={runCompare}
              disabled={compareIds.length < 2 || compareLoading}>
              {compareLoading ? <RefreshCw className="w-3 h-3 mr-1 animate-spin" /> : <GitCompare className="w-3 h-3 mr-1" />}
              Compare
            </Button>
          } className="mt-3">
            {compareIds.length < 2 ? (
              <p className="text-xs text-white/30 py-4 text-center">Select at least 2 strategies using the checkboxes in the list view</p>
            ) : comparison ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-white/[0.06]">
                      <th className="text-left text-white/30 font-medium pb-2 pr-4">Metric</th>
                      {comparison.strategies.map(s => (
                        <th key={s.id} className="text-right text-white/50 font-medium pb-2 px-2">{s.name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(comparison.metrics).map(([metric, values]) => (
                      <tr key={metric} className="border-b border-white/[0.03]">
                        <td className="py-2 pr-4 text-white/40 capitalize">{metric.replace(/_/g, " ")}</td>
                        {comparison.strategies.map(s => {
                          const raw = values[s.id];
                          if (typeof raw !== "number") {
                            return <td key={s.id} className="py-2 px-2 text-right font-mono text-white/20">—</td>;
                          }
                          const val = raw;
                          const isPnl = metric === "totalPnl" || metric === "return_pct";
                          return (
                            <td key={s.id} className={cn("py-2 px-2 text-right font-mono", isPnl && pnlColor(val))}>
                              {isPnl ? metric === "totalPnl" ? formatCurrency(val) : `${val.toFixed(2)}%` : val.toFixed(3)}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-white/30 py-4 text-center">Click Compare to see side-by-side metrics</p>
            )}
          </ChartCard>
        </TabsContent>

        {/* ponytail: schema/loader/adapter tabs removed — hardcoded JSON, no backend */}
      </Tabs>
    </div>
  );
}

export default function StrategiesPage() {
  return (
    <ErrorBoundary>
      <StrategiesContent />
    </ErrorBoundary>
  );
}
