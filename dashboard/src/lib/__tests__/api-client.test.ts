import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { apiRequest, apiRequestText, ApiError, agentsApi, tradingApi, marketApi, portfolioApi, resolveApiBase } from "../api-client";

// ── Helpers ─────────────────────────────────────────────────────────
// NOTE: api-client calls RELATIVE proxy URLs (/api/...); proxy.ts injects
// the ApiKey server-side. Tests must assert relative paths, not API_BASE.

function mockFetch(status: number, body: unknown, ok?: boolean) {
  return vi.mocked(fetch).mockResolvedValueOnce({
    ok: ok ?? (status >= 200 && status < 300),
    status,
    json: () => Promise.resolve(body),
    statusText: status === 200 ? "OK" : "Error",
  } as Response);
}

// ── Setup ────────────────────────────────────────────────────────────

// ── Minimal browser globals (config uses environment: "node") ───────
// api-client only touches window.location.origin and localStorage when
// resolving the base URL; emulate exactly that instead of pulling in jsdom.
const store = new Map<string, string>();
const memoryStorage: Storage = {
  getItem: (k) => (store.has(k) ? store.get(k)! : null),
  setItem: (k, v) => { store.set(k, String(v)); },
  removeItem: (k) => { store.delete(k); },
  clear: () => { store.clear(); },
  key: (i) => Array.from(store.keys())[i] ?? null,
  get length() { return store.size; },
};

// Node test environment: expose only the two browser globals api-client reads.
interface BrowserGlobals {
  window?: unknown;
  localStorage?: Storage;
}
const browserGlobals = globalThis as unknown as BrowserGlobals;

