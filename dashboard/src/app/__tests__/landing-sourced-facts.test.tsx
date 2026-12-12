// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
//
// No jest-dom setup file exists (vitest.config.ts has setupFiles: []), so these
// assert on textContent the way orderflow/__tests__/sourced-facts.test.tsx does.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

const getSentiment = vi.hoisted(() => vi.fn());
const listBrokers = vi.hoisted(() => vi.fn());
const getSchedulerStatus = vi.hoisted(() => vi.fn());
const storeAgents = vi.hoisted(() => ({
  rows: [] as Array<{ name: string; role: string; registered: boolean }>,
}));

// The store is mocked deliberately. The original defect lived behind
// `loadingStates.health.lastUpdated`, which only `fetchHealth` sets — and the
// page's initial load never calls it. Without a store mock carrying a
// populated `lastUpdated`, the stage-count branch is unreachable and this
// test passes vacuously. That is not hypothetical: the first mutation run
// restored the bug and the test still passed, because the branch never ran.
//
// `fresh` is hoisted with the rest because vi.mock factories run above
// module scope. store.ts:142 `defaultEndpointState()` is exactly this shape.
const fresh = vi.hoisted(() => ({ loading: false, error: null, lastUpdated: null }));

vi.mock("@/lib/store", () => ({
  useAppStore: () => ({
    killSwitch: false,
    agents: storeAgents.rows,
    portfolio: null,
    realtimePrices: {},
    realtimeRegime: null,
    realtimePortfolio: null,
    wsConnected: false,
    loadingStates: {
      agents: fresh,
      portfolio: fresh,
      // Populated on purpose. This is the exact state the original defect
      // required: a completed /health poll, which is all the "15/15" was
      // ever gated on.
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

/**
 * The regression this file exists to prevent: the landing page carried a
 * hardcoded pipeline stage count.
 *
 * It read:
 *
 *   const pipelineStages = loadingStates.health.lastUpdated ? "15/15" : "—";
 *
 * `lastUpdated` only records that a /health poll came back at some point, so
 * any reachable backend produced "Stages: 15/15" — an all-stages-passing
 * pipeline — and kept producing it if a stage actually failed. There is no
 * per-stage endpoint to read: store.ts:433 calls `/health`, which returns
 * only `{ status, service }`. The number had no source at all.
 *
 * This is the same defect class the Python side spent this session removing:
 * a value the system never measured, rendered as though it had been.
 *
 * The fix is to report nothing. A stage count cannot be derived from the
 * payload, so the label is omitted rather than asserted — see the comment
 * above `pipelineStages` in ../page.tsx.
 */
describe("landing page: a number the backend never sent never appears", () => {
  beforeEach(() => {
    storeAgents.rows.length = 0;
    getSentiment.mockReset();
    listBrokers.mockReset();
    getSchedulerStatus.mockReset();

    // A perfectly healthy backend. This is the case that used to render
    // "15/15": nothing is broken, and the stage count is still unknowable.
    getSentiment.mockResolvedValue({ fear_greed: 55, label: "Neutral" });
    listBrokers.mockResolvedValue({
      accounts: [{ id: "mt5", connected: true, balance: 1000 }],
    });
    getSchedulerStatus.mockResolvedValue({
      running: false,
      interval_minutes: 15,
    });
  });

  it("renders the page body, proving the assertions below are not vacuous", async () => {
    render(<HomePage />);
    await waitFor(() => expect(screen.queryByText("Quant Nanggroe Algorithmic")).toBeTruthy(), {
      timeout: 5000,
    });
    // The scheduler footer is the block the stage label lived in. If this
    // ever goes missing, the sibling assertions prove nothing.
    await waitFor(
      () => expect(document.body.textContent).toContain("Every 15m"),
      { timeout: 5000 },
    );
  });

  it("does not claim a pipeline stage count", async () => {
    render(<HomePage />);
    await waitFor(
      () => expect(document.body.textContent).toContain("Every 15m"),
      { timeout: 5000 },
    );

    const { textContent } = document.body;

    // The fabricated claim, in every form it could take.
    expect(textContent).not.toContain("15/15");
    expect(textContent).not.toMatch(/Stages:\s*\d+/);
    expect(textContent).not.toMatch(/\b\d+\s*\/\s*\d+\s*stages?/i);
  });

  it("does not render a measured zero active-agent count from registry-only records", async () => {
    storeAgents.rows.push({ name: "Risk Agent", role: "Risk", registered: true });
    render(<HomePage />);
    await waitFor(() => expect(document.body.textContent).toContain("liveness not reported"));
    expect(document.body.textContent).toContain("UNKNOWN");
    expect(document.body.textContent).not.toContain("0 active");
    expect(document.body.textContent).not.toContain("IDLE");
  });

  it("still reports real, measured values", async () => {
    render(<HomePage />);
    await waitFor(
      () => expect(document.body.textContent).toContain("Every 15m"),
      { timeout: 5000 },
    );
    // The scheduler interval IS in the payload, so rendering it is correct.
    expect(document.body.textContent).toContain("Every 15m");
  });
});
