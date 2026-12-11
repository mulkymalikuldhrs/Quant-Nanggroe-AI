const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

/** localStorage key for an operator-supplied QNA backend origin. */
export const API_BASE_STORAGE_KEY = "qna-api-base-url";

/**
 * Only same-origin and loopback origins may receive browser credentials.
 * The override is operator-editable, so it is untrusted input: anything else
 * is ignored rather than followed. The LLM provider base URL is a separate
 * backend setting (`qna-llm-base-url` is deliberately not read here).
 */
export function isTrustedApiBase(candidate: string): boolean {
  if (typeof window === "undefined") return false;
  try {
    const url = new URL(candidate, window.location.origin);
    if (url.protocol !== "http:" && url.protocol !== "https:") return false;
    if (url.origin === window.location.origin) return true;
    return (
      url.hostname === "localhost" ||
      url.hostname === "127.0.0.1" ||
      url.hostname === "[::1]"
    );
  } catch {
    return false;
  }
}

/**
 * Effective API base: a trusted operator override from localStorage wins,
 * else the build-time NEXT_PUBLIC_API_URL. Read fresh on every call so
 * clearing the override takes effect without a rebuild. The server-side
 * proxy (`/api/assistant/[...path]/route.ts`) deliberately does NOT read
 * this — localStorage is a browser-only surface; the proxy stays on env
 * config.
 */
export function resolveApiBase(): string {
  if (typeof window !== "undefined") {
    try {
      const override = localStorage.getItem(API_BASE_STORAGE_KEY);
      if (override) {
        const normalized = override.replace(/\/+$/, "");
        if (isTrustedApiBase(normalized)) return normalized;
        console.warn(
          "Ignoring qna-api-base-url outside the trusted localhost/same-origin allowlist",
        );
      }
    } catch {
      // localStorage may throw in privacy mode; fall through to API_BASE
    }
  }
  return API_BASE;
}

// ponytail: no server-side key. The browser supplies its own credential from
// localStorage (set on Settings) and the backend middleware decides whether it
// is valid. Never read a key from NEXT_PUBLIC_* or inject one at build time.
export function clientApiKey(): string {
  if (typeof window === "undefined") return "";
  try {
    return localStorage.getItem("qna-api-key") || "";
  } catch {
    return "";
  }
}

function defaultHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const key = clientApiKey();
  return key ? { Authorization: `ApiKey ${key}`, ...extra } : { ...extra };
}

// ── Retry configuration ───────────────────────────────────────────

const RETRY_CONFIG = {
  maxRetries: 3,
  baseDelayMs: 500,
  maxDelayMs: 5000,
  // Status codes that should NOT be retried. 503 here is a deterministic
  // refusal (no MT5 account, raw fallback disabled), not a transient outage:
  // retrying it only multiplies operator-facing errors and API log noise.
  nonRetryableStatuses: [400, 401, 403, 404, 405, 422, 429, 503],
};

// ── Request deduplication ─────────────────────────────────────────

const pendingRequests = new Map<string, Promise<unknown>>();

function getRequestKey(endpoint: string, options: RequestInit = {}): string {
  return `${options.method || "GET"}:${endpoint}:${JSON.stringify(options.body || "")}`;
}

// ── Error class ───────────────────────────────────────────────────

export class ApiError extends Error {
  status: number;
  body: unknown;
  retryable: boolean;

  constructor(message: string, status: number, body: unknown, retryable = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
    this.retryable = retryable;
  }
}

// ── Delay helper ──────────────────────────────────────────────────

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// ── Core API request with retry ───────────────────────────────────

export async function apiRequest<T>(
  endpoint: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    headers = {},
    signal,
    retries = RETRY_CONFIG.maxRetries,
    deduplicate = true,
  } = options;

  // Check for duplicate in-flight request
  if (deduplicate && method === "GET") {
    const key = getRequestKey(endpoint, { method, body: undefined });
    const existing = pendingRequests.get(key);
    if (existing) return existing as Promise<T>;
  }

  const config: RequestInit = {
    method,
    headers: { "Content-Type": "application/json", ...defaultHeaders(headers) },
    signal,
  };

  if (body) config.body = JSON.stringify(body);

  const execute = async (attempt: number): Promise<T> => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);

    // Combine external signal with timeout
    const combinedSignal = signal
      ? combineAbortSignals(signal, controller.signal)
      : controller.signal;
    config.signal = combinedSignal;

    try {
      const response = await fetch(`${resolveApiBase()}${endpoint}`, config);
      clearTimeout(timeout);

      if (!response.ok) {
        const errorBody = await response.json().catch(() => null);

        // Determine if retryable
        const isRetryable =
          attempt < retries &&
          !RETRY_CONFIG.nonRetryableStatuses.includes(response.status) &&
          response.status >= 500;

        let message: string;
        if (response.status === 429) {
          message = "Rate limited. Please wait...";
        } else if (response.status >= 500) {
          // A 503 is often a deterministic refusal with a precise reason
          // ("REAL-ONLY mode: …"). Surface it instead of hiding it behind a
          // generic server error the operator cannot act on.
          const detail = typeof errorBody?.detail === "string" ? errorBody.detail : "";
          message = detail
            ? `${detail}${isRetryable ? " Retrying..." : ""}`
            : `Server error (${response.status}). ${isRetryable ? "Retrying..." : ""}`;
        } else if (response.status === 422) {
          const detail = errorBody?.detail
            ? Array.isArray(errorBody.detail)
              ? errorBody.detail.map((d: { msg?: string }) => d.msg || "").join(", ")
              : errorBody.detail
            : "";
          message = `Validation error: ${detail || response.statusText}`;
        } else {
          // FastAPI puts the reason in `detail` for every HTTPException,
          // including 403/404/409. Reading only `.message` turned a policy
          // refusal into "API Error: 409 Conflict" and discarded the reason.
          const detail = typeof errorBody?.detail === "string" ? errorBody.detail : "";
          message = detail || errorBody?.message || `API Error: ${response.status} ${response.statusText}`;
        }

        if (isRetryable) {
          const backoff = Math.min(
            RETRY_CONFIG.baseDelayMs * Math.pow(2, attempt),
            RETRY_CONFIG.maxDelayMs,
          );
          await delay(backoff);
          return execute(attempt + 1);
        }

        throw new ApiError(message, response.status, errorBody, isRetryable);
      }

      // Handle 204 No Content
      if (response.status === 204) {
        return undefined as T;
      }

      return response.json();
    } catch (error) {
      clearTimeout(timeout);

      if (error instanceof ApiError) throw error;

      // Network error — retry if attempts remain
      if (attempt < retries) {
        const backoff = Math.min(
          RETRY_CONFIG.baseDelayMs * Math.pow(2, attempt),
          RETRY_CONFIG.maxDelayMs,
        );
        await delay(backoff);
        return execute(attempt + 1);
      }

      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError("Request timed out after 30s", 0, null, true);
      }

      throw new ApiError(
        error instanceof Error ? error.message : "Network error",
        0,
        null,
        true,
      );
    }
  };

  const key = getRequestKey(endpoint, { method, body: undefined });
  const promise = execute(0);

  if (deduplicate && method === "GET") {
    pendingRequests.set(key, promise);
    // The finally() chain creates a derived promise that would reject
    // unhandled on request failure — swallow it here; the caller still
    // receives the original rejection via `promise` below.
    promise.finally(() => pendingRequests.delete(key)).catch(() => {});
  }

  return promise;
}

/**
 * Text response variant for endpoints that do not speak JSON (currently the
 * Prometheus exposition at `/api/system/metrics`). Shares the credential and
 * timeout rules with `apiRequest`; no retry or dedup because a scrape is cheap
 * and a stale text body has no merge semantics.
 */
export async function apiRequestText(
  endpoint: string,
  options: { method?: string; headers?: Record<string, string>; signal?: AbortSignal } = {},
): Promise<string> {
  const { method = "GET", headers = {}, signal } = options;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30000);
  const combinedSignal = signal
    ? combineAbortSignals(signal, controller.signal)
    : controller.signal;

  try {
    const response = await fetch(`${resolveApiBase()}${endpoint}`, {
      method,
      headers: defaultHeaders(headers),
      signal: combinedSignal,
      cache: "no-store",
    });
    clearTimeout(timeout);
    const text = await response.text();
    if (!response.ok) {
      let body: unknown = text;
      try {
        body = JSON.parse(text);
      } catch {
        // A non-JSON error body is still evidence; keep the text.
      }
      throw new ApiError(
        `API Error: ${response.status} ${response.statusText}`,
        response.status,
        body,
      );
    }
    return text;
  } catch (error) {
    clearTimeout(timeout);
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request timed out after 30s", 0, null, true);
    }
    throw new ApiError(
      error instanceof Error ? error.message : "Network error",
      0,
      null,
      true,
    );
  }
}

// ── Combine two AbortSignals ──────────────────────────────────────

function combineAbortSignals(
  s1: AbortSignal,
  s2: AbortSignal,
): AbortSignal {
  if (s1.aborted || s2.aborted) {
    return s1.aborted ? s1 : s2;
  }

  const controller = new AbortController();
  const abort = () => controller.abort();

  s1.addEventListener("abort", abort, { once: true });
  s2.addEventListener("abort", abort, { once: true });

  return controller.signal;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  retries?: number;
  deduplicate?: boolean;
}

// ════════════════════════════════════════════════════════════════════
//  API Endpoints
// ════════════════════════════════════════════════════════════════════

export const agentsApi = {
  run: (req: AgentRunRequest) =>
    apiRequest<AgentRunResponse>("/api/agents/run", { method: "POST", body: req }),
  getStatus: () =>
    apiRequest<AgentStatusResponse>("/api/agents/status"),
  activateKillSwitch: (reason: string) =>
    apiRequest<KillSwitchStatusResponse>("/api/agents/kill-switch/activate", {
      method: "POST",
      body: { reason },
    }),
  resetKillSwitch: () =>
    apiRequest<KillSwitchStatusResponse>("/api/agents/kill-switch/reset", {
      method: "POST",
      body: { confirmation: "CONFIRM_RESET_AFTER_REVIEW" },
    }),
  /**
   * GET /api/agents/kill-switch/status (agents.py:313) — the only endpoint that
   * reports `current_level`. `agentsApi.getStatus()` returns a bare
   * `kill_switch_active: boolean`, which cannot distinguish a verified halt-free
   * switch from one the backend failed to read (that endpoint answers
   * `is_active: null`); this one can.
   */
  getKillSwitchStatus: () =>
    apiRequest<KillSwitchStatusResponse>("/api/agents/kill-switch/status"),
};

export const backtestApi = {
  // Backend BacktestRequest (schemas.py:210) is snake_case. The UI works in
  // camelCase, so translate at this boundary; posting `startDate` returned a
  // deterministic 422.
  run: (config: BacktestRunRequest) =>
    apiRequest<BacktestSubmission>("/api/backtest/run", {
      method: "POST",
      body: {
        strategy: config.strategy,
        symbol: config.symbol,
        start_date: config.startDate,
        end_date: config.endDate,
        initial_capital: config.initialCapital,
        engine: config.engine,
      },
    }),
  getResult: (id: string) =>
    apiRequest<BacktestResult>(`/api/backtest/result/${id}`),
  // ponytail: backend sends walk_forward {validated,oos_sharpe,decayed};
  // the table reads backtest.* — derive the view here, never fabricate runs.
  getStrategies: async (): Promise<Strategy[]> => {
    const rows = await apiRequest<(Strategy & AnyRec)[]>("/api/backtest/strategies");
    return rows.map((s) => {
      const wf = (s?.walk_forward ?? {}) as AnyRec;
      const validated = wf.validated === true;
      // `decayed` is TRI-STATE and must stay that way. `wf.decayed === true`
      // collapsed the backend's `null` — which means "decay was not
      // decidable" (backtest.py:330 sends null when no fold has a training
      // reference) — into `false`, and `false` then flowed into
      // `(decayed ? "REJECT" : "KEEP")`, producing a green KEEP and a green
      // PASS for a strategy nobody could adjudicate.
      //
      // The backend emits `decayed_unknown` precisely so the client can honour
      // this (backtest.py:879), and walkforward/page.tsx:685 already renders
      // null as an amber UNKNOWN badge. This mapper was the one surface that
      // threw the third state away, leaving the client internally
      // inconsistent: the same fact rendered UNKNOWN on one page and KEEP on
      // another. KEEP/PASS is the most actionable claim a strategy registry
      // makes, so an undecidable decay must never produce one.
      const decayed: boolean | null =
        typeof wf.decayed === "boolean" ? wf.decayed : null;
      // Where an undecidable decay is NOT evidence of a rejection. UNKNOWN is
      // the same vocabulary walkforward/page.tsx:685 uses, so one fact has one
      // spelling across both surfaces.
      const verdict = decayed === true ? "REJECT" : decayed === false ? "KEEP" : "UNKNOWN";
      const gate = decayed === true ? "REJECT" : decayed === false ? "PASS" : "UNKNOWN";
      // ponytail: the backend sends oos_sharpe: None for an unvalidated
      // strategy (backtest.py:330). `0` there would claim a measured Sharpe of
      // exactly zero for a strategy that was never run, so absent stays absent.
      const oos = typeof wf.oos_sharpe === "number" ? wf.oos_sharpe : undefined;
      // Preserve REAL backend backtest numbers; derive view fields only when missing.
      const realBt = ((s as AnyRec)?.backtest ?? {}) as AnyRec;
      const num = (v: unknown) => (typeof v === "number" ? v : undefined);
      const str = (v: unknown) => (typeof v === "string" ? v : undefined);
      return {
        ...s,
        enabled: Boolean((s as AnyRec).enabled ?? (s as AnyRec).status !== "disabled"),
        description: s.description ?? "",
        timeframes: s.timeframes ?? [],
        backtest: {
          ...realBt,
          verdict: str(realBt.verdict) ?? (validated ? verdict : "UNTESTED"),
          verdictDerived: str(realBt.verdict) == null,
          // Only an explicitly VALIDATED strategy has an out-of-sample figure.
          sharpe: num(realBt.sharpe) ?? oos,
          return_pct: num(realBt.return_pct) ?? num(wf.return_pct),
          max_dd_pct: num(realBt.max_dd_pct) ?? num(wf.max_dd_pct),
          btc_sharpe: num(realBt.btc_sharpe) ?? (validated ? oos : undefined),
          btc_return: num(realBt.btc_return) ?? num(wf.btc_return),
          gate: str(realBt.gate) ?? (validated ? gate : "HOLD"),
          gateDerived: str(realBt.gate) == null,
        },
      };
    });
  },
  getEngines: () =>
    apiRequest<string[]>("/api/backtest/engines"),
  getFactors: () =>
    apiRequest<FactorZoo[]>("/api/backtest/factors"),
  // Walk-Forward endpoints
  runWalkForward: (config: WalkForwardRequest) =>
    apiRequest<WalkForwardResult>("/api/backtest/walk-forward", { method: "POST", body: config }),
  batchWalkForward: (config?: { symbol?: string; period?: string }) =>
    apiRequest<BatchWalkForwardResult>("/api/backtest/walk-forward/batch", { method: "POST", body: config || {} }),
  // ponytail: backend returns {results:[]} not {strategies:[]}; normalize
  walkForwardStatus: async (): Promise<WalkForwardStatus> => {
    const r = await apiRequest<WalkForwardStatus & { results?: WalkForwardStatus["strategies"] }>("/api/backtest/walk-forward/status");
    if (!Array.isArray(r.strategies)) r.strategies = Array.isArray(r.results) ? r.results : [];
    return r;
  },
  // Auto-Tune endpoint
  tune: (config: TuneRequest) =>
    apiRequest<TuneResult>("/api/backtest/tune", { method: "POST", body: config }),
  // Evolution endpoint
  evolutionStatus: () =>
    apiRequest<EvolutionStatus>("/api/backtest/evolution/status"),
};

