"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { RiskGauge } from "@/components/shared/risk-gauge";
import { StatusCard } from "@/components/shared/status-card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { RiskCheckPanel } from "@/components/control/OpsPanels";
import { ProfileSwitcher } from "@/components/control/ProfileSwitcher";
import { apiRequest, ApiError } from "@/lib/api-client";
import { useAppStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import {
  Shield,
  Skull,
  Brain,
  CheckCircle,
  XCircle,
  AlertCircle,
  RefreshCw,
} from "lucide-react";

interface RiskCheck {
  id: number;
  name: string;
  status: "pass" | "warning" | "fail";
  value: string;
  limit: string;
}

interface RiskData {
  var95: number;
  var99: number;
  cvar95: number;
  maxDrawdown: number;
  currentDrawdown: number;
  // Backend PortfolioRiskResponse (schemas.py:311-323) sends no risk_score and
  // no kelly_fraction, so both are undefined unless a future response carries
  // them. Undefined is a DIFFERENT state from 0 and must render "—", never "0".
  kellyFraction?: number;
  riskScore?: number;
  checks: RiskCheck[];
  correlationMatrix: number[][];
  correlationLabels: string[];
  sharpe?: number;
  sortino?: number;
  winRate?: number;
  profitFactor?: number;
}

interface LiveRiskConfig {
  maxRiskPerTrade?: number;
  maxDailyLoss?: number;
  maxDailyTrades?: number;
  maxWeeklyLoss?: number;
  maxDrawdown?: number;
  maxLeverage?: number;
  maxPositionSize?: number;
  minRiskReward?: number;
  maxCorrelatedPositions?: number;
}

/**
 * RiskGauge derives its own axis from `maxValue = value * 3`, which is
 * degenerate at 0: `maxValue` of 0 is falsy, so the component silently falls
 * into percentage mode and prints "0%" under a sublabel that says "dollars" —
 * a percent number wearing a currency label.
 *
 * So the scale is only handed over when it is a real, positive, non-zero
 * measurement. A measured 0 is still a measurement and is reported as 0, with
 * the unit spelled out and no invented axis. An absent value is not a
 * measurement and gets an explicit "not measured" cell instead of a gauge that
 * would draw an empty arc — an empty arc is indistinguishable from a perfect
 * score to anyone glancing at it.
 */
function MeasuredGauge({
  value,
  label,
  unit,
  variant,
}: {
  value: number | null;
  label: string;
  unit: string;
  variant: string;
}) {
  const frame = "flex flex-col items-center text-center";

  if (value == null) {
    return (
      <div className={cn(frame, "py-2")}>
        <span className="text-sm font-mono font-bold text-white/30">—</span>
        <p className="text-[10px] text-white/30 mt-0.5">{label}</p>
        <p className="text-[11px] text-white/50 mt-0.5">not measured</p>
      </div>
    );
  }

  if (value === 0) {
    return (
      <div className={cn(frame, "py-2")}>
        <span className="text-sm font-mono font-bold text-white/70">0 {unit}</span>
        <p className="text-[10px] text-white/30 mt-0.5">{label}</p>
        <p className="text-[11px] text-white/50 mt-0.5">measured zero — no scale to plot</p>
      </div>
    );
  }

  return <RiskGauge value={value} maxValue={value * 3} label={label} sublabel={unit} variant={variant} />;
}

function RiskContent() {
  const { killSwitch, toggleKillSwitch, killSwitchStatus, loadingStates } = useAppStore();
  const [riskData, setRiskData] = useState<RiskData | null>(null);
  const [riskConfig, setRiskConfig] = useState<LiveRiskConfig | null>(null);
  const [liveEquity, setLiveEquity] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRiskData = async () => {
    setLoading(true);
    setError(null);
    try {
      // ponytail: backend omits perf fields -> leave undefined, render "—"
      //
      // The raw payload is mapped HERE rather than through portfolioApi.getRisk()
      // because that helper's `num()` maps an absent field to 0. risk_score and
      // kelly_fraction are absent from PortfolioRiskResponse, so `num()` would
      // hand this page a real-looking 0 for both — the exact "failure rendered as
      // good news" shape. Presence is decided by whether the KEY is in the
      // response, so a genuine 0 and a missing field stay distinguishable.
      const raw = await apiRequest<Record<string, unknown>>("/api/portfolio/risk");
      const present = (v: unknown): number | undefined =>
        typeof v === "number" && Number.isFinite(v) ? v : undefined;
      // Fields declared float = 0.0 in the schema: the backend always sends
      // them, so a 0 here IS a measurement and stays 0.
      const declared = (v: unknown): number => present(v) ?? 0;
      const numArray = (v: unknown): number[][] =>
        Array.isArray(v) ? v.filter((row): row is number[] => Array.isArray(row) && row.every((n) => typeof n === "number")) : [];
      const strArray = (v: unknown): string[] =>
        Array.isArray(v) ? v.filter((s): s is string => typeof s === "string") : [];
      setRiskData({
        var95: declared(raw.var_95),
        var99: declared(raw.var_99),
        cvar95: declared(raw.cvar_95),
        maxDrawdown: declared(raw.max_drawdown),
        currentDrawdown: declared(raw.current_drawdown),
        // Real measurements — the schema declares both as float.
        sharpe: declared(raw.sharpe_ratio),
        sortino: declared(raw.sortino_ratio),
        kellyFraction: present(raw.kelly_fraction),
        riskScore: present(raw.risk_score),
        // Not in PortfolioRiskResponse — left empty so the panels below render
        // their explicit "not measured" state rather than an empty list that
        // reads like a gate that evaluated and found nothing to report.
        checks: Array.isArray(raw.checks) ? (raw.checks as RiskCheck[]) : [],
        correlationMatrix: numArray(raw.correlation_matrix),
        correlationLabels: strArray(raw.correlation_labels),
      });
    } catch (err) {
      // A 503 here is a refusal with a reason ("REAL-ONLY mode: no MT5
      // account connected"). Reporting that as "unreachable" replaces a
      // precise refusal with a network story the operator cannot act on.
      const detail =
        err instanceof ApiError && err.body && typeof err.body === "object" && "detail" in err.body
          ? String((err.body as { detail: unknown }).detail)
          : null;
      setError(detail ? `Risk data unavailable — ${detail}` : "Risk data unavailable — backend /api/portfolio/risk unreachable");
    }
    // Live constitutional limits — independent of risk payload so one failure doesn't block the other
    try {
      const cfg = await apiRequest<LiveRiskConfig>("/api/risk-config");
      setRiskConfig(cfg);
    } catch {
      setRiskConfig(null);
    }
    // Live equity for Kelly sizing — independent fetch
    try {
      const summary = await apiRequest<{ total_value: number }>("/api/portfolio/summary");
      if (typeof summary?.total_value === "number" && summary.total_value > 0) {
        setLiveEquity(summary.total_value);
      } else {
        setLiveEquity(null);
      }
    } catch {
      setLiveEquity(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadRiskData(); }, []);

  const checkIcon = (status: string) => {
    switch (status) {
      case "pass":
        return <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />;
      case "warning":
        return <AlertCircle className="w-3.5 h-3.5 text-amber-400" />;
      case "fail":
        return <XCircle className="w-3.5 h-3.5 text-red-400" />;
      default:
        return null;
    }
  };

  const pct = (v: number | undefined, digits = 1) =>
    v != null && isFinite(v) ? `${(v * 100).toFixed(digits)}%` : "—";

  if (loading && !riskData) {
    return (
      <div className="space-y-4 animate-slide-up">
        <div className="h-8 w-64 rounded-lg bg-white/5 animate-pulse" />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-32 rounded-xl bg-white/5 animate-pulse" />
          ))}
        </div>
        <LoadingSkeleton variant="page" />
      </div>
    );
  }

  if (!riskData) {
    // A disconnected broker removes the MEASURED risk panels (VaR, drawdown
    // utilisation). It does not remove the constitutional limits: those come
    // from /api/risk-config, an independent read. Hiding them behind the
    // portfolio failure made an armed policy look absent.
    const limitRows: { name: string; value: string }[] = riskConfig
      ? [
          { name: "Max Risk Per Trade", value: pct(riskConfig.maxRiskPerTrade) },
          { name: "Max Daily Loss", value: pct(riskConfig.maxDailyLoss) },
          { name: "Max Weekly Loss", value: pct(riskConfig.maxWeeklyLoss) },
          { name: "Max Drawdown", value: pct(riskConfig.maxDrawdown, 0) },
          { name: "Max Leverage", value: riskConfig.maxLeverage != null ? `${riskConfig.maxLeverage.toFixed(1)}x` : "—" },
          { name: "Max Daily Trades", value: riskConfig.maxDailyTrades != null ? String(riskConfig.maxDailyTrades) : "—" },
          { name: "Min Risk / Reward", value: riskConfig.minRiskReward != null ? `${riskConfig.minRiskReward.toFixed(1)} : 1` : "—" },
          { name: "Max Correlated Positions", value: riskConfig.maxCorrelatedPositions != null ? String(riskConfig.maxCorrelatedPositions) : "—" },
        ]
      : [];
    return (
      <div className="space-y-4 animate-slide-up">
        <div className="flex items-start gap-3">
          <Shield className="w-5 h-5 text-cyan-400 mt-0.5" />
          <div>
            <h2 className="text-xl font-bold text-white">Risk</h2>
            <p className="text-sm text-white/40 mt-0.5">
              Constitutional limits remain in force; broker-measured exposure is unavailable.
            </p>
          </div>
        </div>

        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/20">
          <p className="text-sm text-red-400">{error || "No risk data available"}</p>
          <p className="text-xs text-white/40 mt-1">
            VaR, CVaR and drawdown utilisation are not measured without an MT5
            account. They are shown as unavailable — not as zero.
          </p>
        </div>

        <ChartCard
          title="Constitutional Limits"
          subtitle={
            riskConfig
              ? "Live from /api/risk-config • usage is NOT measured — no endpoint reports realised risk, loss or leverage"
              : "limits not measured (backend /api/risk-config unreachable)"
          }
        >
          {riskConfig ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
              {limitRows.map((row) => (
                <div key={row.name} className="flex items-center justify-between border-b border-white/[0.04] pb-2">
                  <span className="text-xs text-white/50">{row.name}</span>
                  <span className="font-mono text-sm text-white/80">{row.value}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-6 text-center text-sm text-white/40">
              Limits could not be read. Nothing is asserted.
            </p>
          )}
        </ChartCard>

        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={loadRiskData} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />Retry
          </Button>
        </div>
      </div>
    );
  }

  const data = riskData;

  // risk_score is NOT in PortfolioRiskResponse (schemas.py:311-323) — it arrives
  // undefined on every response, so `undefined` must flow all the way to the UI.
  // Coercing it to 0 here is what made the headline gauge read "Low Risk" and the
  // card read a green "0/100": a missing field dressed as a perfect score.
  const riskScore = typeof data.riskScore === "number" && Number.isFinite(data.riskScore)
    ? data.riskScore
    : null;
  const var95 = Math.abs(data.var95);
  const cvar95 = Math.abs(data.cvar95);
  const drawdown = data.maxDrawdown;

  // kelly_fraction is likewise absent from PortfolioRiskResponse.
  const kellyFraction = typeof data.kellyFraction === "number" && Number.isFinite(data.kellyFraction)
    ? data.kellyFraction
    : null;

  // Only `limit` has a backend source. `current` and `used` do not: no endpoint
  // reports realised per-trade risk, realised daily/weekly loss, or realised
  // leverage, so those rows are null and render "—" with NO bar. A fabricated
  // `used: 83` previously painted a RED "Max Weekly Loss" alarm out of nothing.
  const drawdownLimit = riskConfig?.maxDrawdown;
  const drawdownUsed =
    riskConfig?.maxDrawdown != null && riskConfig.maxDrawdown > 0 && Number.isFinite(data.maxDrawdown)
      ? Math.min(100, Math.round((data.maxDrawdown / (riskConfig.maxDrawdown * 100)) * 100))
      : null;

  // Utilisation of the WORST drawdown ever seen. Requires a non-zero denominator:
  // 0/0 is NaN, and `Math.max(maxDrawdown, 1)` would quietly floor a genuinely
  // small max drawdown at 1% and understate how much of it has been used.
  // null means "there is no denominator", which the bar must not render.
  const ddUtilization =
    Number.isFinite(data.currentDrawdown) &&
    Number.isFinite(data.maxDrawdown) &&
    data.maxDrawdown > 0
      ? data.currentDrawdown / data.maxDrawdown
      : null;
  const limitRows: { name: string; current: string | null; limit: string; used: number | null }[] = [
    { name: "Max Risk Per Trade", current: null, limit: pct(riskConfig?.maxRiskPerTrade), used: null },
    { name: "Max Daily Loss", current: null, limit: pct(riskConfig?.maxDailyLoss), used: null },
    { name: "Max Weekly Loss", current: null, limit: pct(riskConfig?.maxWeeklyLoss), used: null },
    {
      name: "Max Drawdown",
      // max_drawdown IS measured (RiskManager drawdown state) and maxDrawdown IS
      // configured, so this row is the one real current/limit/utilisation pair.
      current: Number.isFinite(data.maxDrawdown) ? `${data.maxDrawdown.toFixed(1)}%` : null,
      limit: pct(drawdownLimit, 0),
      used: drawdownUsed,
    },
    // Realised leverage needs a broker position feed; risk-config only states the cap.
    { name: "Max Leverage", current: null, limit: riskConfig?.maxLeverage != null ? `${riskConfig.maxLeverage.toFixed(1)}x` : "—", used: null },
  ];

  // Kelly sizing base: live equity from /api/portfolio/summary. When that fetch
  // fails there is NO base — a hardcoded $25k would size a real order off a
  // number the operator never configured, so the dollar figure renders "—".
  const recommendedSize =
    kellyFraction != null && liveEquity != null
      ? `$${Math.round(kellyFraction * liveEquity).toLocaleString()}`
      : "—";

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Shield className="w-5 h-5 text-amber-400" />
            Risk Management
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            VaR • CVaR • Kelly Criterion • 9-checkpoint gate • Kill Switch • limit USAGE and CURRENT figures are not measured (no backend source) — shown as &quot;—&quot;, not as 0
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-white/30 hover:text-white/50"
            onClick={loadRiskData}
            disabled={loading}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </Button>
          <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-red-500/5 border border-red-500/20">
            <Skull className="w-4 h-4 text-red-400" />
            <span className="text-sm text-red-400 font-medium">Kill Switch</span>
            {loadingStates.killSwitch.loading ? (
              <RefreshCw className="w-3.5 h-3.5 text-red-300 animate-spin" />
            ) : loadingStates.killSwitch.error ? (
              <span className="text-[10px] text-red-400/70" title={loadingStates.killSwitch.error}>!</span>
            ) : null}
            {/* A binary switch has no third position, so an unmeasured
                state cannot be rendered as one. `null` disables the control
                instead of resolving it either way -- forcing it to `false`
                would display "not halted" over a halt nobody has read yet. */}
            <Switch
              checked={killSwitch === true}
              onCheckedChange={toggleKillSwitch}
              disabled={loadingStates.killSwitch.loading || killSwitch === null}
            />
          </div>
        </div>
      </div>

      {/* Kill Switch Warning */}
      {killSwitch && (
        <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/30 flex items-center gap-3 animate-slide-up">
          <Skull className="w-6 h-6 text-red-400 flex-shrink-0" />
          <div>
            <p className="text-sm font-medium text-red-400">EMERGENCY KILL SWITCH ACTIVE</p>
            {killSwitchStatus?.activation_reason && (
              <p className="text-xs text-red-400/60 mt-0.5">
                Reason: {killSwitchStatus.activation_reason}
              </p>
            )}
            <p className="text-xs text-red-400/60 mt-0.5">
              All trading operations suspended. No new orders will be placed. Existing orders may be cancelled.
            </p>
          </div>
        </div>
      )}

      {/* Error State */}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={loadRiskData}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}

      {/* Kill Switch Error */}
      {loadingStates.killSwitch.error && !killSwitch && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2 animate-slide-up">
          <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">Kill Switch: {loadingStates.killSwitch.error}</p>
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <StatusCard
          title="Risk Score"
          value={riskScore == null ? "—" : `${riskScore}/100`}
          // info, never success: a null score means the backend sent no
          // risk_score field, which is not a good score — it is no score.
          variant={riskScore == null ? "info" : riskScore > 60 ? "danger" : riskScore > 35 ? "warning" : "success"}
          subtitle={riskScore == null ? "not reported by /api/portfolio/risk" : undefined}
          trend={riskScore == null ? "neutral" : riskScore > 50 ? "down" : "up"}
        />
        <StatusCard
          title="Sharpe Ratio"
          value={data.sharpe == null ? "—" : data.sharpe.toFixed(2)}
          variant={data.sharpe == null ? "info" : data.sharpe > 2 ? "success" : data.sharpe > 1 ? "info" : "warning"}
        />
        <StatusCard
          title="Sortino Ratio"
          value={data.sortino == null ? "—" : data.sortino.toFixed(2)}
          variant={data.sortino == null ? "info" : data.sortino > 2 ? "success" : "info"}
        />
        <StatusCard
          title="Win Rate"
          value={data.winRate == null ? "—" : `${data.winRate}%`}
          variant={data.winRate == null ? "info" : data.winRate > 60 ? "success" : "warning"}
        />
        <StatusCard
          title="Profit Factor"
          value={data.profitFactor == null ? "—" : data.profitFactor.toFixed(2)}
          variant={data.profitFactor == null ? "info" : data.profitFactor > 2 ? "success" : data.profitFactor > 1.5 ? "info" : "warning"}
        />
      </div>

      {/* Risk Gauges */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {/* Overall Risk: RiskGauge's own label asserts "Low Risk" from a
            threshold comparison (risk-gauge.tsx:49). With no risk_score in the
            response that comparison would be made against a value that does
            not exist, so the gauge is withheld entirely rather than shown
            asserting a risk level nobody measured. */}
        {riskScore == null ? (
          <div className="flex flex-col items-center text-center py-2">
            <span className="text-sm font-mono font-bold text-white/30">—</span>
            <p className="text-[10px] text-white/30 mt-0.5">Overall Risk</p>
            <p className="text-[11px] text-white/50 mt-0.5">not measured — no risk_score in /api/portfolio/risk</p>
          </div>
        ) : (
          <RiskGauge
            value={riskScore}
            label="Overall Risk"
            sublabel="/100"
            variant={riskScore > 60 ? "danger" : riskScore > 35 ? "warning" : "success"}
          />
        )}
        <MeasuredGauge value={var95} label="VaR (95%)" unit="dollars" variant="warning" />
        <MeasuredGauge value={cvar95} label="CVaR (95%)" unit="dollars" variant="danger" />
        <MeasuredGauge value={drawdown} label="Max Drawdown" unit="percent" variant="danger" />
      </div>

      <Tabs defaultValue="checks">
        <TabsList>
          <TabsTrigger value="checks">Risk Checks</TabsTrigger>
          <TabsTrigger value="correlation">Correlation</TabsTrigger>
          <TabsTrigger value="kelly">Kelly & Sizing</TabsTrigger>
          <TabsTrigger value="parity">Risk Parity</TabsTrigger>
          <TabsTrigger value="performance">Performance</TabsTrigger>
        </TabsList>

        <TabsContent value="checks">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
            {/* PortfolioRiskResponse (schemas.py:311-323) has no `checks` field, so
                this list is empty on every successful response. An empty list is
                not a passing gate — it renders an explicit unmeasured state
                rather than an empty success-looking panel. */}
            <ChartCard
              title="9-Checkpoint Risk Gate"
              subtitle={
                data.checks.length === 0
                  ? "not measured — /api/portfolio/risk sends no checks array"
                  : "Constitutional risk checks"
              }
            >
              <div className="space-y-2">
                {data.checks.length === 0 ? (
                  <p className="text-xs text-white/35 leading-relaxed border border-dashed border-white/10 rounded-lg px-3 py-3">
                    No per-check evaluation is reported. Reporting pass/warn/fail
                    per constitutional checkpoint would require the risk endpoint to
                    return a <span className="font-mono">checks[]</span> array; it
                    does not, so this gate cannot be shown as passing.
                  </p>
                ) : (
                  data.checks.map((check) => (
                    <div
                      key={check.id}
                      className={cn(
                        "flex items-center justify-between p-3 rounded-lg border transition-colors",
                        check.status === "pass"
                          ? "bg-emerald-500/[0.03] border-emerald-500/10"
                          : check.status === "warning"
                            ? "bg-amber-500/[0.05] border-amber-500/15"
                            : "bg-red-500/[0.05] border-red-500/15",
                      )}
                    >
                      <div className="flex items-center gap-3">
                        {checkIcon(check.status)}
                        <div>
                          <p className="text-xs font-medium text-white/70">{check.name}</p>
                          <p className="text-[10px] text-white/30">
                            Value: <span className="text-white/50">{check.value}</span> • Limit: <span className="text-white/50">{check.limit}</span>
                          </p>
                        </div>
                      </div>
                      <Badge
                        variant={check.status === "pass" ? "success" : check.status === "warning" ? "warning" : "danger"}
                        className="text-[10px]"
                      >
                        {check.status.toUpperCase()}
                      </Badge>
                    </div>
                  ))
                )}
              </div>
            </ChartCard>

            {/* M3 (uiux-audit 2026-10-26): the chart above is permanently empty
                because /api/portfolio/risk sends no checks[] (see its subtitle).
                The actionable verdict ("which gate rejects?") lives in the
                read-only risk-check probe — surfaced here so the operator does
                not have to hunt for it in /ops. */}
            <div className="mt-4">
              <ProfileSwitcher />
            </div>
            <div className="mt-4">
              <RiskCheckPanel />
            </div>

            <div className="space-y-4">
              <ChartCard
                title="Constitutional Limits"
                subtitle={
                  riskConfig
                    ? "Limits are live from /api/risk-config • current usage is NOT measured — no endpoint reports realised risk, loss or leverage, so it shows —"
                    : "limits not measured (backend /api/risk-config unreachable) • current usage is NOT measured either — no endpoint reports it"
                }
              >
                <div className="space-y-3">
                  {limitRows.map((item, i) => (
                    <div key={i}>
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-xs text-white/50">{item.name}</span>
                        <span className="text-[10px] text-white/30">
                          {item.current ?? "—"} / {item.limit}
                        </span>
                      </div>
                      {/* No bar at all when `used` has no backend source. A zero-width
                          bar still reads as "a measurement came back and it was 0%",
                          which is exactly the failure this page must not commit. */}
                      {item.used == null ? (
                        <p className="text-[11px] text-white/50">usage not measured</p>
                      ) : (
                        <div className="h-1.5 bg-white/5 rounded-full overflow-hidden">
                          <div
                            className={cn(
                              "h-full rounded-full transition-[width]",
                              item.used > 80 ? "bg-red-400" : item.used > 60 ? "bg-amber-400" : "bg-emerald-400",
                            )}
                            style={{ width: `${item.used}%` }}
                          />
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </ChartCard>

              <ChartCard title="Emotional Lockout" subtitle="Trading psychology monitor">
                {/* No endpoint reports per-agent emotional/psychological state, so
                    this card cannot say the system is in "Autonomous Mode" — that
                    emerald badge asserted a healthy operating mode with zero
                    fetches behind it. It now states the measurement is absent. */}
                <div className="p-4 rounded-lg bg-white/[0.02] border border-white/[0.06] text-center">
                  <Brain className="w-8 h-8 text-white/30 mx-auto mb-2" />
                  <p className="text-sm font-medium text-white/60">Not measured</p>
                  <p className="text-xs text-white/30 mt-1">
                    No backend endpoint reports agent emotional state or lockout
                    status, so neither &quot;Autonomous Mode&quot; nor a lockout can be
                    asserted here. An endpoint returning per-agent lockout state
                    would be required before this card says anything.
                  </p>
                </div>
              </ChartCard>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="correlation">
          <ChartCard
            title="Correlation Matrix"
            subtitle={
              data.correlationMatrix.length === 0
                ? "not measured — /api/portfolio/risk sends no correlation matrix"
                : "Asset correlation heatmap"
            }
            className="mt-3"
          >
            {data.correlationMatrix.length === 0 ? (
              <p className="text-xs text-white/35 leading-relaxed border border-dashed border-white/10 rounded-lg px-3 py-3">
                No correlation matrix is returned by the risk endpoint, so no
                pairwise relationship is plotted. A correlation matrix would
                require the risk response (or a dedicated endpoint) to carry
                <span className="font-mono"> correlation_matrix</span> plus its
                asset labels.
              </p>
            ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="p-2" />
                    {data.correlationLabels.map((label) => (
                      <th key={label} className="p-2 text-xs text-white/40 font-medium">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.correlationMatrix.map((row, i) => (
                    <tr key={i}>
                      <td className="p-2 text-xs text-white/40 font-medium">
                        {data.correlationLabels[i]}
                      </td>
                      {row.map((val, j) => {
                        const color =
                          val > 0.7
                            ? "bg-red-500/30"
                            : val > 0.5
                              ? "bg-amber-500/20"
                              : val > 0.3
                                ? "bg-amber-500/10"
                                : val < -0.1
                                  ? "bg-blue-500/15"
                                  : "bg-white/5";
                        return (
                          <td key={j} className="p-1">
                            <div
                              className={cn(
                                "w-12 h-12 rounded flex items-center justify-center text-xs font-mono",
                                color,
                              )}
                            >
                              <span className={val > 0.7 ? "text-red-300" : val > 0.3 ? "text-amber-300" : "text-white/50"}>
                                {val.toFixed(2)}
                              </span>
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </ChartCard>
        </TabsContent>

        <TabsContent value="kelly">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
            <ChartCard title="Kelly Criterion" subtitle="Optimal position sizing">
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] text-center">
                    <p className="text-xs text-white/40 mb-1">Kelly Fraction</p>
                    <p className="text-2xl font-mono font-bold text-amber-400">
                      {kellyFraction == null ? "—" : `${(kellyFraction * 100).toFixed(1)}%`}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] text-center">
                    <p className="text-xs text-white/40 mb-1">Half-Kelly</p>
                    <p className="text-2xl font-mono font-bold text-emerald-400">
                      {kellyFraction == null ? "—" : `${(kellyFraction * 50).toFixed(1)}%`}
                    </p>
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <p className="text-xs text-white/40 mb-2">Kelly Parameters</p>
                  <div className="space-y-2">
                    <div className="flex justify-between">
                      <span className="text-xs text-white/40">Win Probability</span>
                      <span className="text-xs font-mono text-white/70">{data.winRate == null ? "—" : `${data.winRate}%`}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-xs text-white/40">Win/Loss Ratio</span>
                      <span className="text-xs font-mono text-white/70">{data.profitFactor == null ? "—" : data.profitFactor.toFixed(2)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-xs text-white/40">Recommended Size</span>
                      <span
                        className={cn(
                          "text-xs font-mono",
                          recommendedSize === "—" ? "text-white/30" : "text-emerald-400",
                        )}
                      >
                        {recommendedSize}
                      </span>
                    </div>
                    <p className="text-[10px] text-white/25">
                      {kellyFraction == null
                        ? "not measured — /api/portfolio/risk sends no kelly_fraction"
                        : liveEquity != null
                          ? `of live equity $${liveEquity.toLocaleString()} (via /api/portfolio/summary)`
                          : "not measured — equity base unavailable from /api/portfolio/summary, so no size is computed (no fallback equity is assumed)"}
                    </p>
                  </div>
                </div>
              </div>
            </ChartCard>

            <ChartCard title="Position Sizing" subtitle="Risk-adjusted sizing (FX/Commodity focus) • static reference — not live">
              <div className="space-y-3">
                {[
                  { symbol: "XAUUSD", kelly: 15, halfKelly: 7.5, note: "Gold — archive_aroon specialist" },
                  { symbol: "EURUSD", kelly: 12, halfKelly: 6, note: "FX Major — kaufman_ama specialist" },
                  { symbol: "GBPUSD", kelly: 10, halfKelly: 5, note: "FX Major — kaufman_ama" },
                  { symbol: "USOIL", kelly: 8, halfKelly: 4, note: "Energy — needs WF validation" },
                ].map((item) => (
                  <div key={item.symbol} className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-medium text-white">{item.symbol}</span>
                      <span className="text-xs font-mono text-emerald-400">
                        {item.halfKelly}% allocation
                      </span>
                    </div>
                    <div className="h-1.5 bg-white/5 rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full bg-emerald-400/60"
                        style={{ width: `${item.halfKelly * 5}%` }}
                      />
                    </div>
                    <p className="text-[10px] text-white/25 mt-1.5">{item.note}</p>
                  </div>
                ))}
              </div>
            </ChartCard>
          </div>
        </TabsContent>

        <TabsContent value="parity">
          <ChartCard title="Risk Parity Allocation" subtitle="Equal risk contribution (FX/Commodity) • static reference — not live" className="mt-3">
            <div className="space-y-3">
              {[
                { name: "XAUUSD", riskContrib: 30, weight: 30, vol: 15 },
                { name: "EURUSD", riskContrib: 25, weight: 25, vol: 8 },
                { name: "GBPUSD", riskContrib: 20, weight: 20, vol: 10 },
                { name: "USOIL", riskContrib: 15, weight: 15, vol: 28 },
                { name: "USDJPY", riskContrib: 10, weight: 10, vol: 7 },
              ].map((item) => (
                <div key={item.name} className="flex items-center gap-3">
                  <span className="text-xs text-white/50 w-16">{item.name}</span>
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-2 bg-white/5 rounded-full overflow-hidden">
                        <div
                          className="h-full rounded-full bg-blue-400/60"
                          style={{ width: `${item.weight * 4}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-mono text-white/40 w-10">{item.weight}%</span>
                    </div>
                    <div className="flex items-center gap-2 mt-0.5">
                      <div className="flex-1 h-1 bg-white/5 rounded-full overflow-hidden">
                        <div
                          className="h-full rounded-full bg-amber-400/40"
                          style={{ width: `${item.riskContrib * 4}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-mono text-amber-400/60 w-10">{item.riskContrib}%</span>
                    </div>
                  </div>
                  <span className="text-[10px] text-white/30 w-12 text-right">σ {item.vol}%</span>
                </div>
              ))}
            </div>
            {/* The weights above are a static reference, not a measurement, so no
                weight deviation can be computed from them. A success badge here
                would be a verdict derived from invented numbers: it could never
                read anything but "Balanced". Parity would need live per-symbol
                weights (e.g. positions[].weight from /api/portfolio/summary) and
                each symbol's volatility to become a real verdict. */}
            <div className="mt-4 p-2 rounded-lg bg-white/[0.03] border border-white/[0.04]">
              <div className="flex items-center justify-between">
                <span className="text-xs text-white/40">Risk Parity Status</span>
                <Badge variant="info" className="text-[10px]">Not measured</Badge>
              </div>
              <p className="text-[10px] text-white/25 mt-1">
                No backend source reports live per-symbol weights or volatility, so
                weight deviation cannot be computed. Weights above are a static
                reference, not a measurement.
              </p>
            </div>
          </ChartCard>
        </TabsContent>

        <TabsContent value="performance">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
            <ChartCard title="Risk-Adjusted Returns" subtitle="Sharpe, Sortino, Calmar ratios">
              <div className="space-y-3">
                {[
                  { label: "Sharpe Ratio", value: data.sharpe, max: 3, color: "bg-blue-400" },
                  { label: "Sortino Ratio", value: data.sortino, max: 3, color: "bg-emerald-400" },
                  { label: "Win Rate", value: data.winRate == null ? null : data.winRate / 100, max: 1, color: "bg-purple-400", pct: true },
                  { label: "Profit Factor", value: data.profitFactor == null ? null : Math.min(data.profitFactor / 3, 1), max: 1, color: "bg-amber-400" },
                ].map((item) => (
                  <div key={item.label}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs text-white/50">{item.label}</span>
                      <span className="text-xs font-mono text-white/70">
                        {item.value == null ? "—" : item.pct ? `${(item.value * 100).toFixed(1)}%` : item.value.toFixed(2)}
                      </span>
                    </div>
                    {/* No bar when unmeasured: a zero-width fill still renders as
                        "a measurement arrived and it was 0.00". */}
                    {item.value == null ? (
                      <p className="text-[11px] text-white/50">not measured</p>
                    ) : (
                      <div className="h-2 bg-white/5 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${item.color}/60 transition-[width]`}
                          style={{ width: `${(item.value / item.max) * 100}%` }}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </ChartCard>

            <ChartCard title="Drawdown Analysis" subtitle="Current vs Max drawdown">
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] text-center">
                    <p className="text-xs text-white/40 mb-1">Current Drawdown</p>
                    <p className={`text-2xl font-mono font-bold ${data.currentDrawdown > 3 ? "text-red-400" : "text-amber-400"}`}>
                      -{data.currentDrawdown.toFixed(1)}%
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] text-center">
                    <p className="text-xs text-white/40 mb-1">Max Drawdown</p>
                    <p className="text-2xl font-mono font-bold text-red-400">
                      -{data.maxDrawdown.toFixed(1)}%
                    </p>
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <p className="text-xs text-white/40 mb-2">Drawdown Utilization</p>
                  {/* Two defects in one bar.

                      (a) When max drawdown is 0 the ratio is 0/0 = NaN, and both
                          `NaN > 0.7` and `NaN > 0.4` are FALSE — so the "low
                          risk" branch painted a GREEN bar and a "0% used" label
                          for a comparison that was never made. There is no
                          denominator, so there is no utilisation.

                      (b) `Math.max(data.maxDrawdown, 1)` silently substituted a
                          denominator of 1 for any real max drawdown below 1%,
                          so a book that HAD drawn down 0.5% of its 1% worst
                      case reported "50% used" when it was at 100%. That
                      understates realised drawdown on a risk page. */}
                  {ddUtilization == null ? (
                    <p className="text-xs text-white/30">
                      not measured — max drawdown has no non-zero value, so utilisation against it is undefined
                    </p>
                  ) : (
                    <>
                      <div className="h-3 bg-white/5 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-[width] ${
                            ddUtilization > 0.7
                              ? "bg-red-400"
                              : ddUtilization > 0.4
                                ? "bg-amber-400"
                                : "bg-emerald-400"
                          }`}
                          style={{ width: `${Math.min(100, ddUtilization * 100)}%` }}
                        />
                      </div>
                      <div className="flex justify-between mt-1">
                        <span className="text-[10px] text-white/30">0%</span>
                        <span className="text-[10px] text-white/30">{Math.round(ddUtilization * 100)}% used</span>
                        <span className="text-[10px] text-white/30">100%</span>
                      </div>
                    </>
                  )}
                </div>
              </div>
            </ChartCard>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function RiskPage() {
  return (
    <ErrorBoundary>
      <RiskContent />
    </ErrorBoundary>
  );
}
