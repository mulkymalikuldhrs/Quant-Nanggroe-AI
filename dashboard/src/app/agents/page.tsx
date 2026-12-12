"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect, useCallback } from "react";
import { AgentCard } from "@/components/shared/agent-card";
import { ColonyPanel } from "@/components/agents/colony-panel";
import { ChartCard } from "@/components/shared/chart-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { agentsApi } from "@/lib/api-client";
import type { Agent, AgentRunRequest } from "@/lib/api-client";
import { useAppStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import {
  Bot,
  Play,
  Search,
  Network,
  AlertTriangle,
  Skull,
  RefreshCw,
} from "lucide-react";

// Agent graph visualization
const AGENT_GRAPH = {
  nodes: [
    { id: "research", x: 250, y: 50, label: "Research" },
    { id: "market_intel", x: 450, y: 50, label: "Market Intel" },
    { id: "macro", x: 650, y: 50, label: "Macro" },
    { id: "strategy", x: 450, y: 180, label: "Strategy" },
    { id: "portfolio", x: 250, y: 180, label: "Portfolio" },
    { id: "risk", x: 650, y: 180, label: "Risk" },
    { id: "crypto", x: 150, y: 310, label: "Crypto" },
    { id: "forex", x: 350, y: 310, label: "Forex" },
    { id: "prediction", x: 550, y: 310, label: "Prediction" },
    { id: "trader", x: 450, y: 430, label: "Trader" },
    { id: "execution", x: 250, y: 430, label: "Execution" },
  ],
  edges: [
    ["research", "strategy"],
    ["market_intel", "strategy"],
    ["macro", "strategy"],
    ["strategy", "portfolio"],
    ["strategy", "risk"],
    ["portfolio", "trader"],
    ["risk", "trader"],
    ["crypto", "strategy"],
    ["forex", "strategy"],
    ["prediction", "strategy"],
    ["trader", "execution"],
  ] as [string, string][],
};

function AgentsContent() {
  const { killSwitch, toggleKillSwitch, killSwitchStatus, agents: storeAgents, loadingStates, fetchAgents } = useAppStore();
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [runSymbol, setRunSymbol] = useState("EURUSD");
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load agents from API on mount
  useEffect(() => {
    fetchAgents();
  }, [fetchAgents]);

  // Use store agents if available, show empty state otherwise
  // /api/agents/status (agents.py:147-164) returns, per agent, ONLY
  // {name, role, registered}. There is no emotion, no lastDecision, no status and
  // no icon. The mapper below invented all four:
  //   emotion: "neutral"                     — a sentiment the engine never reported
  //   lastDecision: "Active and monitoring"  — a decision record that does not exist
  //   status: "active" when the agent merely appears in the registry
  //   action: a.role || "Processing..."     — a placeholder string
  // An agent listed by the registry is REGISTERED, not active: registration is a
  // static declaration. Status would have to come from an endpoint that reports it.
  const agents = storeAgents.map((a): Agent => ({
    id: a.name?.toLowerCase().replace(/\s+/g, "_") || a.name,
    name: a.name,
    // Registry presence is not runtime liveness; unknown is explicit in the API type.
    status: "unknown",
    emotion: "unknown",
    action: a.role || "Role not reported",
    lastDecision: "No decision record reported by /api/agents/status",
    icon: "🤖",
  }));

  const filteredAgents = agents.filter(
    (a) =>
      a.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      a.id.toLowerCase().includes(searchTerm.toLowerCase()),
  );

  // /api/agents/status reports registry rows, not runtime liveness. Do not render
  // an invented zero; show the count as unavailable until the backend measures it.
  const activeCount: number | null = null;

  const handleRunPipeline = useCallback(async () => {
    setIsRunning(true);
    setError(null);
    try {
      await agentsApi.run({ symbol: runSymbol } as AgentRunRequest);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Agent pipeline unavailable");
    } finally {
      setIsRunning(false);
    }
  }, [runSymbol]);

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Bot className="w-5 h-5 text-emerald-400" />
            Agent Council
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            {activeCount == null ? "Active count unavailable" : `${activeCount} active`} of {agents.length} registered &bull; liveness not reported by /api/agents/status
            {loadingStates.agents.loading && " • Refreshing..."}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-white/30 hover:text-white/50"
            onClick={fetchAgents}
            disabled={loadingStates.agents.loading}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingStates.agents.loading ? "animate-spin" : ""}`} />
          </Button>
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/[0.03] border border-white/[0.06]">
            <Skull className="w-3.5 h-3.5 text-red-400" />
            <span className="text-xs text-white/50">Kill Switch</span>
            {loadingStates.killSwitch.loading ? (
              <RefreshCw className="w-3.5 h-3.3 text-white/30 animate-spin" />
            ) : loadingStates.killSwitch.error ? (
              <span className="text-[10px] text-red-400/70" title={loadingStates.killSwitch.error}>!</span>
            ) : null}
            {/* Unknown state disables rather than resolving to false. */}
            <Switch
              checked={killSwitch === true}
              onCheckedChange={toggleKillSwitch}
              disabled={loadingStates.killSwitch.loading || killSwitch === null}
            />
          </div>
        </div>
      </div>

      {/* Pipeline Runner + Search */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="flex items-center gap-2 flex-1">
          <Input
            placeholder="Search agents..."
            icon={<Search className="w-3.5 h-3.5" />}
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        <div className="flex items-center gap-2">
          <Input
            placeholder="Symbol"
            value={runSymbol}
            onChange={(e) => setRunSymbol(e.target.value)}
            className="w-28"
          />
          <Button
            variant="glow"
            onClick={handleRunPipeline}
            /* `null` means the kill switch was never read. `isRunning ||
               killSwitch` treats null as false and would ENABLE the run
               button over an unknown safety state -- the fail-open this
               repo forbids. Disabled until it is actually measured. */
            disabled={isRunning || killSwitch !== false}
          >
            {isRunning ? (
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5 mr-1.5" />
            )}
            {isRunning ? "Running..." : "Run Pipeline"}
          </Button>
        </div>
      </div>

      {/* Error State */}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2 animate-slide-up">
          <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={fetchAgents}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}

      {/* Kill Switch Error */}
      {loadingStates.killSwitch.error && !killSwitch && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2 animate-slide-up">
          <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">Kill Switch: {loadingStates.killSwitch.error}</p>
        </div>
      )}

      {/* Kill Switch Warning */}
      {killSwitch && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2 animate-slide-up">
          <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-red-400">
              Kill switch is active. All agent operations are suspended.
            </p>
            {killSwitchStatus?.activation_reason && (
              <p className="text-xs text-red-400/60 mt-0.5">
                Reason: {killSwitchStatus.activation_reason}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Loading State */}
      {loadingStates.agents.loading && agents.length === 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-32 rounded-xl bg-white/5 animate-pulse" />
          ))}
        </div>
      ) : (
        <>
          {/* Agent Grid — fail-closed: empty when backend unavailable, never fabricated */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {agents.length === 0 ? (
              loadingStates.agents.error ? (
                <div className="col-span-full p-8 text-center text-amber-300/80">
                  <AlertTriangle className="w-8 h-8 mx-auto mb-2 opacity-60" />
                  <p className="text-sm">/api/agents/status not read — {loadingStates.agents.error}</p>
                  <p className="text-xs text-white/30 mt-1">The agent registry is unknown, not empty.</p>
                </div>
              ) : (
                <div className="col-span-full p-8 text-center text-white/30">
                  <Bot className="w-8 h-8 mx-auto mb-2 opacity-50" />
                  <p className="text-sm">Registry answered with zero agents — none are registered.</p>
                </div>
              )
            ) : filteredAgents.length === 0 ? (
              <div className="col-span-full p-8 text-center text-white/30">
                <Search className="w-8 h-8 mx-auto mb-2 opacity-50" />
                <p className="text-sm">No agents found matching &quot;{searchTerm}&quot;</p>
              </div>
            ) : (
              filteredAgents.map((agent) => (
                <AgentCard
                  key={agent.id}
                  {...agent}
                  onClick={() => setSelectedAgent(selectedAgent === agent.id ? null : agent.id)}
                  className={cn(
                    selectedAgent === agent.id && "ring-1 ring-emerald-500/30",
                  )}
                />
              ))
            )}
          </div>

          {/* Agent Graph Visualization */}
          {agents.length > 0 && (
            <ChartCard
              title="Agent Graph"
              subtitle="LangGraph node orchestration"
              action={
                <Badge variant="default">
                  <Network className="w-3 h-3 mr-1" />
                  Static map
                </Badge>
              }
            >
              <div className="relative w-full overflow-x-auto">
                <svg
                  viewBox="0 0 800 500"
                  className="w-full min-w-[600px] h-auto"
                  style={{ maxHeight: "400px" }}
                >
                  {/* Edges */}
                  {AGENT_GRAPH.edges.map(([from, to], i) => {
                    const fromNode = AGENT_GRAPH.nodes.find((n) => n.id === from)!;
                    const toNode = AGENT_GRAPH.nodes.find((n) => n.id === to)!;
                    return (
                      <line
                        key={i}
                        x1={fromNode.x}
                        y1={fromNode.y}
                        x2={toNode.x}
                        y2={toNode.y}
                        stroke="rgba(255,255,255,0.08)"
                        strokeWidth={1.5}
                        strokeDasharray="4,4"
                      />
                    );
                  })}
                  {/* Nodes */}
                  {AGENT_GRAPH.nodes.map((node) => {
                    const agent = agents.find((a) => a.id === node.id);
                    const isActive = agent?.status === "active";
                    const isSelected = selectedAgent === node.id;
                    return (
                      <g key={node.id}>
                        <circle
                          cx={node.x}
                          cy={node.y}
                          r={isSelected ? 32 : 28}
                          fill={isActive ? "rgba(255,165,0,0.1)" : "rgba(255,255,255,0.03)"}
                          stroke={isSelected ? "var(--color-accent)" : isActive ? "rgba(255,165,0,0.3)" : "rgba(255,255,255,0.08)"}
                          strokeWidth={isSelected ? 2 : 1}
                          className="cursor-pointer transition-[color,background-color,border-color,opacity]"
                          onClick={() => setSelectedAgent(selectedAgent === node.id ? null : node.id)}
                        />
                        {isActive && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={28}
                            fill="none"
                            stroke="rgba(16,185,129,0.15)"
                            strokeWidth={4}
                            className="animate-pulse"
                          />
                        )}
                        <text
                          x={node.x}
                          y={node.y - 4}
                          textAnchor="middle"
                          fill="white"
                          fontSize="16"
                          className="pointer-events-none"
                        >
                          {agent?.icon || "🤖"}
                        </text>
                        <text
                          x={node.x}
                          y={node.y + 12}
                          textAnchor="middle"
                          fill="rgba(255,255,255,0.5)"
                          fontSize="8"
                          className="pointer-events-none"
                        >
                          {node.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>
            </ChartCard>
          )}

        </>
      )}

      <ColonyPanel />
    </div>
  );
}

export default function AgentsPage() {
  return (
    <ErrorBoundary>
      <AgentsContent />
    </ErrorBoundary>
  );
}
