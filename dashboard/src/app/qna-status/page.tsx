"use client";

import React, { useState, useEffect } from "react";
import { Activity, ShieldOff, ShieldCheck, ShieldQuestion, RefreshCw, AlertCircle } from "lucide-react";
import { ChartCard } from "@/components/shared/chart-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { cn } from "@/lib/utils";

interface QueueItem {
  id: string;
  title: string;
  sev: string;
  ref: string;
}

interface QnaStatus {
  // `active` is a tri-state on purpose: `null` means the state file was
  // unreadable, which is NOT the same as inactive. The declared type used to
  // say `boolean`, which was a lie about the wire and is what let a `?? false`
  // slip in and render unreadable as a green "INACTIVE".
  kill_switch: { active: boolean | null; state_file_readable?: boolean; file_path: string };
  guard_config: {
    // `null` here is a MEANINGFUL value, not a missing field:
    //   allowed_symbols === null -> no allowlist configured, every symbol passes
    //   max_notional === null    -> no notional cap (guards.py `if self._max_notional`)
    // Rendering either as `0` or as an empty-but-real list states a limit the
    // guard is not enforcing.
    allowed_symbols: string[] | null;
    blocked_symbols: string[];
    cooldown: number;
    /** FRACTION of portfolio (0.25 = 25%), matching MaxPositionGuard.max_pct. */
    max_position_pct: number;
    max_notional: number | null;
  };
  graph_queue: QueueItem[];
  last_ledger: string;
}

// Self-evaluation record (GET /api/self-eval -> self_eval.api_payload). The
// backend always answers 200, and `state` is a measurement outcome, not an HTTP
// outcome: "insufficient_data" means nothing was measured, which is NOT the
// same as "measured and fine". `usable` folds in freshness, so a week-old
// "ok" record renders as stale rather than as today's evidence.
interface SelfEvalStrategy {
  state: string;
  n_trades: number;
  metrics?: { expectancy: number | null; verdict: string } | null;
}

interface SelfEvalFinding {
  strategy: string;
  action: string;
  kind?: string;
  reason: string;
}

interface SelfEvalPayload {
  state: string;
  usable: boolean;
  stale: boolean | null;
  reason: string;
  error: string | null;
  generated_at: string | null;
  window_days: number | null;
  required_samples: number | null;
  flagged: string[];
  blocked: SelfEvalFinding[];
  insufficient: string[];
  proposals: SelfEvalFinding[];
  strategies: Record<string, SelfEvalStrategy>;
}

// Readiness payload (GET /api/readiness -> readiness_score.Result via route)
interface ReadinessComponent {
  name: string;
  weight: number;
  points: number;
  detail: string;
  cmd: string;
  hard: boolean;
  gate: boolean | null;
}

interface ReadinessPayload {
  // `/api/readiness` reports a verdict and hard-gate result; it does not
  // always report a `state`. Typing that field as required is what let
  // `state.toUpperCase()` crash the whole route when it was absent.
  state?: string;
  score: number;
  max_score: number;
  verdict: string;
  components: ReadinessComponent[];
  hard_gates_ok: boolean;
  missing_evidence: string[];
  error?: string;
}

const readinessStateVariant: Record<string, "success" | "danger" | "warning" | "default"> = {
  ok: "success",
  insufficient_data: "warning",
};

const readinessStateLabel: Record<string, string> = {
  ok: "MEASURED",
  insufficient_data: "NOT MEASURED",
};
const selfEvalStateVariant: Record<string, "success" | "danger" | "warning" | "default"> = {
  ok: "success",
  blocked: "danger",
  insufficient_data: "warning",
};

// Labels say what the operator may CONCLUDE, not what the HTTP call did.
const selfEvalStateLabel: Record<string, string> = {
  ok: "MEASURED",
  blocked: "BLOCKED",
  insufficient_data: "NOT MEASURED",
};

const verdictVariant = (verdict: string): "success" | "danger" | "warning" | "info" | "default" => {
  if (verdict === "PROVEN_GOOD") return "success";
  if (verdict === "NEGATIVE_EDGE") return "danger";
  if (verdict === "MARGINAL_POSITIVE") return "info";
  if (verdict === "INSUFFICIENT_DATA") return "warning";
  return "default";
};

// ponytail: severity → existing badge variant; one map, no switch soup
const sevVariant: Record<string, "success" | "danger" | "warning" | "info" | "default"> = {
  done: "success",
  high: "danger",
  med: "warning",
  medium: "warning",
  low: "info",
};

