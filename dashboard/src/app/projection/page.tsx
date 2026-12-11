"use client";
export const dynamic = "force-dynamic";

/**
 * Projection — a compounding MODEL over the REAL balance, in Euler and
 * Fibonacci form. It is arithmetic applied to a rate the user types. It is not
 * a forecast, not a target, and not evidence that any capital should be risked.
 *
 * SOURCES (both real, both consumed here)
 *
 * 1. GET /api/portfolio/broker-account  — routes/portfolio.py:96-107
 *    THE principal. `{"connected": true, "balance": <float>, "equity": <float>,
 *    "profit": ..., "login", "server", "currency", "source": "mt5"}` when the
 *    terminal answers. When `mt5.initialize()` fails or raises, `_mt5_account()`
 *    returns {} and the route emits EXACTLY `{"connected": false, "source":
 *    "mt5"}` — no `balance` key at all. So the absent key, not a zero, is how a
 *    dead broker is told apart from a genuine $0 account. A measured 0 renders
 *    0 and projects from 0; an absent balance renders "—" and projects nothing.
 *
 * 2. GET /api/portfolio/summary — routes/portfolio.py:159-215
 *    CORROBORATION ONLY, never the principal. `get_portfolio_summary` wraps the
 *    ExchangeManager call in a bare `except Exception` (portfolio.py:202-203) and
 *    returns `PortfolioSummaryResponse()` — every field defaulting to 0 — when
 *    it raises (portfolio.py:213-215). `total_value: 0.0` is therefore produced
 *    by at least two genuinely different worlds (a dead ExchangeManager and an
 *    account that really is empty) and CANNOT be told apart from the response
 *    body alone. Any page that projected from this field would be projecting
 *    from a failure. It is displayed with its source named and an explicit note
 *    that it is not used, so the number on screen is never mistaken for the
 *    principal the maths runs on.
 *
 * THE RATE IS USER INPUT, NEVER A SYSTEM EXPECTATION
 * There is no measured return rate in this system to read: the only candidate,
 * `ensemble`, fails walk-forward at OOS PF 0.999 against a required 1.30
 * (docs/SHIP_REVIEW.md:24, engine/risk/trading_permission.py:21). So the rate
 * box starts EMPTY and an empty box reads "No rate supplied" — never "0%", which
 * would be a claim that a 0% return was measured. With no rate there is no
 * doubling time and no Euler curve; the Fibonacci sequence panel still runs,
 * because it is a property of the sequence and not of the account.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Sigma, TrendingUp } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

import { apiRequest } from "@/lib/api-client";

/* ══════════════════════════════════════════════════════════════════════
   Local response types.

   Declared HERE rather than imported from lib/api-client.ts on purpose.
   `portfolioApi.getSummary` normalises through `num()`, which turns a field
   the backend did not send into 0 — precisely the unmeasured-as-measured
   collapse this page exists to prevent (see the api-client comment at
   api-client.ts:411-414 and the identical reasoning at app/events/page.tsx).
   The raw envelopes are declared from routes/portfolio.py:96-107 and
   schemas.py:303-312 so an absent field stays absent all the way to the DOM.
   ══════════════════════════════════════════════════════════════════════ */

/** routes/portfolio.py:96-107. `balance`/`equity` exist only when connected. */
interface BrokerAccountRaw {
  connected?: boolean;
  source?: string;
  login?: number;
  server?: string;
  balance?: number;
  equity?: number;
  profit?: number;
  margin?: number;
  currency?: string;
}

/** schemas.py:303-312, PortfolioSummaryResponse — every field has a default. */
interface PortfolioSummaryRaw {
  total_value?: number;
  unrealized_pnl?: number;
  realized_pnl?: number;
  position_count?: number;
  cash_balance?: number;
  timestamp?: string;
}

const BROKER_ENDPOINT = "/api/portfolio/broker-account";
const SUMMARY_ENDPOINT = "/api/portfolio/summary";

