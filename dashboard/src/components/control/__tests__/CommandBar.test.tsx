// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those 79 tests untouched.
import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

import CommandBar from "@/components/control/CommandBar";

/**
 * These cover the SAFETY contract of the control panel: the command bar must
 * refuse every verb that would mutate live trading state, and must never reach
 * the network for one. A regression here means the UI can place or kill a trade.
 */

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

// vi.hoisted: the mock factory is hoisted above module init, so the api object
// must be created inside hoisted() to be available when the factory runs.
const api = vi.hoisted(() => ({
  agentsApi: { getStatus: vi.fn() },
  portfolioApi: {
    getSummary: vi.fn(),
    getRisk: vi.fn(),
    getPerformance: vi.fn(),
    getEquityCurve: vi.fn(),
    getBrokerAccount: vi.fn(),
  },
  tradingApi: {
    getPositions: vi.fn(),
    getOrders: vi.fn(),
    getHistory: vi.fn(),
  },
  strategiesApi: { performanceAll: vi.fn() },
}));

vi.mock("@/lib/api-client", () => api);

function typeAndRun(value: string) {
  const input = screen.getByLabelText("command");
  fireEvent.change(input, { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: /run/i }));
}

describe("CommandBar — refusal contract", () => {
  beforeEach(() => vi.clearAllMocks());

  const REFUSED = ["buy", "sell", "close", "order", "kill", "reset", "start", "stop", "deploy"];

  it.each(REFUSED)("refuses the mutating verb %r", (verb) => {
    render(<CommandBar />);
    typeAndRun(`${verb} EURUSD`);
    const out = screen.getByText(/refused/i);
    expect(out.textContent).toContain(verb);
  });

  it("does not call any API for a refused verb", () => {
    render(<CommandBar />);
    typeAndRun("sell GBPUSD");
    const called = [
      ...Object.values(api.agentsApi),
      ...Object.values(api.portfolioApi),
      ...Object.values(api.tradingApi),
      ...Object.values(api.strategiesApi),
    ].some((fn) => (fn as ReturnType<typeof vi.fn>).mock.calls.length > 0);
    expect(called).toBe(false);
  });

  it("rejects an unknown verb instead of guessing", () => {
    render(<CommandBar />);
    typeAndRun("wat");
    expect(screen.getByText(/unknown verb/i)).toBeTruthy();
  });

  it("refuses a refused verb even when padded with arguments", () => {
    render(<CommandBar />);
    typeAndRun("  KILL   now  ");
    expect(screen.getByText(/refused/i)).toBeTruthy();
  });
});

describe("CommandBar — read-only verbs", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.agentsApi.getStatus.mockResolvedValue({
      agents: [],
      active: false,
      kill_switch_active: true,
    } as never);
  });

  it("runs `status` and surfaces the real kill-switch state", async () => {
    render(<CommandBar />);
    typeAndRun("status");
    await waitFor(() => {
      const pre = document.querySelector("pre");
      expect(pre?.textContent).toContain("kill_switch_active");
    });
    expect(api.agentsApi.getStatus).toHaveBeenCalled();
  });

  it("`help` answers locally without touching the network", () => {
    render(<CommandBar />);
    typeAndRun("help");
    expect(screen.getByText(/show this list/i)).toBeTruthy();
    expect(api.agentsApi.getStatus).not.toHaveBeenCalled();
  });

  it("reports a failure instead of rendering stale data", async () => {
    api.agentsApi.getStatus.mockRejectedValue(new Error("boom"));
    render(<CommandBar />);
    typeAndRun("status");
    await waitFor(() => {
      expect(screen.getByText(/failed/i)).toBeTruthy();
    });
  });
});
