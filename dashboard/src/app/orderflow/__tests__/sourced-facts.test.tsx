// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
//
// No jest-dom setup file exists (vitest.config.ts has setupFiles: []), so these
// assert on textContent the way src/app/tools/__tests__/page.test.tsx does,
// and drive the UI with fireEvent rather than user-event (not a dependency).
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

const getOrderBook = vi.hoisted(() => vi.fn());
const getTicks = vi.hoisted(() => vi.fn());
const getSchedulerStatus = vi.hoisted(() => vi.fn());
const getSystemHealth = vi.hoisted(() => vi.fn());
const getAgentsStatus = vi.hoisted(() => vi.fn());
const getStrategies = vi.hoisted(() => vi.fn());
const listBrokers = vi.hoisted(() => vi.fn());
const riskConfig = vi.hoisted(() => vi.fn());
const request = vi.hoisted(() => vi.fn());
const getEFeatureSurface = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  orderFlowApi: {
    getOrderBook: (...a: unknown[]) => getOrderBook(...a),
    getTicks: (...a: unknown[]) => getTicks(...a),
  },
  schedulerApi: { getStatus: () => getSchedulerStatus() },
  healthApi: { getSystemHealth: () => getSystemHealth() },
  agentsApi: { getStatus: () => getAgentsStatus() },
  backtestApi: { getStrategies: () => getStrategies() },
  brokersApi: { list: () => listBrokers(), riskConfig: () => riskConfig() },
  surfaceApi: { getEFeatureSurface: () => getEFeatureSurface() },
  apiRequest: (...a: unknown[]) => request(...a),
}));

import ArchitecturePage from "../../architecture/page";
import OrderFlowPage from "../../orderflow/page";

/**
 * The regression these two pages exist to prevent: a backend that does not
 * answer must produce "unmeasured", never a plausible number.
 *
 * Both pages used to carry hardcoded literals instead of readings —
 * architecture asserted "38 route modules", "34 pages", a 15-stage pipeline
 * and an "Evidence 2026-09-09" narrative; orderflow shipped a ten-row table
 * of invented mid prices (EURUSD 1.0875, XAUUSD 2420, …) with per-symbol
 * tick sizes, and rendered them whether or not any request succeeded. Each
 * test below pins that a dead backend cannot produce a number now.
 */

// Verbatim from orderbook.py:138-150 (OrderBookResponse).
const REAL_BOOK = {
  symbol: "EURUSD",
  exchange: "binance",
  bids: [
    { price: 1.08751, quantity: 4.0, total: 4.35 },
    { price: 1.08749, quantity: 2.0, total: 2.17 },
  ],
  asks: [{ price: 1.08755, quantity: 3.0, total: 3.26 }],
  bid_depth: 6.0,
  ask_depth: 3.0,
  spread: 0.00004,
  spread_pct: 0.0037,
  mid_price: 1.08753,
  timestamp: "2026-09-30T12:00:00+00:00",
  source: "binance_rest",
};

/**
 * StatusCard renders <p>{title}</p> inside a flex header, whose parent holds
 * the title, the value and the subtitle. Two levels up is the whole card.
 */
function cardText(title: string): string {
  const el = screen.getByText(title).parentElement?.parentElement;
  return el?.textContent ?? "";
}

function selectSymbol(symbol: string) {
  fireEvent.change(screen.getByLabelText("Symbol"), {
    target: { value: symbol },
  });
  fireEvent.click(screen.getByRole("button", { name: "Load" }));
}