/* ══════════════════════════════════════════════════════════════════════
   The three states, kept apart end to end.

   measured — the backend sent this number. A measured 0 is a real 0.
   absent   — the backend sent no such field. Renders "—".
   failed   — the request did not return a usable body. Renders the named error.
   A fourth state, `loading`, exists only while the fetch is in flight and is
   never rendered as a value.
   ══════════════════════════════════════════════════════════════════════ */

export type Tri<T> =
  | { kind: "loading" }
  | { kind: "absent" }
  | { kind: "failed"; message: string }
  | { kind: "measured"; value: T };

export const NOT_REPORTED = "—";

function errorMessage(err: unknown): string {
  if (err instanceof Error && err.message) return err.message;
  return String(err);
}

/* ══════════════════════════════════════════════════════════════════════
   THE MATHS — pure, exported, and tested against hand-computed constants.
   ══════════════════════════════════════════════════════════════════════ */

/** Golden ratio. Fibonacci ratios converge here; that is the whole content. */
export const PHI = (1 + Math.sqrt(5)) / 2;

/** Fibonacci with F(1) = F(2) = 1. Iterative: no recursion depth cliff. */
export function fib(n: number): number {
  if (n < 2) return n;
  let a = 1;
  let b = 1;
  for (let i = 3; i <= n; i += 1) {
    const next = a + b;
    a = b;
    b = next;
  }
  return b;
}

/** Euler, continuous compounding: P · e^(r·t). */
export function eulerContinuous(principal: number, rate: number, years: number): number {
  return principal * Math.exp(rate * years);
}

/** Euler, discrete compounding n times a year: P · (1 + r/n)^(n·t). */
export function eulerDiscrete(
  principal: number,
  rate: number,
  periodsPerYear: number,
  years: number,
): number {
  return principal * Math.pow(1 + rate / periodsPerYear, periodsPerYear * years);
}

/**
 * Continuous-case doubling time, derived from e^(r·t) = 2:
 *   t = ln 2 / r.
 * This is NOT 72/r. 72/r is the discrete rule-of-72 approximation; the two are
 * printed side by side so the difference is visible rather than folklore.
 */
export function doublingTime(rate: number): number {
  return Math.LN2 / rate;
}

/** The usual rule of 72, for a rate given in DECIMAL form (0.05 → 72/5 = 14.4y). */
export function ruleOf72(rate: number): number {
  return 0.72 / rate;
}

/**
 * Sum of the first n Fibonacci terms = F(n+2) − 1.
 * 1,2,4,7,12,20,33,54,88,143,232 for n = 1..11.
 */
export function fibSum(n: number): number {
  return fib(n + 2) - 1;
}

/** Golden-ratio growth factor phi^n. A sequence property, NOT a return rate. */
export function phiGrowth(n: number): number {
  return Math.pow(PHI, n);
}

/* ══════════════════════════════════════════════════════════════════════
   Models
   ══════════════════════════════════════════════════════════════════════ */

export type ModelId = "euler-continuous" | "euler-discrete" | "fibonacci-sequence";

export interface ModelDef {
  id: ModelId;
  label: string;
  /** The formula, printed verbatim beside the curve it produced. */
  formula: string;
  /** What the model is, in words, so the label is not mistaken for a result. */
  nature: string;
  needsRate: boolean;
}