export const tradingApi = {
  placeOrder: (req: PlaceOrderRequest) =>
    apiRequest<PlaceOrderResponse>("/api/trading/order", { method: "POST", body: req }),
  getPositions: () =>
    apiRequest<PositionsResponse>("/api/trading/positions"),
  getOrders: () =>
    apiRequest<Order[]>("/api/trading/orders"),
  /** Working orders only; `/orders` is closed trade history. */
  getPendingOrders: () =>
    apiRequest<PendingOrdersResponse>("/api/trading/pending"),
  cancelOrder: (id: string) =>
    apiRequest<{ success: boolean }>(`/api/trading/order/${id}`, { method: "DELETE" }),
  getExchanges: () =>
    apiRequest<Exchange[]>("/api/trading/exchanges"),
  sliceOrder: (req: {
    symbol: string; side: string; quantity: number;
    algo?: string; duration_minutes?: number; num_slices?: number;
  }) =>
    apiRequest<Record<string, unknown>>("/api/trading/slice-order", { method: "POST", body: req }),
  getHistory: (params?: {
    symbol?: string; date_from?: string; date_to?: string;
    strategy?: string; limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.symbol) q.set("symbol", params.symbol);
    if (params?.date_from) q.set("date_from", params.date_from);
    if (params?.date_to) q.set("date_to", params.date_to);
    if (params?.strategy) q.set("strategy", params.strategy);
    q.set("limit", String(params?.limit ?? 50));
    return apiRequest<TradeHistoryResponse>(`/api/trading/history?${q.toString()}`);
  },
  getTradeDetail: (id: string) =>
    apiRequest<TradeDetail>(`/api/trading/history/${id}`),
};

// ponytail: backend takes single-segment symbols (BTC-USD, AAPL); slash splits the route -> 404
const apiSymbol = (s: string) => s.replace(/\//g, "-");

export const marketApi = {
  getPrice: (symbol: string) =>
    apiRequest<PriceResponse>(`/api/market/price/${apiSymbol(symbol)}`),
  getSentiment: () =>
    apiRequest<MarketSentiment>("/api/market/sentiment"),
  getCandles: (symbol: string, timeframe?: string) => {
    const q = timeframe ? `?timeframe=${encodeURIComponent(timeframe)}` : "";
    return apiRequest<CandleStick[]>(`/api/market/candles/${apiSymbol(symbol)}${q}`);
  },
  // POST /api/market/ohlcv is the failover-chain fetch. An absent history is
  // `data: []` plus `count: 0`; the endpoint does not throw.
  getOHLCV: (req: { symbol: string; timeframe?: string; limit?: number }) =>
    apiRequest<OHLCVResult>("/api/market/ohlcv", { method: "POST", body: req }),
  // Pressure is null on insufficient history and 503 on a crash. Both are
  // refusals — never a 0.5/0.5 "balanced" reading.
  getPressure: (symbol: string) =>
    apiRequest<MarketPressure>(`/api/market/pressure/${apiSymbol(symbol)}`),
  // Raw MT5 fallback is disabled unless the operator opts in; the endpoint
  // answers 200 with `{error}` in that case.
  getMT5Market: (symbol: string) =>
    apiRequest<MT5MarketData>(`/api/market/mt5/${apiSymbol(symbol)}`),
  // ponytail: backend wraps in {signals:[...], status}
  getSignals: async (): Promise<TradingSignal[]> => {
    const r = await apiRequest<TradingSignal[] | { signals?: TradingSignal[] }>("/api/market/signals");
    return Array.isArray(r) ? r : (r.signals ?? []);
  },
  // An unavailable order book (503: weekend/closed market, no L2 feed) must not be
  // re-fetched by every panel on every poll. Cache the failure briefly so the UI
  // degrades quietly instead of spraying 5 identical 503s per page load.
  getOrderBook: (() => {
    let unavailableUntil = 0;
    return async (symbol: string, limit: number = 20) => {
      if (Date.now() < unavailableUntil) {
        throw new Error("order book recently unavailable");
      }
      try {
        return await apiRequest<OrderBookResponse>(
          `/api/market/orderbook/${apiSymbol(symbol)}?limit=${limit}`);
      } catch (e) {
        unavailableUntil = Date.now() + 30_000;
        throw e;
      }
    };
  })(),
};

// ── FedWatch (CME Fed Funds futures probabilities) ─────────────────────
export type FedWatchMeeting = {
  meeting: string;
  effr_start: number;
  effr_end: number;
  expected_bp: number;
  probs: Record<string, number>;
  cumulative: Record<string, number>;
  modal_bp: number;
  modal_prob: number;
};

export type FedWatchSnapshot = {
  generated_at: string;
  anchor_month: string;
  source: string;
  prices_used: Record<string, number>;
  meetings: FedWatchMeeting[];
  next_meeting: FedWatchMeeting | null;
  symbol_impact?: {
    symbol: string;
    asset_class: string;
    bias: string;
    strength: string;
    modal_bp: number;
    modal_prob: number;
    expected_bp: number;
    next_meeting: string;
    evidence: string;
  };
};

export type FomcEvent = {
  date: string;
  month_key: string;
  is_future: boolean;
  days_until: number | null;
};

export const macroApi = {
  getFedWatch: (symbol?: string) =>
    apiRequest<FedWatchSnapshot>(
      symbol ? `/api/macro/fedwatch?symbol=${encodeURIComponent(symbol)}` : "/api/macro/fedwatch",
    ),
  getFomcEvents: () =>
    apiRequest<{ events: FomcEvent[]; source: string }>("/api/macro/fomc/events"),
};

// ponytail: backend speaks snake_case; map to camelCase once at boundary
type AnyRec = Record<string, unknown>;
const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);
// optNum: missing backend field → undefined (render "—"), never fake 0.
const optNum = (v: unknown): number | undefined =>
  (typeof v === "number" && Number.isFinite(v) ? v : undefined);

export interface StressScenario {
  description: string;
  portfolio_value_pre: number;
  estimated_loss: number;
  loss_pct: number;
  portfolio_value_post: number;
  p95_loss: number;
  p99_loss: number;
}
export interface StressTestResult {
  scenarios: Record<string, StressScenario>;
  summary: {
    portfolio_value: number;
    worst_scenario: string;
    worst_case_loss_pct: number;
    total_scenarios: number;
  };
  timestamp: string;
}

export const portfolioApi = {
  getSummary: async (): Promise<PortfolioSummary> => {
    // ponytail: backend speaks snake_case (total_value, positions[].ticker...);
    // map once here. dayPnlPercent/totalPnlPercent/cashBalance/investedAmount
    // don't exist backend-side → undefined (render "—", never 0).
    const r = await apiRequest<PortfolioSummary & AnyRec>("/api/portfolio/summary");
    const positionsRaw: AnyRec[] = (Array.isArray(r.positions) ? r.positions : []) as unknown as AnyRec[];
    return {
      totalValue: optNum((r as AnyRec).totalValue ?? (r as AnyRec).total_value),
      dayPnl: optNum((r as AnyRec).dayPnl ?? (r as AnyRec).realized_pnl),
      dayPnlPercent: optNum((r as AnyRec).dayPnlPercent),
      totalPnl: optNum((r as AnyRec).totalPnl ?? (r as AnyRec).unrealized_pnl),
      totalPnlPercent: optNum((r as AnyRec).totalPnlPercent),
      cashBalance: optNum((r as AnyRec).cashBalance ?? (r as AnyRec).cash_balance),
      investedAmount: optNum((r as AnyRec).investedAmount),
      positions: positionsRaw.map((p) => ({
        symbol: String(p.symbol ?? p.ticker ?? ""),
        name: String(p.name ?? ""),
        quantity: num(p.quantity ?? p.amount),
        avgPrice: num(p.avgPrice ?? p.avg_price),
        currentPrice: num(p.currentPrice ?? p.current_price),
        pnl: num(p.pnl),
        // ponytail: PositionResponse carries no pnl_percent and no weight
        // (schemas.py:108-116). optNum, so these render "—" rather than a 0
        // that reads as "flat position" / "0% of the book".
        pnlPercent: optNum(p.pnlPercent ?? p.pnl_percent),
        weight: optNum(p.weight),
        side: (String(p.side ?? "").toLowerCase() === "short" ? "short" : "long") as "long" | "short",
      })),
      allocation: Array.isArray((r as AnyRec).allocation) ? (r as AnyRec).allocation as AllocationBucket[] : [],
    };
  },
  getBrokerAccount: () =>
    apiRequest<BrokerAccount>("/api/portfolio/broker-account"),
  getStressTest: () =>
    apiRequest<StressTestResult>("/api/portfolio/stress-test"),
  getPerformance: async (): Promise<PerformanceMetrics> => {
    const r = await apiRequest<PerformanceMetrics & AnyRec>("/api/portfolio/performance");
    return {
      sharpe: num(r.sharpe ?? r.sharpe_ratio),
      sortino: num(r.sortino ?? r.sortino_ratio),
      // ponytail: /portfolio/performance never sends `calmar` (routes/portfolio.py:274-284)
      // — the endpoint would have to compute and return it for this to be a number.
      calmar: optNum(r.calmar),
      maxDrawdown: num(r.maxDrawdown ?? r.max_drawdown),
      winRate: num(r.winRate ?? r.win_rate),
      // ponytail: the same response sends no profit_factor / avg_win / avg_loss.
      profitFactor: optNum(r.profitFactor ?? r.profit_factor),
      avgWin: optNum(r.avgWin ?? r.avg_win),
      avgLoss: optNum(r.avgLoss ?? r.avg_loss),
      totalTrades: num(r.totalTrades ?? r.total_trades),
      avgHoldingPeriod: typeof r.avgHoldingPeriod === "string" ? r.avgHoldingPeriod : "--",
    };
  },
  getEquityCurve: async (): Promise<EquityCurveResponse> => {
    const r = await apiRequest<EquityCurveResponse & AnyRec>(
      "/api/portfolio/equity-curve",
    );
    return {
      points: r.points ?? [],
      unresolvedExits: optNum(r.unresolvedExits ?? r.unresolved_exits) ?? null,
      journalMissing: Boolean(r.journalMissing ?? r.journal_missing),
    };
  },
  getRisk: async (): Promise<RiskData> => {
    const r = await apiRequest<RiskData & AnyRec>("/api/portfolio/risk");
    return {
      var95: num(r.var95 ?? r.var_95),
      // ponytail: PortfolioRiskResponse has no var_99 — only the 95% tail is
      // computed (schemas.py:314-317). Unmeasured at 99% → "—".
      var99: optNum(r.var99 ?? r.var_99),
      cvar95: num(r.cvar95 ?? r.cvar_95),
      maxDrawdown: num(r.maxDrawdown ?? r.max_drawdown),
      currentDrawdown: num(r.currentDrawdown ?? r.current_drawdown),
      // ponytail: backend may report daily_pnl_pct/risk_status; absent → undefined/"unknown" at boundary, never fake 0.
      dailyPnlPct: optNum(r.dailyPnlPct ?? r.daily_pnl_pct),
      riskStatus: typeof (r.riskStatus ?? r.risk_status) === "string" ? String(r.riskStatus ?? r.risk_status) : undefined,
      // ponytail: PortfolioRiskResponse has NO kelly_fraction and NO risk_score
      // (schemas.py:311-324). A fabricated 0 here rendered a green "Low Risk"
      // gauge and a 0.0% Kelly — both would require the endpoint to send them.
      kellyFraction: optNum(r.kellyFraction ?? r.kelly_fraction),
      riskScore: optNum(r.riskScore ?? r.risk_score),
      checks: Array.isArray(r.checks) ? r.checks : [],
      correlationMatrix: Array.isArray(r.correlationMatrix) ? r.correlationMatrix : [],
      correlationLabels: Array.isArray(r.correlationLabels) ? r.correlationLabels : [],
    };
  },
};

