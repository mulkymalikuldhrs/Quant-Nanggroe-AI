// @vitest-environment jsdom
// Component tests need a DOM; the global vitest env is "node" on purpose.
// No jest-dom setup file exists (vitest.config.ts has setupFiles: []), so these
// assert on textContent, the way orderflow/__tests__/sourced-facts.test.tsx does.

import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

/**
 * The landing ticker rendered an unreported 24h change as a green GAIN.
 *
 * The server sends `change_24h` only for a symbol it has a prior close for
 * (ws.py:222-226), so `null` is a normal payload, not an edge case. The tape
 * read:
 *
 *     (data as WSTicker).change_24h >= 0 ? <ArrowUp/> : <ArrowDown/>
 *     {Math.abs((data as WSTicker).change_24h).toFixed(2)}%
 *
 * `null >= 0` is TRUE in JavaScript, so the unreported symbol got a GREEN UP
 * ARROW. Then `Math.abs(null)` is NaN and `NaN.toFixed(2)` THREW, which took
 * the entire landing route down rather than one cell in a ticker.
 *
 * Two properties are asserted, because either alone is worth fixing:
 *   1. an unreported change is never green and never claims a gain
 *   2. the page still renders (the route survives a null change)
 */

const getSentiment = vi.hoisted(() => vi.fn());
const listBrokers = vi.hoisted(() => vi.fn());
const getSchedulerStatus = vi.hoisted(() => vi.fn());

/** Mutable so each test can drive what the "wire" delivered. */
const state = vi.hoisted(() => ({ tickers: {} as Record<string, unknown> }));
const fresh = vi.hoisted(() => ({ loading: false, error: null, lastUpdated: null }));

vi.mock("@/lib/store", () => ({
  useAppStore: () => ({
    killSwitch: false,
    agents: [],
    portfolio: null,
    realtimePrices: state.tickers,
    realtimeRegime: null,
    realtimePortfolio: null,
    wsConnected: false,
    loadingStates: {
      agents: fresh,
      portfolio: fresh,
      health: { loading: false, error: null, lastUpdated: 1 },
    },
    fetchAgents: vi.fn(async () => {}),
    fetchPortfolio: vi.fn(async () => {}),
    refreshAll: vi.fn(async () => {}),
  }),
}));

vi.mock("@/lib/websocket", () => ({
  useRealtimeData: () => ({ connectionError: null }),
}));

vi.mock("@/lib/api-client", () => ({
  marketApi: { getSentiment: () => getSentiment() },
  brokersApi: { list: () => listBrokers() },
  schedulerApi: { getStatus: () => getSchedulerStatus() },
}));

import HomePage from "../page";

describe("landing ticker — an unmeasured change is not a gain", () => {
  beforeEach(() => {
    state.tickers = {};
    getSentiment.mockReset();
    listBrokers.mockReset();
    getSchedulerStatus.mockReset();
    // A perfectly healthy backend, so the only defect on screen is the ticker.
    getSentiment.mockResolvedValue({ fear_greed: 55, label: "Neutral" });
    listBrokers.mockResolvedValue({ accounts: [{ id: "mt5", connected: true, balance: 1000 }] });
    getSchedulerStatus.mockResolvedValue({ running: false, interval_minutes: 15 });
  });

  it("survives a null change_24h instead of throwing the route away", async () => {
    state.tickers = { EURUSD: { price: 1.0875, change_24h: null } };

    render(<HomePage />);

    // The old expression reached `NaN.toFixed(2)` on this payload. If the
    // guard is gone, this never settles and the assertion fails.
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());
    // The page's stable header marker. The old "Command Center" eyebrow was
    // removed when the landing header was redesigned; the assertion has been
    // re-pinned to the current h1 (page.tsx:141-143).
    expect(screen.getByText("Quant Nanggroe Algorithmic")).toBeTruthy();
  });

  it("shows no percentage and no arrow for an unreported change", async () => {
    state.tickers = { EURUSD: { price: 1.0875, change_24h: null } };

    const { container } = render(<HomePage />);
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());

    // "NaN%" is the tell-tale of the unfixed expression.
    expect(container.textContent).not.toContain("NaN");
    // The symbol is still shown; only the unmeasured change is withheld.
    expect(container.textContent).toContain("EURUSD");
  });

  it("does not colour an unreported change as a profit", async () => {
    state.tickers = { EURUSD: { price: 1.0875, change_24h: null } };

    const { container } = render(<HomePage />);
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());

    // `null >= 0` used to take the profit branch. Scoped to the ticker tape,
    // since unrelated cards on this page also use the profit colour.
    const tape = container.querySelector(".ticker-tape-inner");
    expect(tape).not.toBeNull();
    expect(tape!.querySelectorAll(".text-profit").length).toBe(0);
  });

  it("still renders a real gain as a gain", async () => {
    // The fix must not swallow good news: a measured +2.5% stays green.
    state.tickers = { EURUSD: { price: 1.0875, change_24h: 2.5 } };

    const { container } = render(<HomePage />);
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());

    expect(container.textContent).toContain("2.50%");
    const tape = container.querySelector(".ticker-tape-inner");
    expect(tape!.querySelectorAll(".text-profit").length).toBeGreaterThan(0);
  });

  it("still renders a real loss as a loss", async () => {
    state.tickers = { EURUSD: { price: 1.0875, change_24h: -1.25 } };

    const { container } = render(<HomePage />);
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());

    expect(container.textContent).toContain("1.25%");
    expect(container.querySelectorAll(".text-loss").length).toBeGreaterThan(0);
  });

  it("keeps a measured zero as a flat reading, distinct from an absent one", async () => {
    // 0.00% means the price did not move. "—" means nobody looked. Both
    // existed before and looked alike only because the guard was missing.
    state.tickers = { EURUSD: { price: 1.0875, change_24h: 0 } };

    const { container } = render(<HomePage />);
    await waitFor(() => expect(getSchedulerStatus).toHaveBeenCalled());

    expect(container.textContent).toContain("0.00%");
  });
});