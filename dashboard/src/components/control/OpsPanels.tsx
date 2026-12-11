"use client";

import { useCallback, useState } from "react";


import { apiRequest, marketApi } from "@/lib/api-client";
import { isMeasured } from "@/lib/utils";

/**
 * Read-only operator panels for backend capabilities that had no UI surface.
 *
 * SAFETY RULES encoded here — do not relax them:
 *  - Read-only. Nothing in this file can place, modify, close, start or stop
 *    anything. The POST endpoints used are *evaluations* (/api/market/regime
 *    and /api/trading/risk-check return a verdict), not order routes.
 *  - No auto-polling of POST endpoints. Every call is behind an explicit Run
 *    button so nothing fires unattended on a live account.
 *  - Never fabricate a response shape. Endpoints whose OpenAPI schema is empty
 *    ({} or additionalProperties) are rendered through RawJson, which shows
 *    exactly what came back rather than a guessed field layout.
 *  - Any error renders "unavailable". A stale number is worse than no number.
 */

// ── Types, taken from the live OpenAPI spec ────────────────────────────────

interface MarketRegimeResponse {
  symbol: string;
  regime: string;
  base_regime: string;
  volatility: string;
  liquidity: string;
  no_trade_reasons?: string[] | null;
  trade_allowed?: boolean;
  inputs?: Record<string, unknown>;
  timestamp?: string;
}

interface RiskCheckResponse {
  symbol: string;
  direction: string;
  lot_size: number;
  entry: number;
  stop_loss: number | null;
  take_profit: number | null;
  risk_pct: number;
  rr_ratio?: number;
  verdict: string;
  checkpoints: Record<string, unknown>;
  veto_count_total?: number;
  approval_count_total?: number;
  timestamp?: string;
}

interface TradeHistoryResponse {
  trades?: unknown[];
  total_count?: number;
  limit?: number;
}

type ProbeResult =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "error"; message: string }
  | { state: "ok"; data: unknown };

const SYMBOLS = ["EURUSD.vx", "XAUUSD.vx", "GBPUSD.vx", "USDCAD.vx", "USDJPY.vx"];

// ── Shared shell ──────────────────────────────────────────────────────────

function Panel({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="bbg-panel flex min-h-0 flex-col">
      <header className="bbg-header flex items-baseline justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-white/70">
          {title}
        </h2>
        {hint ? <span className="text-[10px] text-white/30">{hint}</span> : null}
      </header>
      <div className="flex-1 overflow-auto p-3">{children}</div>
    </section>
  );
}

function Unavailable({ message }: { message: string }) {
  return (
    <p className="text-xs text-white/30" role="status">
      unavailable — {message}
    </p>
  );
}

/**
 * Renders a response whose schema is untyped in OpenAPI. Shows the real
 * payload instead of inventing a field layout.
 */
function RawJson({ data }: { data: unknown }) {
  if (data === null || typeof data !== "object") {
    return <pre className="whitespace-pre-wrap text-[11px] text-white/60">{String(data)}</pre>;
  }
  const entries = Object.entries(data as Record<string, unknown>);
  if (entries.length === 0) {
    return <Unavailable message="endpoint returned an empty object" />;
  }
  return (
    <dl className="space-y-1">
      {entries.slice(0, 24).map(([k, v]) => (
        <div key={k} className="grid grid-cols-[minmax(0,140px)_1fr] gap-2">
          <dt className="truncate text-[11px] text-white/40">{k}</dt>
          <dd className="truncate font-mono text-[11px] text-white/70">
            {typeof v === "object" ? JSON.stringify(v) : String(v)}
          </dd>
        </div>
      ))}
      {entries.length > 24 ? (
        <p className="text-[10px] text-white/25">+{entries.length - 24} more fields</p>
      ) : null}
    </dl>
  );
}

function useProbe() {
  const [result, setResult] = useState<ProbeResult>({ state: "idle" });
  const run = useCallback(async (fn: () => Promise<unknown>) => {
    setResult({ state: "loading" });
    try {
      setResult({ state: "ok", data: await fn() });
    } catch (e) {
      const message = e instanceof Error ? e.message : "request failed";
      setResult({ state: "error", message });
    }
  }, []);
  return { result, run };
}

