"use client";
export const dynamic = "force-dynamic";

import React, { useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { StatusCard } from "@/components/shared/status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { securityApi } from "@/lib/api-client";
import type { SecurityEvent, SecurityStatus } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import {
  Shield,
  ShieldCheck,
  AlertTriangle,
  AlertCircle,
  CheckCircle,
  RefreshCw,
} from "lucide-react";
// GET /api/security/events returns {events, total, source}, not a bare array,
// and GET /api/security/status returns {kill_switch_active, level, status,
// reason, total_activations, source} (security.py:57-71) — no sandbox state at
// all. Both shapes are now declared truthfully in lib/api-client.ts, so this
// page no longer has to re-declare and defensively re-derive them. The old
// SecurityStatus interface claimed sandboxRunning / permissions / activeRules,
// none of which exist on the wire; reading them produced a permanent
// "12 permissions / 4 active rules / Sandbox Stopped".

function SecurityContent() {
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [status, setStatus] = useState<SecurityStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    setBackendUnavailable(false);
    try {
      const [audit, st] = await Promise.all([
        securityApi.getEvents(),
        securityApi.getStatus(),
      ]);
      setEvents(Array.isArray(audit.events) ? audit.events : []);
      setStatus(st);
    } catch {
      setEvents([]);
      setStatus(null);
      setBackendUnavailable(true);
      setError("Backend unavailable — security data could not be loaded.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, []);

  if (loading) return (
    <div className="space-y-4 animate-slide-up">
      <div className="h-8 w-48 rounded-lg bg-white/5 animate-pulse" />
      <LoadingSkeleton variant="dashboard" />
      <LoadingSkeleton variant="page" />
    </div>
  );

  const severityStyles: Record<string, string> = {
    info: "border-cyan-500/20 bg-cyan-500/5",
    warning: "border-amber-500/20 bg-amber-500/5",
    critical: "border-red-500/20 bg-red-500/5",
  };
  const severityDots: Record<string, string> = {
    info: "bg-cyan-500", warning: "bg-amber-500", critical: "bg-red-500",
  };
  const severityIcons: Record<string, React.ReactNode> = {
    info: <CheckCircle className="w-3.5 h-3.5 text-cyan-400" />,
    warning: <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />,
    critical: <AlertCircle className="w-3.5 h-3.5 text-red-400" />,
  };

  const infoCount = events.filter((e) => e.severity === "info").length;
  const warningCount = events.filter((e) => e.severity === "warning").length;
  const criticalCount = events.filter((e) => e.severity === "critical").length;

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Shield className="w-5 h-5 text-cyan-400" />
          Security & Audit
        </h2>
        {/* Backend /api/security/status (security.py:57-71) returns
            {kill_switch_active, level, status, reason, total_activations, source}.
            It carries no sandbox state at all, so naming a sandbox here would be
            asserting a runtime environment nobody reports. */}
      <p className="text-sm text-white/40 mt-0.5">
     Kill switch: {status?.status ?? "—"}
     {/* `level` was already in the payload (security.py:66) and named in the
          comment directly above, then dropped on the floor: level_1 and
          level_3 rendered an identical line. It is reported only when the
 backend actually sent a non-empty one. */}
        {status?.level && status.level !== "none"
    ? ` · level ${status.level}`
  : ""}
      {status?.reason ? ` — ${status.reason}` : ""}
        {" • "}Active rules: —{" "}(not reported by /api/security/status)
      </p>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-3 gap-3">
        {/* A failed fetch yields no measurement, so these must not read "0" —
            an unreadable audit log is not a clean one. Each card falls back to
            "—" and drops the success variant when the events call failed. */}
        <StatusCard
          title="Info Events"
          value={backendUnavailable ? "—" : infoCount}
          variant="info"
        />
        <StatusCard
          title="Warnings"
          value={backendUnavailable ? "—" : warningCount}
          variant={backendUnavailable ? "info" : warningCount > 0 ? "warning" : "success"}
        />
        <StatusCard
          title="Critical"
          value={backendUnavailable ? "—" : criticalCount}
          variant={backendUnavailable ? "info" : criticalCount > 0 ? "danger" : "success"}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Audit Log */}
        <ChartCard title="Audit Log" subtitle="Security event history" className="lg:col-span-2">
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {events.length === 0 ? (
              <div className="text-center py-8 text-white/30">
                <ShieldCheck className="w-8 h-8 mx-auto mb-2 opacity-50" />
                <p className="text-sm">{backendUnavailable ? "No security events — backend unavailable" : "No security events"}</p>
                {error && <p className="text-xs text-amber-400/70 mt-1">{error}</p>}
                {backendUnavailable && (
                  <Button variant="outline" size="sm" onClick={loadData} className="mt-3 gap-1.5">
                    <RefreshCw className="w-3.5 h-3.5" /> Retry
                  </Button>
                )}
              </div>
            ) : (
              events.map((event) => (
                <div key={event.id} className={cn("p-3 rounded-lg border", severityStyles[event.severity] || "border-white/5")}>
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      {severityIcons[event.severity]}
                      <span className="text-white/70 text-xs font-medium">{event.type.replace(/_/g, " ").toUpperCase()}</span>
                    </div>
                    <span className="text-white/20 text-[10px]">{new Date(event.timestamp).toLocaleString()}</span>
                  </div>
                  <p className="text-white/50 text-xs ml-5">{event.detail || event.message}</p>
                  <div className="text-white/20 text-[10px] ml-5 mt-1">Agent: {event.agent}</div>
                </div>
              ))
            )}
          </div>
        </ChartCard>

        {/* Sandbox & Permissions */}
        <div className="space-y-4">
          <ChartCard
            title="Sandbox Status"
            subtitle="Isolated execution environments — not instrumented"
          >
            {/* F5: the previous Docker/WASM rows (with a green "running" badge and
                invented CPU/memory percentages) and the permission/rule counts
                were literals. No endpoint reports sandbox processes, their
                resource usage, a permission count, or a rule count, so nothing
                here is a measurement. Each row says which field would be needed. */}
            <div className="space-y-3">
              {[
                { name: "Docker Sandbox", need: "a sandbox status field plus per-process CPU/memory from a runtime telemetry endpoint" },
                { name: "WASM Sandbox", need: "a sandbox status field plus per-process CPU/memory from a runtime telemetry endpoint" },
              ].map((sb) => (
                <div key={sb.name} className="p-3 rounded-lg bg-white/[0.02] border border-white/5">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-white/70 text-xs font-medium">{sb.name}</span>
                    <Badge variant="info" className="text-[10px]">Not measured</Badge>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <span className="text-[10px] text-white/30">CPU: <span className="text-xs text-white/50">—</span></span>
                    <span className="text-[10px] text-white/30">Memory: <span className="text-xs text-white/50">—</span></span>
                  </div>
                  <p className="text-[10px] text-white/20 mt-1.5">
                    Not reported — would require {sb.need}.
                  </p>
                </div>
              ))}
              <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5 flex items-center justify-between">
                <span className="text-xs text-white/50">Permissions</span>
                <span className="text-xs font-mono text-white/70">—</span>
              </div>
              <p className="text-[10px] text-white/20">
                Not reported — /api/security/status (security.py:57-71) returns
                kill-switch state only; a granted-permission count would have to
                come from a permission registry it does not carry.
              </p>
              <div className="p-3 rounded-lg bg-white/[0.02] border border-white/5 flex items-center justify-between">
                <span className="text-xs text-white/50">Active Rules</span>
                <span className="text-xs font-mono text-white/70">—</span>
              </div>
              <p className="text-[10px] text-white/20">
                Not reported — a count of enabled rules would require a rules
                listing; /api/security/status carries no rule inventory.
              </p>
            </div>
          </ChartCard>

          <ChartCard
            title="Permission Rules"
            subtitle="Sandbox permissions — not instrumented"
          >
            {/* The GRANT/DENY table was a hardcoded literal, not a policy read
                from anywhere: it asserted that shell execution and network access
                are granted to the executor and browser, and that the engine
                cannot write /etc, with no policy file behind it. Displaying a
                permission grant that was never read is worse than showing none,
                so this names the missing source instead. */}
            <p className="text-xs text-white/35 leading-relaxed border border-dashed border-white/10 rounded-lg px-3 py-3">
              Not measured. No endpoint returns a permission policy, so no rule
              can be shown as granted or denied. The engine&apos;s permission gate
              would need to expose its active rules (e.g. a
              <span className="font-mono"> GET /api/security/permissions</span>{" "}
              returning each rule, its scope, and its effective action) before any
              GRANT or DENY shown here would be a fact rather than a guess.
            </p>
          </ChartCard>
        </div>
      </div>
    </div>
  );
}

export default function SecurityPage() {
  return (
    <ErrorBoundary>
      <SecurityContent />
    </ErrorBoundary>
  );
}
