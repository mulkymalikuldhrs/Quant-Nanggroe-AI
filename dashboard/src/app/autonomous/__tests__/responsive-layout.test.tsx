// @vitest-environment jsdom
//
// At a 320px viewport the page header row (title + running badge + Start
// button) measured 316px inside a 240px column, and the three tab triggers
// measured 299px. Both overflowed their container; the page's outer
// `overflow-x-auto` wrapper hid it, so nothing broke — the row just scrolled
// sideways on a phone. These pin the responsive classes that fix it, because
// the defect is geometric and invisible to any assertion on text content.
import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import AutonomousPage from "../page";

const apiRequest = vi.fn();

vi.mock("@/lib/api-client", () => ({
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

const AVAILABLE = {
  available: true,
  measured_at: "2026-10-03T20:16:53.417147+00:00",
  lifecycle: { active: 69, hibernating: 0, killed: 0, archived: 0, total: 69 },
  measured_closed_trades: 358,
  total_pnl: 197.69,
  n_proven: 0,
  n_negative: 0,
  n_unattributable_verdicts: 5,
  attribution_reason: "341 of 358 rows carry magic 888888",
  last_self_improvement_epoch: null,
  unmeasured_note: "cycle_count and sharpe_ratio belonged to the archived orchestrator.",
  is_running: true,
  error_count: null,
  last_error: null,
  cycle_count: null,
  total_trades_evaluated: null,
  strategies_evolved: null,
  strategies_validated: null,
  capital_deployed: null,
  current_equity: null,
  sharpe_ratio: null,
  drawdown: null,
};

describe("autonomous page narrow-viewport layout", () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockImplementation((url: string) =>
      url.includes("/status")
        ? Promise.resolve(AVAILABLE)
        : Promise.reject(new Error("no pipeline")),
    );
  });

  it("stacks the header below sm instead of forcing it onto one row", async () => {
    const { container } = render(<AutonomousPage />);
    await waitFor(() => expect(container.querySelector("h2")).toBeTruthy());

    const header = container.querySelector("h2")!.closest("div")!.parentElement!;

    // Stacks on mobile, returns to a single row from the sm breakpoint up.
    expect(header.className).toContain("flex-col");
    expect(header.className).toContain("sm:flex-row");
    // The title column must be allowed to shrink or the long h2 forces width.
    expect(header.firstElementChild!.className).toContain("min-w-0");
  });

  it("wraps the tab triggers instead of overflowing the tablist", async () => {
    const { container } = render(<AutonomousPage />);
    await waitFor(() => expect(container.querySelector('[role="tab"]')).toBeTruthy());

    const list = container.querySelector('[role="tablist"]')!;

    expect(list.className).toContain("flex-wrap");
    // h-auto overrides Radix's fixed h-9 so a second row is not clipped.
    expect(list.className).toContain("h-auto");
  });
});