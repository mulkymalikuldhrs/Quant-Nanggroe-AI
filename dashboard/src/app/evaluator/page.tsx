"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { StatusCard } from "@/components/shared/status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { evaluatorApi } from "@/lib/api-client";
import type {
  StrategyRegistryEntry, EvaluatorEvolutionStatus, PipelineStatus,
} from "@/lib/api-client";
import { cn, formatPercent } from "@/lib/utils";
import {
  Sigma, Activity, CheckCircle2, XCircle, AlertTriangle,
  RefreshCw, TrendingUp, TrendingDown, Clock, Zap, FlaskConical,
  BarChart3, GitBranch, Shield,
} from "lucide-react";

function StrategyRow({ s }: { s: StrategyRegistryEntry }) {
  return (
    <div className="flex items-center gap-4 px-4 py-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-white/10 transition-colors">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-white truncate">{s.name}</span>
          {/* No backend field drives this. `/api/strategy/registry` sends
              {id,name,description} only, and api-client.ts:1020 coerces a missing
              `enabled` to true — a badge that always read "Active". The backend
              would have to send a boolean `enabled` per strategy for this to be
              a measurement. */}
          <Badge variant="default">Enabled state not reported</Badge>
        </div>
        <p className="text-xs text-white/30 mt-0.5 truncate">{s.description}</p>
      </div>
      {/* category / asset_classes / timeframes are never sent by
          /api/strategy/registry either; they were rendered from the mapper's "" and
          [] placeholders. Omit them rather than print placeholders as data. */}
      <div className="flex items-center gap-3 text-xs text-white/30">
        <span className="font-mono">{s.id}</span>
      </div>
    </div>
  );
}

function PipelineStageRow({ stage }: { stage: PipelineStatus["stages"][0] }) {
  const isActive = stage.status === "active";
  const isError = stage.status === "error";

  return (
    <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-white/[0.02]">
      <div className={cn(
        "w-2 h-2 rounded-full",
        isActive ? "bg-emerald-500" : isError ? "bg-red-500" : "bg-white/20",
      )} />
      <span className="text-sm text-white/70 flex-1">{stage.name}</span>
      <span className="text-xs font-mono text-white/30">
        {stage.last_run ? new Date(stage.last_run).toLocaleTimeString() : "—"}
      </span>
      <Badge variant={isActive ? "success" : isError ? "danger" : "default"}>
        {stage.status}
      </Badge>
    </div>
  );
}

