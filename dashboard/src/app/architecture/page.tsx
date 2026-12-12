"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useEffect, useState } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatusCard } from "@/components/shared/status-card";
import { Activity, AlertCircle, Layers, RefreshCw, Shield } from "lucide-react";
import {
  agentsApi,
  apiRequest,
  backtestApi,
  brokersApi,
  healthApi,
  schedulerApi,
  surfaceApi,
  type AgentStatusResponse,
  type BrokerListResponse,
  type EFeatureSurface,
  type SchedulerStatus,
  type Strategy,
} from "@/lib/api-client";

/**
 * This page used to be a drawing of the system, not a view of it: frozen
 * route-module counts, a dashboard page count, a "15-stage" pipeline list
 * and an "Evidence 2026-09-09" trade narrative, every one a literal. A
 * reader could not tell a number from a picture, and the picture stayed
 * confidently wrong after everything it depicted had changed.
 *
 * The rule now: this page reports what THIS deployment reports.
 *
 *   GET /api/version            → app.py:532          version()
 *   GET /health                 → app.py:448          health_check()
 *   GET /api/agents/status      → agents.py:116       get_agent_status()
 *   GET /api/scheduler/status   → scheduler.py:15     scheduler_status()
 *   GET /api/backtest/strategies→ backtest.py:301     list_strategies()
 *   GET /api/brokers/           → brokers.py:77       list_brokers()
 *   GET /api/risk-config        → risk_config.py:294  get_risk_config()
 *
 * Every figure below comes from one of those. An endpoint that fails, or a
 * field the backend did not send, renders "—" and the failure is named —
 * never a zero, a blank, or a green badge. A measured 0 renders "0".
 *
 * The two diagrams are the exception: they are prose about source code,
 * which is knowable from the repo. They deliberately carry no numerals, so
 * nothing on this page can be mistaken for a measurement.
 */

// The literal the previous version displayed, kept ONLY as the "not measured"
// sentinel. It is never a fallback for a failed request.
const NOT_MEASURED = "—";

interface Facts {
  version: string | null;
  health: Record<string, unknown> | null;
  agents: AgentStatusResponse | null;
  scheduler: SchedulerStatus | null;
  strategies: Strategy[] | null;
  brokers: BrokerListResponse | null;
  riskConfig: Record<string, number> | null;
  eSurface: EFeatureSurface | null;
  /** endpoint → failure message. A failed source must be visible as failed. */
  failures: Record<string, string>;
}

const EMPTY: Facts = {
  version: null,
  health: null,
  agents: null,
  scheduler: null,
  strategies: null,
  brokers: null,
  riskConfig: null,
  eSurface: null,
  failures: {},
};

/**
 * Runs one source and records its failure instead of swallowing it.
 * Seven independent sources call this, so a single failure degrades exactly
 * one figure and is reported by name.
 */
async function settle<T>(
  failures: Record<string, string>,
  endpoint: string,
  read: () => Promise<T>,
): Promise<T | null> {
  try {
    return await read();
  } catch (e) {
    failures[endpoint] = e instanceof Error ? e.message : String(e);
    return null;
  }
}

async function loadFacts(): Promise<Facts> {
  const failures: Record<string, string> = {};

  const [version, health, agents, scheduler, strategies, brokers, riskConfig, eSurface] =
    await Promise.all([
      settle(failures, "GET /api/version", async () => {
        const r = await apiRequest<{ version?: unknown }>("/api/version", {
          retries: 0,
          deduplicate: false,
        });
        // The route sends `{"version": <pkg __version__>}`. An empty string
        // is a value the backend chose, not a measurement we can show.
        return typeof r.version === "string" && r.version.length > 0
          ? r.version
          : null;
      }),
      settle(failures, "GET /health", () => healthApi.getSystemHealth()),
      settle(failures, "GET /api/agents/status", () => agentsApi.getStatus()),
      settle(failures, "GET /api/scheduler/status", () =>
        schedulerApi.getStatus(),
      ),
      settle(failures, "GET /api/backtest/strategies", () =>
        backtestApi.getStrategies(),
      ),
      settle(failures, "GET /api/brokers/", () => brokersApi.list()),
      settle(failures, "GET /api/risk-config", () => brokersApi.riskConfig()),
      settle(failures, "GET /api/e-feature-surface", () =>
        surfaceApi.getEFeatureSurface(),
      ),
    ]);

  return {
    version,
    // The health route returns a dict; Facts models it loosely because the
    // dashboard only reads five named keys from it below.
    health: health as Record<string, unknown> | null,
    agents,
    scheduler,
    strategies,
    brokers,
    riskConfig,
    eSurface,
    failures,
  };
}

function Mermaid({ code }: { code: string }) {
  return (
    <pre className="text-[11px] leading-relaxed font-mono text-white/70 whitespace-pre-wrap bg-white/[0.04] border border-white/[0.06] rounded-xl p-4 overflow-x-auto">
      {code}
    </pre>
  );
}

