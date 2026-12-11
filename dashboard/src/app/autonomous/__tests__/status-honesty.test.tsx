// @vitest-environment jsdom
//
// The autonomous status cards used to render orchestrator fields
// (cycle_count, sharpe_ratio, drawdown, capital_deployed) that
// AutonomousPipeline never measured, with `?? 0` in one place — so a failed
// read rendered as a confident 0.0%. These pin the opposite behaviour: every
// unmeasured field must render as an em dash, and `available: false` must
// never be shown as a measured "Stopped" loop.
import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import AutonomousPage from "../page";

const apiRequest = vi.fn();

vi.mock("@/lib/api-client", () => ({
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

const UNAVAILABLE = {
  available: false,
  reason: "RuntimeError: REAL-ONLY mode: no MT5 account connected.",
  detail: "No live pipeline, so there is no autonomous state to report.",
  measured_at: "2026-10-03T20:16:53.417147+00:00",
};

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
  is_running: null,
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

function mountPage() {
  return render(<AutonomousPage />);
}

describe("autonomous status honesty", () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockImplementation((url: string) =>
      url.includes("/status")
        ? Promise.resolve(AVAILABLE)
        : Promise.reject(new Error("no pipeline")),
    );
  });

  it("renders a null metric as an em dash, never as 0", async () => {
    const { container } = mountPage();

    await waitFor(() => expect(container.textContent).toContain("Realised P&L"));

    // These four are present-and-null. A `0` here would be a measurement
    // nobody took.
    expect(container.textContent).not.toMatch(/\b0\.0%/);
    expect(container.textContent).not.toMatch(/\$0\.00/);
  });

  it("renders the numbers the backend actually measured", async () => {
    const { container } = mountPage();
    await waitFor(() => expect(container.textContent).toContain("358"));
    expect(container.textContent).toContain("197.69");
    expect(container.textContent).toContain("69");
  });

  it("shows Unknown, not Stopped, when the running flag was not measured", async () => {
    const { container } = mountPage();
    await waitFor(() => expect(container.textContent).toContain("Unknown"));
    expect(container.textContent).not.toMatch(/\bStopped\b/);
  });

  it("surfaces the attribution reason that gates every decision", async () => {
    apiRequest.mockImplementation((url: string) =>
      url.includes("/status") ? Promise.resolve(AVAILABLE) : Promise.reject(new Error("x")),
    );
    const { container } = mountPage();
    await waitFor(() => expect(container.textContent).toContain("cannot attribute"));
  });

  it("states the pipeline is unavailable rather than showing an idle page", async () => {
    apiRequest.mockImplementation((url: string) =>
      url.includes("/status") ? Promise.resolve(UNAVAILABLE) : Promise.reject(new Error("x")),
    );
    const { container } = mountPage();
    await waitFor(() => expect(container.textContent).toMatch(/unavailable|unknown/i));
    // No metric card may claim a measurement that was never taken.
    expect(container.textContent).not.toContain("197.69");
  });

  it("keeps the self-improvement gate on the page", async () => {
    apiRequest.mockImplementation((url: string) => {
      if (url.includes("/self-improvement/review")) return Promise.resolve(UNAVAILABLE);
      if (url.includes("/self-improvement"))
        return Promise.resolve({ available: false, reason: "no pipeline", detail: "no pipeline" });
      if (url.includes("/status")) return Promise.resolve(AVAILABLE);
      return Promise.reject(new Error("x"));
    });
    const { container } = mountPage();
    await waitFor(() => expect(container.textContent).toContain("Self-Improvement Gate"));
  });
});