export const MODELS: ModelDef[] = [
  {
    id: "euler-continuous",
    label: "Euler — continuous compounding",
    formula: "V(t) = P · e^(r·t)",
    nature:
      "Continuous compounding: the limit of compounding infinitely often. " +
      "It always sits slightly ABOVE the discrete form below.",
    needsRate: true,
  },
  {
    id: "euler-discrete",
    label: "Euler — discrete compounding",
    formula: "V(t) = P · (1 + r/n)^(n·t)   (n = compounding periods per year)",
    nature:
      "Interest credited n times a year. As n rises this approaches the " +
      "continuous form from below; the gap between the two IS Euler's point.",
    needsRate: true,
  },
  {
    id: "fibonacci-sequence",
    label: "Fibonacci — sequence growth factor",
    formula: "growth factor at term n = Σ F(i), i=1..n = F(n+2) − 1;   balance × φ^n",
    nature:
      "A SEQUENCE model, not a rate model. The Fibonacci sequence has no " +
      "annual return in it. Applying φ^n to a dollar balance is a mathematical " +
      "curiosity, shown because it was asked for — it is not a strategy and " +
      "carries no expectation about the account.",
    needsRate: false,
  },
];

const CURVE_POINTS = 21;
const FIB_TERMS = 21;

export interface CurvePoint {
  x: number;
  value: number;
}

/** Growth factor for the Fibonacci model at term n (both curves share the x-axis). */
export interface FibPoint {
  n: number;
  factor: number;
  phi: number;
}

export interface Curve {
  points: CurvePoint[];
  /** Axis label for x — years for Euler, TERM INDEX for Fibonacci. */
  xLabel: string;
}

export function buildCurve(
  model: ModelId,
  principal: number,
  rate: number,
  periodsPerYear: number,
  years: number,
): Curve {
  if (model === "fibonacci-sequence") {
    const points: CurvePoint[] = [];
    for (let i = 0; i < FIB_TERMS; i += 1) {
      const n = i + 1;
      points.push({ x: n, value: principal * fibSum(n) });
    }
    return { points, xLabel: "term index n (NOT years)" };
  }
  const points: CurvePoint[] = [];
  for (let i = 0; i < CURVE_POINTS; i += 1) {
    const t = (years * i) / (CURVE_POINTS - 1);
    const value =
      model === "euler-continuous"
        ? eulerContinuous(principal, rate, t)
        : eulerDiscrete(principal, rate, periodsPerYear, t);
    points.push({ x: t, value });
  }
  return { points, xLabel: "years from now" };
}

/** Euler table rows: both forms at five horizons, so the gap is visible. */
export interface EulerRow {
  years: number;
  continuous: number;
  discrete: number;
}

export function eulerTable(principal: number, rate: number, periodsPerYear: number, years: number): EulerRow[] {
  const rows: EulerRow[] = [];
  for (let i = 0; i <= 4; i += 1) {
    const t = (years * i) / 4;
    rows.push({
      years: t,
      continuous: eulerContinuous(principal, rate, t),
      discrete: eulerDiscrete(principal, rate, periodsPerYear, t),
    });
  }
  return rows;
}

export function fibTable(): FibPoint[] {
  const rows: FibPoint[] = [];
  for (let i = 0; i <= 20; i += 1) {
    const n = i + 1;
    rows.push({ n, factor: fibSum(n), phi: phiGrowth(n) });
  }
  return rows;
}

/* ══════════════════════════════════════════════════════════════════════
   Formatting
   ══════════════════════════════════════════════════════════════════════ */

