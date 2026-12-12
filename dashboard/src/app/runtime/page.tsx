"use client";
export const dynamic = "force-dynamic";

/**
 * Runtime probes — the process-side truth that `/qna-status` does not carry.
 *
 * `/api/system/health` answers "which components are healthy, degraded or
 * unhealthy, and what should a human do about it"; `/ready` and `/live` are
 * the orchestration contracts; `/metrics` is the Prometheus exposition.
 *
 * Deliberately NOT called from this page:
 *   - GET /api/system/symbols attaches to the MT5 terminal.
 *   - GET /api/system/guardian runs network probes and can take ~1 minute.
 * Both remain reachable through API Explorer, where invoking them is an
 * explicit operator action rather than a page-load side effect.
 */

import { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, Gauge, HeartPulse, RefreshCw, Server } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { systemApi } from "@/lib/api-client";
import type { SystemProbeHealth, SystemProbeLive, SystemProbeReady } from "@/lib/api-client";
import { cn } from "@/lib/utils";

type ProbeState = "loading" | "ok" | "error";

interface Loadable<T> {
  state: ProbeState;
  data: T | null;
  error: string | null;
}

function idle<T>(): Loadable<T> {
  return { state: "loading", data: null, error: null };
}

const statusVariant: Record<string, "success" | "danger" | "warning" | "default"> = {
  healthy: "success",
  degraded: "warning",
  unhealthy: "danger",
};