function SymbolPicker({
  symbol,
  onChange,
}: {
  symbol: string;
  onChange: (s: string) => void;
}) {
  return (
    <select
      value={symbol}
      onChange={(e) => onChange(e.target.value)}
      aria-label="symbol"
      className="bg-black/40 border border-white/10 rounded px-1.5 py-0.5 font-mono text-[11px] text-white/80"
    >
      {SYMBOLS.map((s) => (
        <option key={s} value={s}>
          {s}
        </option>
      ))}
    </select>
  );
}

// ── Panels ────────────────────────────────────────────────────────────────

function RegimePanel() {
  const [symbol, setSymbol] = useState(SYMBOLS[0]);
  const { result, run } = useProbe();

  return (
    <Panel title="Market Regime" hint="POST /api/market/regime">
      <div className="mb-3 flex items-center gap-2">
        <SymbolPicker symbol={symbol} onChange={setSymbol} />
        <RunButton
          busy={result.state === "loading"}
          onClick={() => run(() => apiRequest<MarketRegimeResponse>("/api/market/regime", {
            method: "POST",
            body: { symbol },
          }))}
        />
      </div>
      {result.state === "idle" ? <Hint>Not run.</Hint> : null}
      {result.state === "loading" ? <Hint>Querying…</Hint> : null}
      {result.state === "error" ? <Unavailable message={result.message} /> : null}
      {result.state === "ok" ? <RegimeBody data={result.data as MarketRegimeResponse} /> : null}
    </Panel>
  );
}

