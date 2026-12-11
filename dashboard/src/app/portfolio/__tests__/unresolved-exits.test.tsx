// @vitest-environment jsdom
// The equity curve is NOT the whole book. `routes/portfolio.py:604` excludes
// exits the broker never priced and returns that count as `unresolved_exits`
// in the same response, calling it out in the code as "named, never implied".
//
// The client typed the response as `{ points }` only, so the count was
// discarded at the boundary and the page drew a curve covering fewer trades
// than the journal held, with nothing on screen saying so. These tests pin
// the whole path: backend field -> client mapping -> rendered disclosure.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import PortfolioPage from "../page";

const getSummary = vi.hoisted(() => vi.fn());
const getPerformance = vi.hoisted(() => vi.fn());
const getEquityCurve = vi.hoisted(() => vi.fn());
const getRisk = vi.hoisted(() => vi.fn());
const listBrokers = vi.hoisted(() => vi.fn());
const getBrokerAccount = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  portfolioApi: {
    getSummary: () => getSummary(),
    getPerformance: () => getPerformance(),
    getEquityCurve: () => getEquityCurve(),
    getRisk: () => getRisk(),
    getBrokerAccount: () => getBrokerAccount(),
  },
  brokersApi: { list: () => listBrokers() },
}));

const SUMMARY = {
  totalValue: 10000,
  dayPnl: 0,
  totalPnl: 0,
  cashBalance: 10000,
  investedAmount: 0,
  positions: [],
  allocation: [],
};

const PERF = {
  sharpe: 0,
  sortino: 0,
  maxDrawdown: 0,
  winRate: 0,
  totalTrades: 0,
  avgHoldingPeriod: "--",
};

const RISK = {
  var95: 0,
  cvar95: 0,
  maxDrawdown: 0,
  currentDrawdown: 0,
  checks: [],
  correlationMatrix: [],
  correlationLabels: [],
};

function curve(unresolvedExits: number | null) {
  return {
    points: [
      { date: "2026-10-01", value: 100, trade_pnl: 10, strategy: "ens", symbol: "X", outcome: "win" },
      { date: "2026-10-02", value: 110, trade_pnl: 10, strategy: "ens", symbol: "X", outcome: "win" },
    ],
    unresolvedExits,
    journalMissing: unresolvedExits === null,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  getSummary.mockResolvedValue(SUMMARY);
  getPerformance.mockResolvedValue(PERF);
  getRisk.mockResolvedValue(RISK);
  listBrokers.mockResolvedValue({ accounts: [] });
  getBrokerAccount.mockResolvedValue(null);
  getEquityCurve.mockResolvedValue(curve(0));
});

describe("equity curve discloses the exits it omits", () => {
  it("states the count when the broker never reported some exits", async () => {
    getEquityCurve.mockResolvedValue(curve(364));
    render(<PortfolioPage />);
    await waitFor(() => {
      expect(screen.getByText(/364 exits never reported by the broker/i)).toBeTruthy();
    });
    // The disclosure must say the curve is PARTIAL, not merely state a number.
    // Asserted as a single text match: the number alone reads as a footnote,
    // and "excluded from this curve" alone does not say the curve is
    // incomplete. Mutation proving showed each half survives on its own --
    // the second sentence is the one that carries the warning, so it is
    // pinned explicitly.
    expect(screen.getByText(/excluded from this curve/i)).toBeTruthy();
    expect(screen.getByText(/fewer trades than the book holds/i)).toBeTruthy();
  });

  it("says nothing when every exit was observed", async () => {
    getEquityCurve.mockResolvedValue(curve(0));
    render(<PortfolioPage />);
    await waitFor(() => expect(getEquityCurve).toHaveBeenCalled());
    // A permanent warning about zero rows trains the eye to ignore it.
    expect(screen.queryByText(/never reported by the broker/i)).toBeNull();
  });

  it("renders no count when the journal itself was missing", async () => {
    // null means "journal missing" -- a different fact from "0 unresolved".
    // Rendering 0 here would claim a complete book from no book at all.
    getEquityCurve.mockResolvedValue(curve(null));
    render(<PortfolioPage />);
    await waitFor(() => expect(getEquityCurve).toHaveBeenCalled());
    expect(screen.queryByText(/never reported by the broker/i)).toBeNull();
    expect(screen.queryByText(/0 exits never reported/i)).toBeNull();
  });

  it("uses the singular for exactly one omitted exit", async () => {
    getEquityCurve.mockResolvedValue(curve(1));
    render(<PortfolioPage />);
    await waitFor(() => {
      expect(screen.getByText(/1 exit never reported by the broker/i)).toBeTruthy();
    });
  });
});