function formatUptime(seconds: number | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  const total = Math.max(0, Math.floor(seconds));
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m ${total % 60}s`;
}

function errorMessage(endpoint: string, error: unknown): string {
  const detail = error instanceof Error ? error.message : String(error);
  return `GET ${endpoint} failed — measurement UNKNOWN (${detail})`;
}

function ProbeError({ message }: { message: string }) {
  return (
    <p role="alert" className="text-xs text-amber-400 flex items-start gap-1.5">
      <AlertCircle className="w-3.5 h-3.5 mt-0.5 flex-shrink-0" />
      {message}
    </p>
  );
}

function LoadingLine() {
  return <p className="text-xs text-white/30">measuring…</p>;
}

export default function RuntimePage() {
  const [health, setHealth] = useState<Loadable<SystemProbeHealth>>(idle);
  const [ready, setReady] = useState<Loadable<SystemProbeReady>>(idle);
  const [live, setLive] = useState<Loadable<SystemProbeLive>>(idle);
  const [metrics, setMetrics] = useState<Loadable<string>>(idle);
  const [refreshing, setRefreshing] = useState(false);

  const loadHealth = useCallback(async () => {
    setHealth(idle<SystemProbeHealth>());
    try {
      setHealth({ state: "ok", data: await systemApi.getHealth(), error: null });
    } catch (e) {
      setHealth({ state: "error", data: null, error: errorMessage("/api/system/health", e) });
    }
  }, []);

  const loadReady = useCallback(async () => {
    setReady(idle<SystemProbeReady>());
    try {
      setReady({ state: "ok", data: await systemApi.getReady(), error: null });
    } catch (e) {
      setReady({ state: "error", data: null, error: errorMessage("/api/system/ready", e) });
    }
  }, []);

  const loadLive = useCallback(async () => {
    setLive(idle<SystemProbeLive>());
    try {
      setLive({ state: "ok", data: await systemApi.getLive(), error: null });
    } catch (e) {
      setLive({ state: "error", data: null, error: errorMessage("/api/system/live", e) });
    }
  }, []);

  const loadMetrics = useCallback(async () => {
    setMetrics(idle<string>());
    try {
      setMetrics({ state: "ok", data: await systemApi.getMetrics(), error: null });
    } catch (e) {
      setMetrics({ state: "error", data: null, error: errorMessage("/api/system/metrics", e) });
    }
  }, []);

  const loadAll = useCallback(() => {
    setRefreshing(true);
    void Promise.all([loadHealth(), loadReady(), loadLive(), loadMetrics()]).finally(() =>
      setRefreshing(false),
    );
  }, [loadHealth, loadReady, loadLive, loadMetrics]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const components = health.data?.components ?? [];
  const degraded = components.filter((c) => c.status === "degraded").length;
  const unhealthy = components.filter((c) => c.status === "unhealthy").length;

  const metricLines = (metrics.data ?? "").split("\n");
  const metricSeries = metricLines.filter((line) => line && !line.startsWith("#")).length;
  const metricTypes = metricLines.filter((line) => line.startsWith("# TYPE ")).length;

  return (
    <div className="space-y-4 animate-slide-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <HeartPulse className="w-5 h-5 text-emerald-400" />
            Runtime Probes
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            Component health · readiness · liveness · Prometheus metrics
          </p>
        </div>
        <Button variant="ghost" size="sm" className="h-7 px-2 text-white/40" onClick={loadAll} disabled={refreshing}>
          <RefreshCw className={cn("w-3.5 h-3.5", refreshing && "animate-spin")} />
          <span className="ml-1.5 text-xs">Refresh</span>
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Gauge className="w-4 h-4 text-white/40" />
              Health
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {health.state === "loading" && <LoadingLine />}
            {health.state === "error" && <ProbeError message={health.error ?? "unknown"} />}
            {health.data && (
              <>
                <div className="flex items-center gap-2">
                  <Badge variant={statusVariant[health.data.status] ?? "default"}>
                    {health.data.status.toUpperCase()}
                  </Badge>
                  <span className="text-xs text-white/40">v{health.data.version}</span>
                </div>
                <p className="text-xs text-white/50">
                  {components.length} component(s): {degraded} degraded, {unhealthy} unhealthy
                </p>
                <p className="text-[11px] text-white/30 font-mono">
                  uptime {formatUptime(health.data.uptime_seconds)} · {health.data.timestamp}
                </p>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Server className="w-4 h-4 text-white/40" />
              Readiness
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {ready.state === "loading" && <LoadingLine />}
            {ready.state === "error" && <ProbeError message={ready.error ?? "unknown"} />}
            {ready.data && (
              <>
                <Badge variant={ready.data.ready ? "success" : "danger"}>
                  {ready.data.ready ? "READY" : "NOT READY"}
                </Badge>
                <div className="space-y-1">
                  {Object.entries(ready.data.checks).map(([name, status]) => (
                    <div key={name} className="flex items-center justify-between gap-2 text-xs">
                      <span className="text-white/60 font-mono">{name}</span>
                      <Badge variant={statusVariant[status] ?? "default"}>{status}</Badge>
                    </div>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Activity className="w-4 h-4 text-white/40" />
              Liveness
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {live.state === "loading" && <LoadingLine />}
            {live.state === "error" && <ProbeError message={live.error ?? "unknown"} />}
            {live.data && (
              <>
                <Badge variant={live.data.alive ? "success" : "danger"}>
                  {live.data.alive ? "ALIVE" : "DEAD"}
                </Badge>
                <p className="text-xs text-white/50">
                  process uptime {formatUptime(live.data.uptime_seconds)}
                </p>
                <p className="text-[11px] text-white/30 font-mono">{live.data.timestamp}</p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Health components</CardTitle>
          <p className="text-xs text-white/40">
            A component that is not healthy states its own remediation; a registered
            fix is applied only from API Explorer or Doctor, never by viewing this page.
          </p>
        </CardHeader>
        <CardContent>
          {health.state === "loading" && <LoadingLine />}
          {health.state === "error" && <ProbeError message={health.error ?? "unknown"} />}
          {health.data && components.length === 0 && (
            <p className="text-xs text-white/30">No components reported.</p>
          )}
          {components.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-white/40 text-[11px] uppercase tracking-wider">
                    <th className="text-left py-2 pr-3 font-medium">Component</th>
                    <th className="text-left py-2 pr-3 font-medium">Status</th>
                    <th className="text-right py-2 pr-3 font-medium">Latency</th>
                    <th className="text-left py-2 font-medium">Detail / remediation</th>
                  </tr>
                </thead>
                <tbody>
                  {components.map((component) => (
                    <tr key={component.name} className="border-t border-white/[0.04] align-top">
                      <td className="py-2 pr-3 font-mono text-white/80">{component.name}</td>
                      <td className="py-2 pr-3">
                        <Badge variant={statusVariant[component.status] ?? "default"}>
                          {component.status.toUpperCase()}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-xs text-white/40">
                        {component.latency_ms.toFixed(1)} ms
                      </td>
                      <td className="py-2 text-xs text-white/50">
                        {component.message || "—"}
                        {component.remediation && (
                          <span className="block text-amber-400/80 mt-0.5">
                            {component.remediation}
                            {component.fix_id ? ` (fix: ${component.fix_id})` : ""}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Prometheus metrics</CardTitle>
          <p className="text-xs text-white/40">
            Raw exposition from GET /api/system/metrics. First 120 lines shown; the
            endpoint remains the complete source.
          </p>
        </CardHeader>
        <CardContent className="space-y-2">
          {metrics.state === "loading" && <LoadingLine />}
          {metrics.state === "error" && <ProbeError message={metrics.error ?? "unknown"} />}
          {metrics.data && (
            <>
              <p className="text-xs text-white/50">
                {metricSeries} series · {metricTypes} metric type(s) · {metrics.data.length} bytes
              </p>
              <pre className="max-h-80 overflow-auto rounded-lg bg-black/40 border border-white/[0.06] p-3 text-[11px] leading-relaxed text-white/60">
                {metricLines.slice(0, 120).join("\n")}
              </pre>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