// ── Diagrams: describe the code path. No numerals. ───────────────────
const FLOW = `qna.py daemon (PID file)
  -> CandleScheduler (engine/candle_scheduler.py)
    -> on each candle close, for each configured symbol:
      -> fetch OHLCV + validate (stale / gap veto)
      -> regime HMM -> context gate
      -> macro / FedWatch symbol bias
      -> strategy signal aggregation (one position per symbol)
      -> committee vote + RiskAgent veto
      -> risk gate + kill switch + trailing stop
      -> execution guards -> broker -> FILL
      -> journal_sync (SQLite)
      -> evaluator (sharpe / win rate)
      -> retrain + WS broadcast`;

const DEPLOY = `daemon <-> FastAPI <-> dashboard
  TUI / tray  <-> /health + JWT
  WS stream   <-> /api/ws/stream ?token= JWT`;

export default function ArchitecturePage() {
  const [facts, setFacts] = useState<Facts>(EMPTY);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setFacts(await loadFacts());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // ── Derived figures. Each is `number | undefined`: undefined means the
  // backend never sent it. The difference from a measured 0 is the whole
  // point of this page, so it is preserved all the way to the DOM.
  const status =
    typeof facts.health?.status === "string" && facts.health.status
      ? facts.health.status
      : undefined;

  const agentCount = facts.agents?.agents?.length;
  const strategyCount = facts.strategies?.length;
  const brokerCount = facts.brokers?.count;
  const connectedBrokers = facts.brokers?.accounts?.reduce(
    (n, a) => n + (a.connected === true ? 1 : 0),
    0,
  );
  const riskKeyCount = facts.riskConfig
    ? Object.keys(facts.riskConfig).length
    : undefined;

  const killSwitch = facts.agents?.kill_switch_active;
  const tradingPermitted = facts.health?.trading_permitted;
  const schedulerRunning = facts.scheduler?.running;
  const schedulerSymbols = facts.scheduler?.symbols;
  const killReason = facts.health?.kill_switch_reason;

  const failures = Object.entries(facts.failures);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-white/90 tracking-tight flex items-center gap-2">
            <Layers className="w-5 h-5 text-emerald-400" /> Architecture
          </h2>
          <p className="text-sm text-white/40 mt-1">
            version{" "}
            <span className="font-mono text-white/70">
              {loading
                ? "…"
                : facts.version ?? "unreported"}
            </span>{" "}
            · every figure below is read live from this deployment
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="info" className="text-[10px]">
            <Activity className="w-3 h-3 mr-1" />
            LIVE
          </Badge>
          <button
            onClick={load}
            aria-label="Refresh architecture facts"
            className="p-1.5 rounded-lg bg-white/[0.04] border border-white/[0.06] text-white/40 hover:text-white transition-colors"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
            />
          </button>
        </div>
      </div>

      {failures.length > 0 && (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-amber-400 mt-0.5 shrink-0" />
            <div className="text-xs">
              <p className="text-amber-300 font-medium">
                {failures.length} source{failures.length === 1 ? "" : "s"}{" "}
                did not respond. Their figures read &ldquo;{NOT_MEASURED}&rdquo;
                &mdash; that means unmeasured, not zero.
              </p>
              <ul className="mt-1.5 space-y-0.5 text-amber-200/60 font-mono text-[11px]">
                {failures.map(([path, msg]) => (
                  <li key={path}>
                    {path}: {msg}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatusCard
          title="Health"
          value={loading ? "…" : status ?? "unavailable"}
          format="text"
          icon={<Activity className="w-4 h-4" />}
          variant={
            status === "healthy"
              ? "success"
              : status === undefined
                ? "default"
                : "warning"
          }
          subtitle="GET /health"
        />
        <StatusCard
          title="Registered strategies"
          value={strategyCount === undefined ? NOT_MEASURED : String(strategyCount)}
          format="text"
          icon={<Layers className="w-4 h-4" />}
          subtitle="GET /api/backtest/strategies"
        />
        <StatusCard
          title="Agents"
          value={agentCount === undefined ? NOT_MEASURED : String(agentCount)}
          format="text"
          icon={<Activity className="w-4 h-4" />}
          subtitle="GET /api/agents/status"
        />
        <StatusCard
          title="Broker accounts"
          value={brokerCount === undefined ? NOT_MEASURED : String(brokerCount)}
          format="text"
          icon={<Shield className="w-4 h-4" />}
          subtitle={
            connectedBrokers === undefined
              ? "GET /api/brokers/"
              : `GET /api/brokers/ · ${connectedBrokers} connected`
          }
        />
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>E-repo candidate surface</CardTitle>
            <CardDescription>
              Read-only candidates from the E-repo feature matrix (
              <code className="font-mono">GET /api/e-feature-surface</code>). Every row is{" "}
              <span className="font-mono">live_trade: false</span>; admission still
              requires the OOS evidence gate.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {facts.failures["GET /api/e-feature-surface"] ? (
            <p role="alert" className="text-xs text-amber-200/80">
              Candidate surface not read —{" "}
              {facts.failures["GET /api/e-feature-surface"]}
            </p>
          ) : !facts.eSurface ? (
            <p className="text-xs text-white/30">Candidate surface not loaded.</p>
          ) : facts.eSurface.surface.length === 0 ? (
            <p className="text-xs text-white/40">
              Backend returned zero candidates — {facts.eSurface.count} reported.
            </p>
          ) : (
            <>
              <p className="text-xs text-white/40 mb-2">
                {facts.eSurface.count} candidates · live trading{" "}
                <span className="font-mono">
                  {facts.eSurface.live_trading ? "reported" : "disabled"}
                </span>
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-white/30 border-b border-white/[0.06]">
                      <th className="py-1.5 pr-3 font-medium">Repo</th>
                      <th className="py-1.5 pr-3 font-medium">Priority</th>
                      <th className="py-1.5 pr-3 font-medium">Surface</th>
                      <th className="py-1.5 pr-3 font-medium">Key files</th>
                      <th className="py-1.5 font-medium">Live</th>
                    </tr>
                  </thead>
                  <tbody>
                    {facts.eSurface.surface.map((c) => (
                      <tr
                        key={c.repo}
                        className="border-b border-white/[0.04] text-white/60"
                      >
                        <td className="py-1.5 pr-3 font-mono text-white/80">{c.repo}</td>
                        <td className="py-1.5 pr-3">{c.priority}</td>
                        <td className="py-1.5 pr-3">{c.surface}</td>
                        <td className="py-1.5 pr-3 font-mono text-[10px] text-white/35">
                          {c.key_files.join(", ")}
                        </td>
                        <td className="py-1.5">
                          <Badge variant={c.live_trade ? "warning" : "default"}>
                            {c.live_trade ? "true" : "false"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Alur Utama Daemon</CardTitle>
            <CardDescription>
              Candle close → pipeline → broker → journal → evolve. These stage
              names describe the code path; none of them is a measurement.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Mermaid code={FLOW} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Deployment surfaces</CardTitle>
            <CardDescription>
              Processes and transport. Ports are deployment config; the
              backend reports no port counts, so none are shown.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Mermaid code={DEPLOY} />
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4">
            {[
              { k: "Daemon", d: "Candle scheduler" },
              { k: "API", d: "FastAPI" },
              { k: "Dashboard", d: "Next.js" },
              { k: "TUI / tray", d: "Rich + pystray" },
            ].map((s) => (
              <div
                key={s.k}
                className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3"
              >
                <p className="text-[10px] uppercase tracking-wider text-white/30">
                  {s.k}
                </p>
                <p className="text-[11px] text-white/40 mt-1">{s.d}</p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Pipeline &amp; risk — measured</CardTitle>
            <CardDescription>
              Values as the running backend reports them. A dash means the
              backend did not send that field.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3 text-sm">
            <Row
              k="Kill switch active"
              endpoint="GET /api/agents/status"
              v={
                killSwitch === undefined ? (
                  NOT_MEASURED
                ) : killSwitch ? (
                  <span className="text-red-400 font-medium">yes</span>
                ) : (
                  <span className="text-emerald-400 font-medium">no</span>
                )
              }
            />
            <Row
              k="Kill switch reason"
              endpoint="GET /health"
              v={
                typeof killReason === "string" && killReason.length > 0 ? (
                  killReason
                ) : (
                  "not reported"
                )
              }
            />
            <Row
              k="Trading permitted"
              endpoint="GET /health"
              v={
                typeof tradingPermitted !== "boolean" ? (
                  "not reported"
                ) : tradingPermitted ? (
                  <span className="text-emerald-400 font-medium">yes</span>
                ) : (
                  <span className="text-red-400 font-medium">no</span>
                )
              }
            />
            <Row
              k="Scheduler running"
              endpoint="GET /api/scheduler/status"
              v={
                schedulerRunning === undefined ? (
                  "not reported"
                ) : schedulerRunning ? (
                  <span className="text-emerald-400 font-medium">yes</span>
                ) : (
                  <span className="text-white/50">no</span>
                )
              }
            />
            <Row
              k="Scheduler symbols"
              endpoint="GET /api/scheduler/status"
              v={
                Array.isArray(schedulerSymbols) ? (
                  schedulerSymbols.length === 0 ? (
                    <span className="text-white/50">0 configured</span>
                  ) : (
                    <span className="font-mono text-white/70 text-xs">
                      {schedulerSymbols.join(", ")}
                    </span>
                  )
                ) : (
                  "not reported"
                )
              }
            />
            <Row
              k="Risk config keys"
              endpoint="GET /api/risk-config"
              v={riskKeyCount === undefined ? NOT_MEASURED : String(riskKeyCount)}
            />
          </div>
          <p className="text-[11px] text-white/30 mt-4">
            The risk-limit values themselves live on Risk Config, which reads
            the same endpoint. Stage-by-stage pipeline metrics live on
            Pipeline; this page does not restate them from memory.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

function Row({
  k,
  v,
  endpoint,
}: {
  k: string;
  v: React.ReactNode;
  endpoint: string;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-white/[0.04] pb-2">
      <span className="text-white/40">{k}</span>
      <span className="text-right">
        {v}
        <span className="block text-[10px] text-white/20 font-mono">
          {endpoint}
        </span>
      </span>
    </div>
  );
}