describe("orderflow: a failed or absent response never yields a number", () => {
  beforeEach(() => {
    getOrderBook.mockReset();
    getTicks.mockReset();
    getSchedulerStatus.mockReset();
    // Healthy-looking tape, so each depth failure is visible on its own.
    getTicks.mockResolvedValue([]);
    getSchedulerStatus.mockResolvedValue({
      running: false,
      symbols: ["EURUSD"],
    });
  });

  it("reports the reason and shows no mid, spread, depth or imbalance when depth is unavailable", async () => {
    // orderbook.py:105-109 raises 503 once Binance REST, CCXT and the MT5
    // book fallback have all failed.
    getOrderBook.mockRejectedValue(
      new Error("API Error: 503 Order book unavailable for EURUSD"),
    );

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    expect(await screen.findByText(/No depth feed for EURUSD/)).toBeTruthy();

    // Every measured figure must read as unmeasured...
    for (const title of ["Mid", "Spread", "Bid depth", "Ask depth", "Imbalance"]) {
      expect(cardText(title)).toContain("—");
    }

    // ...and specifically not as the invented mid the old page hardcoded,
    // nor as any of the zeros a naive fallback would have produced.
    const { textContent } = document.body;
    expect(textContent).not.toContain("1.0875");
    expect(textContent).not.toContain("0.00000");
    expect(textContent).not.toContain("50.0%");
    expect(textContent).not.toContain("0.00");

    // The ladder must not appear at all under a 503: an empty side reading
    // "No bid levels" would look like a measured zero on each side.
    expect(screen.queryByText("No bid levels")).toBeNull();
    expect(screen.queryByText("No ask levels")).toBeNull();
  });

  it("distinguishes an empty book from a measured zero", async () => {
    // A 200 whose bids and asks are both empty. orderbook.py:132-135 derives
    // mid_price = 0.0 from a missing side — not a price anyone measured.
    getOrderBook.mockResolvedValue({
      ...REAL_BOOK,
      bids: [],
      asks: [],
      bid_depth: 0.0,
      ask_depth: 0.0,
      spread: 0.0,
      spread_pct: 0.0,
      mid_price: 0.0,
    });

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    expect(await screen.findByText(/no bid or ask levels/)).toBeTruthy();
    expect(cardText("Mid")).toContain("—");
    expect(document.body.textContent).not.toContain("0.00000");
    // Empty is explicitly not a flat market.
    expect(screen.getByText("No bid levels")).toBeTruthy();
    expect(screen.getByText("No ask levels")).toBeTruthy();
  });

  it("renders a genuinely measured zero depth as 0, not as a dash", async () => {
    // Depth is a real sum over real levels (orderbook.py:116-130); a book can
    // legitimately carry no size, and that reading must survive as 0.
    getOrderBook.mockResolvedValue({ ...REAL_BOOK, bid_depth: 0.0 });

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    await waitFor(() => expect(getOrderBook).toHaveBeenCalled());
    await waitFor(() => expect(cardText("Bid depth")).toContain("Bid depth0"));
    expect(cardText("Bid depth")).not.toContain("Bid depth—");
  });

  it("renders real levels and real depth when the backend answers", async () => {
    getOrderBook.mockResolvedValue(REAL_BOOK);

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    // 6.0 / (6.0 + 3.0) — derived only from values the backend sent.
    expect(await screen.findByText("66.7%")).toBeTruthy();
    expect(document.body.textContent).toContain("1.08751");
    // The source label is the backend's own `source` field.
    expect(screen.getByText(/binance_rest/)).toBeTruthy();
  });

  it("says the tape is missing coverage rather than showing an empty market", async () => {
    // market.py:366-368 returns [] when the tape has no rows. That means
    // "recorded nothing", not "no trades happened".
    getOrderBook.mockResolvedValue(REAL_BOOK);
    getTicks.mockResolvedValue([]);

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    expect(
      await screen.findByText(/recorded no ticks in this window/),
    ).toBeTruthy();
  });

  it("reports a failed tape as unmeasured instead of an empty tape", async () => {
    getOrderBook.mockResolvedValue(REAL_BOOK);
    getTicks.mockRejectedValue(new Error("API Error: 503"));

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    expect(await screen.findByText(/Tape request failed/)).toBeTruthy();
    expect(screen.queryByText(/recorded no ticks in this window/)).toBeNull();
  });

  it("does not invent a symbol list when the scheduler does not answer", async () => {
    // The old page hardcoded ten instruments; the list must now come from
    // GET /api/scheduler/status or not exist.
    getSchedulerStatus.mockRejectedValue(new Error("down"));
    getOrderBook.mockResolvedValue(REAL_BOOK);

    render(<OrderFlowPage />);
    selectSymbol("EURUSD");

    expect(await screen.findByText(/Symbol suggestions unavailable/)).toBeTruthy();
    expect(screen.queryByText("scheduler symbols:")).toBeNull();
  });
});

