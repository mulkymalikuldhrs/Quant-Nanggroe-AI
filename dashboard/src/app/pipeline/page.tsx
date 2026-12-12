"use client";

import React, { useState, useEffect, useCallback } from "react";
import { PIPELINE_COMPONENTS } from "@/lib/pipeline-components";
import {
  Activity,
  AlertTriangle,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  DollarSign,
  Download,
  Filter,
  GitBranch,
  Play,
  RefreshCw,
  ScrollText,
  Shield,
  ShieldAlert,
  Sliders,
  Terminal,
  Users,
} from "lucide-react";
import { useAppStore } from "@/lib/store";
import { apiRequest } from "@/lib/api-client";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";


type PipelineComponent = (typeof PIPELINE_COMPONENTS)[number];

type PipelineCardProps = {
  component: PipelineComponent;
  isLast: boolean;
  runMsg: { id: string; text: string } | null;
  runComponent: (componentId: string) => void;
};

// ponytail: module scope so expanded state survives parent renders
function PipelineCard({ component, isLast, runMsg, runComponent }: PipelineCardProps) {
  const [expanded, setExpanded] = useState(false);
  // ponytail: API stages carry no component fn; fall back or React #130
  const Icon = typeof component.icon === "function" ? component.icon : Activity;
  // A structural fact, not a health check: nothing probes these stages.
  const isDefined = component.status === "defined";
  const statusColor = isDefined ? "text-sky-400" : "text-gray-500";
  const statusBg = isDefined
    ? "bg-sky-500/10 border-sky-500/20"
    : "bg-gray-500/10 border-gray-500/20";

  return (
    <div className={`group rounded-xl border ${statusBg} transition-[color,background-color,border-color] duration-300 hover:border-white/20 hover:bg-white/[0.04]`}>
      <button onClick={() => setExpanded(!expanded)} aria-expanded={expanded} className="w-full flex items-center gap-4 p-4 text-left">
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-white/[0.06] flex items-center justify-center text-xs font-mono text-white/40">
          {String(component.stage).padStart(2, "0")}
        </div>
        <div className={`flex-shrink-0 w-10 h-10 rounded-lg bg-white/[0.04] flex items-center justify-center ${statusColor}`}>
          <Icon className="w-5 h-5" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-medium text-white/90 truncate">{component.name}</h3>
            <div className={`flex-shrink-0 w-1.5 h-1.5 rounded-full ${isDefined ? "bg-sky-400" : "bg-gray-500"}`} />
          </div>
          <p className="text-xs text-white/40 mt-0.5 line-clamp-1">{component.description}</p>
        </div>
        <div className="flex items-center gap-3 flex-shrink-0">
          <span className={`text-[10px] uppercase tracking-wider font-medium ${statusColor}`}>{component.status}</span>
          {expanded ? <ChevronDown className="w-4 h-4 text-white/30" /> : <ChevronRight className="w-4 h-4 text-white/30" />}
        </div>
      </button>

      {expanded && (
        <div className="px-4 pb-4 pt-0 border-t border-white/[0.06] animate-slide-up">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-3">
            <div>
              <h4 className="text-[10px] uppercase tracking-wider text-white/30 font-medium mb-2 flex items-center gap-1.5">
                <Sliders className="w-3 h-3" /> Configuration
              </h4>
              <div className="space-y-1.5">
                {Object.entries(component.config).map(([key, value]) => (
                  <div key={key} className="flex items-center justify-between py-1">
                    <span className="text-xs text-white/40 font-mono">{key.replace(/_/g, " ")}</span>
                    <div className="flex items-center gap-2">
                      {typeof value === "boolean" ? (
                        // ponytail: read-only — no per-component config endpoint; was local-only lie
                        <span className={`text-[10px] font-mono px-2 py-0.5 rounded ${value ? "bg-emerald-500/10 text-emerald-400" : "bg-white/[0.04] text-white/40"}`}>
                          {value ? "ON" : "OFF"}
                        </span>
                      ) : (
                        <span className="text-xs text-white/70 font-mono bg-white/[0.04] px-2 py-0.5 rounded">{String(value)}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h4 className="text-[10px] uppercase tracking-wider text-white/30 font-medium mb-2 flex items-center gap-1">
                <Activity className="w-3 h-3" /> Runtime metrics
              </h4>
              {/* This stage previously rendered a hardcoded `metrics` object in
                  emerald (last_fetch "12s ago", vote "buy", regime "ranging",
                  total_logs 128). Those were invented: no endpoint ever supplied
                  them, and /api/pipeline/status was removed 2026-09-16. An empty
                  state is the only honest thing to show until a real telemetry
                  endpoint exists. */}
              <p className="text-xs text-white/35 leading-relaxed border border-dashed border-white/10 rounded-lg px-3 py-3">
                Not measured. No runtime telemetry endpoint exists for this
                stage, so nothing is reported here. Values shown elsewhere on
                this page come from source, not from a running pipeline.
              </p>
              <div className="mt-3 flex gap-2">
                <button
                  onClick={() => runComponent(component.id)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 text-[10px] uppercase tracking-wider font-medium transition-colors duration-200 border border-emerald-500/20 active:scale-95"
                  title={`Trigger global evaluate (POST /api/autonomous/evaluate)`}
                >
                  <Play className="w-3 h-3" /> Evaluate
                </button>
                {/* ponytail: Configure/Logs removed — no per-component config or logs endpoint */}
              </div>
              {runMsg?.id === component.id && (
                <p className="mt-2 text-[11px] font-mono text-white/50">{runMsg.text}</p>
              )}
            </div>
          </div>
        </div>
      )}

      {!isLast && (
        <div className="flex justify-center pb-0">
          <div className="w-px h-4 bg-gradient-to-b from-white/[0.08] to-transparent" />
        </div>
      )}
    </div>
  );
}

export default function PipelinePage() {
  const { killSwitch } = useAppStore();
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [filter, setFilter] = useState<"all" | "defined" | "bridged">("all");
  const [time, setTime] = useState(new Date());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [liveData, setLiveData] = useState<PipelineComponent[] | null>(null);
  const [runMsg, setRunMsg] = useState<{ id: string; text: string } | null>(null);

  const fetchPipelineStatus = useCallback(async () => {
    // Backend /api/pipeline/status was removed 2026-09-16 and its proxy deleted
    // 2026-09-24; Static PIPELINE_COMPONENTS is the source of truth. Calling it
    // only produced a guaranteed 404 (discarded) on every page load.
    setLoading(false);
  }, []);

  const runComponent = useCallback(async (componentId: string) => {
    setRunMsg({ id: componentId, text: "Running..." });
    try {
      await apiRequest("/api/autonomous/evaluate", { method: "POST" });
      setRunMsg({ id: componentId, text: "✓ Triggered" });
    } catch (e) {
      setRunMsg({ id: componentId, text: `✗ ${e instanceof Error ? e.message : "failed"}` });
    }
    setTimeout(() => setRunMsg(null), 4000);
  }, []);

  useEffect(() => { fetchPipelineStatus(); }, [fetchPipelineStatus]);

  useEffect(() => {
    if (!autoRefresh) return;
    const interval = setInterval(() => {
      setTime(new Date());
      fetchPipelineStatus();
    }, 30000);
    return () => clearInterval(interval);
  }, [autoRefresh, fetchPipelineStatus]);

  // ponytail: backend /api/pipeline/status removed 2026-09-16; Next proxy deleted 2026-09-24.
  // Static PIPELINE_COMPONENTS is source of truth until real endpoint exists.
  const components = liveData ?? PIPELINE_COMPONENTS;
  const usingFallback = !liveData;
  const filtered = filter === "all" ? components : components.filter((c: PipelineComponent) => c.status === filter);

  if (loading) {
    return (
      <div className="space-y-4 p-6">
        <LoadingSkeleton /><LoadingSkeleton /><LoadingSkeleton />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] gap-4">
        <AlertTriangle className="w-12 h-12 text-amber-400" />
        <p className="text-white/60">{error}</p>
        <button onClick={() => { setError(null); setLoading(true); setTimeout(() => setLoading(false), 600); }}
          className="px-4 py-2 rounded-lg bg-white/[0.06] hover:bg-white/[0.1] text-white/80 text-sm transition-colors">
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-white/90 tracking-tight">Pipeline</h2>
          <p className="text-sm text-white/40 mt-1">
            Autonomous Hedge Fund Pipeline — {components.length} stages declared in source.
            Runtime health is not measured: no telemetry endpoint exists for these stages.
            {killSwitch && <span className="ml-2 text-red-400">· Kill Switch Active</span>}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/[0.04] border border-white/[0.06]">
            <div className="w-2 h-2 rounded-full bg-emerald-400" />
            <span className="text-xs text-white/60 font-mono">{time.toLocaleTimeString()}</span>
          </div>
          <button onClick={() => setAutoRefresh(!autoRefresh)}
            className={`p-2 rounded-lg transition-colors duration-200 ${autoRefresh ? "bg-emerald-500/10 text-emerald-400" : "bg-white/[0.04] text-white/40"}`}>
            <RefreshCw className={`w-4 h-4 ${autoRefresh ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      <div className="flex items-center gap-2 mb-2">
        {(["all", "defined", "bridged"] as const).map((f) => (
          <button key={f} onClick={() => setFilter(f)}
            className={`px-3 py-1.5 rounded-lg text-[10px] uppercase tracking-wider font-medium transition-[color,background-color,border-color,opacity] duration-200 ${filter === f ? "bg-white/[0.08] text-white border border-white/[0.1]" : "text-white/30 hover:text-white/50 hover:bg-white/[0.04] border border-transparent"}`}>
            {f}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "Total Stages", value: components.length, icon: GitBranch, color: "text-blue-400" },
          // "Operational", "Degraded" and "Health %" were computed from a
          // hardcoded status field, so they always read the same fixed numbers
          // and looked like a measurement. No stage is probed, so there is no
          // health to report. These are now computed from source, and say so.
          // NOTE: the "Hedge Fund Bridge" card (stage 4, claiming `providers:
          // 10` and `method: "weighted_vote"`) was removed: every claim on it
          // was false — the bridge's get_signal() raised unconditionally, so
          // no vote was ever produced. See quant_nanggroe/agents/hedge_fund_bridge.py.
          { label: "Defined In Code", value: components.filter((c: PipelineComponent) => c.status === "defined").length, icon: CheckCircle2, color: "text-sky-400" },
          { label: "Bridged", value: components.filter((c: PipelineComponent) => c.status === "bridged").length, icon: AlertTriangle, color: "text-white/40" },
          { label: "Telemetry", value: "none", icon: Activity, color: "text-white/40" },
        ].map((stat) => (
          <div key={stat.label} className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-4 hover:border-white/10 transition-colors duration-200">
            <div className="flex items-center gap-3">
              <div className={`w-10 h-10 rounded-lg bg-white/[0.04] flex items-center justify-center ${stat.color}`}>
                <stat.icon className="w-5 h-5" />
              </div>
              <div>
                <p className="text-2xl font-semibold text-white/90">{stat.value}</p>
                <p className="text-[10px] uppercase tracking-wider text-white/30">{stat.label}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {liveData && (
        <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-[10px]">
          <Activity className="w-3 h-3" /> Live data from API
        </div>
      )}

      <div className="rounded-xl bg-white/[0.02] border border-white/[0.06] p-6">
        <h3 className="text-xs uppercase tracking-wider text-white/30 font-medium mb-4">Pipeline Flow</h3>
        <div className="flex flex-wrap items-center gap-2">
          {components.slice(0, 14).map((comp: PipelineComponent, i: number) => (
            <React.Fragment key={comp.id}>
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/[0.04] border border-white/[0.06] hover:bg-white/[0.08] transition-colors cursor-default">
                <comp.icon className="w-3 h-3 text-emerald-400/80" />
                <span className="text-[10px] text-white/60 font-medium whitespace-nowrap">{comp.stage}. {comp.name}</span>
              </div>
              {i < 13 && <ChevronRight className="w-3 h-3 text-white/20 flex-shrink-0" />}
            </React.Fragment>
          ))}
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20">
            <RefreshCw className="w-3 h-3 text-emerald-400" />
            <span className="text-[10px] text-emerald-400 font-medium">Repeat</span>
          </div>
        </div>
      </div>

      <div className="space-y-1">
        {filtered.map((component: PipelineComponent, index: number) => (
          <PipelineCard key={component.id} component={component} isLast={index === filtered.length - 1} runMsg={runMsg} runComponent={runComponent} />
        ))}
      </div>
    </div>
  );
}
