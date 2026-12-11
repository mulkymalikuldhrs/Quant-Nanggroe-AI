"use client";

import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Brain, RefreshCw, Play, AlertCircle, Archive, Wrench, Trash2, CheckCircle2 } from "lucide-react";

/** Mirrors `StrategyDecision.to_dict()` in engine/agentic/self_improvement.py. */
interface StrategyDecision {
  strategy: string;
  decision: string;
  reason: string;
  verdict: string;
  n_trades: number;
  expectancy: number | null;
  tune_attempts: number;
  promoted: boolean;
  baseline_metric: number | null;
  mutated_metric: number | null;
  timestamp: string;
}

/** Mirrors `ReviewResult.to_dict()` plus the fields the pipeline adds. */
interface ReviewResult {
  reviewed: number;
  kept: number;
  tuned: number;
  killed: number;
  archived: number;
  skipped: number;
  decisions: StrategyDecision[];
  ran: boolean;
  last_review_epoch?: number | null;
}

/** Mirrors GET /api/autonomous/self-improvement. */
interface GateStanding {
  available: boolean;
  reason?: string;
  detail?: string;
  interval_seconds?: number;
  last_review_epoch?: number | null;
  never_reviewed?: boolean;
  next_review_epoch?: number;
  seconds_until_due?: number;
}

const DECISION_STYLE: Record<string, { variant: "success" | "warning" | "danger" | "info" | "default"; icon: typeof CheckCircle2 }> = {
  KEEP: { variant: "success", icon: CheckCircle2 },
  TUNE: { variant: "info", icon: Wrench },
  KILL: { variant: "danger", icon: Trash2 },
  ARCHIVE: { variant: "warning", icon: Archive },
};

function formatDue(seconds: number | null): string {
  // An absent countdown is unknown, not "due now" — a measured 0 is due now.
  if (seconds === null) return "schedule not reported";
  if (!Number.isFinite(seconds) || seconds <= 0) return "due now";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h`;
  return `${Math.floor(seconds % 3600)}m`;
}

export function SelfImprovementGate() {
  const [standing, setStanding] = useState<GateStanding | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReviewResult | null>(null);
  const [running, setRunning] = useState(false);

  const fetchStanding = useCallback(async () => {
    try {
      const data = await apiRequest<GateStanding>("/api/autonomous/self-improvement");
      setStanding(data);
      setError(null);
    } catch (err) {
      setStanding(null);
      setError(
        `Gate status unavailable: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Scheduled, not awaited inline: an async fetcher invoked directly in the
    // effect body sets state during the effect (a cascading render).
    const kick = () => void fetchStanding();
    kick();
    const t = setInterval(kick, 30000);
    return () => clearInterval(t);
  }, [fetchStanding]);

  const runNow = async () => {
    setRunning(true);
    try {
      const data = await apiRequest<ReviewResult>("/api/autonomous/self-improvement/review", {
        method: "POST",
        body: { force: true },
      });
      setResult(data);
      setError(null);
      await fetchStanding();
    } catch (err) {
      setError(`Review failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setRunning(false);
    }
  };

  if (loading) {
    return (
      <Card aria-busy="true" aria-label="Loading self-improvement gate">
        <CardHeader>
          <CardTitle>Self-Improvement Gate</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-4 w-64" />
        </CardContent>
      </Card>
    );
  }

  if (error) {
    return (
      <Card className="border-destructive/40">
        <CardHeader>
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-destructive" aria-hidden="true" />
            <CardTitle>Self-Improvement Gate</CardTitle>
          </div>
        </CardHeader>
        <CardContent>
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        </CardContent>
      </Card>
    );
  }

  if (!standing?.available) {
    return (
      <Card className="border-amber-500/40">
        <CardHeader>
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-amber-500" aria-hidden="true" />
            <CardTitle>Self-Improvement Gate</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm font-medium text-amber-500">Gate unavailable</p>
          <p className="text-sm text-muted-foreground">{standing?.detail ?? "Unknown reason."}</p>
          {standing?.reason && (
            <p className="break-words font-mono text-xs text-muted-foreground">{standing.reason}</p>
          )}
        </CardContent>
      </Card>
    );
  }

  // `?? 0` fed `formatDue` a zero, which it renders as "due now". A payload
  // that omits the countdown is unknown, not due — and "due now" on a badge
  // next to a "Run review now" button invites a pointless expensive review.
  const dueIn = standing.seconds_until_due ?? null;
  const never = standing.never_reviewed ?? false;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Brain className="h-5 w-5 text-purple-500" aria-hidden="true" />
            <CardTitle>Self-Improvement Gate</CardTitle>
            <Badge variant={never ? "warning" : "info"} live>
              {never ? "never run" : `next in ${formatDue(dueIn)}`}
            </Badge>
          </div>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={fetchStanding}
              aria-label="Refresh gate status"
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button size="sm" onClick={runNow} disabled={running}>
              <Play className="h-4 w-4" aria-hidden="true" />
              {running ? "Reviewing…" : "Run review now"}
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {result?.ran && (
          <>
            {/* Without this the review result is silent to a screen reader: the
                button's press resolves into new content that nothing announces. */}
            <p role="status" className="sr-only">
              Review complete. {result.reviewed} reviewed, {result.kept} kept,{" "}
              {result.tuned} tuned, {result.killed} killed, {result.archived} archived,{" "}
              {result.skipped} skipped.
            </p>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-6">
              {(
                [
                  ["Reviewed", result.reviewed],
                  ["Kept", result.kept],
                  ["Tuned", result.tuned],
                  ["Killed", result.killed],
                  ["Archived", result.archived],
                  ["Skipped", result.skipped],
                ] as const
              ).map(([label, value]) => (
                <div key={label} className="rounded-md border border-border/50 px-3 py-2">
                  <dt className="text-xs text-muted-foreground">{label}</dt>
                  <dd className="text-lg font-semibold tabular-nums">{value}</dd>
                </div>
              ))}
            </dl>

            {result.decisions.length === 0 ? (
              <p role="status" className="text-sm text-muted-foreground">
                No strategy was actioned. Every candidate was skipped — most often because the
                journal rows cannot be attributed to a specific strategy.
              </p>
            ) : (
              <ul className="divide-y divide-border/50">
                {result.decisions.map((d) => {
                  const style = DECISION_STYLE[d.decision] ?? {
                    variant: "default" as const,
                    icon: AlertCircle,
                  };
                  const Icon = style.icon;
                  return (
                    <li key={d.strategy} className="flex flex-col gap-1 py-2 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <span className="font-mono text-sm">{d.strategy}</span>
                        <p className="text-xs text-muted-foreground">{d.reason}</p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="text-xs text-muted-foreground tabular-nums">
                          n={d.n_trades}
                          {d.tune_attempts > 0 && ` · attempt ${d.tune_attempts}`}
                        </span>
                        <Badge variant={style.variant} live>
                          <Icon className="h-3 w-3" aria-hidden="true" />
                          {d.decision}
                        </Badge>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </>
        )}

        {!result?.ran && (
          <p className="text-sm text-muted-foreground">
            No review has been run in this session. The gate runs automatically from the trading
            cycle once a week has elapsed, or on demand above.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