describe("architecture: a failed or absent response never yields a number", () => {
  beforeEach(() => {
    for (const m of [
      getSystemHealth,
      getAgentsStatus,
      getSchedulerStatus,
      getStrategies,
      listBrokers,
      riskConfig,
      request,
      getEFeatureSurface,
    ]) {
      m.mockReset();
      m.mockRejectedValue(new Error("connection refused"));
    }
  });

  it("names every failed source and renders no counts", async () => {
    render(<ArchitecturePage />);

    // Eight independent sources, all named by path.
    expect(await screen.findByText(/8 sources did not respond/)).toBeTruthy();
    for (const path of [
      "/api/version",
      "/health",
      "/api/agents/status",
      "/api/scheduler/status",
      "/api/backtest/strategies",
      "/api/brokers/",
      "/api/risk-config",
      "/api/e-feature-surface",
    ]) {
      const re = new RegExp(path.replace(/[/.]/g, "\\$&"));
      expect(
        within(document.body).queryAllByText(re).length,
      ).toBeGreaterThan(0);
    }

    // Health reads "unavailable" rather than a bare dash: /health failing is a
    // different failure from /health answering without a `status` field.
    expect(cardText("Health")).toContain("unavailable");
    for (const title of ["Registered strategies", "Agents", "Broker accounts"]) {
      expect(cardText(title)).toContain("—");
    }

    // The literals the old static page asserted must be gone outright.
    const { textContent } = document.body;
    expect(textContent).not.toContain("38 route modules");
    expect(textContent).not.toContain("34 pages");
    expect(textContent).not.toContain("Evidence 2026-09-09");
    expect(textContent).not.toContain("v8.2.0");
    expect(textContent).not.toContain("372044706");
    // "Risk config keys" must not read 0 just because the call failed.
    const riskRow = screen.getByText("Risk config keys").parentElement!;
    expect(riskRow.textContent).toContain("—");
    expect(riskRow.textContent).not.toContain("GET /api/risk-config0");
  });

  it("shows health and counts when the sources answer", async () => {
    request.mockResolvedValue({ version: "9.9.9" });
    getSystemHealth.mockResolvedValue({
      status: "healthy",
      kill_switch_active: false,
      kill_switch_reason: "",
      trading_permitted: true,
    });
    getAgentsStatus.mockResolvedValue({
      agents: [{ id: "a" }, { id: "b" }],
      kill_switch_active: false,
    });
    getStrategies.mockResolvedValue([{ id: "x" }, { id: "y" }, { id: "z" }]);
    listBrokers.mockResolvedValue({
      accounts: [
        { name: "a", connected: true },
        { name: "b", connected: false },
      ],
      count: 2,
    });
    riskConfig.mockResolvedValue({ maxRiskPerTrade: 0.005, maxLeverage: 3 });

    render(<ArchitecturePage />);

    await waitFor(() => expect(getStrategies).toHaveBeenCalled());
    await waitFor(() =>
      expect(cardText("Registered strategies")).toContain("3"),
    );
    expect(cardText("Agents")).toContain("2");
    expect(cardText("Broker accounts")).toContain("2");
    expect(cardText("Health")).toContain("healthy");
    // Version comes from GET /api/version, not a literal.
    await waitFor(() => expect(document.body.textContent).toContain("9.9.9"));
    expect(document.body.textContent).not.toContain("unreported");
  });

  it("renders a measured zero for counts that really are zero", async () => {
    request.mockResolvedValue({ version: "9.9.9" });
    getSystemHealth.mockResolvedValue({
      status: "healthy",
      kill_switch_active: false,
      trading_permitted: true,
    });
    // Zero agents, zero strategies, zero brokers: all real readings.
    getAgentsStatus.mockResolvedValue({ agents: [], kill_switch_active: false });
    getSchedulerStatus.mockResolvedValue({ running: false, symbols: [] });
    getStrategies.mockResolvedValue([]);
    listBrokers.mockResolvedValue({ accounts: [], count: 0 });

    render(<ArchitecturePage />);

    // 0 must read "0" and stay visibly different from "—".
    await waitFor(() => expect(cardText("Agents")).toContain("Agents0"));
    expect(cardText("Agents")).not.toContain("—");
    await waitFor(() =>
      expect(cardText("Registered strategies")).toContain("0"),
    );
    // An empty symbol list is also a real reading, not a missing one.
    await waitFor(() =>
      expect(screen.getByText("0 configured")).toBeTruthy(),
    );
  });
});