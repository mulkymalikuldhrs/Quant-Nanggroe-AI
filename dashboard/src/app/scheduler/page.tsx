"use client";
export const dynamic = "force-dynamic";

/**
 * Scheduler — the four /api/scheduler endpoints, and nothing invented.
 *
 * Envelope discipline (this is the whole point of the page):
 *   GET  /api/scheduler/status  → routes/scheduler.py:15-28 returns THREE bodies:
 *       {running:false, reason:"not started"}                 — never started
 *       {running:bool, interval_minutes:n, symbols:[...]|null}
 *       {running:false, error:"..."}                          — handler swallowed an exception
 *   POST /start, /stop  → {status:"started"|"stopped"|"error", ...}
 *   POST /cycle          → {total, success_count, results:[...]}
 *
 * A 200 carrying `error` is a FAILURE. It is rendered as a failure, never as an
 * idle scheduler — the exact "backend-down looks like waiting" bug.
 *
 * TIMESTAMPS ARE NOT REPORTED. Neither the route nor PipelineScheduler records a
 * last-run or next-due time, and no endpoint in the 179-path OpenAPI exposes one.
 * Those cells render "—" (not reported). They are NOT computed from interval_minutes,
 * because a next-due time derived from an unmeasured start is a fabrication.
 */

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CalendarClock,
  ListChecks,
  Play,
  RefreshCw,
  Square,
  Zap,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartCard } from "@/components/shared/chart-card";
import { schedulerApi } from "@/lib/api-client";
import type { PipelineCycleResult, RetryFlattenResponse, SchedulerControlResponse, SessionFlattenState } from "@/lib/api-client";

/** Rendered wherever the backend sent no value. Never a 0, never a blank. */
const NOT_REPORTED = "—";

interface ActionResult {
  ok: boolean;
  label: string;
  message: string;
}

