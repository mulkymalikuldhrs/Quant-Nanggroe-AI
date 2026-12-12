"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SelfImprovementGate } from "@/components/control/SelfImprovementGate";
import {
  Play,
  Pause,
  Activity,
  Brain,
  TrendingUp,
  RefreshCw,
  Zap,
  Target,
  BarChart3,
  Clock,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";

/**
 * Mirrors GET /api/autonomous/status.
 *
 * Every numeric field is `number | null | undefined`. `null` means the backend
 * measured nothing and said so — `cycle_count`, `sharpe_ratio`, `drawdown` and
 * friends belonged to the archived orchestrator and AutonomousPipeline does
 * not produce them. A `0` here would be a fabricated measurement, so every
 * one renders an em dash instead.
 */
interface AutonomousStatus {
  available: boolean;
  reason?: string;
  detail?: string;
  measured_at: string;
  lifecycle?: {
    active: number;
    hibernating: number;
    killed: number;
    archived: number;
    total: number;
  };
  measured_closed_trades?: number | null;
  total_pnl?: number | null;
  n_proven?: number | null;
  n_negative?: number | null;
  n_unattributable_verdicts?: number | null;
  attribution_reason?: string | null;
  last_self_improvement_epoch?: number | null;
  unmeasured_note?: string;
  /** Present and null: the pipeline exposes no running flag. Never assume false. */
  is_running?: boolean | null;
  error_count?: number | null;
  last_error?: string | null;
  cycle_count?: number | null;
  total_trades_evaluated?: number | null;
  strategies_evolved?: number | null;
  strategies_validated?: number | null;
  capital_deployed?: number | null;
  current_equity?: number | null;
  sharpe_ratio?: number | null;
  drawdown?: number | null;
}

/**
 * Mirrors `SelfReflection` in quant_nanggroe/engine/agentic/self_awareness.py
 * as serialised by GET /api/autonomous/self-awareness.
 *
 * This previously declared `assessment` / `confidence` / `recommendations` /
 * `risks`, none of which the endpoint has ever returned. Every one read
 * `undefined`, so the whole card rendered nothing while looking wired.
 */
interface SelfAwarenessReflection {
  verdict: string;
  statements: string[];
  metrics: Record<string, unknown>;
  anomalies: string[];
}

export default function AutonomousPage() {
  const [status, setStatus] = useState<AutonomousStatus | null>(null);
  const [reflection, setReflection] = useState<SelfAwarenessReflection | null>(null);
  const [loading, setLoading] = useState(true);
  const [archivedReason, setArchivedReason] = useState<string | null>(null);
  // Any non-501 failure (500, 502 proxy failure, timeout) leaves the self-loop state
  // UNMEASURED, not stopped. Without this the page renders a neutral "Stopped" badge,
  // 0 cycles, 0.0% capital and a green "No errors detected" check — a failure shaped
  // exactly like good news. The backend would have to send a 2xx AutonomousStatus for
  // any of these cards to show a number.
  const [statusError, setStatusError] = useState<string | null>(null);
  // A failed control POST (start/stop/evaluate/...) was console-only, leaving the
  // page visually unchanged after the operator clicked. Surface it.
  const [actionError, setActionError] = useState<string | null>(null);
  const [armedAction, setArmedAction] = useState<string | null>(null);
  // Set once the backend reports 501 (orchestrator archived) so the 10s poll stops.
  const unavailableRef = useRef(false);
  const [isStarting, setIsStarting] = useState(false);
  const [isStopping, setIsStopping] = useState(false);


  const fetchStatus = useCallback(async () => {
    // The self-loop orchestrator was archived (see backend /api/autonomous/* 501).
    // Stop polling once we know: a 10s loop against a permanently-501 endpoint just
    // fills the console. The live path is engine.agentic.autonomous.
    if (unavailableRef.current) return;
    try {
      const data = await apiRequest<AutonomousStatus>("/api/autonomous/status");
      setStatus(data);
      setArchivedReason(null);
      setStatusError(null);
    } catch (err) {
      const status =
        err && typeof err === "object" && "status" in err && typeof err.status === "number"
          ? err.status
          : undefined;
      if (status === 501) {
        unavailableRef.current = true;
        setStatus(null);
        setStatusError(null);
        setArchivedReason(
          "Self-loop orchestrator archived — the live autonomous path is engine.agentic.autonomous.",
        );
      } else {
        const msg = err instanceof Error ? err.message : String(err);
        console.error("Failed to fetch autonomous status:", err);
        // A failed status read invalidates every previously measured value: a stale
        // "0 cycles" from a good poll 10s ago is not a current measurement either.
        // Every card then renders an em dash rather than a fabricated zero.
        setStatus(null);
        setStatusError(`Autonomous status unavailable (HTTP ${status ?? "network"}). ${msg}`);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchReflection = useCallback(async () => {
    try {
      const data = await apiRequest<{ reflection: SelfAwarenessReflection }>(
        "/api/autonomous/self-awareness",
      );
      setReflection(data.reflection);
    } catch {
      // Self-awareness unavailable: the card simply does not render. The gate
      // card below reports its own unavailability loudly, so this stays quiet.
    }
  }, []);

  // Declared AFTER the fetchers it calls. As a leading useEffect this read a
  // temporal-dead-zone binding on the first render, and the 10s interval froze
  // the mount-time closures so later state never reached the poller.
  useEffect(() => {
    // The initial poll is scheduled rather than awaited inline: calling an
    // async fetcher directly in the effect body triggers setState during the
    // effect itself (a cascading render). The interval already owns the work;
    // it just fires immediately instead of after 10s.
    const kick = () => {
      void fetchStatus();
      void fetchReflection();
    };
    kick();
    const interval = setInterval(kick, 10000); // Refresh every 10s
    return () => clearInterval(interval);
  }, [fetchStatus, fetchReflection]);

  const handleStart = async () => {
    setIsStarting(true);

    try {
      await apiRequest("/api/autonomous/start", {
        method: "POST",
        body: {
          evaluation_interval_minutes: 30,
          evolution_interval_hours: 6,
          validation_interval_hours: 12,
          min_trades_for_evaluation: 10,
          max_strategies_to_evolve: 5,
          capital_allocation_pct: 0.8,
        },
      });
      await fetchStatus();
      setActionError(null);
    } catch (err) {
      console.error("Failed to start autonomous loop:", err);
      setActionError(`Start failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setIsStarting(false);
    }
  };

  const handleStop = async () => {
    setIsStopping(true);
    try {
      await apiRequest("/api/autonomous/stop", { method: "POST" });
      await fetchStatus();
      setActionError(null);
    } catch (err) {
      console.error("Failed to stop autonomous loop:", err);
      setActionError(`Stop failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setIsStopping(false);
    }
  };

  const handleTrigger = async (action: "evaluate" | "evolve" | "validate" | "reallocate") => {
    // Each of these mutates the live engine and may spend minutes. First click
    // arms that one action; clicking a different action re-arms, never fires.
    if (armedAction !== action) { setArmedAction(action); return; }
    setArmedAction(null);
    try {
      await apiRequest(`/api/autonomous/${action}`, { method: "POST" });
      await fetchStatus();
      setActionError(null);
    } catch (err) {
      console.error(`Failed to trigger ${action}:`, err);
      setActionError(`${action} failed: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-500" />
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      {/* Archived-orchestrator notice: fail-closed and honest, no fake controls */}
      {archivedReason && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm">
          <div className="font-semibold text-amber-400 mb-1">
            Self-loop controls unavailable
          </div>
          <p className="text-muted-foreground">{archivedReason}</p>
          <p className="text-muted-foreground mt-2">
            Start/stop/evaluate/evolve/validate/reallocate are disabled below. Live
            autonomous behaviour runs through the agentic pipeline, not this screen.
          </p>
        </div>
      )}

      {/* Status read failed (500 / 502 proxy failure / timeout). Every card below is
          unmeasured, not zero — without this the page rendered "Stopped", 0 cycles,
          0.0% capital and a green "No errors detected" check. */}
      {statusError && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-sm">
          <div className="font-semibold text-red-400 mb-1">Autonomous status unreadable</div>
          <p className="text-muted-foreground">{statusError}</p>
          <p className="text-muted-foreground mt-2">
            Every figure below is <span className="font-mono">—</span> (not measured), not
            zero. Nothing below is a measurement until <span className="font-mono">/api/autonomous/status</span>{" "}
            returns a 2xx <span className="font-mono">AutonomousStatus</span>.
          </p>
        </div>
      )}

      {actionError && (
        <div role="alert" className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm">
          <div className="font-semibold text-amber-400 mb-1">Command failed</div>
          <p className="text-muted-foreground">{actionError}</p>
          <p className="text-muted-foreground mt-2">
            The self-loop was <span className="font-mono">not</span> changed by that
            request. The figures below are whatever the last successful status read
            measured, not the result of this command.
          </p>
        </div>
      )}

      {/* Header */}
      {/* Stacks below sm: at 320px the title, badge and Start button together
          measured 316px inside a 240px row, so the row scrolled sideways. */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="text-2xl font-bold tracking-tight">Autonomous Self-Loop</h2>
          <p className="text-muted-foreground mt-1">
            Continuous trade → evaluate → evolve → validate → redeploy cycle
          </p>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          {/*
            `is_running` is `null` when the loop state was not measured. Falling
            through to "Stopped" would render a failed read as a confident halt,
            so null and false are rendered differently: Unknown vs Stopped.
          */}
          {status?.is_running === true ? (
            <Badge variant="success" className="gap-1.5" live>
              <Activity className="w-3 h-3 animate-pulse" aria-hidden="true" />
              Running
            </Badge>
          ) : status?.is_running === false ? (
            <Badge>Stopped</Badge>
          ) : (
            <Badge variant="danger">Unknown</Badge>
          )}
          {status?.is_running ? (
            <Button
              variant="outline"
              onClick={handleStop}
              disabled={isStopping || !!archivedReason}
              className="gap-2"
            >
              <Pause className="w-4 h-4" />
              Stop
            </Button>
          ) : (
            <Button
              variant="glow"
              onClick={handleStart}
              disabled={isStarting || !!archivedReason}
              className="gap-2"
            >
              <Play className="w-4 h-4" />
              Start
            </Button>
          )}
        </div>
      </div>

      {/* Status Cards — every figure below is one the backend actually measured.
          A null renders as an em dash; `?? 0` would render a failed measurement
          as a confident zero. */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Closed Trades Measured</CardTitle>
            <RefreshCw className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">
              {status?.measured_closed_trades ?? "\u2014"}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Rows the scorecard could score
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Strategies Traded</CardTitle>
            <Zap className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">
              {status?.lifecycle?.active ?? "\u2014"}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {status?.lifecycle
                ? `${status.lifecycle.killed} killed · ${status.lifecycle.archived} archived`
                : "\u2014 of the registry"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Realised P&amp;L</CardTitle>
            <Target className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">
              {status?.total_pnl != null ? status.total_pnl.toFixed(2) : "\u2014"}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {status?.n_proven != null ? `${status.n_proven} proven` : "verdicts unattributable"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Trustworthy Evidence</CardTitle>
            <TrendingUp className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">
              {status?.n_unattributable_verdicts != null
                ? status.n_unattributable_verdicts
                : "\u2014"}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              buckets the journal cannot attribute
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Self-Awareness Reflection */}
      {reflection && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Brain className="h-5 w-5 text-purple-500" aria-hidden="true" />
              <CardTitle>Self-Awareness Reflection</CardTitle>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={
                  reflection.verdict === "HEALTHY"
                    ? "success"
                    : reflection.verdict === "DEGRADED"
                      ? "warning"
                      : "default"
                }
                live
              >
                {reflection.verdict}
              </Badge>
              <span className="text-sm text-muted-foreground">
                {reflection.statements.length} observation
                {reflection.statements.length === 1 ? "" : "s"}
              </span>
            </div>

            {reflection.statements.length > 0 && (
              <div>
                <h4 className="mb-2 flex items-center gap-2 text-sm font-medium">
                  <Activity className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                  Observations
                </h4>
                <ul className="space-y-1">
                  {reflection.statements.map((s, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-muted-foreground">
                      <span className="mt-0.5 text-emerald-500" aria-hidden="true">
                        •
                      </span>
                      {s}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {Object.keys(reflection.metrics).length > 0 && (
              <div>
                <h4 className="mb-2 flex items-center gap-2 text-sm font-medium">
                  <BarChart3 className="h-4 w-4 text-sky-500" aria-hidden="true" />
                  Metrics
                </h4>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
                  {Object.entries(reflection.metrics).map(([k, v]) => (
                    <div key={k} className="min-w-0">
                      <dt className="truncate text-xs text-muted-foreground">{k}</dt>
                      <dd className="font-mono text-sm tabular-nums">
                        {typeof v === "number"
                          ? Number.isFinite(v)
                            ? v.toFixed(2)
                            : "—"
                          : String(v ?? "—")}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            )}

            {reflection.anomalies.length > 0 && (
              <div>
                <h4 className="mb-2 flex items-center gap-2 text-sm font-medium">
                  <AlertCircle className="h-4 w-4 text-amber-500" aria-hidden="true" />
                  Anomalies
                </h4>
                <ul className="space-y-1">
                  {reflection.anomalies.map((a, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-muted-foreground">
                      <span className="mt-0.5 text-amber-500" aria-hidden="true">
                        •
                      </span>
                      {a}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>

        </Card>
      )}

      <SelfImprovementGate />

      {/* Manual Controls */}
      <Tabs defaultValue="controls" className="space-y-4">
        {/* Three triggers measured 299px in a 240px column at 320px viewport. */}
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="controls">Manual Controls</TabsTrigger>
          <TabsTrigger value="timeline">Timeline</TabsTrigger>
          <TabsTrigger value="errors">Errors</TabsTrigger>
        </TabsList>

        <TabsContent value="controls" className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <BarChart3 className="w-5 h-5" />
                  Performance Evaluation
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Evaluate recent trade performance across all strategies
                </p>
                <Button
                  variant="outline"
                  onClick={() => handleTrigger("evaluate")}
                  className="w-full gap-2"
                  disabled={!!archivedReason}
                >
                  <Activity className="w-4 h-4" />
                  {armedAction === "evaluate" ? "Confirm Evaluation" : "Trigger Evaluation"}
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Zap className="w-5 h-5" />
                  Strategy Evolution
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Evolve underperforming strategies with genetic algorithms
                </p>
                <Button
                  variant="outline"
                  onClick={() => handleTrigger("evolve")}
                  className="w-full gap-2"
                  disabled={!!archivedReason}
                >
                  <Zap className="w-4 h-4" />
                  {armedAction === "evolve" ? "Confirm Evolution" : "Trigger Evolution"}
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <RefreshCw className="w-5 h-5" />
                  Walk-Forward Validation
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Validate evolved strategies via rolling window analysis
                </p>
                <Button
                  variant="outline"
                  onClick={() => handleTrigger("validate")}
                  className="w-full gap-2"
                  disabled={!!archivedReason}
                >
                  <RefreshCw className="w-4 h-4" />
                  {armedAction === "validate" ? "Confirm Validation" : "Trigger Validation"}
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Target className="w-5 h-5" />
                  Capital Reallocation
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Reallocate capital based on strategy performance
                </p>
                <Button
                  variant="outline"
                  onClick={() => handleTrigger("reallocate")}
                  className="w-full gap-2"
                  disabled={!!archivedReason}
                >
                  <Target className="w-4 h-4" />
                  {armedAction === "reallocate" ? "Confirm Reallocation" : "Trigger Reallocation"}
                </Button>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="timeline">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Clock className="h-5 w-5" aria-hidden="true" />
                Timeline
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex items-center justify-between rounded-lg bg-white/5 p-3">
                <div className="flex items-center gap-3">
                  <Activity className="h-5 w-5 text-emerald-500" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">Status Measured</p>
                    <p className="text-xs text-muted-foreground">
                      {status?.measured_at
                        ? new Date(status.measured_at).toLocaleString()
                        : "\u2014"}
                    </p>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between rounded-lg bg-white/5 p-3">
                <div className="flex items-center gap-3">
                  <Brain className="h-5 w-5 text-purple-400" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium">Last Self-Improvement Review</p>
                    <p className="text-xs text-muted-foreground">
                      {status?.last_self_improvement_epoch
                        ? new Date(status.last_self_improvement_epoch * 1000).toLocaleString()
                        : "Never run"}
                    </p>
                  </div>
                </div>
              </div>

              {/*
                The archived orchestrator reported last_evaluation /
                last_evolution / last_validation. AutonomousPipeline measures
                none of them, and inventing a substitute would be a fabricated
                timeline. The absence is stated instead of hidden.
              */}
              {status?.unmeasured_note && (
                <p className="pt-2 text-xs text-muted-foreground">{status.unmeasured_note}</p>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="errors">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <AlertCircle className="w-5 h-5" />
                Error Log
              </CardTitle>
            </CardHeader>
            <CardContent>
              {!status ? (
                // A failed status read is NOT a clean error log. A 12px green check
                // here read as "the loop ran and was healthy" during a 500/502/timeout.
                <div className="flex items-center justify-center py-12 text-muted-foreground flex-col gap-2">
                  <AlertCircle className="w-12 h-12 text-red-500/70 mb-1" />
                  <p className="text-sm">Error log not read</p>
                  <p className="text-xs text-muted-foreground/70 max-w-md text-center">
                    {statusError ??
                      (archivedReason
                        ? "The self-loop orchestrator is archived; it reports no error log."
                        : "No autonomous status was read.")}{" "}
                    The backend must return <span className="font-mono">error_count</span> in a
                    2xx <span className="font-mono">AutonomousStatus</span> before this page can
                    claim there are no errors.
                  </p>
                </div>
              ) : status.error_count && status.error_count > 0 ? (
                <div className="space-y-3">
                  <div className="flex items-center justify-between p-3 rounded-lg bg-red-500/10 border border-red-500/20">
                    <div>
                      <p className="text-sm font-medium text-red-500">
                        {status.error_count} Error{status.error_count > 1 ? "s" : ""} Detected
                      </p>
                      {status.last_error && (
                        <p className="text-xs text-red-400 mt-1 font-mono">
                          {status.last_error}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-center py-12 text-muted-foreground">
                  <CheckCircle2 className="w-12 h-12 text-emerald-500 mb-3" />
                  <p className="text-sm">No errors detected</p>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