function QnaStatusContent() {
  const [data, setData] = useState<QnaStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selfEval, setSelfEval] = useState<SelfEvalPayload | null>(null);
  const [selfEvalError, setSelfEvalError] = useState<string | null>(null);
  const [readiness, setReadiness] = useState<ReadinessPayload | null>(null);
  const [readinessError, setReadinessError] = useState<string | null>(null);

  const load = async () => {
    setError(null);
    try {
      const res = await fetch("/api/qna-status", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
    } catch {
      setError("Failed to load QNA status. Backend /api/qna-status unavailable.");
    } finally {
      setLoading(false);
    }
  };

  // Loaded separately: a readiness backend problem must not blank the status
  // page, and the status page must not mask a missing measurement.
  const loadReadiness = async () => {
    setReadinessError(null);
    try {
      const res = await fetch("/api/readiness", { cache: "no-store" });
      const body = await res.json().catch(() => null);
      if (!res.ok && !body) throw new Error(`HTTP ${res.status}`);
      // The proxy's 502 still carries the contract body; render it, but say the
      // read failed so an unreachable backend is not shown as a clean record.
      if (!res.ok) setReadinessError("Readiness backend unreachable — record unknown.");
      if (body) setReadiness(body);
    } catch {
      setReadinessError("Failed to load readiness. Backend /api/readiness unavailable.");
    }
  };

  // Loaded separately: a self-eval backend problem must not blank the status
  // page, and the status page must not mask a missing measurement.
  const loadSelfEval = async () => {
    setSelfEvalError(null);
    try {
      const res = await fetch("/api/self-eval", { cache: "no-store" });
      const body = await res.json().catch(() => null);
      if (!res.ok && !body) throw new Error(`HTTP ${res.status}`);
      // The proxy's 502 still carries the contract body; render it, but say the
      // read failed so an unreachable backend is not shown as a clean record.
      if (!res.ok) setSelfEvalError("Self-evaluation backend unreachable — record unknown.");
      if (body) setSelfEval(body);
    } catch {
      setSelfEvalError("Failed to load self-evaluation. Backend /api/self-eval unavailable.");
    }
  };

  useEffect(() => { load(); loadReadiness(); loadSelfEval(); }, []);

  if (loading && !data) {
    return (
      <div className="space-y-4 animate-slide-up">
        <div className="h-8 w-64 rounded-lg bg-white/5 animate-pulse" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="h-64 rounded-xl bg-white/5 animate-pulse" />
          ))}
        </div>
        <LoadingSkeleton variant="page" />
      </div>
    );
  }

  const gc = data?.guard_config;
  // Tri-state, and the third state is load-bearing. `route.ts` deliberately
  // returns `active: null` when the state file is unreadable — unreadable is
  // NOT the same as inactive, and it is the one state in which the kill switch
  // must never be assumed off. The `?? false` that used to sit here collapsed
  // that null straight back to false, so an unreadable file rendered as a
  // green "Kill Switch INACTIVE" badge over a live level-3 halt. That is
  // exactly the F44 regression `route.ts` was written to prevent; the route
  // was fixed and the page re-introduced it one layer down.
  const ksRaw = data?.kill_switch.active;
  const ksReadable = data?.kill_switch.state_file_readable !== false;
  const ksActive: boolean | null = ksRaw === undefined ? null : ksRaw;
  // Three different facts were being conflated into one number here.
  //
  // 1. `allowed_symbols: null` means NO allowlist is configured, and
  //    WhitelistGuard then permits EVERY symbol. Drawing that as a two-symbol
  //    allowlist told the operator the book was fenced when it was not.
  // 2. `max_position_pct` is a FRACTION (0.25 = 25%), not a percent. The old
  //    code read an env var the guard never reads and multiplied nothing, so a
  //    configured 0.25 was displayed as "0.25%".
  // 3. `max_notional: null` (or 0) means NO notional cap — guards.py:401 checks
  //    `if self._max_notional`, so a falsy value disables the check entirely.
  //    Showing "0" claims a cap of zero; showing "—" hides the fact that the
  //    position-size guard has no absolute ceiling at all.
  const maxNotional = gc?.max_notional;
  const maxNotionalText =
    maxNotional == null ? "none (uncapped)" : `$${maxNotional.toLocaleString()}`;
  const maxPctText =
    gc?.max_position_pct == null ? "—" : `${(gc.max_position_pct * 100).toFixed(1)}%`;

  // guard rows: allowed=green limit, blocked=red limit
  const allowedSymbols = gc?.allowed_symbols ?? null;
  const guardRows = [
    ...(allowedSymbols ?? []).map((s) => ({
      symbol: s,
      status: "allowed" as const,
      limit: `${maxPctText} / ${maxNotionalText}`,
    })),
    ...(allowedSymbols === null
      ? [
          {
            symbol: "ALL SYMBOLS — no allowlist configured",
            status: "allowed" as const,
            limit: `${maxPctText} / ${maxNotionalText}`,
          },
        ]
      : []),
    ...(gc?.blocked_symbols ?? []).map((s) => ({
      symbol: s,
      status: "blocked" as const,
      limit: "—",
    })),
  ];

  // A bucket with no closed trades has no expectancy: it renders as "—", never
  // as 0.00, because a zero is a measurement and this is the absence of one.
  const selfEvalRows = Object.entries(selfEval?.strategies ?? {}).map(([name, s]) => ({
    name,
    n: s.n_trades > 0 ? String(s.n_trades) : "—",
    expectancy: s.metrics?.expectancy == null ? "—" : s.metrics.expectancy.toFixed(3),
    verdict: s.metrics?.verdict ?? "—",
    state: s.state,
  }));
  // Proposals and blocks are the same evidence at two different levels: a block
  // is a finding the module refuses to act on. Showing both keeps the refusal
  // visible instead of letting it look like "nothing found".
  const selfEvalFindings: SelfEvalFinding[] = [
    ...(selfEval?.proposals ?? []),
    ...(selfEval?.blocked ?? []),
  ];
  const selfEvalMissing = selfEval ? Object.values(selfEval.strategies).filter((s) => s.state === "insufficient_data").length : 0;

  return (
    <div className="space-y-4 animate-slide-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-emerald-400" />
            QNA Status
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            Kill-switch • Guard config • Graph queue • Ledger
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" className="h-7 px-2 text-white/30 hover:text-white/50" onClick={() => { setLoading(true); load(); loadReadiness(); loadSelfEval(); }} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
          </Button>
          {/* An unreadable state file must NOT borrow the green "INACTIVE"
              styling. It gets its own neutral badge so the operator sees
              "we could not tell", which is the truth. */}
          <div className={cn("flex items-center gap-2 px-3 py-2 rounded-lg border",
            ksActive === null
              ? "bg-amber-500/5 border-amber-500/20"
              : ksActive
                ? "bg-red-500/5 border-red-500/20"
                : "bg-emerald-500/5 border-emerald-500/20")}>
            {ksActive === null
              ? <ShieldQuestion className="w-4 h-4 text-amber-400" />
              : ksActive
                ? <ShieldOff className="w-4 h-4 text-red-400" />
                : <ShieldCheck className="w-4 h-4 text-emerald-400" />}
            <span className={cn("text-sm font-medium",
              ksActive === null ? "text-amber-400" : ksActive ? "text-red-400" : "text-emerald-400")}>Kill Switch</span>
            <Badge variant={ksActive === null ? "warning" : ksActive ? "danger" : "success"} pulse={ksActive === true}>
              {ksActive === null ? (ksReadable ? "UNKNOWN" : "UNREADABLE") : ksActive ? "ACTIVE" : "INACTIVE"}
            </Badge>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => { setLoading(true); load(); loadReadiness(); loadSelfEval(); }}>Retry</Button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Guard Config */}
        <ChartCard title="Guard Config" subtitle="Allowed / blocked symbols & limits">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-white/40 text-[11px] uppercase tracking-wider">
                  <th className="text-left py-2 pr-3 font-medium">Symbol</th>
                  <th className="text-left py-2 pr-3 font-medium">Status</th>
                  <th className="text-left py-2 font-medium">Limit</th>
                </tr>
              </thead>
              <tbody>
                {guardRows.length === 0 && (
                  <tr><td colSpan={3} className="py-3 text-white/30 text-xs">No symbols configured.</td></tr>
                )}
                {guardRows.map((r) => (
                  <tr key={r.symbol} className="border-t border-white/[0.04]">
                    <td className="py-2 pr-3 font-mono text-white/80">{r.symbol}</td>
                    <td className="py-2 pr-3">
                      <Badge variant={r.status === "allowed" ? "success" : "danger"}>{r.status.toUpperCase()}</Badge>
                    </td>
                    <td className="py-2 font-mono text-white/50 text-xs">{r.limit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 pt-3 border-t border-white/[0.04] grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] py-2">
              <p className="text-[10px] text-white/40">Cooldown</p>
              <p className="text-sm font-mono text-white/80">{gc?.cooldown ?? "—"}s</p>
            </div>
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] py-2">
              <p className="text-[10px] text-white/40">Max Pos %</p>
              <p className="text-sm font-mono text-white/80">{maxPctText}</p>
            </div>
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.04] py-2">
              <p className="text-[10px] text-white/40">Max Notional</p>
              <p className="text-sm font-mono text-white/80">{maxNotionalText}</p>
            </div>
          </div>
        </ChartCard>

        {/* Self Evaluation — measured edge, drift, proposals (GET /api/self-eval) */}
        <ChartCard title="Self Evaluation" subtitle="Measured edge • drift • proposals">
          {selfEvalError && (
            <div className="mb-2 p-2 rounded-lg bg-amber-500/10 border border-amber-500/20 flex items-start gap-2">
              <AlertCircle className="w-3.5 h-3.5 text-amber-400 flex-shrink-0 mt-0.5" />
              <p className="text-[11px] text-amber-400">{selfEvalError}</p>
            </div>
          )}
          {!selfEval && !selfEvalError && (
            <p className="text-xs text-white/30 py-2">No record loaded.</p>
          )}
          {selfEval && (
            <>
              <div className="flex items-center gap-2 flex-wrap">
                {/* `state` is the measurement outcome. It is never defaulted to
                    a green badge: an unknown record must not read as health. */}
                <Badge variant={selfEvalStateVariant[selfEval.state] ?? "default"} live>
                  {selfEvalStateLabel[selfEval.state] ?? (selfEval.state ? selfEval.state.toUpperCase() : "NOT REPORTED")}
                </Badge>
                {selfEval.stale === true && <Badge variant="warning">STALE</Badge>}
                <span className="text-[11px] text-white/40 font-mono">
                  {selfEval.generated_at
                    ? `generated ${new Date(selfEval.generated_at).toLocaleString()}`
                    : "no record — nothing measured"}
                </span>
              </div>
              {(selfEval.state !== "ok" || selfEval.stale === true) && selfEval.reason && (
                <p className="mt-2 text-[11px] text-white/40 leading-relaxed">{selfEval.reason}</p>
              )}
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-white/40 text-[11px] uppercase tracking-wider">
                      <th className="text-left py-2 pr-3 font-medium">Strategy</th>
                      <th className="text-left py-2 pr-3 font-medium">N</th>
                      <th className="text-left py-2 pr-3 font-medium">Expectancy</th>
                      <th className="text-left py-2 font-medium">Verdict</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selfEvalRows.length === 0 && (
                      <tr>
                        <td colSpan={4} className="py-3 text-white/30 text-xs">
                          No strategy measured — nothing to evaluate.
                        </td>
                      </tr>
                    )}
                    {selfEvalRows.map((r) => (
                      <tr key={r.name} className="border-t border-white/[0.04]">
                        <td className="py-2 pr-3 font-mono text-white/80">{r.name}</td>
                        <td className="py-2 pr-3 font-mono text-white/60 text-xs">{r.n}</td>
                        <td className={cn("py-2 pr-3 font-mono text-xs",
                          r.expectancy === "—" ? "text-white/30" : r.expectancy.startsWith("-") ? "text-red-400" : "text-emerald-400")}>
                          {r.expectancy}
                        </td>
                        <td className="py-2">
                          <Badge variant={verdictVariant(r.verdict)}>{r.verdict === "—" ? "—" : r.verdict}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {selfEvalMissing > 0 && (
                <p className="mt-2 text-[11px] text-white/40">
                  {selfEvalMissing} strateg{selfEvalMissing === 1 ? "y" : "ies"} below the sample bar — not evidence of health.
                </p>
              )}
              {selfEvalFindings.length > 0 && (
                <div className="mt-3 pt-3 border-t border-white/[0.04] space-y-1.5">
                  {selfEvalFindings.map((f, i) => (
                    <div key={`${f.strategy}-${i}`} className="flex items-start gap-2">
                      <Badge variant={f.action === "demote" ? "danger" : "warning"} className="mt-0.5 flex-shrink-0">
                        {f.action ? f.action.toUpperCase() : "FLAGGED"}
                      </Badge>
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-white/80">{f.strategy}</p>
                        <p className="text-[10px] text-white/40 leading-relaxed break-words">{f.reason}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </ChartCard>

        {/* Readiness — capital readiness score (GET /api/readiness) */}
        <ChartCard title="Readiness" subtitle="Capital readiness • hard gates • evidence">
          {readinessError && (
            <div className="mb-2 p-2 rounded-lg bg-amber-500/10 border border-amber-500/20 flex items-start gap-2">
              <AlertCircle className="w-3.5 h-3.5 text-amber-400 flex-shrink-0 mt-0.5" />
              <p className="text-[11px] text-amber-400">{readinessError}</p>
            </div>
          )}
          {!readiness && !readinessError && (
            <p className="text-xs text-white/30 py-2">No record loaded.</p>
          )}
          {readiness && (
            <>
              <div className="flex items-center gap-2 flex-wrap">
                <Badge
                  variant={
                    (readiness.state ? readinessStateVariant[readiness.state] : undefined) ??
                    (readiness.verdict?.includes("NO-GO") ? "danger" : "warning")
                  }
                  live
                >
                  {readiness.state
                    ? (readinessStateLabel[readiness.state] ?? readiness.state.toUpperCase())
                    : (readiness.verdict || "NOT REPORTED")}
                </Badge>
                <span className="text-[11px] text-white/40 font-mono">
                  Score: {readiness.score.toFixed(1)} / {readiness.max_score.toFixed(1)}
                </span>
              </div>
              <div className="mt-2 text-sm font-mono text-white/80">
                Verdict: <span className={readiness.verdict.includes("GO") && !readiness.verdict.includes("NO") ? "text-emerald-400" : "text-red-400"}>{readiness.verdict}</span>
              </div>
              {readiness.state !== "ok" && readiness.error && (
                <p className="mt-2 text-[11px] text-white/40 leading-relaxed">{readiness.error}</p>
              )}
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-white/40 text-[11px] uppercase tracking-wider">
                      <th className="text-left py-2 pr-3 font-medium">Criterion</th>
                      <th className="text-left py-2 pr-3 font-medium">Points</th>
                      <th className="text-left py-2 pr-3 font-medium">Gate</th>
                      <th className="text-left py-2 font-medium">Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(readiness.components?.length ?? 0) === 0 && (
                      <tr>
                        <td colSpan={4} className="py-3 text-white/30 text-xs">
                          No criteria evaluated — nothing measured.
                        </td>
                      </tr>
                    )}
                    {(readiness.components ?? []).map((c, i) => (
                      <tr key={`${c.name}-${i}`} className="border-t border-white/[0.04]">
                        <td className="py-2 pr-3 font-mono text-white/80 text-xs">{c.name}</td>
                        <td className="py-2 pr-3 font-mono text-white/60 text-xs">
                          {c.points.toFixed(1)} / {c.weight.toFixed(1)}
                        </td>
                        <td className="py-2 pr-3">
                          {c.hard && c.gate !== null && (
                            <Badge variant={c.gate ? "success" : "danger"}>
                              {c.gate ? "PASS" : "FAIL"}
                            </Badge>
                          )}
                          {!c.hard && c.weight > 0 && (
                            <span className="text-[11px] text-white/50 font-mono">
                              {c.points.toFixed(0)} / {c.weight.toFixed(0)}
                            </span>
                          )}
                        </td>
                        <td className="py-2 text-[10px] text-white/40 font-mono break-words">{c.cmd}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {(readiness.missing_evidence?.length ?? 0) > 0 && (
                <div className="mt-3 pt-3 border-t border-white/[0.04] space-y-1.5">
                  <p className="text-[11px] text-amber-400 font-medium">Missing evidence:</p>
                  {(readiness.missing_evidence ?? []).map((m, i) => (
                    <p key={i} className="text-[10px] text-white/50 font-mono">{m}</p>
                  ))}
                </div>
              )}
            </>
          )}
        </ChartCard>

        {/* Graph Queue */}
        <ChartCard title="Graph Queue" subtitle="Pending graph operations">
          <div className="space-y-2">
            {data?.graph_queue?.map((q) => {
              const v = sevVariant[q.sev.toLowerCase()] ?? "default";
              return (
                <div key={q.id} className="flex items-start gap-3 p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <Badge variant={v} className="mt-0.5 flex-shrink-0">{q.sev ? q.sev.toUpperCase() : "INFO"}</Badge>
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-white/80 truncate">{q.title}</p>
                    <p className="text-[10px] text-white/30 font-mono">{q.id} · {q.ref}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </ChartCard>

        {/* Last Ledger */}
        <ChartCard title="Last Ledger" subtitle="Latest decision log entry" className="lg:col-span-2">
          <div className="max-h-80 overflow-auto rounded-lg bg-black/30 border border-white/[0.04] p-3">
            <pre className="text-xs text-white/60 whitespace-pre-wrap font-mono leading-relaxed">
              {data?.last_ledger || "No ledger entry."}
            </pre>
          </div>
        </ChartCard>
      </div>
    </div>
  );
}

export default function QnaStatusPage() {
  return (
    <ErrorBoundary>
      <QnaStatusContent />
    </ErrorBoundary>
  );
}