function RegimeBody({ data }: { data: MarketRegimeResponse }) {
  if (!data || typeof data.regime !== "string") {
    return <Unavailable message="response did not contain a regime" />;
  }
  const blocked = data.trade_allowed === false;
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <span
          className={`font-mono text-lg ${blocked ? "text-red-400" : "text-emerald-400"}`}
        >
          {data.regime}
        </span>
        {blocked ? (
          <span className="text-[10px] uppercase text-red-400/80">no-trade</span>
        ) : null}
      </div>
      <Row k="base" v={data.base_regime} />
      <Row k="volatility" v={data.volatility} />
      <Row k="liquidity" v={data.liquidity} />
      <p className="mt-1 text-[10px] leading-relaxed text-amber-400/80">
        This panel sends no indicators. The endpoint therefore classifies with
        its neutral defaults (ADX 20, RSI 50, ATR 1%, volume 1.0), not with
        measured values — the regime above is not a market observation.
      </p>
      {Array.isArray(data.no_trade_reasons) && data.no_trade_reasons.length > 0 ? (
        <ul className="mt-1 list-inside list-disc text-[11px] text-red-300/80">
          {data.no_trade_reasons.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function RiskCheckPanel() {
  const [symbol, setSymbol] = useState(SYMBOLS[0]);
  const { result, run } = useProbe();

  return (
    <Panel title="Risk Check" hint="POST /api/trading/risk-check">
      <div className="mb-3 flex items-center gap-2">
        <SymbolPicker symbol={symbol} onChange={setSymbol} />
        <RunButton
          busy={result.state === "loading"}
          onClick={() => run(async () => {
            // `entry` is required (gt=0). Omitting it made this probe a 422 on
            // every run, so the panel never produced a verdict. The price is
            // fetched, never assumed.
            const quote = await marketApi.getPrice(symbol);
            if (!(quote.price > 0)) {
              throw new Error(`no measurable price for ${symbol}`);
            }
            return apiRequest<RiskCheckResponse>("/api/trading/risk-check", {
              method: "POST",
              body: { symbol, direction: "buy", entry: quote.price, lot_size: 0.01 },
            });
          })}
        />
      </div>
      {result.state === "idle" ? <Hint>Not run. This only evaluates — it places nothing.</Hint> : null}
      {result.state === "loading" ? <Hint>Evaluating…</Hint> : null}
      {result.state === "error" ? <Unavailable message={result.message} /> : null}
      {result.state === "ok" ? <RiskBody data={result.data as RiskCheckResponse} /> : null}
    </Panel>
  );
}

function RiskBody({ data }: { data: RiskCheckResponse }) {
  if (!data || typeof data.verdict !== "string") {
    return <Unavailable message="response did not contain a verdict" />;
  }
  const vetoed = /reject|veto|deny|block/i.test(data.verdict);
  return (
    <div className="space-y-1.5">
      <div className={`font-mono text-lg ${vetoed ? "text-red-400" : "text-emerald-400"}`}>
        {data.verdict}
      </div>
      <Row k="direction" v={data.direction} />
      <Row k="entry" v={fmt(data.entry)} />
      <Row k="stop loss" v={data.stop_loss == null ? "—" : fmt(data.stop_loss)} />
      <Row k="take profit" v={data.take_profit == null ? "—" : fmt(data.take_profit)} />
      <Row k="lot size" v={String(data.lot_size)} />
      {/* `?? 0` printed a confident "0.000" risk for a check that never reported
          one. On a risk panel that reads as "this trade risks nothing" — the
          single most dangerous possible misreading. Sibling rows already use
          "—"; this one had to as well. */}
      <Row k="risk %" v={isMeasured(data.risk_pct) ? data.risk_pct.toFixed(3) : "—"} />
      <Row k="R:R" v={data.rr_ratio == null ? "—" : data.rr_ratio.toFixed(2)} />
      {typeof data.veto_count_total === "number" && data.veto_count_total > 0 ? (
        <Row k="vetoes" v={String(data.veto_count_total)} />
      ) : null}
    </div>
  );
}

function TradesPanel() {
  const { result, run } = useProbe();
  return (
    <Panel title="Trade History" hint="GET /api/trading/trades">
      <div className="mb-3">
        <RunButton
          busy={result.state === "loading"}
          onClick={() => run(() => apiRequest<TradeHistoryResponse>("/api/trading/trades"))}
        />
      </div>
      {result.state === "idle" ? <Hint>Not run.</Hint> : null}
      {result.state === "loading" ? <Hint>Loading…</Hint> : null}
      {result.state === "error" ? <Unavailable message={result.message} /> : null}
      {result.state === "ok" ? (
        <RawJson data={(result.data as TradeHistoryResponse) ?? null} />
      ) : null}
    </Panel>
  );
}

function LedgerPanel() {
  const { result, run } = useProbe();
  return (
    <Panel title="Account Ledger" hint="GET /api/accounts/ledger">
      <div className="mb-3">
        <RunButton
          busy={result.state === "loading"}
          onClick={() => run(() => apiRequest<unknown>("/api/accounts/ledger"))}
        />
      </div>
      {result.state === "idle" ? (
        <Hint>Schema is untyped in OpenAPI, so the raw response is shown verbatim.</Hint>
      ) : null}
      {result.state === "loading" ? <Hint>Loading…</Hint> : null}
      {result.state === "error" ? <Unavailable message={result.message} /> : null}
      {result.state === "ok" ? <RawJson data={result.data} /> : null}
    </Panel>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,110px)_1fr] gap-2">
      <span className="truncate text-[11px] text-white/40">{k}</span>
      <span className="truncate font-mono text-[11px] text-white/75">{v}</span>
    </div>
  );
}

function Hint({ children }: { children: React.ReactNode }) {
  return <p className="text-[11px] text-white/25">{children}</p>;
}

function RunButton({ onClick, busy }: { onClick: () => void; busy: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className="rounded border border-white/15 bg-white/5 px-2 py-0.5 font-mono text-[11px] text-white/70 hover:bg-white/10 disabled:opacity-40"
    >
      {busy ? "…" : "Run"}
    </button>
  );
}

function fmt(n: number) {
  return typeof n === "number" ? n.toFixed(5) : String(n);
}

export default function OpsPanels() {
  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 xl:grid-cols-4">
      <RegimePanel />
      <RiskCheckPanel />
      <TradesPanel />
      <LedgerPanel />
    </div>
  );
}
