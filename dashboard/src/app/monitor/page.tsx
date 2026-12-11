"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Ban,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  CircleSlash,
} from "lucide-react";

import { healthApi, monitorApi, systemApi } from "@/lib/api-client";
import type { DoctorReport } from "@/lib/api-client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { StatusCard } from "@/components/shared/status-card";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { cn, formatCurrency, formatDateTime } from "@/lib/utils";

// ─────────────────────────────────────────────────────────────────────
// SOURCE OF TRUTH — every key below was read out of the handlers, not
// guessed from a client type:
//
//   GET /api/monitor/summary  -> routes/monitor.py::summary()
//     { health: MonitorHealth, metrics: MetricsEnvelope, pnl: Pnl,
//       regime: Regime, risk: Risk, timestamp }
//
//   GET /health               -> api/app.py::health_check()  (root route,
//     NOT under /api) — the ONLY endpoint that reports the trading
//     permission gate. The monitor namespace has no permission field at all,
//     so a monitor-only page would be structurally unable to show it.
//
// monitorApi/healthApi are typed `Record<string, unknown>` / a partial
// interface, so every field is read through the narrow readers below. That is
// deliberate: a bare `?.` chain would coerce a missing key to `undefined` and
// then to a rendered 0.
// ─────────────────────────────────────────────────────────────────────

const DASH = "—";

type Obj = Record<string, unknown>;

/** Narrow an unknown to a plain object; anything else reads as empty. */
function obj(value: unknown): Obj {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Obj)
    : {};
}

/** A number the backend actually sent. null/undefined/NaN are NOT numbers. */
function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/**
 * Tri-state boolean. The third state is load-bearing: `monitor/risk` sends
 * `kill_switch_active: null` when state.json is missing, and collapsing that
 * to false is the fail-open this page exists to prevent.
 */
type Tri = true | false | "unknown";

function tri(value: unknown): Tri {
  if (value === true) return true;
  if (value === false) return false;
  return "unknown";
}

/** Measured number → text. Absent → em dash. A real 0 renders as 0. */
function measure(value: unknown, format: (n: number) => string = (n) => String(n)): string {
  const n = num(value);
  return n === null ? DASH : format(n);
}

/** Non-empty string → itself. Anything else (missing, "", non-string) → em dash. */
function wording(value: unknown): string {
  return typeof value === "string" && value.trim() !== "" ? value : DASH;
}

function currency(n: number): string {
  return formatCurrency(n, 4);
}

// ── Row primitive ────────────────────────────────────────────────────
// A label/value pair. Reused ~30 times below; the one place a "—" is
// rendered, so the absent-vs-zero distinction is made in exactly one component.
function Row({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1">
      <dt className="text-[11px] uppercase tracking-[0.1em] text-white/30 shrink-0">{label}</dt>
      <dd data-testid={testId} className="font-mono text-xs text-white/80 text-right break-all">
        {value}
      </dd>
    </div>
  );
}

type Degradation = { tone: "danger" | "warning" | "info"; label: string; detail: string };

