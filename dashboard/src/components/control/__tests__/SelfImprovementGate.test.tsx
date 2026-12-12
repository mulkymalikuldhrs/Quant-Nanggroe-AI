// @vitest-environment jsdom
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { SelfImprovementGate } from "../SelfImprovementGate";

const apiRequest = vi.fn();

vi.mock("@/lib/api-client", () => ({
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

const UNAVAILABLE = {
  available: false,
  reason: "RuntimeError: REAL-ONLY mode: no MT5 account connected.",
  detail: "No live pipeline, so no lifecycle gate can report.",
};

const STANDING = {
  available: true,
  interval_seconds: 604800,
  last_review_epoch: null,
  never_reviewed: true,
  next_review_epoch: 0,
  seconds_until_due: 0,
};

const REVIEW = {
  ran: true,
  reviewed: 3,
  kept: 1,
  tuned: 1,
  killed: 1,
  archived: 0,
  skipped: 2,
  decisions: [
    {
      strategy: "smc_trend",
      decision: "KEEP",
      reason: "PROVEN_GOOD: expectancy 0.31 over n=64",
      verdict: "PROVEN_GOOD",
      n_trades: 64,
      expectancy: 0.31,
      tune_attempts: 0,
      promoted: false,
      baseline_metric: null,
      mutated_metric: null,
      timestamp: "2026-10-04T00:00:00Z",
    },
    {
      strategy: "mean_rev",
      decision: "KILL",
      reason: "not attributable to this strategy",
      verdict: "NEGATIVE_EDGE",
      n_trades: 22,
      expectancy: -0.12,
      tune_attempts: 2,
      promoted: false,
      baseline_metric: null,
      mutated_metric: null,
      timestamp: "2026-10-04T00:00:00Z",
    },
  ],
};

describe("SelfImprovementGate", () => {
  beforeEach(() => {
    apiRequest.mockReset();
  });

  it("says the gate is unavailable and why, rather than showing a neutral zero", async () => {
    apiRequest.mockResolvedValue(UNAVAILABLE);
    render(<SelfImprovementGate />);

    expect(await screen.findByText(/gate unavailable/i)).toBeTruthy();
    expect(screen.getByText(/no live pipeline/i)).toBeTruthy();
    expect(screen.getByText(/REAL-ONLY mode/i)).toBeTruthy();
  });

  it("never renders 'healthy' or a decision it was not given", async () => {
    apiRequest.mockResolvedValue(UNAVAILABLE);
    const { container } = render(<SelfImprovementGate />);
    await screen.findByText(/gate unavailable/i);

    for (const word of ["HEALTHY", "KEEP", "TUNE", "KILL", "ARCHIVE"]) {
      expect(container.textContent).not.toContain(word);
    }
  });

  it("marks a gate that has never run, rather than implying a recent clean review", async () => {
    apiRequest.mockResolvedValue(STANDING);
    render(<SelfImprovementGate />);

    expect(await screen.findByText(/never run/i)).toBeTruthy();
  });

  it("shows the countdown to the next scheduled review", async () => {
    apiRequest.mockResolvedValue({
      ...STANDING,
      never_reviewed: false,
      last_review_epoch: 1_700_000_000,
      seconds_until_due: 2 * 86400 + 3 * 3600,
    });
    render(<SelfImprovementGate />);

    expect(await screen.findByText(/next in 2d 3h/i)).toBeTruthy();
  });

  it("renders each decision with the reason the backend gave", async () => {
    apiRequest.mockImplementation((url: string) =>
      Promise.resolve(url.includes("/review") ? REVIEW : STANDING),
    );
    render(<SelfImprovementGate />);

    await screen.findByText(/never run/i);
    fireEvent.click(screen.getByRole("button", { name: /run review now/i }));

    await waitFor(() => expect(screen.getByText("smc_trend")).toBeTruthy());
    expect(screen.getByText("mean_rev")).toBeTruthy();
    expect(screen.getByText(/PROVEN_GOOD: expectancy 0.31/)).toBeTruthy();
    expect(screen.getByText(/not attributable/)).toBeTruthy();
  });

  it("explains an all-skipped review instead of showing a silent empty list", async () => {
    apiRequest.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/review")
          ? { ran: true, reviewed: 5, kept: 0, tuned: 0, killed: 0, archived: 0, skipped: 5, decisions: [] }
          : STANDING,
      ),
    );
    render(<SelfImprovementGate />);

    await screen.findByText(/never run/i);
    fireEvent.click(screen.getByRole("button", { name: /run review now/i }));

    await waitFor(() =>
      expect(screen.getByText(/No strategy was actioned/i)).toBeTruthy(),
    );
  });

  it("announces the review outcome to a screen reader", async () => {
    apiRequest.mockImplementation((url: string) =>
      Promise.resolve(url.includes("/review") ? REVIEW : STANDING),
    );
    render(<SelfImprovementGate />);

    await screen.findByText(/never run/i);
    fireEvent.click(screen.getByRole("button", { name: /run review now/i }));

    // Pressing the button swaps in new content; without a live region the
    // outcome is silent for anyone not watching the visual list.
    const status = await screen.findByText(/review complete/i);
    expect(status.getAttribute("role")).toBe("status");
    expect(status.textContent).toContain("1 killed");
  });

  it("surfaces a failed poll as an alert rather than an empty card", async () => {
    apiRequest.mockRejectedValue(new Error("network down"));
    render(<SelfImprovementGate />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText(/gate status unavailable/i)).toBeTruthy();
  });
});