export const memoryApi = {
  // ponytail: backend returns {results:[{id,type,collection,content,metadata,relevance}]};
  // normalize to MemoryEntry {key, timestamp} at boundary — never trust field names across it.
  search: async (q: string, type?: string): Promise<MemorySearchResponse> => {
    const r = await apiRequest<MemorySearchResponse & { results?: AnyRec[] }>(
      `/api/memory/search?q=${encodeURIComponent(q)}${type ? `&type=${type}` : ""}`,
    );
    const raw = Array.isArray(r.entries) ? r.entries : (r.results ?? []);
    const entries: MemoryEntry[] = (raw as AnyRec[]).map((e: AnyRec) => {
      const meta = (e?.metadata ?? {}) as AnyRec;
      const created = meta.created_at ?? e?.created_at;
      const ts = typeof created === "number" ? created : Date.parse(String(created ?? ""));
      const t = String(e?.type ?? "");
      const mtype: MemoryEntry["type"] =
        (["knowledge", "session", "vector", "condenser", "paging"] as string[]).includes(t)
          ? (t as MemoryEntry["type"]) : "vector";
      return {
        id: String(e?.id ?? ""),
        type: mtype,
        key: `${e?.collection ?? "general"}/${e?.id ?? ""}`,
        content: String(e?.content ?? ""),
        timestamp: Number.isFinite(ts) ? ts : 0,
        relevance: typeof e?.relevance === "number" && Number.isFinite(e.relevance) ? e.relevance : null,
      };
    });
    return { entries, total: r.total ?? entries.length };
  },
  store: (req: StoreMemoryRequest) =>
    apiRequest<{ id: string }>("/api/memory/store", { method: "POST", body: req }),
  getEntry: (id: string) =>
    apiRequest<MemoryEntry>(`/api/memory/entry/${id}`),
  deleteEntry: (id: string) =>
    apiRequest<{ success: boolean }>(`/api/memory/entry/${id}`, { method: "DELETE" }),
  list: (collection?: string, limit = 50) => {
    const p = new URLSearchParams({ limit: String(limit) });
    if (collection) p.set("collection", collection);
    return apiRequest<MemoryListResponse>(`/api/memory/list?${p.toString()}`);
  },
  graph: () => apiRequest<MemoryGraphResponse>("/api/memory/graph"),
  categories: () => apiRequest<MemoryCategoriesResponse>("/api/memory/knowledge/categories"),
  vectorSearch: (collection: string, q: string, limit = 10) => {
    const p = new URLSearchParams({ q, limit: String(limit) });
    return apiRequest<MemoryVectorResponse>(
      `/api/memory/vector/${encodeURIComponent(collection)}/search?${p.toString()}`,
    );
  },
  // Both graph writes take FastAPI scalar params, which arrive as query params.
  addEntity: (name: string, entityType = "symbol") => {
    const p = new URLSearchParams({ name, entity_type: entityType });
    return apiRequest<MemoryEntityCreated>(`/api/memory/graph/entity?${p.toString()}`, { method: "POST" });
  },
  addRelationship: (sourceId: string, targetId: string, relationType = "correlated_with", weight = 1) => {
    const p = new URLSearchParams({
      source_id: sourceId, target_id: targetId,
      relation_type: relationType, weight: String(weight),
    });
    return apiRequest<MemoryRelationshipCreated>(`/api/memory/graph/relationship?${p.toString()}`, { method: "POST" });
  },
};

export const colonyApi = {
  status: () =>
    apiRequest<ColonySystemStatus>("/api/colony/status"),
  list: () =>
    apiRequest<Colony[]>("/api/colony/list"),
  getDetail: (id: string) =>
    apiRequest<ColonyDetail>(`/api/colony/${id}`),
  create: (req: ColonyCreateRequest) =>
    apiRequest<Colony>("/api/colony/create", { method: "POST", body: req }),
  runTask: (id: string, task: string) =>
    apiRequest<{ result: string }>(`/api/colony/${id}/run`, { method: "POST", body: { task } }),
};

/** Response of the root `GET /health`. See quant_nanggroe/api/app.py. */
export interface SystemHealthResponse {
  status: string;
  service: string;
  /** app.py fail-closed on unreadable state file and can emit null — never
   *  collapse that into `false` at the type level (M2, uiux-audit 2026-10-26). */
  kill_switch_active: boolean | null;
  kill_switch_reason: string;
  trading_permitted?: boolean;
  trading_permission_reason?: string;
  // app.py:555,561 has always sent both of these; SystemHealthResponse
  // predated them, so every reader had to re-declare the shape locally or
  // cast its way past the type. Declared here so `/health` has ONE type.
  /** app.py sends str(ready) — a STRING, not a bool. */
  startup_complete?: string;
  execution_backend?: string;
  journal?: Record<string, unknown>;
}

export const monitorApi = {
  getSummary: () => apiRequest<Record<string, unknown>>("/api/monitor/summary"),
  getHealth: () => apiRequest<Record<string, unknown>>("/api/monitor/health"),
  getMetrics: () => apiRequest<Record<string, unknown>>("/api/monitor/metrics"),
  getPnl: () => apiRequest<Record<string, unknown>>("/api/monitor/pnl"),
  getRegime: () => apiRequest<Record<string, unknown>>("/api/monitor/regime"),
  getRisk: () => apiRequest<Record<string, unknown>>("/api/monitor/risk"),
  getAudit: (limit = 20, severity?: string) =>
    apiRequest<Record<string, unknown>[]>(
      `/api/monitor/audit?limit=${limit}${severity ? `&severity=${encodeURIComponent(severity)}` : ""}`,
    ),
  getTradeMonitor: (recentLimit = 50) =>
    apiRequest<Record<string, unknown>>(`/api/monitor/trade-monitor?recent_limit=${recentLimit}`),
};

export const channelsApi = {
  list: () =>
    apiRequest<Channel[]>("/api/channels/list"),
  sendMessage: (channelId: string, content: string) =>
    apiRequest<{ success: boolean }>(`/api/channels/${channelId}/send`, {
      method: "POST",
      body: { content },
    }),
  updateConfig: (channelId: string, config: Record<string, string>) =>
    apiRequest<{ success: boolean }>(`/api/channels/${channelId}/config`, {
      method: "PUT",
      body: config,
    }),
  // Inbound command bridge: configured/running/verified + masked delivery log.
  // "verified" is set only after Telegram getMe accepted the token.
  telegramBridge: () =>
    apiRequest<TelegramBridgeStatus>("/api/channels/telegram/bridge"),
  restartTelegramBridge: () =>
    apiRequest<TelegramBridgeStatus>("/api/channels/telegram/bridge/restart", {
      method: "POST",
    }),
};

export const securityApi = {
  getEvents: () =>
    apiRequest<SecurityEventsResponse>("/api/security/events"),
  getStatus: () =>
    apiRequest<SecurityStatus>("/api/security/status"),
};

export interface RecentLogs {
  lines: string[];
  files: number;
  limit: number;
  truncated: boolean;
  source: string;
}

export const logsApi = {
  recent: (params: { limit?: number; category?: string; status?: string } = {}) => {
    const q = new URLSearchParams();
    if (params.limit) q.set("limit", String(params.limit));
    if (params.category) q.set("category", params.category);
    if (params.status) q.set("status", params.status);
    const suffix = q.toString() ? `?${q.toString()}` : "";
    return apiRequest<RecentLogs>(`/api/logs${suffix}`);
  },
  exportToday: () =>
    apiRequest<{ ok: boolean; archive?: string; throttled?: boolean }>(
      "/api/logs/export",
      { method: "POST" },
    ),
};

export const toolsApi = {
  // ponytail: backend wraps in {tools:[...]}; unwrap at boundary
  list: async (): Promise<Tool[]> => {
    const r = await apiRequest<Tool[] | { tools?: Tool[] }>("/api/tools/list");
    return Array.isArray(r) ? r : (r.tools ?? []);
  },
  execute: (toolId: string, params: Record<string, unknown>) =>
    apiRequest<ExecuteToolResponse>(`/api/tools/${toolId}/execute`, {
      method: "POST",
      body: { toolId, params },
    }),
};