function money(v: number): string {
  return v.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function years(v: number): string {
  return `${v.toFixed(4)} years`;
}

function pct(v: number): string {
  return `${(v * 100).toFixed(2)}%`;
}

/* ══════════════════════════════════════════════════════════════════════
   Tri-state renderer. One component, so the three states cannot drift apart
   between the balance, the summary corroboration, and the rate/horizon.
   ══════════════════════════════════════════════════════════════════════ */

function TriValue<T>({
  state,
  format,
  testId,
}: {
  state: Tri<T>;
  format: (v: T) => string;
  testId: string;
}) {
  if (state.kind === "loading") {
    return (
      <span data-testid={testId} className="text-white/30">
        loading…
      </span>
    );
  }
  if (state.kind === "failed") {
    return (
      <span data-testid={`${testId}-error`} className="text-red-400">
        request failed — {state.message}
      </span>
    );
  }
  if (state.kind === "absent") {
    return (
      <span data-testid={`${testId}-absent`} className="text-white/30">
        {NOT_REPORTED}
      </span>
    );
  }
  return (
    <span data-testid={testId} className="text-white/90">
      {format(state.value)}
    </span>
  );
}

/* ══════════════════════════════════════════════════════════════════════
   Page
   ══════════════════════════════════════════════════════════════════════ */

export default function ProjectionPage() {
  const [broker, setBroker] = useState<Tri<BrokerAccountRaw>>({ kind: "loading" });
  const [summary, setSummary] = useState<Tri<PortfolioSummaryRaw>>({ kind: "loading" });

  const [model, setModel] = useState<ModelId>("euler-continuous");
  const [rateInput, setRateInput] = useState("");
  const [horizonInput, setHorizonInput] = useState("10");
  const [periodsInput, setPeriodsInput] = useState("12");

  const load = useCallback(async () => {
    setBroker({ kind: "loading" });
    setSummary({ kind: "loading" });
    // broker-account is the principal source.
    apiRequest<BrokerAccountRaw>(BROKER_ENDPOINT)
      .then((body) => {
        // portfolio.py:103-104 — a terminal that never answered returns
        // connected:false with NO balance key. Keep that ABSENT: it is the
        // only thing that separates a dead broker from a real $0 account.
        if (body?.connected === true && typeof body.balance === "number") {
          setBroker({ kind: "measured", value: body });
        } else {
          setBroker({ kind: "absent" });
        }
      })
      .catch((err) => setBroker({ kind: "failed", message: errorMessage(err) }));
    // summary is corroboration only — see the header note.
    apiRequest<PortfolioSummaryRaw>(SUMMARY_ENDPOINT)
      .then((body) => {
        if (body && typeof body.total_value === "number") {
          setSummary({ kind: "measured", value: body });
        } else {
          setSummary({ kind: "absent" });
        }
      })
      .catch((err) => setSummary({ kind: "failed", message: errorMessage(err) }));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const activeModel = MODELS.find((m) => m.id === model) ?? MODELS[0];

  // ── Inputs. An empty or unparseable box is "not supplied", never 0. ──
  const rateState: Tri<number> = useMemo(() => {
    if (rateInput.trim() === "") return { kind: "absent" };
    const parsed = Number(rateInput);
    if (!Number.isFinite(parsed)) return { kind: "absent" };
    return { kind: "measured", value: parsed / 100 };
  }, [rateInput]);

  const horizonState: Tri<number> = useMemo(() => {
    if (horizonInput.trim() === "") return { kind: "absent" };
    const parsed = Number(horizonInput);
    if (!Number.isFinite(parsed) || parsed <= 0) return { kind: "absent" };
    return { kind: "measured", value: parsed };
  }, [horizonInput]);

  const periodsState: Tri<number> = useMemo(() => {
    if (periodsInput.trim() === "") return { kind: "absent" };
    const parsed = Number(periodsInput);
    if (!Number.isFinite(parsed) || parsed <= 0) return { kind: "absent" };
    return { kind: "measured", value: parsed };
  }, [periodsInput]);

  const rate = rateState.kind === "measured" ? rateState.value : null;
  const horizon = horizonState.kind === "measured" ? horizonState.value : null;
  const periods = periodsState.kind === "measured" ? periodsState.value : null;

  /** The real balance, or null when it was not measured. Never defaulted to 0. */
  const balance: number | null =
    broker.kind === "measured" ? (broker.value.balance as number) : null;


  // ── Gating. A projection needs a measured balance; the rate need depends. ──
  const blocking: string | null = useMemo(() => {
    if (broker.kind === "loading") return "Reading the live broker balance…";
    if (broker.kind === "failed") {
      return `Balance request failed — ${broker.message}. No projection is drawn from an unknown balance.`;
    }
    if (balance === null) {
      return (
        "No balance was measured. The broker endpoint returned connected:false " +
        "with no `balance` key — portfolio.py:103-104 does this when the MT5 " +
        "terminal is unreachable. A genuine $0 account returns connected:true " +
        "with balance:0. These two are told apart by that flag, not by the " +
        "number; because no number came back, nothing here is projected from zero."
      );
    }
    if (activeModel.needsRate && rate === null) {
      return "No rate supplied. There is no measured return rate in this system to read, so the box is empty by design — an empty box is not a 0% return.";
    }
    if (activeModel.needsRate && rate === 0) {
      return "Rate supplied is 0%. That is a flat line — arithmetic, not a forecast, and not a measured expectation.";
    }
    if (activeModel.needsRate && horizon === null) {
      return "No horizon supplied.";
    }
    if (model === "euler-discrete" && periods === null) {
      return "No compounding frequency supplied (n).";
    }
    return null;
  }, [broker, balance, activeModel, rate, horizon, periods, model]);

  const curve: Curve | null = useMemo(() => {
    if (blocking || balance === null) return null;
    if (model === "fibonacci-sequence") {
      return buildCurve(model, balance, 0, 1, horizon ?? 1);
    }
    return buildCurve(model, balance, rate as number, periods as number, horizon as number);
  }, [blocking, balance, model, rate, periods, horizon]);

  const eulerRows: EulerRow[] | null = useMemo(() => {
    if (balance === null || rate === null || rate === 0 || horizon === null) return null;
    return eulerTable(balance, rate, periods ?? 1, horizon);
  }, [balance, rate, periods, horizon]);

  const doubling = useMemo(() => {
    if (rate === null || rate === 0) return null;
    const cont = doublingTime(rate);
    const approx = ruleOf72(rate);
    return { cont, approx, diff: approx - cont };
  }, [rate]);

  const fibRows = useMemo(() => fibTable(), []);

  const geometry = useMemo(() => {
    if (!curve || curve.points.length === 0) return null;
    const values = curve.points.map((p) => p.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const W = 520;
    const H = 150;
    const xs = curve.points.map((p) => (p.x - curve.points[0].x));
    const xSpan = Math.max(...xs) || 1;
    const d = curve.points
      .map((p, i) => {
        const x = (xs[i] / xSpan) * (W - 8) + 4;
        const y = H - 6 - ((p.value - min) / span) * (H - 16);
        return `${i === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
      })
      .join(" ");
    return { d, min, max };
  }, [curve]);

  const brokerState = broker.kind === "measured" ? broker.value : null;

  return (
    <div className="space-y-6">
      {/* ── Standing statement. Above everything, always rendered, never
             conditional on any measurement having succeeded. ── */}
      <div data-testid="standing-warning" role="alert">
        <Card className="border-red-500/30 bg-red-500/[0.06]">
        <CardContent className="flex gap-3 pt-5">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
          <div className="space-y-2 text-xs leading-relaxed">
            <p className="text-sm font-semibold text-red-300">
              This is a maths model, not a prediction.
            </p>
            <p className="text-white/70">
              Every figure below is arithmetic applied to a rate <em>you</em> type
              in. Nothing here is a measured return, a forecast, a target, or an
              expectation about what this account will be worth. The system has
              no validated edge: the only candidate strategy fails walk-forward at
              out-of-sample profit factor <strong className="text-red-300">0.999</strong>{" "}
              against a required <strong className="text-red-300">1.30</strong>{" "}
              (<code>docs/SHIP_REVIEW.md:24</code>,{" "}
              <code>engine/risk/trading_permission.py:21</code>). A profit factor
              of 0.999 is a coin flip. No projection on this page justifies
              risking real capital, and none of it may be quoted as one.
            </p>
          </div>
        </CardContent>
        </Card>
      </div>

      {/* ── Real balance + its source ── */}
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <TrendingUp className="h-4 w-4 text-emerald-400" />
              Current balance — live MT5 terminal
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="text-2xl font-semibold tabular-nums">
              <TriValue
                state={broker}
                format={(v) => money(v.balance as number)}
                testId="balance"
              />
            </div>
            <p className="text-[11px] leading-relaxed text-white/40">
              Source: <code>GET {BROKER_ENDPOINT}</code> (
              <code>routes/portfolio.py:96</code>) — read straight from the MT5
              terminal.
            </p>
            {brokerState && (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-white/50">
                <dt>terminal</dt>
                <dd className="tabular-nums">
                  {typeof brokerState.server === "string" ? brokerState.server : NOT_REPORTED}
                </dd>
                <dt>login</dt>
                <dd className="tabular-nums">
                  {typeof brokerState.login === "number" ? String(brokerState.login) : NOT_REPORTED}
                </dd>
                <dt>equity</dt>
                <dd className="tabular-nums">
                  {typeof brokerState.equity === "number" ? money(brokerState.equity) : NOT_REPORTED}
                </dd>
                <dt>floating P&amp;L</dt>
                <dd className="tabular-nums">
                  {typeof brokerState.profit === "number" ? money(brokerState.profit) : NOT_REPORTED}
                </dd>
              </dl>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Sigma className="h-4 w-4 text-white/40" />
              Corroboration only — portfolio summary
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="text-2xl font-semibold tabular-nums">
              <TriValue
                state={summary}
                format={(v) => money(v.total_value as number)}
                testId="summary-total"
              />
            </div>
            <p className="text-[11px] leading-relaxed text-white/40">
              Source: <code>GET {SUMMARY_ENDPOINT}</code> (
              <code>routes/portfolio.py:159</code>).
            </p>
            <p className="text-[11px] leading-relaxed text-amber-300/80">
              NOT used as the projection principal. This route catches every
              ExchangeManager exception and returns an all-zero
              <code> PortfolioSummaryResponse</code> (
              <code>portfolio.py:202-215</code>), so a <code>0.00</code> here is
              indistinguishable from a dead ExchangeManager. The balance above,
              with its <code>connected</code> flag, is the only measured figure
              this page projects on.
            </p>
          </CardContent>
        </Card>
      </div>

      {/* ── Model selector: one at a time, always named ── */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Model</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div role="radiogroup" aria-label="Projection model" className="space-y-2">
            {MODELS.map((m) => (
              <label
                key={m.id}
                className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 hover:bg-white/[0.04]"
              >
                <input
                  type="radio"
                  name="projection-model"
                  value={m.id}
                  checked={model === m.id}
                  onChange={() => setModel(m.id)}
                  data-testid={`model-${m.id}`}
                  className="mt-0.5 accent-emerald-500"
                />
                <span className="space-y-1">
                  <span className="block text-xs font-medium text-white/80">
                    {m.label}
                  </span>
                  <code className="block text-[11px] text-emerald-300/90">{m.formula}</code>
                  <span className="block text-[11px] leading-relaxed text-white/40">
                    {m.nature}
                  </span>
                </span>
              </label>
            ))}
          </div>

          {/* ── Inputs ── */}
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <Input
                label="Annual rate % — you supply this"
                id="rate"
                type="number"
                step="any"
                value={rateInput}
                placeholder="no rate supplied"
                onChange={(e) => setRateInput(e.target.value)}
                data-testid="rate-input"
              />
              <p className="mt-1 text-[10px] text-white/40" data-testid="rate-state">
                {rateState.kind === "absent"
                  ? "No rate supplied"
                  : rateState.kind === "measured"
                    ? `Using ${pct(rateState.value)} — your assumption, not a measurement.`
                    : "—"}
              </p>
            </div>
            <div>
              <Input
                label="Horizon (years)"
                id="horizon"
                type="number"
                step="any"
                value={horizonInput}
                onChange={(e) => setHorizonInput(e.target.value)}
                data-testid="horizon-input"
              />
              <p className="mt-1 text-[10px] text-white/40">
                {horizonState.kind === "absent" ? "No horizon supplied" : `${horizon} years`}
              </p>
            </div>
            {model === "euler-discrete" && (
              <div>
                <Input
                  label="Compounding periods/year (n)"
                  id="periods"
                  type="number"
                  step="any"
                  value={periodsInput}
                  onChange={(e) => setPeriodsInput(e.target.value)}
                  data-testid="periods-input"
                />
                <p className="mt-1 text-[10px] text-white/40">
                  {periodsState.kind === "absent"
                    ? "No compounding frequency supplied"
                    : `n = ${periods} per year`}
                </p>
              </div>
            )}
          </div>

          {/* ── Projection or the reason there is none ── */}
          {blocking || balance === null || curve === null ? (
            <p
              data-testid="no-projection"
              role="status"
              className="rounded-xl border border-amber-500/25 bg-amber-500/[0.05] p-4 text-xs leading-relaxed text-amber-200/90"
            >
              No projection drawn.{" "}
              {blocking ?? "The model curve could not be computed."}
            </p>
          ) : (
            <div data-testid="projection" className="space-y-4">
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4">
                <p className="text-[11px] font-medium text-white/40">
                  {activeModel.label} — formula applied
                </p>
                <code className="mt-1 block text-xs text-emerald-300" data-testid="active-formula">
                  {activeModel.formula}
                </code>
                <p className="mt-2 text-[11px] text-white/50">
                  Principal P = {money(balance)} (measured, from{" "}
                  <code>{BROKER_ENDPOINT}</code>)
                  {model !== "fibonacci-sequence" && rate !== null
                    ? ` · r = ${pct(rate)} (typed in)`
                    : ""}
                  {model !== "fibonacci-sequence" && horizon !== null
                    ? ` · t = ${horizon} years`
                    : ""}
                  {model === "euler-discrete" && periods !== null
                    ? ` · n = ${periods}/year`
                    : ""}
                </p>
              </div>

              {geometry && (
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4">
                  <p className="mb-2 text-[11px] text-white/40">
                    x-axis: {curve.xLabel}
                  </p>
                  <svg
                    viewBox="0 0 520 150"
                    className="h-36 w-full"
                    role="img"
                    aria-label={`${activeModel.label} model curve`}
                    data-testid="curve"
                  >
                    <path
                      d={geometry.d}
                      fill="none"
                      stroke="currentColor"
                      className="text-emerald-400/80"
                      strokeWidth={1.5}
                    />
                  </svg>
                  <div className="mt-1 flex justify-between text-[10px] text-white/35 tabular-nums">
                    <span>{money(geometry.min)}</span>
                    <span>{money(geometry.max)}</span>
                  </div>
                  <p className="mt-2 text-[10px] text-white/30">
                    Vertical scale is auto-fitted to this curve; the numbers are
                    printed, not inferred from the picture.
                  </p>
                </div>
              )}

              {model !== "fibonacci-sequence" && eulerRows && (
                <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
                  <table className="w-full text-xs">
                    <caption className="px-3 py-2 text-left text-[11px] text-white/40">
                      Both Euler forms at the same rate, so the gap is visible.
                      Continuous is always ≥ discrete; they converge as n rises.
                    </caption>
                    <thead>
                      <tr className="border-b border-white/[0.06] text-left text-[10px] uppercase tracking-wider text-white/35">
                        <th scope="col" className="px-3 py-2 font-medium">t (years)</th>
                        <th scope="col" className="px-3 py-2 font-medium">P · e^(r·t)</th>
                        <th scope="col" className="px-3 py-2 font-medium">P · (1 + r/n)^(n·t)</th>
                        <th scope="col" className="px-3 py-2 font-medium">gap</th>
                      </tr>
                    </thead>
                    <tbody className="tabular-nums">
                      {eulerRows.map((row) => (
                        <tr key={row.years} className="border-b border-white/[0.04] last:border-0">
                          <td className="px-3 py-1.5 text-white/60">{row.years.toFixed(2)}</td>
                          <td className="px-3 py-1.5 text-white/85" data-testid={`cont-${row.years}`}>
                            {money(row.continuous)}
                          </td>
                          <td className="px-3 py-1.5 text-white/85">{money(row.discrete)}</td>
                          <td className="px-3 py-1.5 text-emerald-300/80">
                            {money(row.continuous - row.discrete)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {model !== "fibonacci-sequence" && doubling && (
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 text-xs">
                  <p className="mb-2 text-[11px] font-medium text-white/40">
                    Doubling time at r = {pct(rate as number)}
                  </p>
                  <dl className="grid gap-1 text-[11px] text-white/60">
                    <div className="flex justify-between gap-4">
                      <dt>continuous, derived from e^(r·t) = 2 → t = ln 2 / r</dt>
                      <dd className="tabular-nums text-white/90" data-testid="doubling-continuous">
                        {years(doubling.cont)}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-4">
                      <dt>rule of 72 (the usual approximation)</dt>
                      <dd className="tabular-nums text-white/90" data-testid="doubling-rule72">
                        {years(doubling.approx)}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-4">
                      <dt>rule of 72 overstates the continuous doubling time by</dt>
                      <dd className="tabular-nums text-amber-300/90">
                        {years(doubling.diff)} ({((doubling.diff / doubling.cont) * 100).toFixed(1)}%)
                      </dd>
                    </div>
                  </dl>
                </div>
              )}

              {model === "fibonacci-sequence" && (
                <>
                  <div className="rounded-xl border border-amber-500/25 bg-amber-500/[0.05] p-4 text-[11px] leading-relaxed text-amber-200/90" data-testid="fib-caution">
                    Read this before the table. Fibonacci growth is a{" "}
                    <strong>sequence</strong> model. There is no annual return in
                    1, 1, 2, 3, 5, 8 … — the sequence grows because each term is
                    the sum of the two before it. Multiplying a dollar balance by
                    φ^n is a mathematical curiosity, not a strategy, and it
                    says nothing about what this account will be worth. It is
                    shown because it was asked for, labelled for exactly that.
                  </div>
                  <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
                    <table className="w-full text-xs">
                      <caption className="px-3 py-2 text-left text-[11px] text-white/40">
                        n is a TERM INDEX, not a year. Column 2 is the sum of the
                        first n terms; column 3 is φ^n for the same n. They are
                        different objects and are deliberately not merged.
                      </caption>
                      <thead>
                        <tr className="border-b border-white/[0.06] text-left text-[10px] uppercase tracking-wider text-white/35">
                          <th scope="col" className="px-3 py-2 font-medium">n</th>
                          <th scope="col" className="px-3 py-2 font-medium">Σ F(i) = F(n+2) − 1</th>
                          <th scope="col" className="px-3 py-2 font-medium">φ^n</th>
                          <th scope="col" className="px-3 py-2 font-medium">P × Σ F(i)</th>
                          <th scope="col" className="px-3 py-2 font-medium">P × φ^n</th>
                        </tr>
                      </thead>
                      <tbody className="tabular-nums">
                        {fibRows.map((row) => (
                          <tr key={row.n} className="border-b border-white/[0.04] last:border-0">
                            <td className="px-3 py-1.5 text-white/60">{row.n}</td>
                            <td className="px-3 py-1.5 text-white/85">{row.factor}</td>
                            <td className="px-3 py-1.5 text-white/85">{row.phi.toFixed(4)}</td>
                            <td className="px-3 py-1.5 text-emerald-300/80">
                              {money(balance * row.factor)}
                            </td>
                            <td className="px-3 py-1.5 text-white/60">
                              {money(balance * row.phi)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}

              <p className="text-[11px] leading-relaxed text-red-300/80">
                Every figure above was computed from one measured number (the
                balance) and the assumption you typed. They are not measurements,
                not forecasts, and not grounds for allocating capital.
              </p>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}