beforeEach(() => {
  store.clear();
  browserGlobals.window = { location: { origin: "http://localhost:3000" } };
  browserGlobals.localStorage = memoryStorage;
  vi.useFakeTimers();
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.spyOn(globalThis, "fetch").mockImplementation(
    () => Promise.resolve(new Response()),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  delete browserGlobals.window;
  delete browserGlobals.localStorage;
});

// ═════════════════════════════════════════════════════════════════════
//  ApiError
// ═════════════════════════════════════════════════════════════════════

describe("ApiError", () => {
  it("creates error with status, body, retryable flag", () => {
    const err = new ApiError("Not found", 404, { detail: "missing" }, false);
    expect(err.message).toBe("Not found");
    expect(err.status).toBe(404);
    expect(err.body).toEqual({ detail: "missing" });
    expect(err.retryable).toBe(false);
    expect(err.name).toBe("ApiError");
  });

  it("defaults retryable to false", () => {
    const err = new ApiError("err", 500, null);
    expect(err.retryable).toBe(false);
  });
});

// ═════════════════════════════════════════════════════════════════════
//  apiRequest — Basic
// ═════════════════════════════════════════════════════════════════════

describe("apiRequest", () => {
  it("makes GET request and returns parsed JSON", async () => {
    const data = { symbol: "BTC", price: 65000 };
    mockFetch(200, data);

    const result = await apiRequest("/api/market/price/BTC");
    expect(result).toEqual(data);
    expect(fetch).toHaveBeenCalledWith(
      `/api/market/price/BTC`,
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("makes POST request with body", async () => {
    const body = { symbol: "BTC", side: "buy" as const, type: "market" as const, quantity: 1 };
    const response = { orderId: "123", status: "filled" as const, message: "ok" };
    mockFetch(200, response);

    const result = await apiRequest("/api/trading/order", { method: "POST", body });
    expect(result).toEqual(response);
    expect(fetch).toHaveBeenCalledWith(
      `/api/trading/order`,
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(body),
      }),
    );
  });

  it("handles 204 No Content", async () => {
    mockFetch(204, null, true);
    const result = await apiRequest("/api/trading/order/123", { method: "DELETE" });
    expect(result).toBeUndefined();
  });
});

// ═════════════════════════════════════════════════════════════════════
//  apiRequest — Retry Logic
// ═════════════════════════════════════════════════════════════════════

describe("apiRequest — retry", () => {
  it("retries on 5xx errors up to maxRetries", async () => {
    const data = { success: true };
    vi.mocked(fetch)
      .mockRejectedValueOnce(new TypeError("Network error"))
      .mockResolvedValueOnce({
        ok: false,
        status: 502,
        json: () => Promise.resolve(null),
        statusText: "Bad Gateway",
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve(data),
        statusText: "OK",
      } as Response);

    const promise = apiRequest("/api/test", { retries: 3 });
    // Attach outcome handler BEFORE advancing timers so rejections are
    // never observed as unhandled (fake-timer attribution lag).
    const assertion = expect(promise).resolves.toEqual(data);
    await vi.advanceTimersByTimeAsync(500);
    await vi.advanceTimersByTimeAsync(1000);
    await assertion;

    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("does NOT retry on 4xx client errors", async () => {
    mockFetch(400, { message: "Bad request" });

    await expect(apiRequest("/api/test", { retries: 3 })).rejects.toThrow(ApiError);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("does NOT retry on 503 deterministic refusal", async () => {
    mockFetch(503, { detail: "Candles unavailable for EURUSD: raw MT5 fallback disabled" });

    await expect(apiRequest("/api/test", { retries: 3 })).rejects.toThrow(
      "raw MT5 fallback disabled",
    );
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("does NOT retry on 429 rate limit", async () => {
    mockFetch(429, { message: "Rate limited" });

    await expect(apiRequest("/api/test", { retries: 3 })).rejects.toThrow("Rate limited");
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("throws non-retryable ApiError for 404", async () => {
    mockFetch(404, { detail: "Not found" });

    await expect(apiRequest("/api/test")).rejects.toMatchObject({
      status: 404,
      retryable: false,
    });
  });

  it("gives up after exhausting retries on persistent network errors", async () => {
    vi.mocked(fetch).mockRejectedValue(new TypeError("Network error"));

    const promise = apiRequest("/api/test", { retries: 2 });
    const assertion = expect(promise).rejects.toThrow("Network error");
    await vi.advanceTimersByTimeAsync(500);
    await vi.advanceTimersByTimeAsync(1000);
    await assertion;
    expect(fetch).toHaveBeenCalledTimes(3); // initial + 2 retries
  });
});

// ═════════════════════════════════════════════════════════════════════
//  apiRequest — Deduplication
// ═════════════════════════════════════════════════════════════════════

describe("apiRequest — dedup", () => {
  it("deduplicates concurrent GET requests to same endpoint", async () => {
    const data = { price: 100 };
    mockFetch(200, data);

    const [r1, r2] = await Promise.all([
      apiRequest("/api/market/price/BTC"),
      apiRequest("/api/market/price/BTC"),
    ]);

    expect(r1).toEqual(data);
    expect(r2).toEqual(data);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("does NOT deduplicate POST requests", async () => {
    mockFetch(200, { id: "1" });
    mockFetch(200, { id: "2" });

    const [r1, r2] = await Promise.all([
      apiRequest("/api/test", { method: "POST", body: { x: 1 } }),
      apiRequest("/api/test", { method: "POST", body: { x: 2 } }),
    ]);

    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("can opt out of dedup via deduplicate: false", async () => {
    mockFetch(200, { a: 1 });
    mockFetch(200, { a: 2 });

    const [r1, r2] = await Promise.all([
      apiRequest("/api/market/price/BTC", { deduplicate: false }),
      apiRequest("/api/market/price/BTC", { deduplicate: false }),
    ]);

    expect(fetch).toHaveBeenCalledTimes(2);
  });
});

// ═════════════════════════════════════════════════════════════════════
//  apiRequest — Non-retryable error propagation
// ═════════════════════════════════════════════════════════════════════

describe("apiRequest — error messages", () => {
  it("formats validation error with detail array", async () => {
    const errorBody = { detail: [{ msg: "symbol is required" }, { msg: "side must be buy or sell" }] };
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 422,
      json: () => Promise.resolve(errorBody),
      statusText: "Unprocessable",
    } as Response);

    await expect(apiRequest("/api/test", { retries: 0 })).rejects.toThrow(
      "Validation error: symbol is required, side must be buy or sell",
    );
  });
});

// ═════════════════════════════════════════════════════════════════════
//  apiRequestText — Prometheus exposition
// ═════════════════════════════════════════════════════════════════════

describe("apiRequestText", () => {
  it("returns the raw body instead of parsing it as JSON", async () => {
    const exposition = "# HELP qna_up Process up\n# TYPE qna_up gauge\nqna_up 1\n";
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      statusText: "OK",
      text: () => Promise.resolve(exposition),
      json: () => Promise.reject(new SyntaxError("not JSON")),
    } as Response);

    await expect(apiRequestText("/api/system/metrics")).resolves.toBe(exposition);
  });

  it("surfaces a non-JSON failure as ApiError instead of returning an empty body", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 502,
      statusText: "Bad Gateway",
      text: () => Promise.resolve("<html>proxy down</html>"),
    } as Response);

    await expect(apiRequestText("/api/system/metrics")).rejects.toMatchObject({
      name: "ApiError",
      status: 502,
      body: "<html>proxy down</html>",
    });
  });
});

// ═════════════════════════════════════════════════════════════════════
//  API Endpoint Objects
// ═════════════════════════════════════════════════════════════════════

describe("API endpoint objects", () => {
  it("agentsApi.getStatus calls correct endpoint", async () => {
    const data = { agents: [], kill_switch_active: false };
    mockFetch(200, data);

    const result = await agentsApi.getStatus();
    expect(result).toEqual(data);
    expect(fetch).toHaveBeenCalledWith(
      `/api/agents/status`,
      expect.any(Object),
    );
  });

  it("tradingApi.placeOrder sends POST with body", async () => {
    const req = { symbol: "BTC", side: "buy" as const, type: "market" as const, quantity: 0.5 };
    const resp = { orderId: "o1", status: "filled" as const, message: "done" };
    mockFetch(200, resp);

    const result = await tradingApi.placeOrder(req);
    expect(result).toEqual(resp);
  });

  it("marketApi.getSentiment returns sentiment data", async () => {
    const sentiment = { overall: 65, fear_greed: 55, sectors: [] };
    mockFetch(200, sentiment);

    const result = await marketApi.getSentiment();
    expect(result.overall).toBe(65);
  });

  it("agentsApi.activateKillSwitch sends reason", async () => {
    mockFetch(200, { is_active: true, activation_reason: "manual override", message: "" });

    const result = await agentsApi.activateKillSwitch("manual override");
    expect(result.is_active).toBe(true);
    expect(fetch).toHaveBeenCalledWith(
      `/api/agents/kill-switch/activate`,
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ reason: "manual override" }),
      }),
    );
  });
});

// ═════════════════════════════════════════════════════════════════════
//  Portfolio totals: unmeasured is not zero
// ═════════════════════════════════════════════════════════════════════

describe("portfolioApi.getSummary", () => {
  it("leaves absent totals undefined so the UI renders an em dash", async () => {
    mockFetch(200, {
      positions: [],
      allocation: [],
      // A failed exchange read can return these as null/absent. Mapping them
      // through `num` would fabricate $0.00 on the capital screens.
      total_value: null,
      unrealized_pnl: null,
    });

    const summary = await portfolioApi.getSummary();

    expect(summary.totalValue).toBeUndefined();
    expect(summary.totalPnl).toBeUndefined();
    expect(summary.dayPnl).toBeUndefined();
  });

  it("keeps a measured zero as zero", async () => {
    mockFetch(200, {
      positions: [],
      allocation: [],
      total_value: 0,
      unrealized_pnl: 0,
      realized_pnl: 0,
    });

    const summary = await portfolioApi.getSummary();

    expect(summary.totalValue).toBe(0);
    expect(summary.totalPnl).toBe(0);
    expect(summary.dayPnl).toBe(0);
  });
});

// ═════════════════════════════════════════════════════════════════════
//  P0: API base isolation — LLM URL must never route credentials
// ═════════════════════════════════════════════════════════════════════

describe("resolveApiBase hardening", () => {
  it("ignores the legacy qna-llm-base-url key entirely", () => {
    localStorage.setItem("qna-llm-base-url", "https://evil.example");
    expect(resolveApiBase()).toBe("");
  });

  it("honors a loopback qna-api-base-url override", () => {
    localStorage.setItem("qna-api-base-url", "http://127.0.0.1:8000/");
    expect(resolveApiBase()).toBe("http://127.0.0.1:8000");
  });

  it("rejects a non-loopback qna-api-base-url override", () => {
    localStorage.setItem("qna-api-base-url", "https://evil.example");
    expect(resolveApiBase()).toBe("");
  });

  it("never sends a request or credential to an attacker-controlled host", async () => {
    localStorage.setItem("qna-llm-base-url", "https://evil.example");
    localStorage.setItem("qna-api-base-url", "https://evil.example");
    localStorage.setItem("qna-api-key", "super-secret");
    mockFetch(200, { ok: true });

    await apiRequest("/health");

    const call = vi.mocked(fetch).mock.calls.at(-1);
    expect(call).toBeDefined();
    const [target] = call!;
    // Base stays relative: the browser key can only reach the same-origin proxy,
    // never the operator-entered host.
    expect(String(target)).not.toContain("evil.example");
    expect(String(target).startsWith("/")).toBe(true);
  });
});