export const brokersApi = {
  list: () =>
    // No trailing slash: FastAPI's slash redirect points at the absolute
    // backend origin, which the browser then blocks as cross-origin. The
    // same-origin Next proxy only forwards the exact path it is given.
    apiRequest<BrokerListResponse>("/api/brokers"),
  account: (name: string) =>
    apiRequest<MT5AccountInfo>(`/api/brokers/${name}/account`),
  positions: (name: string) =>
    apiRequest<BrokerPositionsResponse>(`/api/brokers/${name}/positions`),
  portfolio: (name: string) =>
    apiRequest<Record<string, unknown>>(`/api/brokers/${name}/portfolio`),
  placeOrder: (name: string, order: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>(`/api/brokers/${name}/order`, {
      method: "POST",
      body: order,
    }),
  register: (acc: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>("/api/brokers/register", {
      method: "POST",
      body: acc,
    }),
  modifyPosition: (name: string, ticket: number, sl: number | null, tp: number | null) =>
    apiRequest<Record<string, unknown>>(`/api/brokers/${name}/modify`, {
      method: "POST",
      body: { ticket, stop_loss: sl, take_profit: tp },
    }),
  closePosition: (name: string, ticket: number, volume?: number) =>
    apiRequest<Record<string, unknown>>(`/api/brokers/${name}/close/${ticket}`, {
      method: "POST",
      body: volume != null ? { volume } : {},
    }),
  riskConfig: () => apiRequest<Record<string, number>>("/api/risk-config"),
  updateRiskConfig: (cfg: Record<string, number>) =>
    apiRequest<Record<string, unknown>>("/api/risk-config", {
      method: "PUT",
      body: cfg,
    }),
  // GATE-6: multi-account (all logged-in MT5 terminals + all-ever-connected)
  accounts: () =>
    apiRequest<{ accounts: Array<{ login: number; server: string; name: string; equity: number; balance: number; currency: string; terminal_path: string }>; count: number }>("/api/trading/accounts"),
  ledger: () =>
    apiRequest<LedgerResponse>("/api/accounts/ledger"),
};

export const ordersApi = {
  place: (req: PlaceOrderRequest) =>
    apiRequest<OrderResponse>("/api/orders", { method: "POST", body: req }),
  list: () =>
    apiRequest<{ orders: Order[]; total: number; limit: number }>("/api/orders"),
};

export const journalApi = {
  list: (params?: {
    symbol?: string; date_from?: string; date_to?: string;
    strategy?: string; limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.symbol) q.set("symbol", params.symbol);
    if (params?.date_from) q.set("date_from", params.date_from);
    if (params?.date_to) q.set("date_to", params.date_to);
    if (params?.strategy) q.set("strategy", params.strategy);
    q.set("limit", String(params?.limit ?? 50));
    return apiRequest<TradeHistoryResponse>(`/api/journal?${q.toString()}`);
  },
};

export const riskApi = {
  get: () =>
    apiRequest<{
      kill_switch: { active: boolean | null; level: string | null; reason: string | null };
      permission: { may_trade: boolean | null; reason: string | null };
      exposure: { var_95: number | null; max_drawdown: number | null; current_drawdown: number | null; daily_pnl_pct: number | null };
    }>("/api/risk"),
};

/**
 * Account ledger + operator toggle. `tradable` is the composition of the
 * account-policy verdict AND the stored operator flag; the two are exposed
 * separately so the page can explain a refusal instead of showing a dead
 * switch. Enabling a policy-denied account is a 409 by contract.
 */
export const accountsApi = {
  ledger: () => apiRequest<AccountsLedgerResponse>("/api/accounts/ledger"),
  discover: () =>
    apiRequest<DiscoverAccountsResponse>("/api/accounts/discover", {
      method: "POST",
      body: {},
    }),
  toggle: (login: number, enabled: boolean, broker = "mt5") =>
    apiRequest<{ account: AccountLedgerRow | null; enabled: boolean }>(
      `/api/accounts/${login}/toggle`,
      { method: "POST", body: { enabled, broker } },
    ),
};

export type ConnectionType = "mt5" | "mt5x" | "direct_api";

export interface ConnectionPolicy {
  status: string;
  may_trade: boolean;
  reason: string;
}

export interface ConnectionRecord {
  id: string;
  name: string;
  type: ConnectionType;
  login?: number;
  server?: string;
  exchange?: string;
  terminal_path?: string;
  role: "data_only" | "failover" | "primary";
  enabled: boolean;
  has_password?: boolean;
  password_last4?: string;
  has_api_key?: boolean;
  api_key_last4?: string;
  has_api_secret?: boolean;
  api_secret_last4?: string;
  policy?: ConnectionPolicy;
  execution_eligible?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ConnectionTestResult {
  id: string;
  name: string;
  type: ConnectionType;
  ok: boolean;
  state: string;
  error?: string;
  balance?: number | Record<string, number> | null;
  equity?: number | null;
  account?: Record<string, unknown> | null;
  policy?: ConnectionPolicy;
  connect_attempted?: boolean;
}

export const connectionsApi = {
  list: () =>
    apiRequest<{ connections: ConnectionRecord[]; count: number }>(
      "/api/accounts/connections",
    ),
  add: (payload: Record<string, unknown>) =>
    apiRequest<{ connection: ConnectionRecord }>("/api/accounts/connections", {
      method: "POST",
      body: payload,
    }),
  update: (id: string, payload: Record<string, unknown>) =>
    apiRequest<{ connection: ConnectionRecord }>(
      `/api/accounts/connections/${id}`,
      { method: "PATCH", body: payload },
    ),
  remove: (id: string) =>
    apiRequest<{ deleted: string }>(`/api/accounts/connections/${id}`, {
      method: "DELETE",
    }),
  monitor: (id: string) =>
    apiRequest<ConnectionTestResult & { connected: boolean }>(
      `/api/accounts/connections/${id}/monitor`,
    ),
  test: (id: string) =>
    apiRequest<ConnectionTestResult>(
      `/api/accounts/connections/${id}/test`,
      { method: "POST", body: {} },
    ),
  activate: (id: string, role: "data_only" | "failover" | "primary") =>
    apiRequest<{ connection: ConnectionRecord }>(
      `/api/accounts/connections/${id}/activate`,
      { method: "POST", body: { role, confirm: role !== "data_only" } },
    ),
};

export const schedulerApi = {
  getStatus: () =>
    apiRequest<SchedulerStatus>("/api/scheduler/status"),
  start: (intervalMinutes?: number, symbols?: string[]) =>
    apiRequest<SchedulerControlResponse>("/api/scheduler/start", {
      method: "POST",
      body: { interval_minutes: intervalMinutes, symbols },
    }),
  stop: () =>
    apiRequest<SchedulerControlResponse>("/api/scheduler/stop", { method: "POST" }),
  triggerCycle: (symbols?: string[]) =>
    apiRequest<PipelineCycleResult>("/api/scheduler/cycle", {
      method: "POST",
      body: { symbols },
    }),
  /** POST /api/scheduler/retry-flatten — re-attempt ONLY when the last flatten
   *  left the book unestablished. Trader+ role; a no-op reports `skipped`. */
  retryFlatten: () =>
    apiRequest<RetryFlattenResponse>("/api/scheduler/retry-flatten", {
      method: "POST",
    }),
  /** GET /api/scheduler/session-flatten — scheduled-flatten bookkeeping.
   *  `boundary: null` means the broker did not answer (UNKNOWN), never 0. */
  getSessionFlatten: () =>
    apiRequest<SessionFlattenState>("/api/scheduler/session-flatten"),
};

export interface RetryFlattenResponse {
  status?: string | null;
  reason?: string | null;
  flatten?: Record<string, unknown>;
}

export interface SessionFlattenState {
  boundary?: number | null;
  boundary_symbol?: string | null;
  boundary_error?: string | null;
  boundary_reads?: number;
  boundary_failures?: number;
  last_handled_boundary?: number | null;
  baseline_taken?: boolean;
  runs?: number;
  last_at?: number | null;
  flatten_attempted_for_boundary?: boolean;
  flatten_done?: boolean | null;
  [key: string]: unknown;
}

// Envelope shapes taken from quant_nanggroe/api/routes/scheduler.py, not inferred:
//   GET  /status  → three distinct bodies (see SchedulerStatus below)
//   POST /start   → {status:"started", interval_minutes, symbols} | {status:"error", error}
//   POST /stop    → {status:"stopped"} | {status:"error", error}
// start/stop never return `running`; they return a verb. Modelled as its own type
// so a stopped scheduler cannot be rendered from a response that never said "running".
export interface SchedulerControlResponse {
  status?: "started" | "stopped" | "error";
  interval_minutes?: number;
  // symbols is None when the caller passed none — PipelineScheduler reads None as
  // "discover dynamically from MT5". null is a real mode; undefined means "not sent".
  symbols?: string[] | null;
  error?: string;
}

// GET /api/scheduler/status returns one of three bodies (routes/scheduler.py:15-28):
//   {running: false, reason: "not started"}              — scheduler was never started
//   {running: bool, interval_minutes: n, symbols: arr|null}
//   {running: false, error: "..."}                      — the handler swallowed an exception
// A 200 with `error` is a FAILURE, not an idle scheduler. `reason` and `error` are
// kept distinct so the UI never renders an error as a benign "not started".
export interface SchedulerStatus {
  running: boolean;
  interval_minutes?: number;
  symbols?: string[] | null;
  reason?: string;
  error?: string;
}

export interface PipelineCycleResult {
  total: number;
  success_count: number;
  results: Array<{
    symbol: string;
    success: boolean;
    signal: string;
    confidence: number;
    reason: string;
  }>;
}

export default apiRequest;

// ── Types ────────────────────────────────────────────────────────────

export type OrderSide = "buy" | "sell";
export type OrderType = "market" | "limit" | "stop" | "stop_limit" | "oco" | "oto";
export type OrderStatus = "pending" | "filled" | "active" | "canceled" | "rejected";
export type AgentStatus = "active" | "idle" | "warning" | "error" | "paused" | "unknown";
export type AgentEmotion =
  | "curious" | "focused" | "confident" | "cautious"
  | "analytical" | "patient" | "excited" | "alert"
  | "thoughtful" | "neutral" | "decisive" | "unknown";
export type ExchangeType = "Equity" | "Crypto" | "Prediction" | "DeFi";
export type ExchangeStatus = "connected" | "disconnected" | "degraded";
export type ProviderStatus = "connected" | "disconnected" | "degraded";
export type ColonyStatus = "active" | "idle" | "degraded";
export type MemoryEntryType = "knowledge" | "session" | "vector" | "condenser" | "paging";
export type DecisionImpact = "high" | "medium" | "low";
export type RiskCheckStatus = "pass" | "warning" | "fail";

// ── Market Types ─────────────────────────────────────────────────────
export interface MarketSymbol { symbol: string; price: number; change: number; volume: string; }
export interface SectorSentiment { name: string; sentiment: number; }
export interface MarketSentiment { overall: number; fear_greed: number; sectors: SectorSentiment[]; }
export interface PriceResponse { symbol: string; price: number; change: number; changePercent: number; timestamp: string; }
export interface CandleStick { time: string; open: number; high: number; low: number; close: number; }

export interface OHLCVCandle {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface OHLCVResult {
  symbol: string;
  timeframe: string;
  data: OHLCVCandle[];
  count: number;
}

export interface MarketPressure {
  symbol: string;
  /** null when fewer than 20 candles exist — not measured, not "balanced". */
  buy_pressure: number | null;
  sell_pressure: number | null;
  verdict: string;
  status: "live" | "no_data" | string;
  confidence?: number;
  detail?: string;
  timestamp: string;
}

export interface MT5MarketData {
  error?: string;
  source?: string;
  symbol?: string;
  price?: number;
  bid?: number;
  ask?: number;
  candles?: Array<{ t: string; o: number; h: number; l: number; c: number; v: number }>;
  bids?: number[][];
  asks?: number[][];
}
export interface TradingSignal { id: number; time: string; agent: string; symbol: string; signal: "BUY" | "SELL" | "HOLD"; confidence: number; reason: string; price: number; change_pct: number; volume: number; }

// ── Trading Types ────────────────────────────────────────────────────
export interface Order { id: string; symbol: string; side: OrderSide; type: OrderType; quantity: number; price: number; status: OrderStatus; time: string; exchange: string; }
export interface PlaceOrderRequest { symbol: string; side: OrderSide; order_type?: string; quantity: number; price?: number; stop_loss?: number; take_profit?: number; exchange?: string; strategy?: string; risk_reducing?: boolean; }
export interface PlaceOrderResponse { orderId: string; status: OrderStatus; message: string; }
export interface OrderResponse { order_id: string; status: string; symbol: string; side: string; quantity: number; price: number | null; timestamp: string; }
export interface Position { symbol: string; name: string; quantity: number; avgPrice: number; currentPrice: number; pnl: number; pnlPercent: number; weight: number; side: "long" | "short"; }
export interface PositionsResponse { positions: Position[]; }
export interface Exchange { id: string; name: string; type: ExchangeType; status: ExchangeStatus; }

// ── Agent Types ──────────────────────────────────────────────────────
export interface Agent { id: string; name: string; status: AgentStatus; emotion: AgentEmotion; action: string; lastDecision: string; icon: string; type?: string; }
export interface KillSwitchStatusResponse {
  /** `null` = the switch could not be read. UNKNOWN is not "not halted". */
  is_active: boolean | null;
  activated_at: string | null;
  activation_reason: string | null;
  /**
   * The escalation level ("level_1".."level_3"), the fact that tells a
   * blocked-new-position halt apart from a flatten-and-halt. Nullable for the
   * same reason `is_active` is: UNKNOWN is not "none".
   */
  current_level?: string | null;
  auto_triggers?: number;
  manual_triggers?: number;
  total_resets?: number;
  message: string;
}
export interface AgentRunRequest { symbol: string; agentId?: string; }
export interface AgentRunResponse { success: boolean; result: string; agentId: string; }
export interface AgentStatusResponse { agents: Agent[]; kill_switch_active: boolean; }
export interface Decision { id: number; time: string; agent: string; decision: string; impact: DecisionImpact; }

// ── Backtest Types ───────────────────────────────────────────────────
export interface EquityCurvePoint { date: string; value: number; }
export interface DrawdownCurvePoint { date: string; value: number; }
export interface MonteCarloResult { simulations: number; meanReturn: number; p5Return: number; p95Return: number; worstCase: number; bestCase: number; }
export interface BacktestResult { id: string; strategy: string; symbol: string; startDate: string; endDate: string; initialCapital: number; finalValue: number; totalReturn: number; sharpe: number; maxDrawdown: number; winRate: number; totalTrades: number; equityCurve: EquityCurvePoint[]; drawdownCurve: DrawdownCurvePoint[]; monteCarlo: MonteCarloResult; }
export interface BacktestSubmission { backtest_id: string; status: string; }
export interface BacktestRunRequest { strategy?: string; symbol?: string; startDate?: string; endDate?: string; initialCapital?: number; engine?: string; factors?: string[]; }
export interface Strategy {
  id: string; name: string; description: string; category: string;
  asset_classes: string[]; timeframes: string[]; enabled: boolean;
  backtest?: {
    btc_return?: number; btc_sharpe?: number;
    eur_return?: number; eur_sharpe?: number;
    verdict?: string; reason?: string;
    /**
     * Admission gate. Tri-state in practice and spelled the same way as
     * `verdict`: "PASS" / "REJECT" / "HOLD" / "UNKNOWN". The mapper at
     * getStrategies() has always WRITTEN this field — it was simply never
     * declared, so every reader had to reach for a cast and the compiler could
     * not see that "UNKNOWN" is reachable.
     */
    gate?: string;
    /** Set client-side when gate is inferred from walk-forward, not returned by the API. */
    gateDerived?: boolean;
    /** Set client-side when verdict is inferred from walk-forward, not returned by the API. */
    verdictDerived?: boolean;
  };
  /** Walk-forward results, keyed the same way as backtest. */
  walk_forward?: {
    btc_return?: number; btc_sharpe?: number;
    eur_return?: number; eur_sharpe?: number;
    verdict?: string; reason?: string; verdictDerived?: boolean;
    /**
     * TRI-STATE, never `boolean | undefined`. `null` means the backend could
     * not decide decay (no fold had a training reference — backtest.py:330);
     * absent (`undefined`) means the key was not sent at all. Both are "not
     * decidable", and neither is evidence of no-decay. Typing this as
     * `boolean | undefined` is what let `=== true` silently coerce the third
     * state into a green KEEP.
     */
    decayed?: boolean | null;
  };
}
export interface FactorZoo { name: string; count: number; description: string; }

// ── Portfolio Types ──────────────────────────────────────────────────
// ponytail: `pnlPercent` and `weight` are NOT in PositionResponse
// (schemas.py:108-116 sends only ticker/amount/avg_price/current_price/pnl/
// last_updated) — the endpoint has no percent-of-position or sizing figure to
// send, so they are `number | undefined` and must render "—", not 0.
export interface PortfolioPosition { symbol: string; name: string; quantity: number; avgPrice: number; currentPrice: number; pnl: number; pnlPercent?: number; weight?: number; side: "long" | "short"; }
export interface AllocationBucket { name: string; value: number; color: string; }
// ponytail: totals are optional. A summary can legitimately omit them (or the
// backend can fail before it measures the book); `undefined` renders "—", never
// a fabricated $0.00 that reads like a wiped-out account.
export interface PortfolioSummary { totalValue?: number; dayPnl?: number; dayPnlPercent?: number; totalPnl?: number; totalPnlPercent?: number; cashBalance?: number; investedAmount?: number; positions: PortfolioPosition[]; allocation: AllocationBucket[]; }
// ponytail: live MT5 terminal truth (backend /portfolio/broker-account).
export interface BrokerAccount { connected: boolean; source: string; login?: number; server?: string; balance?: number; equity?: number; profit?: number; margin?: number; currency?: string; }
// ponytail: /portfolio/performance (routes/portfolio.py:274-284) returns
// total_return/cagr/sharpe_ratio/sortino_ratio/max_drawdown/win_rate/
// total_trades/status/timestamp. It sends NO calmar, profit_factor, avg_win or
// avg_loss, so those four are `number | undefined` (render "—"), not 0.
export interface PerformanceMetrics { sharpe: number; sortino: number; calmar?: number; maxDrawdown: number; winRate: number; profitFactor?: number; avgWin?: number; avgLoss?: number; totalTrades: number; avgHoldingPeriod: string; }
export interface EquityCurveResponse {
  points: EquityCurvePoint[];
  // ponytail: routes/portfolio.py:604 returns `unresolved_exits` -- the count
  // of exits EXCLUDED from the curve because the broker never reported them.
  // The backend names it explicitly; the client was dropping it, so a curve
  // covering fewer trades than the book held looked complete. `null` when the
  // journal is missing (routes/portfolio.py:561), which must render an
  // em-dash, not 0.
  unresolvedExits: number | null;
  journalMissing: boolean;
}
export interface RiskCheck { id: number; name: string; status: RiskCheckStatus; value: string; limit: string; }
// ponytail: PortfolioRiskResponse (schemas.py:311-324) sends var_95/cvar_95/
// max_drawdown/current_drawdown/sharpe_ratio/sortino_ratio/daily_pnl_pct/
// weekly_pnl_pct/daily_trades/risk_status/timestamp. It has no var_99 (only the
// 95% tail exists), no kelly_fraction and no risk_score — those three are
// `number | undefined` (render "—"), not 0.
export interface RiskData { var95: number; var99?: number; cvar95: number; maxDrawdown: number; currentDrawdown: number; dailyPnlPct?: number; riskStatus?: string; kellyFraction?: number; riskScore?: number; checks: RiskCheck[]; correlationMatrix: number[][]; correlationLabels: string[]; }

// ── Memory Types ─────────────────────────────────────────────────────
export interface MemoryEntry { id: string; type: MemoryEntryType; key: string; content: string; timestamp: number; relevance: number | null; }
export interface StoreMemoryRequest { key: string; type: MemoryEntryType; content: string; }
export interface MemorySearchResponse { entries: MemoryEntry[]; total: number; }
export interface MemoryListItem { id: string; type: string; category?: string; title?: string; content?: string; tags?: string[]; created_at?: string; confidence?: number; }
export interface MemoryListResponse { entries: MemoryListItem[]; total: number; stats: { total_entries?: number; categories?: Record<string, number>; vector_store?: { total_documents?: number; collections?: string[] } } }
export interface MemoryGraphEntity { id: string; name: string; type: string; degree?: number; }
export interface MemoryGraphRelationship { id: string; source: string; target: string; type: string; weight?: number; }
export interface MemoryGraphResponse { stats: { entity_count?: number; relationship_count?: number }; top_entities: MemoryGraphEntity[]; recent_relationships: MemoryGraphRelationship[]; }
export interface MemoryCategory { name: string; count: number; }
export interface MemoryCategoriesResponse { categories: MemoryCategory[]; total: number; }
export interface MemoryVectorResult { id: string; content: string; metadata?: Record<string, unknown>; distance?: number; relevance?: number; }
export interface MemoryVectorResponse { results: MemoryVectorResult[]; total: number; collection: string; }
export interface MemoryEntityCreated { status: string; id: string; name: string; type: string; source?: string; }
export interface MemoryRelationshipCreated { status?: string; id?: string; source_id?: string; target_id?: string; relation_type?: string; source?: string; }

// ── Other Types ──────────────────────────────────────────────────────
export interface DataProvider { name: string; status: ProviderStatus; type: string; latency: string; }
export interface Colony { id: string; name: string; status: ColonyStatus; health: number; agents: number; capacity: number; schedule: string; }
export interface ColonyAgent { id: string; name: string; role: string; type: string; status: AgentStatus; lastActive: string; }
export interface ColonyDetail extends Colony { memberAgents: ColonyAgent[]; topology: string; }
export interface ColonyCreateRequest { name: string; description?: string; capacity?: number; schedule?: string; }
export interface ColonySystemStatus { status: string; engine_available: boolean; colonies_active: number; total_workers: number; total_tasks_dispatched: number; available_agent_types: string[]; timestamp?: string; }
/** `messages` was `number` here and a literal `0` from the server. No counter
 *  existed anywhere in the codebase, so the field asserted a measured zero that
 *  nobody measured. Removed rather than defaulted. */
export interface Channel { id: string; name: string; type: string; status: string; config: Record<string, unknown>; }
export interface TelegramBridgeEvent {
  ts: number;
  kind: string;
  bot?: string;
  chat?: string;
  command?: string;
  status?: number;
  reason?: string;
  ok?: boolean;
}
export interface TelegramBridgeStatus {
  configured: boolean;
  running: boolean;
  verified: boolean;
  bots: string[];
  chats: number;
  last_error: string | null;
  last_update_ts: number | null;
  handled: number;
  rejected: number;
  problems: string[];
  backend: string;
  log: TelegramBridgeEvent[];
}
export interface SecurityEvent { id: string; type: string; severity: string; message: string; timestamp: string; detail: string; agent: string; }
// GET /api/security/events returns an ENVELOPE, not a bare array
// (quant_nanggroe/api/routes/security.py:34-54):
//   {"events": [], "total": 0, "source": "none"}       # no AuditLogger attached
//   {"events": [...], "total": n, "source": "audit_logger"}
// `source` is load-bearing: it is the only thing separating "nothing was
// measured" from "measured, and it was quiet". Do not collapse it.
export type SecurityEventsSource = "none" | "audit_logger";
export interface SecurityEventsResponse {
  events: SecurityEvent[];
  total: number;
  source: SecurityEventsSource;
}
// GET /api/security/status (security.py:57-71) sends {kill_switch_active, level,
// status, reason, total_activations, source}. The `reason` and
// `total_activations` keys are absent from the no-kill-switch branch.
export interface SecurityStatus {
  kill_switch_active: boolean;
  level: string;
  status: string;
  reason?: string;
  total_activations?: number;
  source: "none" | "kill_switch";
}
export interface Tool { id: string; name: string; description: string; status: string; category: string; executions: number; lastUsed: string | null; }

// ── Brokers (multi-account MT5: Exness / Valutrades / etc) ────────
export interface BrokerAccount { name: string; role: string; connected: boolean; healthy: boolean; state: string; }
export interface BrokerListResponse { accounts: BrokerAccount[]; count: number; }
export interface BrokerPosition { symbol: string; side: string; quantity: number; entry_price: number; current_price: number; unrealized_pnl: number; ticket?: number | null; stop_loss?: number | null; take_profit?: number | null; }
export interface BrokerPositionsResponse { account: string; positions: BrokerPosition[]; }
export interface MT5AccountInfo { login: number; balance: number; equity: number; margin: number; margin_free: number; margin_level: number; server: string; currency: string; leverage: number; }

// ── Account Ledger (GATE-6: all-ever-connected MT5 accounts) ──────
export interface LedgerAccount {
  login: number; name: string; server: string; group: string;
  first_seen: string; last_seen: string; total_trades: number;
  total_pnl: number; status: string;
}
export interface LedgerResponse { accounts: LedgerAccount[]; count: number; }

/** GET /api/accounts/ledger — policy verdict and operator flag kept separate. */
export interface AccountLedgerRow {
  login: number;
  broker: string;
  name?: string;
  server?: string;
  trades?: number;
  first_seen?: string;
  last_seen?: string;
  /** Effective permission: policy_may_trade AND operator_enabled. */
  tradable: boolean;
  operator_enabled: boolean;
  policy_may_trade: boolean;
  policy_status: string;
  policy_reason: string;
  /** Why `tradable` is false; null when it is true. */
  refusal_reason: string | null;
}
export interface AccountsLedgerResponse {
  accounts: AccountLedgerRow[];
  count: number;
  tradable_count: number;
  any_tradable: boolean;
}
export interface DiscoverAccountsResponse extends AccountsLedgerResponse {
  broker: string;
  discovered: number;
  new_accounts: number;
}
export interface OrderBookLevel {
  price: number;
  quantity: number;
  total: number | null;
}

export interface OrderBookResponse {
  symbol: string;
  exchange: string;
  bids: OrderBookLevel[];
  asks: OrderBookLevel[];
  bid_depth: number;
  ask_depth: number;
  spread: number;
  spread_pct: number;
  mid_price: number;
  timestamp: string;
  source: string;
}

export interface PendingOrder {
  id: string;
  ticket: number | null;
  symbol: string;
  side: string;
  quantity: number;
  price: number | null;
  status: string;
  created_at: string;
}

export interface PendingOrdersResponse {
  orders: PendingOrder[];
  total_count: number;
}

export interface TradeDetail {
  id: string;
  ticket: number | null;
  symbol: string;
  side: "buy" | "sell";
  volume: number;
  entry_price: number;
  exit_price: number;
  entry_time: string;
  exit_time: string;
  pnl: number;
  pnl_pct: number | null;
  commission: number;
  swap: number;
  strategy: string | null;
  broker: string | null;
  comment: string | null;
}

export interface TradeHistoryResponse {
  trades: TradeDetail[];
  total_count: number;
  limit: number;
  filters: Record<string, unknown>;
}

// Mirrors quant_nanggroe/api/routes/tools.py::tools_execute EXACTLY. Every field
// except `success` is optional because the route omits fields per branch:
//   unknown id -> {success: false, tool_id, error}          (no `executed`)
//   known id   -> {success: true, tool_id, executed: false, message,
//                  params_received, source}
// The backend sends `message`/`error`, never `result` — a mapper typed on
// `result` silently produced undefined, which rendered as an empty green
// "Success" box. Fail closed: an absent field stays absent here so callers
// cannot read it as a measured value.
export interface ExecuteToolResponse {
  success: boolean;
  tool_id?: string;
  executed?: boolean;
  message?: string;
  error?: string;
  params_received?: boolean;
  source?: string;
}

// ── Config API (dynamic settings) ──────────────────────────────────

// ── Walk-Forward Types ─────────────────────────────────────────────
export interface WalkForwardRequest {
  strategy: string;
  symbol?: string;
  period?: string;
  mode?: "rolling" | "anchored" | "cpcv";
  train_window?: number;
  test_window?: number;
}
export interface WalkForwardFold {
  fold: number;
  train_start: string;
  train_end: string;
  test_start: string;
  test_end: string;
  is_sharpe: number;
  oos_sharpe: number;
  is_return: number;
  oos_return: number;
  is_max_dd: number;
  oos_max_dd: number;
}
export interface WalkForwardResult {
  strategy: string;
  mode: string;
  n_folds: number;
  folds: WalkForwardFold[];
  aggregate: {
    mean_is_sharpe: number;
    mean_oos_sharpe: number;
    std_oos_sharpe: number;
    mean_oos_return: number;
    degradation_ratio: number;
  };
  stability: {
    sharpe_stability: number;
    return_stability: number;
    decay_score: number;
    overall_stability: number;
  };
}
export interface BatchWalkForwardResult {
  total: number;
  validated: number;
  results: Array<{
    strategy: string;
    n_folds: number;
    mean_oos_sharpe: number;
    mean_oos_return: number;
    decayed: boolean;
  }>;
}
export interface WalkForwardStatus {
  total_strategies: number;
  /** backtest.py:801 — counts entries with n_windows > 0, i.e. entries that
   *  actually have OOS evidence. NOT the same as `status === "active"`. */
  validated?: number;
  decayed?: number;
  /** backtest.py:783-791. The per-entry identity is `strategy`, not `name`;
   *  `status` here is registry metadata and is "active" even when
   *  `n_windows` is 0, so it must never be read as evidence. */
  strategies: Array<{
    strategy: string;
    status?: string;
    n_windows?: number;
    avg_train_sharpe?: number;
    avg_test_sharpe?: number;
    decay?: number;
    stability?: number;
    decayed?: boolean;
  }>;
}
export interface TuneRequest {
  strategy: string;
  symbol?: string;
  period?: string;
  param_grid?: Record<string, unknown>;
  n_windows?: number;
  top_n?: number;
}
export interface TuneResult {
  strategy: string;
  n_evaluated: number;
  n_windows: number;
  results: Array<{
    params: Record<string, unknown>;
    sharpe: number;
    return_pct: number;
    max_dd: number;
    win_rate: number;
  }>;
}
export interface EvolutionStatus {
  enabled: boolean;
  total_attempts: number;
  accepted: number;
  rejected: number;
  acceptance_rate: number;
  last_attempts: Array<{
    strategy: string;
    timestamp: string;
    baseline_sharpe: number;
    mutated_sharpe: number;
    accepted: boolean;
  }>;
}

export interface StrategyPerformance {
  winRate: number;
  sharpe: number;
  totalPnl: number;
  trades: number;
  period: string;
}

export interface StrategyComparison {
  strategies: Strategy[];
  metrics: Record<string, Record<string, number>>;
}

export interface StrategyToggleState {
  enabled: boolean;
  params: Record<string, unknown>;
}

export interface StrategySelectorResult {
  regime: string;
  selected: Array<{ name: string; score: number }>;
  compatible_count?: number;
  strategies_considered?: number;
  note?: string;
}

export interface StrategyBacktestResults {
  strategies: Array<Record<string, unknown>>;
  summary: Record<string, number>;
  available?: boolean;
  path?: string;
  note?: string;
}

export const strategiesApi = {
  list: () =>
    apiRequest<{ strategies: Strategy[]; total: number }>("/api/strategies"),
  listNamed: () =>
    apiRequest<{ strategies: Strategy[]; total: number }>("/api/strategies/list"),
  toggle: (id: string, enabled: boolean) =>
    apiRequest<{ success: boolean }>(`/api/strategies/${id}/toggle`, { method: "POST", body: { name: id, enabled } }),
  updateParams: (id: string, params: Record<string, unknown>) =>
    apiRequest<{ success: boolean }>(`/api/strategies/${id}/params`, { method: "PUT", body: params }),
  toggleStates: () =>
    apiRequest<Record<string, StrategyToggleState>>("/api/strategies/toggles"),
  backtestResults: () =>
    apiRequest<StrategyBacktestResults>("/api/strategies/backtest-results"),
  selectorStrategies: (regime: string, topN = 3) =>
    apiRequest<StrategySelectorResult>(
      `/api/strategies/selector/strategies?regime=${encodeURIComponent(regime)}&top_n=${topN}`,
    ),
  performance: (id: string) =>
    apiRequest<StrategyPerformance>(`/api/strategies/${id}/performance`),
  // ponytail: one call for all rows; per-id stays as fallback
  performanceAll: () =>
    apiRequest<Record<string, StrategyPerformance | null>>(`/api/strategies/performance`),
  compare: (ids: string[]) =>
    apiRequest<StrategyComparison>(`/api/strategies/compare`, { method: "POST", body: { ids } }),
};

export const evolutionApi = {
  status: () =>
    apiRequest<EvolutionApiResponse<EvolutionStats>>("/api/evolution/status"),
  strategies: (limit = 50) =>
    apiRequest<EvolutionApiResponse<StrategySnapshot[]>>(`/api/evolution/strategies?limit=${limit}`),
  trades: (limit = 20) =>
    apiRequest<EvolutionApiResponse<ClosedTrade[]>>(`/api/evolution/trades?limit=${limit}`),
  config: () =>
    apiRequest<EvolutionApiResponse<Record<string, unknown>>>("/api/evolution/config"),
  updateConfig: (key: string, value: string) =>
    apiRequest<{ success: boolean }>(`/api/evolution/config?key=${encodeURIComponent(key)}&value=${encodeURIComponent(value)}`, { method: "POST" }),
};

export interface LlmProviderSettings {
  provider: string;
  model: string;
  base_url: string;
  api_key_set: boolean;
  api_key_hint: string;
  api_key_source: string;
  timeout_seconds: number;
  max_tokens: number;
  config_path: string;
  error?: string;
}

export interface LlmProviderProbe {
  reachable: boolean;
  status_code: number | null;
  models_count?: number;
  error?: string;
  base_url: string;
}

export const llmProvidersApi = {
  get: () => apiRequest<LlmProviderSettings>("/api/llm-providers"),
  update: (data: Partial<LlmProviderSettings> & { api_key?: string; clear_api_key?: boolean }) =>
    apiRequest<LlmProviderSettings>("/api/llm-providers", { method: "PUT", body: data }),
  test: () =>
    apiRequest<LlmProviderProbe>("/api/llm-providers/test", { method: "POST" }),
};

export const configApi = {
  /** System config (risk limits) — GET/PATCH /api/config. */
  getConfig: () =>
    apiRequest<Record<string, unknown>>("/api/config"),
  updateConfig: (data: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>("/api/config", { method: "PATCH", body: data }),
  getSchema: () =>
    apiRequest<Record<string, unknown>>("/api/config/schema"),
  validate: () =>
    apiRequest<{ valid: boolean; errors: string[]; config: Record<string, unknown> }>(
      "/api/config/validate",
    ),
  /** Credentials are a separate store — never merged into config risk limits. */
  getCredentials: () =>
    apiRequest<Record<string, unknown>>("/api/credentials"),
  updateCredentials: (data: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>("/api/credentials", { method: "PUT", body: data }),
};

export interface ConfigFileMeta {
  name: string; description: string; kind: string; editable: boolean;
  exists: boolean; size: number; modified: number | null; path: string;
}
export interface ConfigFileContent {
  name: string; exists: boolean; raw: string; parsed: unknown; kind: string;
}
export const configFilesApi = {
  list: () =>
    apiRequest<{ files: ConfigFileMeta[] }>("/api/config/files"),
  read: (name: string) =>
    apiRequest<ConfigFileContent>(`/api/config/files/${encodeURIComponent(name)}`),
  write: (name: string, body: { raw?: string; data?: unknown }) =>
    apiRequest<ConfigFileContent>(`/api/config/files/${encodeURIComponent(name)}`, {
      method: "PUT",
      body,
    }),
};

// ── Committee normalizers (backend field names → frontend contract) ─
function normalizeAgentVote(raw: unknown): AgentVote {
  const r = (raw && typeof raw === "object" ? raw : {}) as AnyRec;
  const voteRaw = String(r.vote ?? r.direction ?? r.decision ?? "").toLowerCase();
  const vote: AgentVote["vote"] =
    voteRaw.includes("bull") || voteRaw === "buy" || voteRaw === "long"
      ? "bull"
      : voteRaw.includes("bear") || voteRaw === "sell" || voteRaw === "short"
        ? "bear"
        : "neutral";
  return {
    agent: String(r.agent ?? r.name ?? r.role ?? r.member ?? "unknown"),
    vote,
    confidence: num(r.confidence),
    reasoning: String(r.reasoning ?? r.rationale ?? r.summary ?? r.note ?? ""),
  };
}

function normalizeCommitteeMember(raw: unknown): CommitteeMember {
  const r = (raw && typeof raw === "object" ? raw : {}) as AnyRec;
  const name = String(r.name ?? r.id ?? r.member ?? "");
  return {
    name,
    display_name: String(r.display_name ?? r.displayName ?? name),
    role: String(r.role ?? ""),
    veto: Boolean(r.veto),
    description: String(r.description ?? r.desc ?? ""),
    liveness: typeof r.liveness === "string" ? r.liveness : undefined,
  };
}

function normalizeCommitteeDecision(raw: unknown, index: number): CommitteeDecision {
  const r = (raw && typeof raw === "object" ? raw : {}) as AnyRec;
  const symbols = Array.isArray(r.symbols)
    ? r.symbols.map((s) => String(s))
    : (typeof r.symbol === "string" && r.symbol ? [r.symbol] : []);
  const symbol = symbols[0] ?? (typeof r.symbol === "string" ? r.symbol : "");
  const directionRaw = String(r.direction ?? r.decision ?? "HOLD").toUpperCase();
  const decision: CommitteeDecision["decision"] =
    directionRaw === "BUY" || directionRaw === "SELL" ||
    directionRaw === "HOLD" || directionRaw === "NO_TRADE"
      ? (directionRaw as CommitteeDecision["decision"])
      : "HOLD";
  const opinions = Array.isArray(r.agent_opinions)
    ? r.agent_opinions
    : (Array.isArray(r.votes) ? r.votes : []);
  const votes = opinions.map(normalizeAgentVote);
  const riskMetrics =
    r.risk_metrics && typeof r.risk_metrics === "object"
      ? (r.risk_metrics as Record<string, unknown>)
      : {};
  const riskVeto = Boolean(
    r.risk_veto ?? riskMetrics.veto ?? riskMetrics.risk_veto ?? riskMetrics.vetoed,
  );
  const riskReason =
    typeof r.risk_reason === "string"
      ? r.risk_reason
      : (typeof riskMetrics.reason === "string" ? (riskMetrics.reason as string) : undefined);
  const ts =
    typeof r.timestamp === "string"
      ? r.timestamp
      : (typeof r.logged_at === "string" ? (r.logged_at as string) : "");
  return {
    id: String(r.decision_id ?? r.id ?? `decision-${index}`),
    timestamp: ts,
    symbol,
    decision,
    confidence: num(r.confidence),
    votes,
    risk_veto: riskVeto,
    risk_reason: riskReason,
    decision_id: typeof r.decision_id === "string" ? r.decision_id : undefined,
    symbols,
    direction: typeof r.direction === "string" ? r.direction : undefined,
    agent_opinions: Array.isArray(r.agent_opinions) ? r.agent_opinions : undefined,
    risk_metrics: riskMetrics,
    reasoning: typeof r.reasoning === "string" ? r.reasoning : undefined,
    debate_rounds: typeof r.debate_rounds === "number" ? r.debate_rounds : undefined,
    final_outcome: r.final_outcome == null ? undefined : String(r.final_outcome),
  };
}

// ── Committee / Evaluator API ─────────────────────────────────────

export const committeeApi = {
  // ponytail: backend records use decision_id/symbols/direction/agent_opinions/risk_metrics.
  listDecisions: async (limit = 50): Promise<CommitteeDecision[]> => {
    const r = await apiRequest<AnyRec>(`/api/council/list?limit=${limit}`);
    const rawList = Array.isArray(r) ? r : (Array.isArray(r?.sessions) ? (r.sessions as unknown[]) : []);
    return rawList.map((item, i) => normalizeCommitteeDecision(item, i));
  },
  getStats: async (): Promise<CommitteeStats> => {
    const r = await apiRequest<AnyRec>("/api/council/stats");
    const directionCounts = (r?.direction_counts && typeof r.direction_counts === "object")
      ? (r.direction_counts as AnyRec) : {};
    const maybeNum = (v: unknown): number | undefined =>
      typeof v === "number" && Number.isFinite(v) ? v : undefined;
    return {
      total_decisions: maybeNum(r?.total_decisions),
      buy_count: maybeNum(directionCounts.BUY),
      sell_count: maybeNum(directionCounts.SELL),
      hold_count: maybeNum(directionCounts.HOLD),
      no_trade_count: maybeNum(directionCounts.NO_TRADE),
      avg_confidence: maybeNum(r?.avg_confidence),
      risk_veto_count: undefined,
      direction_counts: directionCounts as Record<string, number>,
      unique_symbols: maybeNum(r?.unique_symbols),
    };
  },
  getMembers: async (): Promise<CommitteeMembersResponse> => {
    const r = await apiRequest<AnyRec>("/api/council/members");
    const rawMembers = Array.isArray(r?.members) ? (r.members as unknown[]) : [];
    return {
      members: rawMembers.map(normalizeCommitteeMember),
      count: num(r?.count) || rawMembers.length,
      quorum_threshold: num(r?.quorum_threshold) || 3,
      quorum_total: num(r?.quorum_total) || 5,
      module: typeof r?.module === "string" ? r.module : undefined,
      timestamp: typeof r?.timestamp === "string" ? r.timestamp : undefined,
      liveness: typeof r?.liveness === "string" ? r.liveness : "not_reported",
    };
  },
  getVoteHistory: async (limit = 50): Promise<CommitteeDecision[]> => {
    const r = await apiRequest<AnyRec>(`/api/council/vote-history?limit=${limit}`);
    const rawList = Array.isArray(r) ? r :
      (Array.isArray(r?.items) ? (r.items as unknown[]) :
       (Array.isArray(r?.sessions) ? (r.sessions as unknown[]) : []));
    return rawList.map((item, i) => normalizeCommitteeDecision(item, i));
  },
  queryDecisions: async (f: CouncilQueryFilters = {}): Promise<CommitteeDecision[]> => {
    const q = new URLSearchParams();
    if (f.symbol) q.set("symbol", f.symbol);
    if (f.direction) q.set("direction", f.direction);
    if (typeof f.minConfidence === "number") q.set("min_confidence", String(f.minConfidence));
    q.set("limit", String(f.limit ?? 50));
    const r = await apiRequest<AnyRec>(`/api/council/query?${q.toString()}`);
    const rawList = Array.isArray(r?.items) ? (r.items as unknown[]) : [];
    return rawList.map((item, i) => normalizeCommitteeDecision(item, i));
  },
  runDebate: (req: { symbol: string; strategy?: string }) =>
    apiRequest<DebateRunResponse>("/api/debate/new", {
      method: "POST",
      body: {
        topic: req.strategy ? `${req.strategy} on ${req.symbol}` : `Evaluate ${req.symbol}`,
        participants: ["committee"],
        symbol: req.symbol,
      },
    }),
  runWeightedVote: (req: { symbol: string; votes: AgentVote[] }) =>
    apiRequest<AnyRec>("/api/debate/weighted", {
      method: "POST",
      body: {
        symbol: req.symbol,
        opinions: req.votes.map((v) => ({
          agent_id: v.agent,
          signal: v.vote === "bull" ? "buy" : v.vote === "bear" ? "sell" : "hold",
          confidence: v.confidence,
          reasoning: v.reasoning,
        })),
      },
    }),
};

export const debateApi = {
  listModes: async (): Promise<DebateMode[]> => {
    const r = await apiRequest<AnyRec>("/api/debate/list");
    const raw = Array.isArray(r?.debates) ? (r.debates as unknown[]) : [];
    return raw.map((item) => {
      const m = (item ?? {}) as AnyRec;
      return {
        id: String(m.id ?? ""),
        name: String(m.name ?? ""),
        type: String(m.type ?? ""),
        status: String(m.status ?? "unknown"),
        description: String(m.description ?? ""),
        phases: Array.isArray(m.phases) ? (m.phases as string[]) : undefined,
      };
    });
  },
};

export const evaluatorApi = {
  // ponytail: backend wraps in {strategies:[...], count} with sparse fields; normalize
  getRegistry: async (): Promise<StrategyRegistryEntry[]> => {
    const r = await apiRequest<StrategyRegistryEntry[] | { strategies?: Array<Partial<StrategyRegistryEntry>> }>("/api/strategy/registry");
    const list = Array.isArray(r) ? r : (r.strategies ?? []);
    return list.map((s, i) => ({
      id: typeof s.id === "string" ? s.id : `strategy-${i}`,
      name: typeof s.name === "string" ? s.name : "Unknown",
      description: typeof s.description === "string" ? s.description : "",
      category: typeof s.category === "string" ? s.category : "unclassified",
      enabled: typeof s.enabled === "boolean" ? s.enabled : true,
      asset_classes: Array.isArray(s.asset_classes) ? s.asset_classes as string[] : [],
      timeframes: Array.isArray(s.timeframes) ? s.timeframes as string[] : [],
    }) as StrategyRegistryEntry);
  },
  getStrategy: (name: string) =>
    apiRequest<StrategyRegistryEntry>(`/api/strategy/registry/${name}`),
  getEvolutionStatus: () =>
    apiRequest<EvaluatorEvolutionStatus>("/api/backtest/evolution/status"),
  // getPipelineStatus removed: /api/pipeline/status no longer exists on the backend
  // and has no Next proxy, so it could only ever 404. Do not re-add without a real
  // endpoint returning PipelineStatus.
};

export const causalApi = {
  getStatus: () =>
    apiRequest<CausalStatus>("/api/causal/status"),
  // ponytail: backend returns flat COT signal, not {instruments:[]}
  getCotData: async (): Promise<CotData> => {
    const r = await apiRequest<CotData & AnyRec>("/api/causal/cot");
    return {
      updated_at: typeof r.updated_at === "string" ? r.updated_at : null,
      instruments: Array.isArray(r.instruments) ? r.instruments : [],
    };
  },
  getMsi: () =>
    apiRequest<MsiData>("/api/causal/msi"),
  // ponytail: backend returns {pairs:{key:{pair_name,diverged,zscore}}}; map to array at boundary
  getSmtPairs: async (): Promise<SmtPair[]> => {
    const r = await apiRequest<SmtPair[] | { pairs?: SmtPair[] | Record<string, AnyRec> }>("/api/causal/smt/pairs");
    if (Array.isArray(r)) return r;
    const p = r.pairs;
    if (Array.isArray(p)) return p;
    if (p && typeof p === "object") {
      return Object.entries(p).map(([k, v]) => ({
        pair: typeof v.pair_name === "string" ? v.pair_name : k,
        // ponytail: pair_summary() sends `zscore`, and it is null until a real
        // check has run (smt_divergence.py:295). optNum so an unmeasured pair
        // renders "—" instead of a "0.00" that reads as "no divergence".
        strength: optNum(v.strength ?? v.zscore),
        divergence: Boolean(v.divergence ?? v.diverged ?? false),
        description: typeof v.severity === "string" ? v.severity : "",
      }) as SmtPair);
    }
    return [];
  },
  // ponytail: backend thesis guard returns {stage,action,n_active_theses}; map to display shape
  getThesis: async (): Promise<ThesisData> => {
    const r = await apiRequest<ThesisData & AnyRec>("/api/causal/thesis");
    if (typeof r.current_thesis === "string") return r as ThesisData;
    return {
      current_thesis: typeof r.stage === "string" ? String(r.stage).replace(/_/g, " ") : "No active thesis",
      // ponytail: ThesisDriftResponse (causal_engine.py:130-134) sends neither
      // `confidence` nor `drift` — the endpoint would have to add them.
      confidence: optNum(r.confidence),
      drift: optNum(r.drift),
      factors: Array.isArray(r.factors) ? r.factors as string[] : [],
    };
  },
  // ponytail: backend returns {asset_biases:{SYM:val}}; map to rows
  getBiases: async (): Promise<BiasData[]> => {
    const r = await apiRequest<unknown>("/api/causal/biases");
    if (Array.isArray(r)) return r as BiasData[];
    const m = (r as AnyRec)?.asset_biases;
    if (m && typeof m === "object") {
      // ponytail: CausalBiasResponse.asset_biases is Dict[str, float]
      // (causal_engine.py:57). A non-numeric bias is NOT a neutral bias — it is
      // an unmeasured one, so the row is dropped rather than rendered as a
      // confident "neutral" with a zero-width bar.
      return Object.entries(m)
        .filter(([, v]) => typeof v === "number" && Number.isFinite(v))
        .map(([name, v]) => {
          const n = v as number;
          return {
            name,
            direction: n > 0.15 ? "bullish" : n < -0.15 ? "bearish" : "neutral",
            strength: Math.abs(n),
            source: "causal",
          } as BiasData;
        });
    }
    return [];
  },
  // ponytail: backend returns {classification,dxy_change_pct,...}; map
  getMacroWeather: async (): Promise<MacroWeather> => {
    const r = await apiRequest<MacroWeather & AnyRec>("/api/causal/weather");
    if (typeof r.regime === "string") return r as MacroWeather;
    return {
      regime: typeof r.classification === "string" ? String(r.classification).replace(/_/g, " ") : "Unknown",
      // ponytail: MacroWeatherResponse (causal_engine.py:62-66) has no
      // `risk_on` field at all. `undefined` (not `false`) so the panel renders
      // "not reported" instead of asserting a red Risk-Off it never received.
      risk_on: typeof r.risk_on === "boolean" ? r.risk_on : undefined,
      vix: typeof r.vix === "number" ? r.vix : null,
      // ponytail: `dxy_change_pct` IS sent (defaults 0.0 server-side). `?? null`
      // rather than `|| null` so a genuinely measured 0.00 still reads "0.00";
      // only an absent/non-numeric field becomes null → "—".
      dxy: optNum(r.dxy ?? r.dxy_change_pct) ?? null,
      yields: r.yields && typeof r.yields === "object" ? r.yields as Record<string, number> : {},
    };
  },
  // ponytail: backend returns phase object; map known phases to stage rows
  getPipeline: async (): Promise<CausalPipelineStage[]> => {
    const r = await apiRequest<CausalPipelineStage[] & AnyRec>("/api/causal/pipeline");
    if (Array.isArray(r)) return r;
    if (r && typeof r === "object") {
      return Object.keys(r)
        .filter((k) => k.startsWith("phase"))
        .map((k) => ({
          id: k,
          name: k.replace(/_/g, " "),
          status: "idle" as const,
          last_run: null,
          data_points: 0,
        }));
    }
    return [];
  },
  getDccStatus: () => apiRequest<DccStatus>("/api/causal/dcc/status"),
  getDccCorrelation: () => apiRequest<DccCorrelation>("/api/causal/dcc/correlation"),
  getDccPair: (assetI: string, assetJ: string) => {
    const q = new URLSearchParams({ asset_i: assetI, asset_j: assetJ });
    return apiRequest<DccPairCorrelation>(`/api/causal/dcc/pair?${q.toString()}`);
  },
  refreshDcc: (interval = "1h", lookback = 100) => {
    const q = new URLSearchParams({ interval, lookback: String(lookback) });
    return apiRequest<CmeRefreshResult>(`/api/causal/dcc/refresh?${q.toString()}`, { method: "POST" });
  },
  getCmePrices: () => apiRequest<CmePrices>("/api/causal/cme/prices"),
  getCmeReturns: (interval = "1h", lookback = 100) => {
    const q = new URLSearchParams({ interval, lookback: String(lookback) });
    return apiRequest<CmeReturns>(`/api/causal/cme/returns?${q.toString()}`);
  },
};

export const surfaceApi = {
  getEFeatureSurface: () =>
    apiRequest<EFeatureSurface>("/api/e-feature-surface"),
};

// ── Committee Types ────────────────────────────────────────────────

export interface AgentVote {
  agent: string;
  vote: "bull" | "bear" | "neutral";
  confidence: number;
  reasoning: string;
}

export interface CommitteeMember {
  name: string;
  display_name: string;
  role: string;
  veto: boolean;
  description: string;
  liveness?: string;
}

export interface CommitteeMembersResponse {
  members: CommitteeMember[];
  count: number;
  quorum_threshold: number;
  quorum_total: number;
  module?: string;
  timestamp?: string;
  liveness: string;
}

export interface CommitteeDecision {
  id: string;
  timestamp: string;
  symbol: string;
  decision: "BUY" | "SELL" | "HOLD" | "NO_TRADE";
  confidence: number;
  votes: AgentVote[];
  risk_veto: boolean;
  risk_reason?: string;
  // Backend-native fields (optional; preserved for vote-history fidelity).
  decision_id?: string;
  symbols?: string[];
  direction?: string;
  agent_opinions?: unknown[];
  risk_metrics?: Record<string, unknown>;
  reasoning?: string;
  debate_rounds?: number;
  final_outcome?: string;
}

// Alias kept for callers that name the vote-history row differently.
export type CommitteeVoteHistoryItem = CommitteeDecision;

export interface CommitteeStats {
  /** Absent means the backend did not report the measure — never a measured 0. */
  total_decisions?: number;
  buy_count?: number;
  sell_count?: number;
  hold_count?: number;
  no_trade_count?: number;
  avg_confidence?: number;
  risk_veto_count?: number;
  direction_counts?: Record<string, number>;
  unique_symbols?: number;
}

export interface DebateResult {
  decision: string;
  confidence: number;
  votes: AgentVote[];
  risk_veto: boolean;
  reasoning: string;
}

// /api/council/query returns {items, count}; /api/debate/list returns
// {debates, module, timestamp}; /api/debate/new returns either
// {status:"completed", result:{investment_verdict, risk_level, ...}} or
// {status:"created", topic, participants, hint}. These are separate shapes —
// collapsing the verdict into a BUY/SELL decision and approved size into a
// confidence would invent a probability the backend never measured.
export interface CouncilQueryFilters {
  symbol?: string;
  direction?: string;
  minConfidence?: number;
  limit?: number;
}

export interface DebateMode {
  id: string;
  name: string;
  type: string;
  status: string;
  description: string;
  phases?: string[];
}

export interface DebateGraphResult {
  symbol: string;
  investment_verdict: string;
  risk_level: string;
  approved_size_pct: number;
  bull_score: number;
  bear_score: number;
  key_factors: string[];
  conditions: string[];
}

export interface DebateRunResponse {
  id?: string;
  type?: string;
  status: string;
  symbol?: string;
  result?: DebateGraphResult;
  topic?: string;
  participants?: string[];
  hint?: string;
  timestamp?: string;
}

export interface StrategyRegistryEntry {
  id: string;
  name: string;
  description: string;
  category: string;
  asset_classes: string[];
  timeframes: string[];
  enabled: boolean;
}

export interface EvaluatorEvolutionStatus {
  total_strategies: number;
  active_strategies: number;
  disabled_strategies: number;
  last_evaluation: string | null;
  last_evolution: string | null;
}

export interface PipelineStatus {
  running: boolean;
  last_cycle: string | null;
  cycle_count: number;
  success_rate: number;
  stages: Array<{
    id: string;
    name: string;
    status: "active" | "idle" | "error" | "disabled";
    last_run: string | null;
  }>;
}

export interface CausalStatus {
  running: boolean;
  last_update: string | null;
  components: Record<string, boolean>;
}

export interface CotData {
  updated_at: string | null;
  instruments: Array<{
    name: string;
    net_long: number;
    net_short: number;
    change_week: number;
    sentiment: "bullish" | "bearish" | "neutral";
  }>;
}

export interface MsiData {
  value: number;
  label: string;
  components: Record<string, number>;
}

export interface SmtPair {
  pair: string;
  divergence: boolean;
  // ponytail: pair_summary() (smt_divergence.py:289-299) sends `zscore`, which
  // is null until a check has actually run. No measured z-score → `undefined`
  // so the row renders "—" instead of a confident "0.00".
  strength?: number;
  description: string;
}

export interface ThesisData {
  current_thesis: string;
  // ponytail: ThesisDriftResponse (causal_engine.py:130-134) is
  // {stage, action, n_active_theses, theses} — it has no `confidence` and no
  // `drift` scalar. Both render "—" until the endpoint sends them.
  confidence?: number;
  drift?: number;
  factors: string[];
}

export interface BiasData {
  name: string;
  direction: "bullish" | "bearish" | "neutral";
  strength: number;
  source: string;
}

export interface MacroWeather {
  // ponytail: derived from the backend's `classification` string.
  regime: string;
  // ponytail: MacroWeatherResponse (causal_engine.py:62-66) is
  // {classification, dxy_change_pct, bond_change_pct}. `risk_on` is NEVER sent,
  // so it is `boolean | undefined` — an unmeasured risk call must render
  // "not reported", never a default "false" that reads as Risk-Off.
  risk_on?: boolean;
  vix: number | null;
  dxy: number | null;
  yields: Record<string, number>;
}

export interface EFeatureCandidate {
  repo: string;
  priority: string;
  surface: string;
  key_files: string[];
  live_trade: boolean;
}

export interface EFeatureSurface {
  surface: EFeatureCandidate[];
  count: number;
  live_trading: boolean;
  note: string;
}

export interface DccStatus {
  fitted: boolean;
  mean_corr: number | null;
  mean_vol_pct: number | null;
  n_assets: number;
  asset_names: string[];
  correlation_matrix: number[][];
  volatilities: number[];
  update_count: number;
  last_update: string | null;
  dcc_a: number;
  dcc_b: number;
}

export interface DccCorrelation {
  correlation_matrix: number[][];
  asset_names: string[];
  fitted: boolean;
}

export interface DccPairCorrelation {
  pair: string;
  correlation: number;
}

export interface CmePrices {
  prices: Record<string, number>;
  n_symbols: number;
  watchlist: string[];
}

export interface CmeReturns {
  n_assets: number;
  n_observations: number;
  symbols: string[];
  interval: string;
}

export interface CmeRefreshResult {
  status: "fitted" | "failed";
  n_assets: number;
  n_observations: number;
  interval: string;
}

export interface CausalPipelineStage {
  id: string;
  name: string;
  status: "active" | "idle" | "error";
  last_run: string | null;
  data_points: number;
}

// ── Evolution Types ──────────────────────────────────────────────────

export interface EvolutionApiResponse<T> {
  success: boolean;
  data: T;
}

export interface EvolutionStats {
  total_trades: number;
  active_strategies: number;
  disabled_count: number;
  last_run: string | null;
  total_pnl: number;
}

export interface StrategySnapshot {
  id: number;
  run_id: number;
  strategy_name: string;
  timeframe: string | null;
  sharpe: number | null;
  sortino: number | null;
  win_rate: number | null;
  profit_factor: number | null;
  max_drawdown: number | null;
  avg_return: number | null;
  trade_count: number;
  action: string | null;
  action_reason: string | null;
  run_timestamp: string | null;
  run_trigger: string | null;
}

export interface ClosedTrade {
  id: number;
  timestamp: string;
  symbol: string;
  strategy: string;
  timeframe: string | null;
  direction: string;
  entry_price: number | null;
  exit_price: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  hold_hours: number | null;
}


/** Root system health, kept separate from `monitorApi` to avoid the
 *  `getHealth` (process liveness) vs `getSystemHealth` (kill switch + trading
 *  permission) collision. Added 2026-09-28. */
export const healthApi = {
  /**
   * `/health` answers 503 while the system is degraded, and that body is a
   * measurement: status, startup_complete, kill_switch_active, trading gate.
   * Throwing it away turned a reported degradation into "unreachable", which
   * is a different and more alarming fact. Unwrap a readable 503 body; any
   * other failure still rejects.
   */
  getSystemHealth: async (): Promise<SystemHealthResponse> => {
    try {
      return await apiRequest<SystemHealthResponse>("/health");
    } catch (error) {
      if (error instanceof ApiError && error.status === 503 && error.body && typeof error.body === "object") {
        return error.body as SystemHealthResponse;
      }
      throw error;
    }
  },
};

export interface SystemProbeComponent {
  name: string;
  status: string;
  latency_ms: number;
  message: string;
  remediation: string;
  fix_id: string | null;
}

export interface SystemProbeHealth {
  status: string;
  version: string;
  uptime_seconds: number;
  timestamp: string;
  components: SystemProbeComponent[];
}

export interface SystemProbeReady {
  ready: boolean;
  status: string;
  timestamp: string;
  checks: Record<string, string>;
}

export interface SystemProbeLive {
  alive: boolean;
  uptime_seconds: number;
  timestamp: string;
}

export const systemApi = {
  /** GET /api/system/doctor — actionable diagnosis, read-only, never mutates. */
  getDoctor: () => apiRequest<DoctorReport>("/api/system/doctor"),
  /** POST /api/system/doctor/fix — apply ONE registered repair, explicit only. */
  postDoctorFix: (fix_id: string) =>
    apiRequest<DoctorFixResult>("/api/system/doctor/fix", {
      method: "POST",
      body: { fix_id },
    }),
  /** GET /api/system/health — per-component probe with remediation. */
  getHealth: () => apiRequest<SystemProbeHealth>("/api/system/health"),
  /** GET /api/system/ready — Kubernetes-style readiness contract. */
  getReady: () => apiRequest<SystemProbeReady>("/api/system/ready"),
  /** GET /api/system/live — process liveness and uptime. */
  getLive: () => apiRequest<SystemProbeLive>("/api/system/live"),
  /** GET /api/system/metrics — Prometheus text exposition, not JSON. */
  getMetrics: () => apiRequestText("/api/system/metrics"),
};

export interface DoctorReport {
  ok: boolean;
  finding_count: number;
  auto_fixable_count: number;
  findings: DoctorFinding[];
  available_fixes: string[];
  market_calendar: unknown;
  timestamp: string;
}

export interface DoctorFinding {
  source: string;
  component: string;
  severity: "healthy" | "degraded" | "unhealthy";
  detail: string;
  remediation: string;
  fix_id: string | null;
  auto_fixable: boolean;
}

export interface DoctorFixResult {
  applied: boolean;
  fix_id: string;
  summary: string;
  error: string | null;
  timestamp: string;
}

/** `POST /api/assistant/chat` and `/api/assistant/chat_llm`.
 *
 *  Field names are the literal keys the backend builds in
 *  quant_nanggroe/api/routes/assistant.py — not inferred from a sample.
 *
 *  `/chat` is a REGEX INTENT ROUTER (`_INTENT_PATTERNS`, assistant.py:202).
 *  It pattern-matches the text and calls a handler. It is not a model, it
 *  holds no context, and it cannot reason. `intent` is the handler name that
 *  fired, which is a real measurement of which regex matched.
 *
 *  `/chat_llm` is the only endpoint that reaches a real model
 *  (NIMProvider -> NVIDIA NIM, then Ollama). It is REAL-ONLY: with no model
 *  backend configured the provider raises and the route answers 501
 *  (assistant.py:299-304). There is no streaming on either path — NIM is
 *  called without `stream`, Ollama with `"stream": False`
 *  (nim_provider.py:552), and the NIM branch reads the complete
 *  `choices[0].message.content`. Nothing arrives token by token.
 *
 *  `retries: 0` on both. A 501 means "no model backend is configured", which
 *  is a property of the deployment and cannot become true on retry; the
 *  default 3-attempt backoff would spend ~3.5s re-deriving the same answer.
 *  Transient 5xx is handled by the page's explicit manual retry instead of a
 *  hidden one. */

export interface AssistantAction {
  type: string;
  format?: string;
}

export interface AssistantChatReply {
  reply: string;
  data?: unknown;
  actions?: AssistantAction[];
  /** Handler that fired, or the literal "llm" for the model path. */
  intent: string;
}

export interface AssistantLlmReply {
  reply: string;
  intent: string;
  /** "nim" | "ollama" — which backend actually served it (NIMResponse.source). */
  source?: string;
  // NIMResponse.model, .usage, .latency_ms, .cost_usd and .is_mock are all
  // populated by the provider and then DISCARDED by assistant.py:294-298, which
  // forwards only reply/intent/source. They are absent because the backend does
  // not send them — NOT because they are zero and NOT because they are unknown.
}

export interface AssistantHistoryTurn {
  role: string;
  content: string;
}

export const assistantApi = {
  /** Rule-based intent router. Stateless: the body carries no history. */
  chat: (message: string) =>
    apiRequest<AssistantChatReply>("/api/assistant/chat", {
      method: "POST",
      body: { message },
      retries: 0,
      deduplicate: false,
    }),
  /** Real model path. Throws ApiError(501) when no backend is configured.
 *  `history` is the client's own transcript — the backend holds no session and
 *  reads only the last 8 turns (assistant.py:283). */
  chatLlm: (message: string, history: AssistantHistoryTurn[]) =>
    apiRequest<AssistantLlmReply>("/api/assistant/chat_llm", {
      method: "POST",
      body: { message, history },
      retries: 0,
      deduplicate: false,
    }),
};

/**
 * Frame shapes from `/api/assistant/chat_stream`. Each SSE record is one
 * `data:` line holding one of these, terminated by a blank line. `delta.text`
 * is a FRAGMENT in arrival order, not a cumulative message — concatenating the
 * deltas reconstructs the reply, and any single frame alone is meaningless.
 *
 * `status`  — no backend could even be constructed. No delta was sent.
 * `delta`   — one provider fragment.
 * `done`    — terminal, success.
 * `error`   — terminal, failure. The body is NEVER silent: the stream always
 *             ends in exactly one of `done` / `error`.
 */
export type AssistantStreamFrame =
  | { type: "delta"; text: string }
  | { type: "done" }
  | { type: "error"; error: string }
  | { type: "status"; detail: string };

export type AssistantStreamListener = (frame: AssistantStreamFrame) => void;

/**
 * Real token stream from the model backend.
 *
 * fetch + ReadableStream, NOT EventSource: the endpoint takes a POST body
 * (`{message, history}`), and EventSource is GET-only — it cannot send one.
 * The server sends no CORS `Access-Control-Allow-Origin` on the stream (the
 * app's CORSMiddleware supplies it), so the POST is same-origin via the
 * dashboard's existing API proxy and no `withCredentials` is needed.
 *
 * Uses the raw `fetch` rather than `apiRequest` because `apiRequest` buffers
 * `response.json()` — by construction it cannot surface a body in pieces.
 *
 * THROWS when the request itself fails (no route, proxy down, non-2xx). It
 * does NOT throw for an in-stream failure: that arrives as an `error` frame,
 * so the caller can render the delta already delivered alongside the reason
 * it stopped. Either way the caller must end up showing a terminal frame —
 * silence is never a valid outcome.
 */
export async function streamAssistantChat(
  message: string,
  history: AssistantHistoryTurn[],
  onFrame: AssistantStreamListener,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch(`${resolveApiBase()}/api/assistant/chat_stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
    signal,
  });

  if (!resp.ok) {
    throw new ApiError(
      `Stream request failed (${resp.status}).`,
      resp.status,
      await resp.json().catch(() => null),
    );
  }

  const reader = resp.body?.getReader();
  if (!reader) {
    throw new Error("stream response carried no readable body");
  }

  // SSE records are separated by a blank line. Bytes are split on record
  // boundaries, NOT on newlines alone: a fragment may itself contain "\n",
  // so splitting per-line would corrupt any delta holding a newline.
  const decoder = new TextDecoder();
  let buffer = "";
  let sawTerminal = false;

  const handle = (record: string) => {
    if (!record) return;
    // A real delta may legitimately be whitespace (" " between words), which
    // is why this tests the PREFIX, not the trimmed value.
    if (!record.startsWith("data: ")) return;
    let frame: AssistantStreamFrame;
    try {
      frame = JSON.parse(record.slice("data: ".length)) as AssistantStreamFrame;
    } catch {
      return; // A partial/unparseable frame is dropped, not invented.
    }
    if (frame.type === "done" || frame.type === "error") {
      sawTerminal = true;
    }
    onFrame(frame);
  };

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sep = buffer.indexOf("\n\n");
    while (sep !== -1) {
      handle(buffer.slice(0, sep));
      buffer = buffer.slice(sep + 2);
      sep = buffer.indexOf("\n\n");
    }
  }
  handle(buffer); // trailing record with no terminator

  if (!sawTerminal) {
    // The connection closed with no `done` and no `error`. The contract says
    // that cannot happen; if it does, the caller is told the stream was
    // incomplete rather than left believing a truncated reply was complete.
    throw new Error("stream ended without a terminal frame");
  }
}

// ── Order Flow (Level 2 depth + tick tape) ──────────────────────────
// Sources, both real:
//   GET /api/market/orderbook/{symbol}  → orderbook.py::get_orderbook
//   GET /api/market/ticks/{symbol}      → market.py::get_ticks
// The order-book route already resolves Binance REST → CCXT → an MT5
// market-book fallback for FX/metals and raises 503 only when every source
// failed. That 503 is a genuine "not measured", so the page must render it as
// unavailable rather than substituting a zeroed book.

/** Mirrors TickStore.replay output as serialised by market.py:364-365. */
export interface TickPoint {
  symbol: string;
  bid: number;
  ask: number;
  mid: number;
  /** Unix seconds — the tape's own clock, not the browser's. */
  ts: number;
}

export const orderFlowApi = {
  /**
   * Level 2 depth for `symbol`. Throws ApiError(503) when the backend
   * exhausted every upstream source — callers must surface that as
   * unavailable, never as an empty (but "healthy") book.
   */
  getOrderBook: (symbol: string, limit = 25) =>
    apiRequest<OrderBookResponse>(
      `/api/market/orderbook/${apiSymbol(symbol)}?limit=${limit}`,
    ),
  /**
   * Tick tape replay over a closed window. Both bounds are required by the
   * route (`Query(...)`, market.py:352-353). Fail-closed by design: the route
   * returns `[]` when the tape has no coverage, which means "recorded
   * nothing", NOT "no trades happened".
   */
  getTicks: (symbol: string, startTs: number, endTs: number, limit = 10000) =>
    apiRequest<TickPoint[]>(
      `/api/market/ticks/${apiSymbol(symbol)}` +
        `?start_ts=${startTs}&end_ts=${endTs}&limit=${limit}`,
    ),
};
