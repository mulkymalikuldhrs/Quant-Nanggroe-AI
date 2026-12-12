"use client";
export const dynamic = "force-dynamic";

import React, { useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { toolsApi } from "@/lib/api-client";
import type { Tool, ExecuteToolResponse } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import {
  Wrench,
  Play,
  Terminal,
  RefreshCw,
  AlertCircle,
  CheckCircle,
  XCircle,
} from "lucide-react";

function ToolsContent() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedTool, setSelectedTool] = useState<string | null>(null);
  const [params, setParams] = useState("{}");
  const [execResult, setExecResult] = useState<ExecuteToolResponse | null>(null);
  const [executing, setExecuting] = useState(false);
  const [armed, setArmed] = useState(false);

  const loadTools = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await toolsApi.list();
      setTools(data);
    } catch {
      setTools([]);
      setError("No tools — backend unavailable");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadTools(); }, []);

  const handleExecute = async () => {
    if (!selectedTool) return;
    // POST /api/tools/{id}/execute may reach an external provider. First
    // click arms; second click runs. Any tool/params change disarms.
    if (!armed) { setArmed(true); return; }
    setArmed(false);
    setExecuting(true);
    setExecResult(null);
    try {
      let parsed: Record<string, unknown> = {};
      try { parsed = JSON.parse(params); } catch { /* use empty */ }
      const result = await toolsApi.execute(selectedTool, parsed);
      setExecResult(result);
    } catch (err) {
      setExecResult({
        success: false,
        // A transport/ApiError is a definite failure, not a non-execution.
        // `executed` is deliberately left undefined so the UI cannot read this
        // branch as a measured run that the backend chose not to perform.
        message: err instanceof Error ? err.message : "Execution failed",
      });
    } finally {
      setExecuting(false);
    }
  };

  if (loading) return (
    <div className="space-y-4 animate-slide-up">
      <div className="h-8 w-48 rounded-lg bg-white/5 animate-pulse" />
      <LoadingSkeleton variant="page" />
    </div>
  );

  // ── Execution verdict ────────────────────────────────────────────
  // `success` alone is NOT an execution result. The backend's happy path is
  // {success: true, executed: false, message: "..."} — it acknowledges the
  // request and then declines to run it. Treating `success` as "it ran" told
  // the operator a tool had executed when nothing had. Nothing else counts as
  // success: a missing `executed` is an unknown verdict, never a pass.
  const verdict = (() => {
    if (!execResult) return null;
    const detail =
      execResult.error ?? execResult.message ??
      (execResult.executed === false ? "Tool did not execute." : null);
    if (execResult.success === false || execResult.executed === false) {
      return { ok: false as const, label: "Failed", detail };
    }
    if (execResult.executed === true) {
      return { ok: true as const, label: "Executed", detail };
    }
    return { ok: false as const, label: "Unknown", detail };
  })();

  const categories = [...new Set(tools.map((t) => t.category))];

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Wrench className="w-5 h-5 text-purple-400" />
          Tool Registry
        </h2>
        <p className="text-sm text-white/40 mt-0.5">{tools.length} tools &bull; {categories.length} categories</p>
      </div>

      {/* Error */}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={loadTools}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}

      {tools.length === 0 ? (
        <div className="py-16 text-center border border-dashed border-white/10 rounded-xl bg-white/[0.02]">
          <Wrench className="w-8 h-8 mx-auto mb-3 text-white/20" />
          <p className="text-sm text-white/40">No tools — backend unavailable</p>
          <Button variant="outline" size="sm" onClick={loadTools} className="mt-4 gap-1.5">
            <RefreshCw className="w-3.5 h-3.5" /> Retry
          </Button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Tool Categories */}
          <div className="lg:col-span-2 space-y-4">
            {categories.map((cat) => (
              <ChartCard key={cat} title={cat.toUpperCase()} subtitle={`${tools.filter((t) => t.category === cat).length} tools`}>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {tools.filter((t) => t.category === cat).map((tool) => (
                    <div key={tool.id} onClick={() => { setSelectedTool(tool.id); setExecResult(null); setArmed(false); }}
                      className={cn(
                        "p-3 rounded-lg border cursor-pointer transition-[transform,background-color,border-color,color] hover:scale-[1.02]",
                        selectedTool === tool.id
                          ? "bg-purple-500/10 border-purple-500/30"
                          : "bg-white/[0.02] border-white/[0.04] hover:bg-white/[0.06]",
                      )}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-sm font-medium text-white/80">{tool.name}</span>
                        {/* tools.py hardcodes executions to 0 as a placeholder; it
                            is not a measurement. Do not present it as one. */}
                        <span className="text-[10px] font-mono text-white/30">
                          {tool.executions > 0 ? `${tool.executions} runs` : "runs not recorded"}
                        </span>
                      </div>
                      <p className="text-xs text-white/40">{tool.description}</p>
                      <div className="flex items-center justify-between mt-1.5">
                        {/* lastUsed is null until the backend records one — absent is
                            not the same as "never ran", so it gets an em dash. */}
                        <span className="text-[9px] text-white/20">Last: {tool.lastUsed ?? "—"}</span>
                        {/* tools.py hardcodes status:"active" for every registered
                            tool — it says the tool is REGISTERED, not that it is
                            healthy or running. Rendering that as a green health
                            badge told the operator a tool was good when nothing
                            had checked it. Registered is not "active". */}
                        <Badge variant="default" className="text-[9px]">{tool.status === "active" ? "registered" : tool.status}</Badge>
                      </div>
                    </div>
                  ))}
                </div>
              </ChartCard>
            ))}
          </div>

          {/* Execution Panel */}
          <ChartCard title="Execute Tool" subtitle={selectedTool ? tools.find((t) => t.id === selectedTool)?.name || "" : "Select a tool"}>
            <div className="space-y-4">
              <div>
                <label className="text-xs text-white/40 mb-1 block">Selected Tool</label>
                <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.04] text-white/70 text-sm font-mono">
                  {selectedTool || "None selected"}
                </div>
              </div>
              <div>
                <label htmlFor="tool-params" className="text-xs text-white/40 mb-1 block">Parameters (JSON)</label>
                <textarea id="tool-params" value={params} onChange={(e) => { setParams(e.target.value); setArmed(false); }}
                  className="w-full h-28 bg-white/5 border border-white/10 rounded-lg p-2 text-white/70 text-xs font-mono focus:outline-none focus:border-purple-500/50 resize-none"
                />
              </div>
              <Button variant="glow" className="w-full" onClick={handleExecute} disabled={!selectedTool || executing}>
                {executing ? (
                  <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                ) : (
                  <Play className="w-3.5 h-3.5 mr-1.5" />
                )}
                {executing ? "Executing..." : armed ? "Click again to confirm" : "Execute"}
              </Button>
              {verdict && (
                <div className={cn("p-3 rounded-lg border", verdict.ok ? "bg-emerald-500/5 border-emerald-500/20" : "bg-red-500/5 border-red-500/20")}>
                  <div className="flex items-center gap-2 mb-1">
                    {verdict.ok ? (
                      <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-red-400" />
                    )}
                    <span className={cn("text-xs font-medium", verdict.ok ? "text-emerald-400" : "text-red-400")}>
                      {verdict.label}
                    </span>
                  </div>
                  {/* The backend sends no `result` field, and a missing reason
                      must not render as a blank success. An absent detail reads
                      as "not reported", never as empty-means-fine. */}
                  <p className="text-xs text-white/50 font-mono break-all">
                    {verdict.detail ?? "No reason reported by backend."}
                  </p>
                  {execResult?.source && (
                    <p className="text-[10px] text-white/30 font-mono mt-1">source: {execResult.source}</p>
                  )}
                </div>
              )}
              {!execResult && (
                <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5 text-center">
                  <Terminal className="w-6 h-6 text-white/10 mx-auto mb-1" />
                  <p className="text-xs text-white/20 italic">Select a tool and execute to see results</p>
                </div>
              )}
            </div>
          </ChartCard>
        </div>
      )}
    </div>
  );
}

export default function ToolsPage() {
  return (
    <ErrorBoundary>
      <ToolsContent />
    </ErrorBoundary>
  );
}
