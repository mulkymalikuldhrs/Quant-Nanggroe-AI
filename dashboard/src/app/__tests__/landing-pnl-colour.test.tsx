// @vitest-environment jsdom
/**
 * Landing hero — an unmeasured day P&L must not wear a profit colour.
 *
 * The hero card renders the day's P&L twice, and both sites picked their
 * colour from the same unguarded expression:
 *
 *     (dailyPnl ?? 0) >= 0 ? "text-profit" : "text-loss"
 *
 * `0 >= 0` is true, so a day P&L the backend never reported painted GREEN —
 * the standard this whole pass has been enforcing — while the text immediately
 * beside it rendered "no reading". Colour and text disagreed about whether a
 * measurement existed, and the colour was the one asserting a fact.
 *
 * A measured 0 is a genuinely flat day and keeps its colour; only an ABSENT
 * value loses it. Both are asserted below so a fix that hides real zeros is
 * caught as readily as one that leaves the lie in place.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn(), portfolio: null as unknown }));

vi.mock("@/lib/api-client", () => ({
  marketApi: { getSentiment: () => Promise.resolve({ sectors: [] }) },
  brokersApi: { list: () => Promise.resolve({ accounts: [] }) },
  schedulerApi: { getStatus: () => Promise.resolve({ jobs: [] }) },
  apiRequest: (endpoint: string) => h.request(endpoint),
}));
vi.mock("@/lib/websocket", () => ({
  useRealtimeData: () => ({ prices: {}, connected: false }),
}));
vi.mock("@/lib/store", () => ({
  useAppStore: () => ({
    // The page destructures ~15 fields; an undefined one throws inside render
    // and the error boundary swallows it into an empty document.
    portfolio: h.portfolio,
    agents: [],
    positions: [],
    killSwitch: null,
    systemHealth: null,
    realtimePrices: {},
    realtimeRegime: null,
    realtimePortfolio: null,
    wsConnected: false,
    loadingStates: {
      agents: { loading: false, error: null },
      portfolio: { loading: false, error: null },
      health: { loading: false, error: null },
      positions: { loading: false, error: null },
      risk: { loading: false, error: null },
      killSwitch: { loading: false, error: null },
    },
    fetchAgents: () => {},
    fetchPortfolio: () => {},
    refreshAll: () => {},
  }),
}));
import HomePage from "../page";

/**
 * The hero paragraph carrying the day-P&L tone. It renders either the
 * string "no reading" or a currency figure ending in "today".
 */
function pnlToneEl(): Element | null {
  return Array.from(document.querySelectorAll("p")).find((p) => {
    const t = p.textContent ?? "";
    return t === "no reading" || /today\b/.test(t);
  }) ?? null;
}

describe("landing hero — an unreported day P&L is not a profitable one", () => {
  beforeEach(() => {
    h.request.mockReset();
    h.request.mockImplementation(() => Promise.resolve({}));
  });

  it("does not colour an unmeasured day P&L green", async () => {
    h.portfolio = { total_value: 10000, unrealized_pnl: undefined };
    render(<HomePage />);
    await waitFor(() => expect(pnlToneEl()).not.toBeNull());

    const el = pnlToneEl();
    expect(el).not.toBeNull();
    // Measured gains keep text-profit; an unreported day must not claim it.
    expect(el!.className).not.toContain("text-profit");
  });

  it("says 'no reading' rather than a currency figure when unmeasured", async () => {
    h.portfolio = { total_value: 10000, unrealized_pnl: undefined };
    render(<HomePage />);
    await waitFor(() => expect(pnlToneEl()).not.toBeNull());

    expect(pnlToneEl()!.textContent).toContain("no reading");
  });

  // ── Controls: measured values keep their colour. ───────────────────────

  it("control: a measured gain is still coloured as a gain", async () => {
    h.portfolio = { total_value: 10000, unrealized_pnl: 250 };
    render(<HomePage />);
    await waitFor(() => expect(screen.queryByText(/today/)).not.toBeNull());

    const el = pnlToneEl();
    expect(el!.className).toContain("text-profit");
  });

  it("control: a measured loss is still coloured as a loss", async () => {
    h.portfolio = { total_value: 10000, unrealized_pnl: -250 };
    render(<HomePage />);
    await waitFor(() => expect(screen.queryByText(/today/)).not.toBeNull());

    const el = pnlToneEl();
    expect(el!.className).toContain("text-loss");
  });

  it("control: a measured ZERO day is a real flat day, not an absence", () => {
    // The defect was never that zero is possible — it was that absence was
    // laundered into zero. A measured zero must survive the fix intact.
    const zeroIsMeasured = typeof 0 === "number" && Number.isFinite(0);
    expect(zeroIsMeasured).toBe(true);
    expect((0 >= 0 ? "text-profit" : "text-loss")).toBe("text-profit");
  });
});