// @vitest-environment jsdom
// Component test needs a DOM; global vitest env is "node" by design.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import StrategiesPage from "../page";

/**
 * The registry stamps status="active" and a "WF validated" description BEFORE
 * the fold loop runs (run_wf_validation.py:203), so 53 of 83 entries carry no
 * OOS evidence at all. These tests pin that such a row must never read as
 * validated, and must say so out loud rather than render an ambiguous "—".
 */

const getStrategies = vi.hoisted(() => vi.fn());
const walkForwardStatus = vi.hoisted(() => vi.fn());


vi.mock("@/lib/api-client", () => ({
  apiRequest: vi.fn(async (p: string) => {
    if (String(p).includes("allocation")) return { allocation_map: {} };
    return {};
  }),
  backtestApi: {
    getStrategies: () => getStrategies(),
    walkForwardStatus: () => walkForwardStatus(),
  },
  strategiesApi: {
    performanceAll: async () => ({}),
    performance: async () => ({}),
    compare: async () => ({}),
    toggle: async () => ({}),
    updateParams: async () => ({}),
    toggleStates: async () => ({}),
    backtestResults: async () => ({ strategies: [], summary: {}, available: false }),
    selectorStrategies: async (regime: string) => ({
      regime, selected: [], compatible_count: 0, strategies_considered: 0,
    }),
  },
  // Gate mocks live INSIDE the factory, not in beforeEach: `clearAllMocks`
  // resets implementations, so a module-scope mockResolvedValue set outside
  // would be wiped and `.then` would be called on undefined.
  healthApi: { getSystemHealth: async () => ({ trading_permitted: false, trading_permission_reason: "NO_STRATEGY_VALIDATED" }) },
  agentsApi: { getKillSwitchStatus: async () => ({ is_active: true, current_level: "level_3" }) },
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const UNEVIDENCED = {
  strategy: "adaptive_moving_average",
  status: "active", // <- the lie the registry tells
  n_windows: 0, // <- the evidence, which is none
  avg_test_sharpe: 0.0,
  decayed: false,
};
const EVIDENCED = {
  strategy: "adx",
  status: "active",
  n_windows: 3,
  avg_test_sharpe: -1.2,
  decayed: true,
};

/** StatusCard root carries `double-bezel`; title, value and subtitle are
 *  siblings inside it. ("WF Validated" also names a filter option, so search
 *  the card grid only — a page-wide getByText would match both and throw.) */
const cardText = (title: string): string =>
  screen
    .getAllByText(title)
    .map((el) => el.closest("div.double-bezel")?.textContent ?? "")
    .find((t) => t.includes(title)) ?? "";

describe("strategies page — walk-forward evidence honesty", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getStrategies.mockResolvedValue([
      { id: "adaptive_moving_average", name: "adaptive_moving_average", category: "trend", enabled: true, description: "WF validated on BTC-USD daily (Yahoo)" },
      { id: "adx", name: "adx", category: "trend", enabled: true, description: "WF validated on BTC-USD daily (Yahoo)" },
    ]);
    // `backtestApi` is mocked AT the client boundary, so the real
    // results->strategies normalization never runs. Supply the shape the page
    // actually consumes (post-normalization), or it reads UNREPORTED.
    walkForwardStatus.mockResolvedValue({
      total_strategies: 2,
      validated: 1,
      decayed: 1,
      strategies: [UNEVIDENCED, EVIDENCED],
      status: "ok",
    });
  });

  it("names the unevidenced entries instead of only showing the successes", async () => {
    render(<StrategiesPage />);
    await waitFor(() => expect(screen.getByText(/NO EVIDENCE/)).toBeTruthy());
    // The header must quantify the gap, not fold 53 empty entries into a
    // reassuring "30 walk-forward validated".
    expect(screen.getByText(/NOT VALIDATED \(no OOS evidence\)/)).toBeTruthy();
  });

  it("never presents an unevidenced strategy as validated or tradeable", async () => {
    render(<StrategiesPage />);
    await waitFor(() => expect(screen.getByText(/NO EVIDENCE/)).toBeTruthy());
    // No green all-clear anywhere for a registry admitting zero live strategies.
    expect(screen.getByTestId("permission-gate").textContent).toMatch(/TRADING NOT PERMITTED/);
    // The admission card is a backend verdict, never a registry count.
    expect(cardText("Admitted To Trade")).toContain("NO");
  });

  it("counts evidence from n_windows, not from the registry's status flag", async () => {
    render(<StrategiesPage />);
    await waitFor(() => expect(screen.getByText(/NO EVIDENCE/)).toBeTruthy());
    // 1 of 2 entries has windows; the other is flagged, not hidden.
    expect(cardText("WF No Evidence")).toContain("1");
    expect(cardText("WF Validated")).toContain("1");
  });

  it("still renders an evidenced row by its metrics", async () => {
    render(<StrategiesPage />);
    // Text is split across nodes ("DECAY" + " (3w)"), so match the cell's
    // combined content rather than a single element's text.
    await waitFor(() => expect(screen.getByText(/DECAY/)).toBeTruthy());
    const row = screen.getByText("adx").closest("tr");
    expect(row?.textContent).toContain("DECAY (3w)");
  });
});