export default function SchedulerPage() {
  const [status, setStatus] = useState<{
    running: boolean;
    interval_minutes?: number;
    symbols?: string[] | null;
    reason?: string;
    error?: string;
  } | null>(null);

  /** Request-level failure (network/5xx/throw). Distinct from an in-envelope error. */
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState<ActionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastCycle, setLastCycle] = useState<PipelineCycleResult | null>(null);
  const [flatten, setFlatten] = useState<SessionFlattenState | null>(null);
  const [flattenError, setFlattenError] = useState<string | null>(null);
  const [flattenAction, setFlattenAction] = useState<ActionResult | null>(null);

  const loadFlatten = useCallback(async () => {
    try {
      setFlatten(await schedulerApi.getSessionFlatten());
      setFlattenError(null);
    } catch (e) {
      // A 503 ("no session-flatten state") or 401 is a FAILED read, not an
      // empty book: clear the record so stale state cannot read as current.
      setFlatten(null);
      setFlattenError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const next = await schedulerApi.getStatus();
      setStatus(next);
      setLoadError(null);
    } catch (e) {
      // Data is cleared so a failed refresh can never leave stale "RUNNING" on screen.
      setStatus(null);
      setLoadError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
    await loadFlatten();
  }, [loadFlatten]);

  useEffect(() => {
    void load();
  }, [load]);

  // ── Envelope classification ────────────────────────────────────────────
  // `error` is a failure the handler swallowed. It outranks `reason`: a scheduler
  // that threw is not "not started".
  const envelopeError = status?.error;
  const notStarted = status != null && status.running === false && !envelopeError && !!status.reason;
  const running = status != null && status.running === true && !envelopeError;
  const interval = status?.interval_minutes;

  // symbols: null is a real mode — PipelineScheduler reads None as "discover from
  // MT5". undefined means the field was not sent at all. Different states.
  const symbolsState = (() => {
    if (!status || envelopeError) return "unavailable" as const;
    if (status.symbols === undefined) return "absent" as const;
    if (status.symbols === null) return "dynamic" as const;
    return "listed" as const;
  })();

  const runAction = useCallback(
    async (
      label: string,
      call: () => Promise<SchedulerControlResponse | PipelineCycleResult>,
      refresh: boolean,
    ) => {
      setBusy(true);
      try {
        const res = await call();
        if ("total" in res && "success_count" in res) {
          const cycle = res as PipelineCycleResult;
          setLastCycle(cycle);
          // success_count 0 out of a real total is a MEASURED zero and must read
          // as measured. Absent total would be "—".
          setAction({
            ok: true,
            label,
            message: `Cycle completed — ${cycle.success_count} of ${cycle.total} symbols succeeded.`,
          });
        } else {
          const ctl = res as SchedulerControlResponse;
          if (ctl.status === "error") {
            setAction({ ok: false, label, message: ctl.error ?? "Backend reported status=error." });
          } else if (ctl.status === undefined) {
            // A 200 with no verb at all. Not a success — nothing said it worked.
            setAction({ ok: false, label, message: "No status field in response — outcome unknown." });
          } else {
            setAction({ ok: true, label, message: `Backend reported "${ctl.status}".` });
          }
        }
        if (refresh) await load();
      } catch (e) {
        // 403 from the role guard lands here and MUST NOT read as "done".
        setAction({
          ok: false,
          label,
          message: e instanceof Error ? e.message : String(e),
        });
      } finally {
        setBusy(false);
      }
    },
    [load],
  );

  const runFlatten = useCallback(async () => {
    setBusy(true);
    setFlattenAction(null);
    try {
      const res: RetryFlattenResponse = await schedulerApi.retryFlatten();
      // `status:"skipped"` is a MEASURED no-op (last flatten established a flat
      // book or none was attempted) — it is reported as such, never as a close.
      if (res.status === "skipped") {
        setFlattenAction({
          ok: true,
          label: "retry flatten",
          message: `Skipped — ${res.reason ?? "no unestablished flatten to re-attempt"}.`,
        });
      } else if (res.status) {
        setFlattenAction({ ok: true, label: "retry flatten", message: `Backend reported "${res.status}".` });
      } else {
        setFlattenAction({ ok: false, label: "retry flatten", message: "No status field in response — outcome unknown." });
      }
      await loadFlatten();
    } catch (e) {
      // 403 (role) and 503 (kill switch not initialised) are failures; neither
      // may render as a completed flatten.
      setFlattenAction({ ok: false, label: "retry flatten", message: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }, [loadFlatten]);

  return (
    <div className="space-y-4 animate-slide-up">
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <CalendarClock className="w-5 h-5 text-purple-400" /> Scheduler
        </h2>
        {loading ? (
          <Badge variant="default">Loading</Badge>
        ) : loadError ? (
          // A request that FAILED must never fall through to "Stopped". An
          // unreachable backend is not a healthy idle scheduler.
          <Badge variant="danger" live>Unavailable</Badge>
        ) : envelopeError ? (
          <Badge variant="danger" live>Failed</Badge>
        ) : running ? (
          <Badge variant="success" pulse live>Running</Badge>
        ) : notStarted ? (
          <Badge variant="default">Not started</Badge>
        ) : status == null ? (
          <Badge variant="default">No status</Badge>
        ) : (
          <Badge variant="warning" live>Stopped</Badge>
        )}
        <Button
          size="sm"
          variant="ghost"
          className="ml-auto"
          onClick={() => void load()}
          disabled={loading}
          aria-label="Refresh scheduler status"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </header>

      {loadError && (
        <div
          role="alert"
          className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-red-300">
              GET /api/scheduler/status failed — {loadError}
            </p>
            <p className="text-xs text-red-300/60 mt-1">
              Every value below is unread, not zero and not idle.
            </p>
          </div>
        </div>
      )}

      {envelopeError && (
        <div
          role="alert"
          className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-red-300">
              The backend answered HTTP 200 carrying an error — {envelopeError}
            </p>
            <p className="text-xs text-red-300/60 mt-1">
              routes/scheduler.py:27-28 swallows any exception in the status handler and
              returns <span className="font-mono">{"{running:false, error}"}</span>. This is a
              failed check, not a stopped scheduler.
            </p>
          </div>
        </div>
      )}
      {notStarted && (
        <p className="text-xs text-white/50">
          Backend reports:{" "}
          <span className="font-mono text-white/70">{status?.reason}</span>
        </p>
      )}


      {/* ── Job inventory ─────────────────────────────────────────────── */}
      <Card padding="md">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ListChecks className="w-4 h-4" /> Jobs
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table aria-label="Scheduler jobs" className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-white/40 border-b border-white/10">
                  <th className="py-1.5 pr-3 font-normal">Job</th>
                  <th className="py-1.5 pr-3 font-normal">Enabled</th>
                  <th className="py-1.5 pr-3 font-normal">Interval</th>
                  <th className="py-1.5 pr-3 font-normal">Scope</th>
                  <th className="py-1.5 pr-3 font-normal">Last run</th>
                  <th className="py-1.5 font-normal">Next due</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-white/5 align-top">
                  <td className="py-2 pr-3 text-white/80">PipelineScheduler</td>
                  <td className="py-2 pr-3">
                    {loadError || envelopeError ? (
                      <span className="text-white/30">{NOT_REPORTED}</span>
                    ) : running ? (
                      <span className="text-emerald-400">enabled</span>
                    ) : (
                      <span className="text-white/50">disabled</span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-white/70">
                    {interval !== undefined ? `${interval} min` : (
                      <span className="text-white/30">{NOT_REPORTED}</span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-white/70">
                    {symbolsState === "listed" && status?.symbols
                      ? status.symbols.join(", ")
                      : symbolsState === "dynamic" ? (
                        <span className="text-amber-400/90">auto-discover (MT5)</span>
                      ) : (
                        <span className="text-white/30">{NOT_REPORTED}</span>
                      )}
                  </td>
                  {/* Not reported by any of the 179 API paths. Never derived. */}
                  <td className="py-2 pr-3 text-white/30" title="No endpoint records a last-run timestamp">{NOT_REPORTED}</td>
                  <td className="py-2 text-white/30" title="Cannot be derived without a measured last run">{NOT_REPORTED}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="text-[11px] text-white/35 mt-2 leading-relaxed">
            Last run and next due are reported as {NOT_REPORTED}, not estimated. No scheduler
            endpoint returns a timestamp, and a next-due computed from an unmeasured start time
            would be a number the backend never measured. Boot gate:{" "}
            <span className="font-mono">QNA_SCHEDULER_ENABLED=1</span> starts this job at
            lifespan startup (api/app.py:98-105); otherwise it only runs after a POST /start.
          </p>
        </CardContent>
      </Card>

      {/* ── Controls ──────────────────────────────────────────────────── */}
      <ChartCard
        title="Control"
        subtitle="TRADER+ role required — a 403 renders as failed, never as done"
      >
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            icon={<Play className="w-3 h-3" />}
            iconPosition="left"
            disabled={busy}
            onClick={() => void runAction("start", () => schedulerApi.start(), true)}
          >
            Start
          </Button>
          <Button
            size="sm"
            variant="danger"
            icon={<Square className="w-3 h-3" />}
            iconPosition="left"
            disabled={busy}
            onClick={() => void runAction("stop", () => schedulerApi.stop(), true)}
          >
            Stop
          </Button>
          <Button
            size="sm"
            variant="secondary"
            icon={<Zap className="w-3 h-3" />}
            iconPosition="left"
            disabled={busy}
            onClick={() => void runAction("cycle", () => schedulerApi.triggerCycle(), false)}
          >
            Run one cycle
          </Button>
        </div>

        {action && (
          <p
            role="status"
            className={`text-xs mt-3 ${action.ok ? "text-emerald-400" : "text-red-400"}`}
          >
            {action.label}: {action.message}
          </p>
        )}

        {lastCycle && (
          <div className="mt-3">
            <div className="flex items-center gap-2 text-xs text-white/50 mb-1">
              <Activity className="w-3 h-3" />
              Last cycle result
            </div>
            {lastCycle.results.length === 0 ? (
              <p className="text-xs text-amber-400/90">
                No per-symbol results returned — the backend reported{" "}
                {lastCycle.total === 0 ? (
                  <span className="font-mono">total: 0</span>
                ) : (
                  <span className="font-mono">total: {lastCycle.total}</span>
                )}{" "}
                with an empty results array.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table aria-label="Last cycle results" className="w-full text-xs font-mono">
                  <thead>
                    <tr className="text-left text-white/40 border-b border-white/10">
                      <th className="py-1 pr-3 font-normal">Symbol</th>
                      <th className="py-1 pr-3 font-normal">Signal</th>
                      <th className="py-1 pr-3 font-normal">Conf.</th>
                      <th className="py-1 pr-3 font-normal">Result</th>
                      <th className="py-1 font-normal">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lastCycle.results.map((r) => (
                      <tr key={r.symbol} className="border-b border-white/5">
                        <td className="py-1 pr-3 text-white/80">{r.symbol}</td>
                        <td className="py-1 pr-3 text-white/70">{r.signal || NOT_REPORTED}</td>
                        <td className="py-1 pr-3 text-white/70">
                          {typeof r.confidence === "number" ? r.confidence.toFixed(2) : NOT_REPORTED}
                        </td>
                        <td className="py-1 pr-3">
                          {r.success ? (
                            <span className="text-emerald-400">success</span>
                          ) : (
                            <span className="text-red-400">failed</span>
                          )}
                        </td>
                        <td className="py-1 text-white/50">{r.reason || NOT_REPORTED}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </ChartCard>

      {/* ── Scheduled session flatten ─────────────────────────────────── */}
      <Card padding="md">
        <CardHeader>
          <CardTitle>Session flatten · GET /api/scheduler/session-flatten · POST /api/scheduler/retry-flatten</CardTitle>
        </CardHeader>
        <CardContent>
          {flattenError && (
            <p role="alert" className="text-xs text-red-400 mb-2">
              session-flatten unread — {flattenError}. Not an empty book.
            </p>
          )}
          <dl className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] p-2">
              <dt className="text-white/40">Boundary</dt>
              <dd className="text-white/80">
                {typeof flatten?.boundary === "number"
                  ? new Date(flatten.boundary * 1000).toISOString()
                  : "UNKNOWN"}
              </dd>
            </div>
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] p-2">
              <dt className="text-white/40">Symbol</dt>
              <dd className="text-white/80">{flatten?.boundary_symbol ?? NOT_REPORTED}</dd>
            </div>
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] p-2">
              <dt className="text-white/40">Flatten attempted</dt>
              <dd className="text-white/80">
                {flatten?.flatten_attempted_for_boundary === true
                  ? "yes"
                  : flatten?.flatten_attempted_for_boundary === false
                    ? "no"
                    : NOT_REPORTED}
              </dd>
            </div>
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] p-2">
              <dt className="text-white/40">Runs</dt>
              <dd className="text-white/80">
                {typeof flatten?.runs === "number" ? flatten.runs : NOT_REPORTED}
              </dd>
            </div>
          </dl>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <Button
              size="sm"
              variant="danger"
              icon={<RefreshCw className="w-3 h-3" />}
              iconPosition="left"
              disabled={busy}
              onClick={() => void runFlatten()}
            >
              Retry flatten
            </Button>
            <span className="text-[11px] text-white/35">
              Trader+ role · re-attempts ONLY an unestablished flatten; a flat book reports skipped.
            </span>
          </div>
          {flattenAction && (
            <p role="status" className={`text-xs mt-2 ${flattenAction.ok ? "text-emerald-400" : "text-red-400"}`}>
              {flattenAction.label}: {flattenAction.message}
            </p>
          )}
        </CardContent>
      </Card>

      {/* ── Competing loops ───────────────────────────────────────────── */}
      <Card padding="md">
        <CardHeader>
          <CardTitle>Competing loops — which one is live is not reported</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs text-white/50 leading-relaxed">
          <p>
            Two schedulers can drive the autonomous pipeline, and they are not equivalent:
          </p>
          <ul className="list-disc pl-5 space-y-1">
            <li>
              <span className="text-white/70 font-mono">engine/scheduler.py:156</span> —{" "}
              <span className="font-mono">pipeline.run_batch()</span>, driven by
              {" "}<span className="font-mono">QNA_SCHEDULER_ENABLED</span>. This is the job
              above and the only one the API reports.
            </li>
            <li>
              <span className="text-white/70 font-mono">engine/candle_scheduler.py:704</span> —{" "}
              <span className="font-mono">pipeline.run()</span> per candle close, started only
              from <span className="font-mono">qna.py</span>, never from the API lifespan.
            </li>
          </ul>
          <p className="text-white/40">
            The COT position guard at agentic/autonomous.py:2541 fires on the batch path. This
            page cannot report which loop is active: the candle scheduler holds a module-level
            singleton that no endpoint reads, and its on-disk state file is not served by any of
            the 179 routes. The Enabled column above describes PipelineScheduler only.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}