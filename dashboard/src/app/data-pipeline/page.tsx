"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { StatusCard } from "@/components/shared/status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { causalApi } from "@/lib/api-client";
import type {
  CotData, SmtPair, ThesisData, BiasData, MacroWeather,
  DccStatus, CmePrices, CmeReturns, DccPairCorrelation,
} from "@/lib/api-client";
import { cn } from "@/lib/utils";
import {
  RefreshCw, TrendingUp, TrendingDown, Minus, AlertTriangle,
  Globe, Activity, BarChart3, Cpu,
} from "lucide-react";


function CotRow({ inst }: { inst: CotData["instruments"][0] }) {
  const SentIcon = inst.sentiment === "bullish" ? TrendingUp : inst.sentiment === "bearish" ? TrendingDown : Minus;
  return (
    <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-white/[0.02]">
      <span className="text-sm text-white/70 flex-1">{inst.name}</span>
      <span className={cn("text-xs font-mono", inst.net_long > 0 ? "text-emerald-400" : "text-red-400")}>
        {inst.net_long > 0 ? "+" : ""}{inst.net_long}
      </span>
      <span className={cn("text-xs font-mono", inst.change_week > 0 ? "text-emerald-400" : "text-red-400")}>
        {inst.change_week > 0 ? "+" : ""}{inst.change_week}
      </span>
      <Badge variant={inst.sentiment === "bullish" ? "success" : inst.sentiment === "bearish" ? "danger" : "default"}>
        <SentIcon className="w-3 h-3 mr-1" />
        {inst.sentiment}
      </Badge>
    </div>
  );
}

function BiasRow({ bias }: { bias: BiasData }) {
  return (
    <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-white/[0.02]">
      <span className="text-sm text-white/70 flex-1">{bias.name}</span>
      <span className="text-xs font-mono text-white/40">{bias.source}</span>
      <div className="w-16 h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div
          className={cn(
            "h-full rounded-full",
            bias.direction === "bullish" ? "bg-emerald-500" : bias.direction === "bearish" ? "bg-red-500" : "bg-white/30",
          )}
          style={{ width: `${bias.strength * 100}%` }}
        />
      </div>
      <Badge variant={bias.direction === "bullish" ? "success" : bias.direction === "bearish" ? "danger" : "default"}>
        {bias.direction}
      </Badge>
    </div>
  );
}