function EvaluatorContent() {
  const [strategies, setStrategies] = useState<StrategyRegistryEntry[]>([]);
  const [evolution, setEvolution] = useState<EvaluatorEvolutionStatus | null>(null);
  // There is no endpoint returning PipelineStatus (see loadData), so this is null
  // ALWAYS. The card used to read `pipeline?.running ? "Running" : "Idle"` and
  // therefore permanently asserted a pipeline state that was never measured.
  const [pipeline, setPipeline] = useState<PipelineStatus | null>(null);
  const [loading, setLoading] = useState(true);
  // allSettled never rejects: each rejection is inspected below, otherwise a dead
  // backend produced zeroed stats and "No strategies found in registry".
  const [registryError, setRegistryError] = useState<string | null>(null);
  const [evolutionError, setEvolutionError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const error = registryError || evolutionError;


  const loadData = async () => {
    setLoading(true);
    setRegistryError(null);
    setEvolutionError(null);
    // /api/pipeline/status was removed from the backend (and its Next proxy never
    // existed) — calling it only produced a guaranteed 404 on every page load.
    // There is NO correct substitute: PipelineStatus {running,last_cycle,cycle_count,
    // success_rate,stages[]} is a different shape from EvaluatorEvolutionStatus
    // {total_strategies,active_strategies,disabled_strategies,...}, so mapping one
    // onto the other would render fabricated numbers. Leave it null instead.
    const [reg, evo] = await Promise.allSettled([
      evaluatorApi.getRegistry(),
      evaluatorApi.getEvolutionStatus(),
    ]);
    if (reg.status === "fulfilled") setStrategies(reg.value);
    else {
      setStrategies([]);
      setRegistryError(
        `/api/strategy/registry — ${reg.reason instanceof Error ? reg.reason.message : String(reg.reason)}`,
      );
    }
    if (evo.status === "fulfilled") setEvolution(evo.value);
    else {
      setEvolution(null);
      setEvolutionError(
        `/api/backtest/evolution/status — ${evo.reason instanceof Error ? evo.reason.message : String(evo.reason)}`,
      );
    }
    setPipeline(null);
    setLoading(false);
  };

  useEffect(() => { loadData(); }, []);

  if (loading) return <LoadingSkeleton variant="page" />;
  if (error) return (
    <div className="flex flex-col items-center justify-center py-24 text-center">
      <AlertTriangle className="w-10 h-10 text-amber-400 mb-3" />
      <p className="text-sm text-white/50">{error}</p>
      <Button onClick={loadData} variant="ghost" size="sm" className="mt-3">
        <RefreshCw className="w-4 h-4 mr-2" />
        Retry
      </Button>
    </div>
  );

  // `category` is never sent by /api/strategy/registry (strategy.py:33-38); it is
  // only the mapper's "unclassified" placeholder, so searching it matched every row
  // whose query contained that word. Search the fields the backend actually sends.
  const filtered = strategies.filter(s =>
    s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    s.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
    s.description.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-white">Strategy Evaluator</h2>
          <p className="text-sm text-white/40 mt-1">Rolling Sharpe, auto-disable, pipeline health</p>
        </div>
        <Button onClick={loadData} variant="ghost" size="sm">
          <RefreshCw className="w-4 h-4 mr-2" />
          Refresh
        </Button>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <StatusCard title="Registered Strategies" value={registryError ? "—" : strategies.length} icon={<Sigma className="w-4 h-4" />} />
        {/* strategy.py:33-38 returns only {id,name,description}. It never sends
            `enabled`, and api-client.ts:1020 defaults a missing one to TRUE, so a
            disabled strategy read as Active. "Active"/"Disabled" is a count the
            backend cannot answer: /api/backtest/evolution/status is the only source
            and it is rendered separately below. */}
        <StatusCard title="Active" value="—" icon={<CheckCircle2 className="w-4 h-4" />} />
        <StatusCard title="Disabled" value="—" icon={<XCircle className="w-4 h-4" />} />
        <StatusCard
          title="Pipeline"
          value={pipeline ? (pipeline.running ? "Running" : "Idle") : "Unavailable"}
          icon={<Activity className="w-4 h-4" />}
          variant={pipeline?.running ? "success" : "default"}
          subtitle={pipeline ? undefined : "No endpoint returns pipeline status"}
        />
        <StatusCard
          title="Success Rate"
          value={pipeline ? `${Math.round(pipeline.success_rate * 100)}%` : "—"}
          icon={<BarChart3 className="w-4 h-4" />}
        />
      </div>

      {/* Evolution Status */}
      {evolution && (
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Evolution Status</h2>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div className="text-center">
              <div className="text-lg font-mono text-white">{evolution.total_strategies}</div>
              <div className="text-xs text-white/30">Total</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-mono text-emerald-400">{evolution.active_strategies}</div>
              <div className="text-xs text-white/30">Active</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-mono text-red-400">{evolution.disabled_strategies}</div>
              <div className="text-xs text-white/30">Disabled</div>
            </div>
            <div className="text-center">
              <div className="text-xs text-white/30 mt-1">Last Evaluation</div>
              <div className="text-sm font-mono text-white/60">
                {evolution.last_evaluation ? new Date(evolution.last_evaluation).toLocaleString() : "—"}
              </div>
            </div>
            <div className="text-center">
              <div className="text-xs text-white/30 mt-1">Last Evolution</div>
              <div className="text-sm font-mono text-white/60">
                {evolution.last_evolution ? new Date(evolution.last_evolution).toLocaleString() : "—"}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Pipeline Stages */}
      {pipeline && pipeline.stages.length > 0 && (
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Pipeline Stages</h2>
          <div className="space-y-1">
            {pipeline.stages.map((stage) => (
              <PipelineStageRow key={stage.id} stage={stage} />
            ))}
          </div>
        </div>
      )}

      {/* Strategy Registry */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider">Strategy Registry</h2>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white focus:outline-none focus:border-emerald-500/50 w-48"
            placeholder="Search strategies..."
          />
        </div>
        <div className="space-y-2">
          {filtered.length === 0 ? (
            registryError ? (
              <div className="text-center py-12 text-amber-300/80 text-sm">
                Registry not read — {registryError}
              </div>
            ) : (
              <div className="text-center py-12 text-white/30 text-sm">
                No strategies registered. The registry answered with zero entries.
              </div>
            )
          ) : (
            filtered.map((s) => <StrategyRow key={s.name} s={s} />)
          )}
        </div>
      </div>
    </div>
  );
}

export default function EvaluatorPage() {
  return (
    <ErrorBoundary>
      <EvaluatorContent />
    </ErrorBoundary>
  );
}
