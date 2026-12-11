"use client";

/**
 * Operator landing — the command console.
 *
 * Structure, in order of what an operator needs first:
 *   1. identity + clock + feed/halt state (the header row),
 *   2. the tape (a glance, only measured quotes),
 *   3. a widget workspace whose layout the operator owns (drag, resize,
 *      collapse, hide; persisted per browser under `qna.landing.layout.v1`),
 *   4. error strips for anything the backend refused to answer.
 *
 * Every figure is either measured or an em dash. Nothing here is a mock:
 * the only sources are the app store, `/health` (through the store),
 * `marketApi.getSentiment`, `brokersApi.list`, and `schedulerApi.getStatus`.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, ArrowLeftRight, BarChart3, Bot, Briefcase, Building2, Clock,
  Cpu, GitBranch, Play, Radio, RefreshCw, Shield, Square, TrendingUp,
  Wallet, Wifi, WifiOff, Zap,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorBoundary, ErrorDisplay } from "@/components/shared/error-boundary";
import { WidgetWorkspace } from "@/components/widgets/widget-workspace";
import type { WidgetDef } from "@/components/widgets/types";
import { LivePriceGrid, TickerTape } from "@/components/console/ticker-tape";
import { useAppStore } from "@/lib/store";
import { brokersApi, marketApi, schedulerApi } from "@/lib/api-client";
import type { BrokerAccount, MarketSentiment, SchedulerStatus } from "@/lib/api-client";
import { useRealtimeData } from "@/lib/websocket";
import type { WSTicker } from "@/lib/websocket";
import { PIPELINE_COMPONENTS } from "@/lib/pipeline-components";
import { engineVerdict } from "@/lib/health-verdict";
import { cn, formatCurrency, isMeasured } from "@/lib/utils";

const WIDGETS: WidgetDef[] = [
  { id: "portfolio", title: "Portfolio", category: "info", w: 4, h: 5, minW: 3, minH: 4 },
  { id: "day-pnl", title: "Day P&L", category: "info", w: 4, h: 5, minW: 3, minH: 4 },
  { id: "regime", title: "Market Regime", category: "info", w: 4, h: 5, minW: 3, minH: 4 },
  { id: "pipeline", title: "Pipeline", category: "action", w: 8, h: 9, minW: 4, minH: 6 },
  { id: "brokers", title: "Brokers", category: "info", w: 4, h: 9, minW: 3, minH: 5 },
  { id: "health", title: "System Health", category: "system", w: 5, h: 8, minW: 4, minH: 5 },
  { id: "quick", title: "Quick Actions", category: "action", w: 7, h: 8, minW: 4, minH: 5 },
  { id: "prices", title: "Live Prices", category: "info", w: 12, h: 10, minW: 6, minH: 6 },
];

const QUICK_LINKS = [
  { name: "Trading", href: "/trading", icon: ArrowLeftRight, desc: "Orders & positions" },
  { name: "Portfolio", href: "/portfolio", icon: Briefcase, desc: "Cross-broker view" },
  { name: "Risk", href: "/risk", icon: Shield, desc: "VaR, Kelly, drawdown" },
  { name: "Agents", href: "/agents", icon: Bot, desc: "Council & pipeline" },
  { name: "Backtest", href: "/backtest", icon: BarChart3, desc: "Strategy testing" },
  { name: "Pipeline", href: "/pipeline", icon: GitBranch, desc: `${PIPELINE_COMPONENTS.length}-stage flow` },
  { name: "Brokers", href: "/brokers", icon: Building2, desc: "MT5 accounts" },
  { name: "Settings", href: "/config", icon: Activity, desc: "Config & keys" },
];

function DashboardContent() {
  const {
    killSwitch, agents, portfolio, realtimePrices, realtimeRegime,
    realtimePortfolio, wsConnected, loadingStates, systemHealth,
    fetchAgents, fetchPortfolio, refreshAll,
  } = useAppStore();
  const { connectionError } = useRealtimeData();
  const [mkt, setMkt] = useState<MarketSentiment | null>(null);
  const [mktError, setMktError] = useState<string | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [brokers, setBrokers] = useState<BrokerAccount[]>([]);
  const [brokersError, setBrokersError] = useState<string | null>(null);
  const [scheduler, setScheduler] = useState<SchedulerStatus | null>(null);
  const [schedulerError, setSchedulerError] = useState<string | null>(null);
  const [time, setTime] = useState<Date | null>(null);

  useEffect(() => {
    const id = setInterval(() => setTime(new Date()), 1000);
    setTime(new Date());
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    // A degraded backend can hold these calls open for many seconds. The
    // widgets already render "—" for every absent figure, so a blank skeleton
    // that outlives the first second hides measured state behind an
    // unrelated timeout. Reveal the console, then let the reads fill in.
    const reveal = setTimeout(() => setInitialLoading(false), 1200);
    (async () => {
      await Promise.allSettled([
        fetchAgents(),
        fetchPortfolio(),
        marketApi.getSentiment().then(setMkt).catch((e) => setMktError(e.message)),
        brokersApi.list().then((r) => { setBrokers(r.accounts); setBrokersError(null); }).catch((e) => setBrokersError(e.message)),
        schedulerApi.getStatus().then((s) => { setScheduler(s); setSchedulerError(null); }).catch((e) => setSchedulerError(e.message)),
      ]);
      setInitialLoading(false);
      clearTimeout(reveal);
    })();
    return () => clearTimeout(reveal);
  }, [fetchAgents, fetchPortfolio]);

  useEffect(() => {
    const interval = setInterval(() => refreshAll(), 30000);
    return () => clearInterval(interval);
  }, [refreshAll]);

  const handleRetry = useCallback(() => {
    refreshAll();
    marketApi.getSentiment().then(setMkt).catch((e) => setMktError(e.message));
    brokersApi.list().then((r) => { setBrokers(r.accounts); setBrokersError(null); }).catch((e) => setBrokersError(e.message));
    schedulerApi.getStatus().then((s) => { setScheduler(s); setSchedulerError(null); }).catch((e) => setSchedulerError(e.message));
  }, [refreshAll]);

  // `/api/agents/status` currently returns registry rows only (name/role/registered),
  // not runtime liveness. A missing status is UNKNOWN, never a measured zero.
  const agentStatusRows = agents as Array<(typeof agents)[number] & { status?: string | null }>;
  const hasAgentLiveness = agentStatusRows.some((agent) => typeof agent.status === "string");
  const activeAgents = hasAgentLiveness
    ? agentStatusRows.filter((agent) => agent.status === "active").length
    : null;
  const engineHealth = engineVerdict(systemHealth);
  const portfolioValue = realtimePortfolio?.total_value ?? portfolio?.total_value ?? null;
  const dailyPnl = realtimePortfolio?.unrealized_pnl ?? portfolio?.unrealized_pnl ?? null;
  const regimeReported = realtimeRegime?.available === true;
  const regimeStr = regimeReported
    ? realtimeRegime!.market.charAt(0).toUpperCase() + realtimeRegime!.market.slice(1)
    : mkt?.fear_greed != null
      ? mkt.fear_greed >= 60 ? "Bullish" : mkt.fear_greed >= 40 ? "Neutral" : "Bearish"
      : "—";

  const tickerSymbols = useMemo<Array<[string, WSTicker]>>(
    () => Object.entries(realtimePrices).slice(0, 12),
    [realtimePrices],
  );

  const toggleScheduler = async () => {
    try {
      if (scheduler?.running) await schedulerApi.stop();
      else await schedulerApi.start(30, ["EURUSD", "GBPUSD"]);
      setScheduler(await schedulerApi.getStatus());
    } catch {
      // The control reports failure through the scheduler row; swallowing the
      // rejection here would make a refused start look like a no-op.
      setScheduler({ running: false, error: "scheduler control refused — see system logs" });
    }
  };

  if (initialLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="space-y-2">
          <div className="h-8 w-64 rounded-xl bg-white/5" />
          <div className="h-4 w-48 rounded-lg bg-white/3" />
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 rounded-xl bg-white/3 skeleton-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const renderWidget = (id: string) => {
    switch (id) {
      case "portfolio":
        return (
          <div className="h-full flex flex-col justify-between">
            <div>
              <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-white/30">Equity</p>
              <p className="text-3xl font-mono font-bold tracking-tight text-white mt-1">
                {portfolioValue == null ? "—" : formatCurrency(portfolioValue)}
              </p>
              <p
                className={cn(
                  "text-xs font-mono font-medium mt-1",
                  !isMeasured(dailyPnl) ? "text-white/20" : dailyPnl >= 0 ? "text-profit" : "text-loss",
                )}
              >
                {dailyPnl == null
                  ? "no reading"
                  : `${dailyPnl > 0 ? "+" : ""}${formatCurrency(dailyPnl)} today${
                      portfolio?.total_value
                        ? ` (${((dailyPnl / portfolio.total_value) * 100).toFixed(2)}%)`
                        : ""
                    }`}
              </p>
            </div>
            <div className="flex items-center gap-2 text-[10px] font-mono text-white/30">
              <Wallet className="w-3.5 h-3.5" aria-hidden="true" />
              {realtimePortfolio ? "WebSocket reading" : portfolio ? "REST summary" : "no portfolio payload"}
            </div>
          </div>
        );
      case "day-pnl":
        return (
          <div>
            <div className="flex items-start justify-between">
              <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-white/30">Unrealised P&amp;L</p>
              <TrendingUp className="w-4 h-4 text-white/25" aria-hidden="true" />
            </div>
            <p
              className={cn(
                "text-xl font-mono font-bold tracking-tight mt-2",
                !isMeasured(dailyPnl) ? "text-white/20" : dailyPnl >= 0 ? "text-profit" : "text-loss",
              )}
            >
              {dailyPnl == null ? "—" : formatCurrency(dailyPnl)}
            </p>
            <p className="text-[10px] text-white/30 mt-1">
              {dailyPnl == null ? "The portfolio payload carried no unrealised P&L." : "Measured on the last portfolio push."}
            </p>
          </div>
        );
      case "regime":
        return (
          <div>
            <div className="flex items-start justify-between">
              <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-white/30">Regime</p>
              <Radio className="w-4 h-4 text-white/25" aria-hidden="true" />
            </div>
            <p className={cn("text-xl font-mono font-bold tracking-tight mt-2", regimeStr === "—" ? "text-amber-400" : "text-white")}>
              {regimeStr}
            </p>
            <p className="text-[10px] text-white/30 mt-1">
              {regimeReported
                ? "Reported by the market engine."
                : mkt?.fear_greed != null
                  ? "Derived from the sentiment index; the market engine did not report."
                  : "Neither the market engine nor sentiment answered."}
            </p>
          </div>
        );
      case "pipeline":
        return (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="text-xs text-white/60">
                  {PIPELINE_COMPONENTS.length}-stage declared pipeline
                </p>
                <p className="text-[10px] text-white/30">
                  Stage chips are the declared order, not a live probe of each stage.
                </p>
              </div>
              <Badge variant={scheduler?.error ? "danger" : scheduler?.running ? "success" : "warning"} size="sm" pulse={scheduler?.running}>
                <Activity className="w-3 h-3 mr-1" />
                {scheduler?.error ? "FAULT" : scheduler?.running ? "RUNNING" : scheduler ? "STANDBY" : "UNKNOWN"}
              </Badge>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {PIPELINE_COMPONENTS.map((stage, i) => (
                <div key={stage.id} className="flex items-center gap-1.5">
                  <div className="flex items-center gap-1 px-1.5 py-0.5 rounded bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-[9px] font-mono text-emerald-400/70">{String(i + 1).padStart(2, "0")}</span>
                    <span className="text-[10px] font-medium text-white/70">{stage.name}</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="flex items-center gap-3 pt-1">
              <Button variant="glass" size="sm" className="h-7 text-[11px]" onClick={toggleScheduler}>
                {scheduler?.running ? (
                  <><Square className="w-3 h-3 mr-1.5" /> Stop pipeline</>
                ) : (
                  <><Play className="w-3 h-3 mr-1.5" /> Run pipeline</>
                )}
              </Button>
              {scheduler?.interval_minutes ? (
                <span className="text-[10px] text-white/40 font-mono flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  Every {scheduler.interval_minutes}m
                </span>
              ) : (
                <span className="text-[10px] text-white/25 font-mono">interval —</span>
              )}
              {scheduler?.error && (
                <span className="text-[10px] text-loss font-mono truncate">{scheduler.error}</span>
              )}
            </div>
          </div>
        );
      case "brokers": {
        const connected = brokers.filter((b) => b.connected).length;
        return (
          <div className="space-y-2">
            <p className="text-[10px] text-white/30 font-mono">
              {brokers.length} configured · {connected} connected
            </p>
            {brokers.length === 0 ? (
              <p className="text-xs text-white/20 py-4 text-center">No brokers configured</p>
            ) : (
              brokers.slice(0, 6).map((b) => (
                <div key={b.name} className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className={cn("w-2 h-2 rounded-full shrink-0", b.connected ? "bg-profit" : "bg-white/20")} />
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-white/70 truncate">{b.name}</p>
                      <p className="text-[10px] text-white/30 truncate">{b.role}</p>
                    </div>
                  </div>
                  <Badge variant={b.connected ? "success" : "warning"} size="sm" className="text-[9px]">
                    {b.connected ? "ONLINE" : "OFFLINE"}
                  </Badge>
                </div>
              ))
            )}
          </div>
        );
      }
      case "health":
        return (
          <div className="space-y-1.5">
            {[
              {
                label: "Engine",
                icon: Activity,
                color: engineHealth.color,
                status: engineHealth.variant,
                badge: engineHealth.label,
                detail: systemHealth?.execution_backend ?? undefined,
              },
              {
                label: "Agents",
                icon: Bot,
                color: activeAgents == null ? "text-white/30" : activeAgents > 0 ? "text-cyan-400" : "text-white/30",
                status: activeAgents == null ? "warning" as const : activeAgents > 0 ? "success" as const : "warning" as const,
                badge: activeAgents == null ? "UNKNOWN" : activeAgents > 0 ? "RUNNING" : "IDLE",
                detail: activeAgents == null ? "liveness not reported" : `${activeAgents} active`,
              },
              {
                label: "WebSocket",
                icon: Wifi,
                color: wsConnected ? "text-emerald-400" : "text-amber-400",
                status: wsConnected ? "success" as const : "warning" as const,
                badge: wsConnected ? "CONNECTED" : connectionError ? "FAILED" : "DISCONNECTED",
                detail: wsConnected ? "streaming" : connectionError ? "retried" : "no feed",
              },
              {
                label: "Pipeline",
                icon: GitBranch,
                color: scheduler ? (scheduler.running ? "text-emerald-400" : "text-white/40") : "text-amber-400",
                status: !scheduler ? "warning" as const : scheduler.running ? "success" as const : "warning" as const,
                badge: !scheduler ? "UNKNOWN" : scheduler.running ? "ACTIVE" : "STANDBY",
                detail: scheduler ? (scheduler.running ? "running" : "loaded, idle") : "not loaded",
              },
              {
                label: "Capital",
                icon: Shield,
                color: systemHealth?.trading_permitted ? "text-emerald-400" : "text-amber-400",
                status: systemHealth?.trading_permitted ? "success" as const : "warning" as const,
                badge: systemHealth?.trading_permitted ? "GO" : "NO-GO",
                detail: systemHealth?.trading_permission_reason ?? "no /health reading",
              },
            ].map((svc) => (
              <div key={svc.label} className="flex items-center justify-between p-1.5 rounded bg-white/[0.02] border border-white/[0.04] gap-2">
                <span className="text-[11px] text-white/60 flex items-center gap-1.5 shrink-0">
                  <svc.icon className={cn("w-3.5 h-3.5", svc.color)} aria-hidden="true" />
                  {svc.label}
                </span>
                <div className="flex items-center gap-1.5 min-w-0">
                  {svc.detail && <span className="text-[9px] text-white/30 font-mono truncate">{svc.detail}</span>}
                  <Badge variant={svc.status} size="sm" className="text-[9px] shrink-0">{svc.badge}</Badge>
                </div>
              </div>
            ))}
          </div>
        );
      case "quick":
        return (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {QUICK_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="group flex flex-col items-center gap-1 p-2 rounded-lg bg-white/[0.02] border border-white/[0.04] hover:bg-white/[0.05] hover:border-white/[0.09] transition-[color,background-color,border-color] text-center"
              >
                <item.icon className="w-4 h-4 text-white/40 group-hover:text-emerald-400 transition-colors" aria-hidden="true" />
                <span className="text-[11px] font-medium text-white/70 group-hover:text-white">{item.name}</span>
                <span className="text-[9px] text-white/25 leading-tight">{item.desc}</span>
              </a>
            ))}
          </div>
        );
      case "prices":
        return <LivePriceGrid symbols={tickerSymbols} wsConnected={wsConnected} connectionError={connectionError} />;
      default:
        return null;
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-2xl font-bold text-white tracking-tight">Quant Nanggroe Algorithmic</h2>
          <p className="text-sm text-white/40 mt-0.5 font-mono">
            Command console · {time ? time.toLocaleTimeString() : "—"}
            <span className="text-white/20"> · capital NO-GO</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-white/[0.04] border border-white/[0.06]">
            <div className={cn("w-1.5 h-1.5 rounded-full", wsConnected ? "bg-emerald-500" : "bg-amber-500")} />
            <span className="text-[10px] font-mono font-medium text-white/50">
              {wsConnected ? "WS LIVE" : connectionError ? "RECONNECT" : "OFFLINE"}
            </span>
          </div>
          <Badge variant={killSwitch === null ? "warning" : killSwitch ? "danger" : "success"} className="text-[10px] flex items-center gap-1">
            <Shield className="w-3 h-3" />
            {killSwitch === null ? "HALT UNKNOWN" : killSwitch ? "HALTED" : "NO HALT"}
          </Badge>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleRetry} aria-label="Refresh dashboard">
            <RefreshCw className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>

      <TickerTape symbols={tickerSymbols} />

      {connectionError && (
        <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-500/20">
          <WifiOff className="w-3.5 h-3.5 text-amber-400 flex-shrink-0" />
          <p className="text-xs text-amber-200/80">{connectionError}</p>
          <Button variant="ghost" size="icon" className="h-7 w-7 ml-auto" onClick={handleRetry} aria-label="Retry feed">
            <RefreshCw className="w-3 h-3" />
          </Button>
        </div>
      )}

      <div className="space-y-2">
        {loadingStates.agents.error && (
          <ErrorDisplay error={loadingStates.agents.error} onRetry={fetchAgents} title="Agents unavailable" />
        )}
        {loadingStates.portfolio.error && (
          <ErrorDisplay error={loadingStates.portfolio.error} onRetry={fetchPortfolio} title="Portfolio unavailable" />
        )}
        {mktError && <ErrorDisplay error={mktError} onRetry={handleRetry} title="Market data unavailable" />}
        {brokersError && <ErrorDisplay error={brokersError} onRetry={handleRetry} title="Brokers unavailable" />}
        {schedulerError && <ErrorDisplay error={schedulerError} onRetry={handleRetry} title="Scheduler unavailable" />}
      </div>

      <WidgetWorkspace
        defs={WIDGETS}
        renderWidget={renderWidget}
        storageKey="qna.landing.layout.v1"
        onRefresh={handleRetry}
        emptyHint="Every landing widget is hidden. Restore one from the chooser."
      />

      {loadingStates.agents.loading && (
        <p className="text-[10px] text-white/20 animate-pulse text-center">Refreshing data...</p>
      )}
      <p className="text-[9px] font-mono text-white/20 flex items-center gap-1">
        <Cpu className="w-2.5 h-2.5" aria-hidden="true" />
        Execution backend is reported by /health; a missing backend is not a simulated one.
      </p>
    </div>
  );
}

export default function HomePage() {
  return (
    <ErrorBoundary>
      <DashboardContent />
    </ErrorBoundary>
  );
}