function DataPipelineContent() {
  // `status`, `msi` and `pipeline` are deliberately NOT held as state: the render
  // below reads no single field out of them (see the note at each panel). Their
  // raw shapes are asserted nowhere on this page, so keeping them would only
  // invite a fabricated field to be read back out of a mapper. All three are
  // still fetched, so a failure on them is still reported.
  const [cot, setCot] = useState<CotData | null>(null);
  const [smtPairs, setSmtPairs] = useState<SmtPair[]>([]);
  const [thesis, setThesis] = useState<ThesisData | null>(null);
  const [biases, setBiases] = useState<BiasData[]>([]);
  const [weather, setWeather] = useState<MacroWeather | null>(null);
  const [dcc, setDcc] = useState<DccStatus | null>(null);
  const [cmePrices, setCmePrices] = useState<CmePrices | null>(null);
  const [cmeReturns, setCmeReturns] = useState<CmeReturns | null>(null);
  const [pairA, setPairA] = useState("");
  const [pairB, setPairB] = useState("");
  const [pairResult, setPairResult] = useState<DccPairCorrelation | null>(null);
  const [pairError, setPairError] = useState<string | null>(null);
  const [refreshingDcc, setRefreshingDcc] = useState(false);
  const [dccArm, setDccArm] = useState(false);
  const [dccRefreshMsg, setDccRefreshMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // One flag per endpoint. Promise.allSettled never rejects, so the previous
  // `catch { setError(...) }` was dead code: every panel below quietly kept its
  // previous/empty value and a dead backend looked like a healthy idle engine.
  const [failures, setFailures] = useState<string[]>([]);
  const error = failures.length ? failures.join("; ") : null;
  const [panelError, setPanelError] = useState<Record<string, string>>({});

  const loadData = async () => {
    setLoading(true);
    setFailures([]);
    setPanelError({});
    const names = [
      "/api/causal/status",
      "/api/causal/cot",
      "/api/causal/msi",
      "/api/causal/smt/pairs",
      "/api/causal/thesis",
      "/api/causal/biases",
      "/api/causal/weather",
      "/api/causal/pipeline",
      "/api/causal/dcc/status",
      "/api/causal/cme/prices",
      "/api/causal/cme/returns",
    ] as const;
    const results = await Promise.allSettled([
      causalApi.getStatus(),
      causalApi.getCotData(),
      causalApi.getMsi(),
      causalApi.getSmtPairs(),
      causalApi.getThesis(),
      causalApi.getBiases(),
      causalApi.getMacroWeather(),
      causalApi.getPipeline(),
      causalApi.getDccStatus(),
      causalApi.getCmePrices(),
      causalApi.getCmeReturns(),
    ]);
    const failed: string[] = [];
    const perPanel: Record<string, string> = {};
    results.forEach((r, i) => {
      if (r.status === "rejected") {
        const msg = r.reason instanceof Error ? r.reason.message : String(r.reason);
        failed.push(`${names[i]}: ${msg}`);
        perPanel[names[i]] = msg;
      }
    });
    setFailures(failed);
    setPanelError(perPanel);
    if (results[1].status === "fulfilled") setCot(results[1].value); else setCot(null);
    if (results[3].status === "fulfilled") setSmtPairs(results[3].value); else setSmtPairs([]);
    if (results[4].status === "fulfilled") setThesis(results[4].value); else setThesis(null);
    if (results[5].status === "fulfilled") setBiases(results[5].value); else setBiases([]);
    if (results[6].status === "fulfilled") setWeather(results[6].value); else setWeather(null);
    if (results[8].status === "fulfilled") setDcc(results[8].value); else setDcc(null);
    if (results[9].status === "fulfilled") setCmePrices(results[9].value); else setCmePrices(null);
    if (results[10].status === "fulfilled") setCmeReturns(results[10].value); else setCmeReturns(null);
    setLoading(false);
  };

  useEffect(() => { loadData(); }, []);

  const lookupPair = async () => {
    setPairError(null);
    setPairResult(null);
    if (!pairA.trim() || !pairB.trim()) {
      setPairError("Both asset names are required.");
      return;
    }
    try {
      setPairResult(await causalApi.getDccPair(pairA.trim(), pairB.trim()));
    } catch (e) {
      setPairError(`/api/causal/dcc/pair — ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const refreshDcc = async () => {
    if (!dccArm) {
      setDccArm(true);
      setDccRefreshMsg("Refresh refits DCC-GARCH from the CME provider. Press confirm to run.");
      return;
    }
    setDccArm(false);
    setRefreshingDcc(true);
    setDccRefreshMsg(null);
    try {
      const r = await causalApi.refreshDcc();
      setDccRefreshMsg(
        r.status === "fitted"
          ? `DCC refit complete — ${r.n_assets} assets, ${r.n_observations} observations (${r.interval}).`
          : `DCC refit reported ${r.status}; the correlation matrix is UNKNOWN until a successful fit.`,
      );
      const fresh = await causalApi.getDccStatus();
      setDcc(fresh);
    } catch (e) {
      setDccRefreshMsg(`/api/causal/dcc/refresh — ${e instanceof Error ? e.message : String(e)}`);
    }
    setRefreshingDcc(false);
  };

  if (loading) return <LoadingSkeleton variant="page" />;
  // Partial failure is NOT a full-page failure: each panel below states its own
  // unmeasured condition. Only a total outage (every endpoint rejected) takes over
  // the page, so one dead feed cannot be mistaken for a healthy idle engine.
  const totalOutage = failures.length >= 11;
  if (totalOutage) return (
    <div className="flex flex-col items-center justify-center py-24 text-center" role="alert">
      <AlertTriangle className="w-10 h-10 text-amber-400 mb-3" />
      <p className="text-sm text-white/50">Causal engine unreachable — every panel below is unmeasured, not idle.</p>
      <p className="text-xs text-white/30 mt-2 max-w-xl">{error}</p>
      <Button onClick={loadData} variant="ghost" size="sm" className="mt-3">
        <RefreshCw className="w-4 h-4 mr-2" />
        Retry
      </Button>
    </div>
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-white">Data Pipeline</h2>
          <p className="text-sm text-white/40 mt-1">Causal engine, COT, SMT, macro weather, biases</p>
        </div>
        <Button onClick={loadData} variant="ghost" size="sm">
          <RefreshCw className="w-4 h-4 mr-2" />
          Refresh
        </Button>
      </div>
      {failures.length > 0 && (
        <div role="alert" className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-200/90">
          <span className="font-medium">Partial causal outage — {failures.length}/11 endpoints failed.</span>{" "}
          Panels below that lost their source say so explicitly; nothing is shown as zero.
          <div className="mt-1 font-mono text-[10px] text-amber-200/60">{error}</div>
        </div>
      )}

      {/* Status + MSI */}

      {/* Status + MSI */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* /api/causal/status (causal_engine.py:443-463) returns
            {dcc, cme, pairs_tracked, available_endpoints}. It has NO `running` field,
            so `status?.running ? "Running" : "Idle"` read "Idle" forever — a
            permanently-idle engine badge. The backend would have to send a boolean
            `running` for this card to state a pipeline state. */}
        <StatusCard
          title="Causal Engine"
          value="Not reported"
          icon={<Cpu className="w-4 h-4" />}
          subtitle="/api/causal/status sends no running flag"
        />
        {/* MSIResponse (causal_engine.py:112-116) is
            {connected, n_significant, n_series_total, events} — there is no `value`,
            so `${msi.value}` printed the literal "undefined". */}
        <StatusCard
          title="MSI"
          value="—"
          icon={<Activity className="w-4 h-4" />}
          subtitle="Index value not exposed by /api/causal/msi"
        />
        <StatusCard title="Macro Regime" value={weather?.regime ?? "—"} icon={<Globe className="w-4 h-4" />} />
        <StatusCard
          title="DXY Δ%"
          value={weather?.dxy != null ? weather.dxy.toFixed(2) : "—"}
          icon={<BarChart3 className="w-4 h-4" />}
        />
      </div>

      {/* Thesis */}
      {/* ThesisDriftResponse (causal_engine.py:130-134) is
          {stage, action, n_active_theses, theses}. It has no current_thesis /
          confidence / drift / factors, and api-client.ts:1067-1072 substituted
          "No active thesis" + num() zeros for them — a green 0% confidence and a
          0.00 drift for a thesis the engine never reported. */}
      {thesis && (
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-2">Current Thesis</h2>
          <p className="text-sm text-white/70 mb-2">{thesis.current_thesis}</p>
          <div className="flex items-center gap-4 text-xs text-white/30">
            <span>Confidence: <span className="font-mono">—</span></span>
            <span>Drift: <span className="font-mono">—</span></span>
            <span>Factors: <span className="font-mono">—</span></span>
            <span className="text-white/20">
              /api/causal/thesis returns stage, action, n_active_theses, theses — no
              confidence/drift/factors
            </span>
          </div>
        </div>
      )}

      {/* Macro Weather */}
      {weather && (
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Macro Weather</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="text-center">
              {/* MacroWeatherResponse (causal_engine.py:62-66) is
                  {classification, dxy_change_pct, bond_change_pct}. `risk_on` is
                  never sent, and api-client.ts:1098 hardcodes `: false`, so this
                  block ALWAYS painted a red "Risk-Off" — a market call invented
                  from a field that does not exist. The classification string above
                  is the real measurement. */}
              <div className="text-lg font-mono text-white">
                {weather.regime}
              </div>
              <div className="text-xs text-white/30">Regime</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-mono text-white/30">—</div>
              <div className="text-xs text-white/30">VIX not reported</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-mono text-white/30">—</div>
              <div className="text-xs text-white/30">DXY Δ% not reported</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-mono text-white/30">—</div>
              <div className="text-xs text-white/30">Yields not reported</div>
            </div>
          </div>
        </div>
      )}

      {/* DCC + CME */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider">DCC-GARCH Correlations</h2>
            {dcc ? (
              <Badge variant={dcc.fitted ? "success" : "default"}>{dcc.fitted ? "fitted" : "not fitted"}</Badge>
            ) : null}
          </div>
          {panelError["/api/causal/dcc/status"] ? (
            <p role="alert" className="text-xs text-amber-200/80">
              DCC status not read — {panelError["/api/causal/dcc/status"]}
            </p>
          ) : !dcc ? (
            <p className="text-xs text-white/30">DCC status not loaded.</p>
          ) : dcc.fitted ? (
            <div className="space-y-2 text-xs text-white/60">
              <div className="grid grid-cols-2 gap-2">
                <span>Assets: <span className="font-mono text-white">{dcc.n_assets}</span></span>
                <span>Updates: <span className="font-mono text-white">{dcc.update_count}</span></span>
                <span>Mean corr: <span className="font-mono text-white">{dcc.mean_corr != null ? dcc.mean_corr.toFixed(3) : "—"}</span></span>
                <span>Mean vol: <span className="font-mono text-white">{dcc.mean_vol_pct != null ? `${dcc.mean_vol_pct.toFixed(3)}%` : "—"}</span></span>
              </div>
              <p className="text-white/30 font-mono">last update: {dcc.last_update ?? "not reported"}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {dcc.asset_names.map((a, i) => (
                  <span key={a} className="px-1.5 py-0.5 rounded bg-white/5 font-mono text-[10px] text-white/50">
                    {a}{typeof dcc.volatilities[i] === "number" ? ` ${(dcc.volatilities[i] * 100).toFixed(2)}%` : ""}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-white/40">
              DCC has not been fitted ({dcc.n_assets} assets, {dcc.update_count} updates).
              The correlation matrix is UNKNOWN — not zero and not uncorrelated.
            </p>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={pairA}
              onChange={(e) => { setPairA(e.target.value); setPairResult(null); }}
              placeholder="asset i"
              className="px-2 py-1 rounded-lg bg-white/5 border border-white/10 text-xs text-white font-mono w-28 focus:outline-none focus:border-emerald-500/50"
            />
            <input
              type="text"
              value={pairB}
              onChange={(e) => { setPairB(e.target.value); setPairResult(null); }}
              placeholder="asset j"
              className="px-2 py-1 rounded-lg bg-white/5 border border-white/10 text-xs text-white font-mono w-28 focus:outline-none focus:border-emerald-500/50"
            />
            <Button onClick={lookupPair} size="sm" variant="ghost">Pair corr</Button>
            <Button onClick={refreshDcc} size="sm" variant="ghost" disabled={refreshingDcc}>
              {refreshingDcc ? "Refitting…" : dccArm ? "Confirm refit" : "Refit DCC"}
            </Button>
            {dccArm && (
              <button
                type="button"
                onClick={() => { setDccArm(false); setDccRefreshMsg(null); }}
                className="text-xs text-white/40 hover:text-white/70"
              >
                Cancel
              </button>
            )}
          </div>
          {pairError ? (
            <p role="alert" className="mt-2 text-xs text-red-300">{pairError}</p>
          ) : pairResult ? (
            <p className="mt-2 text-xs text-white/60">
              {pairResult.pair}: <span className="font-mono text-white">{pairResult.correlation.toFixed(4)}</span>
            </p>
          ) : null}
          {dccRefreshMsg ? (
            <p role="status" className="mt-2 text-xs text-white/50">{dccRefreshMsg}</p>
          ) : null}
        </div>

        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider">CME Futures</h2>
            {cmeReturns ? (
              <span className="text-xs text-white/30 font-mono">
                {cmeReturns.n_assets} assets · {cmeReturns.n_observations} obs · {cmeReturns.interval}
              </span>
            ) : null}
          </div>
          {panelError["/api/causal/cme/prices"] ? (
            <p role="alert" className="text-xs text-amber-200/80">
              CME prices not read — {panelError["/api/causal/cme/prices"]}
            </p>
          ) : !cmePrices ? (
            <p className="text-xs text-white/30">CME prices not loaded.</p>
          ) : Object.keys(cmePrices.prices).length === 0 ? (
            <p className="text-xs text-white/40">CME provider returned no prices — UNKNOWN, not zero.</p>
          ) : (
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 max-h-56 overflow-auto">
              {Object.entries(cmePrices.prices).map(([sym, price]) => (
                <div key={sym} className="flex items-center justify-between text-xs">
                  <span className="font-mono text-white/60">{sym}</span>
                  <span className="font-mono text-white">{Number.isFinite(price) ? price.toFixed(4) : "—"}</span>
                </div>
              ))}
            </div>
          )}
          {panelError["/api/causal/cme/returns"] ? (
            <p role="alert" className="mt-2 text-xs text-amber-200/80">
              CME returns not read — {panelError["/api/causal/cme/returns"]}
            </p>
          ) : cmeReturns && cmeReturns.symbols.length === 0 ? (
            <p className="mt-2 text-xs text-white/40">Returns cache is empty — DCC has no observations to fit.</p>
          ) : null}
        </div>
      </div>

      {/* Two Column: COT + SMT */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* COT */}
        {/* COTStatusResponse (causal_engine.py:104-109) is
            {signal, n_extreme_long, n_extreme_short, n_balanced, extreme_assets}.
            It has NO updated_at and NO instruments[], and api-client.ts:1040-1043
            hardcoded updated_at:null + instruments:[]. So a WORKING engine answered
            with a real signal and this panel still printed "No COT data available". */}
        {cot && (
          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider">CFTC COT Data</h2>
              <span className="text-xs text-white/30 font-mono">update time not reported</span>
            </div>
            <div className="space-y-1">
              {cot.instruments.length === 0 ? (
                <div className="text-center py-6 text-white/30 text-xs">
                  Per-instrument COT rows are not reported. /api/causal/cot returns
                  aggregate counts and extreme_assets only.
                </div>
              ) : (
                cot.instruments.map((inst) => <CotRow key={inst.name} inst={inst} />)
              )}
            </div>
          </div>
        )}
        {panelError["/api/causal/cot"] && (
          <div className="rounded-2xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-amber-200/80">
            CFTC COT Data not read — {panelError["/api/causal/cot"]}
          </div>
        )}

        {/* SMT */}
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">SMT Divergences</h2>
          <div className="space-y-1">
            {panelError["/api/causal/smt/pairs"] ? (
              <div className="text-center py-6 text-amber-200/80 text-xs">
                SMT pairs not read — {panelError["/api/causal/smt/pairs"]}
              </div>
            ) : smtPairs.length === 0 ? (
              <div className="text-center py-6 text-white/30 text-xs">No SMT pairs tracked</div>
            ) : (
              smtPairs.map((pair) => (
                <div key={pair.pair} className="flex items-center gap-3 px-3 py-2 rounded-lg bg-white/[0.02]">
                  <span className="text-sm text-white/70 flex-1">{pair.pair}</span>
                  {/* pair_summary() (smt_divergence.py:289-299) sends zscore, not
                      `strength`; api-client.ts:1056 num()s the missing key to 0, so
                      every pair printed "0.00" — reading as no divergence while a
                      divergence:true badge sat two lines below. The z-score is not
                      available to this page while that mapper stands. */}
                  <span className="text-xs font-mono text-white/30">
                    z-score not mapped
                  </span>
                  <Badge variant={pair.divergence ? "warning" : "default"}>
                    {pair.divergence ? "Divergence" : "Aligned"}
                  </Badge>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Biases */}
      {/* getBiases (api-client.ts:1075-1091) derives direction/strength from
          asset_biases values, which IS a real measurement, so rows are kept. */}
      {panelError["/api/causal/biases"] && (
        <div className="rounded-2xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-amber-200/80">
          Detected Biases not read — {panelError["/api/causal/biases"]}
        </div>
      )}
      {biases.length > 0 && panelError["/api/causal/biases"] === undefined && (
        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
          <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Detected Biases</h2>
          <div className="space-y-1">
            {biases.map((bias, i) => <BiasRow key={i} bias={bias} />)}
          </div>
        </div>
      )}

      {/* Causal Pipeline — the panel is kept, but every row it used to show was
          synthesized. /api/causal/pipeline (causal_engine.py:420-433) returns the
          result of evaluate_full_pipeline, not per-stage records; api-client.ts:1105-
          1119 turned each `phase*` key into {status:"idle", data_points:0,
          last_run:null}. So a fully-evaluated pipeline rendered four grey "idle"
          stages with 0 data points. The backend would have to send a per-stage
          status/last_run/data_points for any of these to be a measurement. */}
      <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
        <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Causal Pipeline</h2>
        {panelError["/api/causal/pipeline"] ? (
          <p className="text-xs text-amber-200/80 py-3 text-center">
            Pipeline not read — {panelError["/api/causal/pipeline"]}
          </p>
        ) : (
          <p className="text-xs text-white/30 py-3 text-center">
            Per-stage status, last run and data-point counts are not reported.{" "}
            /api/causal/pipeline returns the evaluate_full_pipeline result object,
            not a stage list — stage rows would have to be synthesized, so none are
            shown.
          </p>
        )}
      </div>
    </div>
  );
}

export default function DataPipelinePage() {
  return (
    <ErrorBoundary>
      <DataPipelineContent />
    </ErrorBoundary>
  );
}