function MonitorContent() {
  const [summary, setSummary] = useState<Obj | null>(null);
  const [health, setHealth] = useState<Obj | null>(null);
  // Each request keeps its OWN error. Collapsing them into one flag would let
  // a healthy /health mask a failed /api/monitor/summary, which is precisely
  // how a broken pane reads as a working system.
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [doctor, setDoctor] = useState<DoctorReport | null>(null);
  const [doctorError, setDoctorError] = useState<string | null>(null);
  const [auditRows, setAuditRows] = useState<Obj[] | null>(null);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [tradeMonitor, setTradeMonitor] = useState<Obj | null>(null);
  const [tradeMonitorError, setTradeMonitorError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<number | null>(null);
  const [nowTick, setNowTick] = useState<number>(() => Date.now());

  const load = useCallback(async () => {
    setSummaryError(null);
    setHealthError(null);
    setDoctorError(null);
    setAuditError(null);
    setTradeMonitorError(null);
    await Promise.all([
      monitorApi
        .getSummary()
        .then((r) => setSummary(obj(r)))
        .catch(() => setSummaryError("GET /api/monitor/summary failed — no monitor state shown.")),
      // A fail here must NOT be reported as "not permitted" or "not active".
      // It is reported as a failure, and the gate verdict below stays unknown.
      healthApi
        .getSystemHealth()
        .then((r) => setHealth(obj(r)))
        .catch(() => setHealthError("GET /health failed — kill switch and trading permission are UNKNOWN, not off.")),
      // Doctor is read-only diagnosis. A failed probe is an unread component,
      // not a healthy one — the record is cleared.
      systemApi
        .getDoctor()
        .then((r) => setDoctor(r))
        .catch(() => {
          setDoctor(null);
          setDoctorError("GET /api/system/doctor failed — actionable diagnosis UNKNOWN.");
        }),
      monitorApi
        .getAudit(20)
        .then((rows) => setAuditRows(rows.map(obj)))
        .catch(() => {
          setAuditRows(null);
          setAuditError("GET /api/monitor/audit failed — audit trail UNKNOWN, not empty.");
        }),
      monitorApi
        .getTradeMonitor(50)
        .then((r) => setTradeMonitor(obj(r)))
        .catch(() => {
          setTradeMonitor(null);
          setTradeMonitorError("GET /api/monitor/trade-monitor failed — protection state UNKNOWN, not protected.");
        }),
    ]);
    setLoading(false);
    setLastRefreshedAt(Date.now());
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // M5 (uiux-audit 2026-10-26): this page shows the MOST critical verdict in
  // the app, yet it fetched once on mount and never again — an operator who
  // leaves the tab open watches a verdict go stale with no indication. Poll
  // every 30s and show the verdict's age next to it.
  useEffect(() => {
    const poll = setInterval(load, 30_000);
    const tick = setInterval(() => setNowTick(Date.now()), 1_000);
    return () => {
      clearInterval(poll);
      clearInterval(tick);
    };
  }, [load]);
  const verdictAgeSeconds =
    lastRefreshedAt === null ? null : Math.max(0, Math.floor((nowTick - lastRefreshedAt) / 1000));

  // ── The trading permission gate ─────────────────────────────────────
  // Fail-closed on absence. `trading_permitted` is optional in the wire type,
  // and a payload that cannot prove permission must never read as permission
  // (same rule as components/control/HealthPanel.tsx).
  const permissionKnown = healthError === null && health !== null && typeof health.trading_permitted === "boolean";
  const permitted = permissionKnown && health.trading_permitted === true;
  const permissionReason = permissionKnown ? wording(health.trading_permission_reason) : DASH;

  // ── The kill switch ────────────────────────────────────────────────
  // TWO independent sources, never merged:
  //  • root /health reads QNA_KILL_SWITCH_STATE_FILE — the same file the
  //    enforcement path reads, and it fails CLOSED on an unreadable file.
  //    This is the verdict that matters.
  //  • monitor /risk derives from state.json. See UNVERIFIED_KS below.
  const ksVerdict: Tri = healthError !== null ? "unknown" : tri(health?.kill_switch_active);
  const ksReason = ksVerdict === true ? wording(health?.kill_switch_reason) : DASH;

  const healthStatus = healthError !== null ? DASH : wording(health?.status);
  // app.py returns execution_backend but SystemHealthResponse predates it;
  // read defensively and render an absent key as absent.
  const backend = health === null ? undefined : (health as { execution_backend?: unknown }).execution_backend;
  // app.py sends str(ready) — a STRING, not a bool. Rendered verbatim: coercing
  // "False" to a boolean here would be inventing a type the backend chose.
  const startup = healthError !== null ? DASH : wording(health?.startup_complete);

  const mh = obj(summary?.health);
  const risk = obj(summary?.risk);
  const metricsEnvelope = obj(summary?.metrics);
  const pnl = obj(summary?.pnl);
  const regime = obj(summary?.regime);
  const snapshot = obj(metricsEnvelope.metrics);
  const state = obj(mh.state);

  const daemonPid = mh.daemon_pid === null || mh.daemon_pid === undefined ? DASH : wording(mh.daemon_pid);
  const daemonRunning = typeof mh.daemon_pid === "string" && mh.daemon_pid.trim() !== "";
  const metricsRecorded = metricsEnvelope.metrics !== null && metricsEnvelope.metrics !== undefined;
  const cycles = num(pnl.total_cycles);
  const stateAvailable = risk.overall_status !== "state_unavailable";

  // ── Degradation: every row is one backend-reported fact ─────────────
  const degradations: Degradation[] = (() => {
    const rows: Degradation[] = [];
    if (healthError) rows.push({ tone: "danger", label: "Root health unreadable", detail: healthError });
    if (summaryError) rows.push({ tone: "danger", label: "Monitor summary failed", detail: summaryError });
    if (!healthError && healthStatus === "degraded")
      rows.push({ tone: "danger", label: "status = degraded", detail: "Reported by GET /health." });
    if (!healthError && backend === "unavailable")
      rows.push({ tone: "danger", label: "Execution backend unavailable", detail: "No broker reachable; no order can be placed." });
    if (summaryError === null && !daemonRunning)
      rows.push({ tone: "danger", label: "Daemon PID absent", detail: "monitor/health reports status= degraded with no daemon.pid." });
    if (summaryError === null && !stateAvailable)
      rows.push({ tone: "danger", label: "state.json unreadable", detail: wording(risk.state_file) });
    if (summaryError === null && !metricsRecorded)
      rows.push({ tone: "warning", label: "No MonitorHub snapshot", detail: "metrics.jsonl has no readable last line." });
    if (summaryError === null && regime.regime === null)
      rows.push({ tone: "warning", label: "No regime recorded", detail: "regime_state.json absent or empty." });
    if (summaryError === null && cycles === 0)
      rows.push({ tone: "warning", label: "No P&L cycles recorded", detail: "pnl.csv holds zero rows — totals are not a flat account, they are unmeasured." });
    return rows;
  })();

  const tmProtection = obj(tradeMonitor?.protection_audit);
  const tmJournal = obj(tradeMonitor?.journal_health);
  const tmGate = obj(tradeMonitor?.gate_state);
  const tmPositionSource = obj(tradeMonitor?.position_source);
  const tmRecentTrades = Array.isArray(tradeMonitor?.recent_trades)
    ? (tradeMonitor.recent_trades as unknown[]).map(obj)
    : [];

  if (loading && !summary && !health) {
    return (
      <div className="space-y-4 animate-slide-up">
        <div className="h-8 w-56 rounded-lg bg-white/5 animate-pulse" />
        <LoadingSkeleton variant="page" />
      </div>
    );
  }

  return (
    <div className="space-y-4 animate-slide-up">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-cyan-400" />
            Monitor
          </h2>
          <p className="text-sm text-white/40 mt-0.5 font-mono">
            /api/monitor/summary · /health
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={healthStatus === "healthy" ? "success" : healthStatus === DASH ? "default" : "warning"} live>
            {healthStatus}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-white/30 hover:text-white/50"
            onClick={() => { setLoading(true); load(); }}
            disabled={loading}
            aria-label="Refresh monitor"
          >
            <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
          </Button>
        </div>
      </div>

      {/* ── GATE — the two facts that must never be misread ───────────── */}
      <Card className="border-red-500/20">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <ShieldAlert className="w-4 h-4" />
            Trading gate
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div
            data-testid="permission-gate"
            className={cn(
              "flex items-center gap-3 rounded-lg border px-4 py-3",
              permitted
                ? "border-emerald-500/30 bg-emerald-500/10"
                : healthError || !permissionKnown
                  ? "border-amber-500/30 bg-amber-500/10"
                  : "border-red-500/40 bg-red-500/15",
            )}
          >
            {permitted ? (
              <ShieldCheck className="w-6 h-6 text-emerald-400 shrink-0" />
            ) : healthError || !permissionKnown ? (
              <CircleSlash className="w-6 h-6 text-amber-400 shrink-0" />
            ) : (
              <Ban className="w-6 h-6 text-red-400 shrink-0" />
            )}
            <div className="min-w-0">
              <p
                className={cn(
                  "font-mono text-lg font-bold tracking-tight",
                  permitted ? "text-emerald-400" : healthError || !permissionKnown ? "text-amber-400" : "text-red-400",
                )}
              >
                {!permissionKnown
                  ? "PERMISSION UNKNOWN"
                  : permitted
                    ? "TRADING PERMITTED"
                    : "TRADING NOT PERMITTED"}
              </p>
              <p className="text-xs text-white/50 mt-0.5 font-mono">
                reason: {permissionReason}
              </p>
              {verdictAgeSeconds !== null && (
                <p className="text-[10px] text-white/30 mt-0.5 font-mono">
                  verdict age: {verdictAgeSeconds}s (refreshes every 30s)
                </p>
              )}
            </div>
            <Badge
              className="ml-auto shrink-0"
              size="md"
              live
              pulse={!permitted}
              variant={permitted ? "success" : healthError || !permissionKnown ? "warning" : "danger"}
            >
              {permitted ? "OPEN" : healthError || !permissionKnown ? "UNKNOWN" : "SHUT"}
            </Badge>
          </div>
          {permissionKnown && !permitted && (
            <p className="text-xs text-red-300/90">
              The gate is closed. Every MT5 order path refuses to open a position while this holds;
              closing positions and attaching stops remain permitted.
            </p>
          )}

          <div
            data-testid="kill-switch"
            className={cn(
              "flex items-center gap-3 rounded-lg border px-4 py-3",
              ksVerdict === true
                ? "border-red-500/40 bg-red-500/15"
                : ksVerdict === false
                  ? "border-white/[0.08] bg-white/[0.02]"
                  : "border-amber-500/30 bg-amber-500/10",
            )}
          >
            {ksVerdict === true ? (
              <Ban className="w-5 h-5 text-red-400 shrink-0" />
            ) : (
              <ShieldCheck className={cn("w-5 h-5 shrink-0", ksVerdict === false ? "text-emerald-400" : "text-amber-400")} />
            )}
            <div className="min-w-0">
              <p
                className={cn(
                  "font-mono text-sm font-bold",
                  ksVerdict === true ? "text-red-400" : ksVerdict === false ? "text-emerald-400" : "text-amber-400",
                )}
              >
                KILL SWITCH{" "}
                {ksVerdict === true ? "ACTIVE" : ksVerdict === false ? "NOT ACTIVE" : "UNKNOWN"}
              </p>
              <p className="text-[11px] text-white/40 font-mono">reason: {ksReason}</p>
            </div>
            <Badge
              className="ml-auto shrink-0"
              live
              pulse={ksVerdict === true}
              variant={ksVerdict === true ? "danger" : ksVerdict === false ? "success" : "warning"}
            >
              {ksVerdict === true ? "HALT" : ksVerdict === false ? "OFF" : "UNKNOWN"}
            </Badge>
          </div>
        </CardContent>
      </Card>

      {/* ── Degradation ──────────────────────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            Active degradation
            <span className="font-mono text-xs text-white/30" data-testid="degradation-count">
              {degradations.length}
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {degradations.length === 0 ? (
            <p className="text-xs text-white/40">
              No degradation reported by any endpoint read on this poll.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {degradations.map((d) => (
                <li key={d.label} className="flex items-start gap-2 text-xs">
                  <Badge variant={d.tone} className="mt-px shrink-0">{d.tone.toUpperCase()}</Badge>
                  <span className="text-white/75">{d.label}</span>
                  <span className="text-white/30 font-mono">{d.detail}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* ── Doctor — read-only diagnosis (GET /api/system/doctor) ─────── */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Activity className="w-4 h-4 text-cyan-400" />
            Doctor
            <span className="font-mono text-xs text-white/30">
              {doctorError ? "UNKNOWN" : doctor ? `${doctor.finding_count} finding(s)` : "…"}
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {doctorError && (
            <p role="alert" className="text-xs text-amber-400">{doctorError}</p>
          )}
          {!doctor && !doctorError && (
            <p className="text-xs text-white/30">No diagnosis loaded.</p>
          )}
          {doctor && !doctorError && (
            <>
              <p className="text-[11px] text-white/40 mb-2">
                {doctor.ok ? "all probes healthy" : "degraded components reported"} ·{" "}
                {doctor.auto_fixable_count} auto-fixable · read-only, applies nothing
              </p>
              {doctor.findings.length === 0 ? (
                <p className="text-xs text-white/30">No findings in this probe.</p>
              ) : (
                <ul className="space-y-1.5">
                  {doctor.findings.map((f, i) => (
                    <li key={`${f.component}-${i}`} className="flex items-start gap-2 text-xs">
                      <Badge
                        variant={f.severity === "healthy" ? "success" : f.severity === "degraded" ? "warning" : "danger"}
                        className="mt-px shrink-0"
                      >
                        {f.severity.toUpperCase()}
                      </Badge>
                      <span className="text-white/75 font-mono">{f.component}</span>
                      <span className="text-white/40 break-words">
                        {f.detail}
                        {f.fix_id ? ` · fix: ${f.fix_id}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </CardContent>
      </Card>

      {/* ── Components ───────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatusCard title="System status" value={healthStatus} format="text" variant={healthStatus === "healthy" ? "success" : healthStatus === DASH ? "default" : "danger"} subtitle="GET /health" loading={loading} />
        <StatusCard title="Startup complete" value={startup} format="text" variant={startup === "True" ? "success" : "default"} subtitle="str(bool), verbatim" loading={loading} />
        <StatusCard title="Execution backend" value={wording(backend)} format="text" variant={backend === "unavailable" ? "danger" : "default"} subtitle="no broker reachable" loading={loading} />
        <StatusCard title="Daemon PID" value={daemonPid} format="text" variant={daemonRunning ? "success" : "danger"} subtitle="daemon.pid" loading={loading} />
      </div>

      {/* ── Risk ─────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Risk · monitor/risk</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-white/[0.04]">
              <Row label="Drawdown current" value={measure(obj(risk.drawdown).current, currency)} testId="drawdown-current" />
              <Row label="Drawdown max" value={measure(obj(risk.drawdown).max, currency)} testId="drawdown-max" />
              <Row label="Overall status" value={wording(risk.overall_status)} />
              <Row
                label="Kill switch (state.json)"
                value={
                  // monitor/risk derives this as
                  // state.get("kill_switch", state.get("kill_switch_active", False)).
                  // state_writer.write_state() emits a FIXED key set
                  // (timestamp, total_value, cash_balance, positions_count,
                  // daily_pnl, weekly_pnl, drawdown, regime) — no kill-switch
                  // key ever lands in state.json. So this field is
                  // structurally hardcoded to false and proves nothing.
                  // Rendering it as "not active" would present a constant as
                  // a measurement. The root /health gate above is the verdict.
                  risk.kill_switch_active === null || risk.kill_switch_active === undefined
                    ? "NOT REPORTED"
                    : String(risk.kill_switch_active).toUpperCase() + " (unverified)"
                }
              />
              <Row label="State file" value={wording(risk.state_file)} />
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Engine state · monitor/health.state</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-white/[0.04]">
              <Row label="Total value" value={measure(state.total_value, currency)} testId="total-value" />
              <Row label="Cash balance" value={measure(state.cash_balance, currency)} />
              <Row label="Positions" value={measure(state.positions_count, (n) => String(n))} testId="positions-count" />
              <Row label="Daily P&L" value={measure(state.daily_pnl, currency)} />
              <Row label="Weekly P&L" value={measure(state.weekly_pnl, currency)} />
              <Row label="Regime · state.json" value={wording(state.regime)} />
              <Row label="Regime · monitor/regime" value={regime.regime === null || regime.regime === undefined ? DASH : wording(regime.regime)} />
              <Row label="state.json timestamp" value={state.timestamp === undefined ? DASH : wording(formatDateTime(String(state.timestamp)))} />
            </dl>
          </CardContent>
        </Card>
      </div>

      {/* ── P&L ──────────────────────────────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            P&amp;L · monitor/pnl
            {cycles === 0 && (
              <span className="ml-2 font-mono text-[11px] font-normal text-amber-400">
                0 cycles recorded — totals below are unmeasured, not flat
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="divide-y divide-white/[0.04]">
            <Row label="Cycles" value={measure(pnl.total_cycles, (n) => String(n))} testId="total-cycles" />
            <Row label="Total P&L" value={measure(pnl.total_pnl, currency)} />
            <Row label="Last 24h" value={measure(pnl.last_24h, currency)} />
            <Row label="Last 7d" value={measure(pnl.last_7d, currency)} />
          </dl>
        </CardContent>
      </Card>

      {/* ── MonitorHub snapshot ──────────────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            MonitorHub · monitor/metrics
            {!metricsRecorded && (
              <span className="ml-2 font-mono text-[11px] font-normal text-amber-400">
                no snapshot recorded
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 divide-y divide-white/[0.04]">
            <Row label="System health" value={measure(snapshot.system_health, (n) => n.toFixed(4))} testId="metric-system-health" />
            <Row label="Execution latency (ms)" value={measure(snapshot.execution_latency_ms, (n) => n.toFixed(2))} />
            <Row label="Error rate" value={measure(snapshot.error_rate, (n) => n.toFixed(4))} />
            <Row label="Signal freshness (s)" value={measure(snapshot.signal_freshness_sec, (n) => n.toFixed(1))} />
            <Row label="P&L per cycle" value={measure(snapshot.pnl_per_cycle, currency)} />
            <Row label="Risk score" value={measure(snapshot.risk_score, (n) => n.toFixed(4))} />
            <Row label="Correlation" value={measure(snapshot.correlation, (n) => n.toFixed(4))} />
            <Row label="Cycle count" value={measure(snapshot.cycle_count, (n) => String(n))} />
            <Row label="Snapshot time" value={snapshot.timestamp === undefined ? DASH : wording(formatDateTime(String(snapshot.timestamp)))} />
          </dl>
        </CardContent>
      </Card>

      {/* ── Trade lifecycle · monitor/trade-monitor ──────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <ShieldAlert className="w-4 h-4 text-amber-400" />
            Trade protection · monitor/trade-monitor
          </CardTitle>
        </CardHeader>
        <CardContent>
          {tradeMonitorError ? (
            <p role="alert" className="text-xs text-amber-400">{tradeMonitorError}</p>
          ) : !tradeMonitor ? (
            <p className="text-xs text-white/30">No trade-monitor snapshot loaded.</p>
          ) : (
            <div className="space-y-3">
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 divide-y divide-white/[0.04]">
                <Row label="Position source" value={wording(tmPositionSource.status)} />
                <Row label="Positions measured" value={measure(tmPositionSource.position_count, (n) => String(n))} />
                <Row label="Protected" value={tmPositionSource.available === true ? measure(tmProtection.protected_count, (n) => String(n)) : DASH} />
                <Row label="Unprotected" value={measure(tmProtection.unprotected_count, (n) => String(n))} />
                <Row
                  label="All protected"
                  value={
                    tmProtection.all_protected === null || tmProtection.all_protected === undefined
                      ? "NOT ASSESSED"
                      : tmProtection.all_protected === true
                        ? "YES"
                        : "NO"
                  }
                />
                <Row label="Journal status" value={wording(tmJournal.status)} />
                <Row label="Journal trades" value={measure(tmJournal.trades_count, (n) => String(n))} />
                <Row label="Journal stale" value={tmJournal.stale === true ? "YES" : tmJournal.stale === false ? "NO" : DASH} />
                <Row label="Kill-switch agreement" value={wording(tmGate.kill_switch_agreement)} />
                <Row
                  label="Any kill switch active"
                  value={
                    tmGate.any_kill_switch_active === null || tmGate.any_kill_switch_active === undefined
                      ? "UNKNOWN"
                      : tmGate.any_kill_switch_active === true
                        ? "YES"
                        : "NO"
                  }
                />
              </dl>
              <p className="text-[11px] text-white/40 break-words">{wording(tmProtection.detail)}</p>
              {wording(tmPositionSource.detail) !== DASH && (
                <p className="text-[11px] text-white/40 break-words">{wording(tmPositionSource.detail)}</p>
              )}
              <div>
                <p className="text-[11px] uppercase tracking-[0.1em] text-white/30 mb-1">
                  Recent trades ({tmRecentTrades.length})
                </p>
                {tmRecentTrades.length === 0 ? (
                  <p className="text-xs text-white/30">No recent journal rows reported.</p>
                ) : (
                  <ul className="space-y-1">
                    {tmRecentTrades.slice(0, 8).map((t, i) => (
                      <li key={`${wording(t.symbol)}-${i}`} className="flex items-center justify-between gap-2 text-[11px] font-mono">
                        <span className="text-white/70">
                          {wording(t.symbol)} · {wording(t.side)} · {wording(t.outcome)}
                        </span>
                        <span className="text-white/40">
                          SL {t.has_stop_loss === true ? "yes" : t.has_stop_loss === false ? "no" : DASH} ·
                          TP {t.has_take_profit === true ? "yes" : t.has_take_profit === false ? "no" : DASH} ·
                          P&amp;L {measure(t.pnl, currency)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* ── Audit trail · monitor/audit ──────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Activity className="w-4 h-4 text-cyan-400" />
            Audit trail · monitor/audit
            <span className="font-mono text-xs text-white/30">
              {auditError ? "UNKNOWN" : auditRows ? `${auditRows.length} entr${auditRows.length === 1 ? "y" : "ies"}` : "…"}
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {auditError ? (
            <p role="alert" className="text-xs text-amber-400">{auditError}</p>
          ) : auditRows === null ? (
            <p className="text-xs text-white/30">No audit read yet.</p>
          ) : auditRows.length === 0 ? (
            <p className="text-xs text-white/40">
              No audit entries on disk for the last 7 days. That is an empty trail, not a verified-clean one.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {auditRows.map((a, i) => {
                const sev = wording(a.severity);
                return (
                  <li key={`${wording(a.id)}-${i}`} className="flex items-start gap-2 text-xs">
                    <Badge
                      variant={sev === "CRITICAL" ? "danger" : sev === "WARNING" ? "warning" : "default"}
                      className="mt-px shrink-0"
                    >
                      {sev}
                    </Badge>
                    <span className="text-white/70 font-mono shrink-0">{wording(a.layer)}</span>
                    <span className="text-white/60 break-words">{wording(a.message)}</span>
                    <span className="text-white/30 font-mono ml-auto shrink-0">
                      {a.timestamp === undefined ? DASH : wording(formatDateTime(String(a.timestamp)))}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function MonitorPage() {
  return (
    <ErrorBoundary>
      <MonitorContent />
    </ErrorBoundary>
  );
}
