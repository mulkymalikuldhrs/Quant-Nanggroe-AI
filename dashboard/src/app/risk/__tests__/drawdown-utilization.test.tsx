// @vitest-environment jsdom
/**
 * Risk page — drawdown utilisation must not report a comparison never made.
 *
 * The bar computed `currentDrawdown / maxDrawdown` and coloured it by
 * threshold. Two distinct defects lived in that one expression:
 *
 *   (a) With max drawdown 0, the ratio is 0/0 = NaN. Every comparison against
 *       NaN is false, so `> 0.7` false and `> 0.4` false fell through to the
 *       LOW-RISK branch: a GREEN bar and a "0% used" label, for a division
 *       that produced no answer at all. On a risk page, "0% of our worst
 *       drawdown used" is the single most reassuring thing it could possibly
 *       say while being the least true.
 *
 *   (b) The denominator was `Math.max(data.maxDrawdown, 1)`. When the real
 *       worst drawdown was below 1%, the floor substituted 1 in its place, so
 *       a book that HAD used 100% of a 0.5% drawdown reported "50% used" —
 *       silently halving realised drawdown.
 *
 * This is the fail-closed property under test: no denominator means no bar,
 * not an empty one.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => {
  // store.ts:155 `defaultEndpointState()`. The page reads
  // `loadingStates.<endpoint>.loading`, so every key must exist or the page
  // throws before it ever renders its tabs.
  const ep = () => ({ loading: false, error: null, lastUpdated: null });
  return {
    request: vi.fn(),
    killSwitch: false,
    loadingStates: {
      agents: ep(), portfolio: ep(), risk: ep(),
      positions: ep(), health: ep(), killSwitch: ep(),
    },
  };
});

vi.mock("@/lib/api-client", () => ({
  apiRequest: (endpoint: string) => h.request(endpoint),
}));

vi.mock("@/lib/store", () => ({
  useAppStore: () => ({
    killSwitch: h.killSwitch,
    killSwitchStatus: null,
    toggleKillSwitch: vi.fn(),
    loadingStates: h.loadingStates,
  }),
}));

import RiskPage from "../page";

/** Risk payload. `current_drawdown` / `max_drawdown` are the two the bar
 *  divides; the rest are only here so the page has something to render. */
function payload(currentDrawdown: number, maxDrawdown: number) {
  return {
    var_95: -1200,
    cvar_95: -2400,
    max_drawdown: maxDrawdown,
    current_drawdown: currentDrawdown,
    sharpe_ratio: 1.4,
    sortino_ratio: 1.9,
    win_rate: 55,
    correlation_matrix: [],
    correlation_labels: [],
  };
}

async function respond(risk: unknown, config: unknown = { maxDrawdown: 0.1 }) {
  h.request.mockImplementation((endpoint: string) => {
    if (endpoint === "/api/portfolio/risk") return Promise.resolve(risk);
    if (endpoint === "/api/risk-config") return Promise.resolve(config);
    if (endpoint === "/api/portfolio/summary") return Promise.resolve({ total_value: 10000 });
    return Promise.reject(new Error(`unexpected endpoint ${endpoint}`));
  });
}

async function openPerformanceTab() {
  render(<RiskPage />);
  // The page shows a skeleton until all three fetches settle, and the tabs
  // do not exist until then.
  await waitFor(() => expect(h.request).toHaveBeenCalledWith("/api/risk-config"));
  const tab = await screen.findByRole("tab", { name: "Performance" });
  // Radix Tabs activate on pointerdown, not click; and only the ACTIVE
  // panel's content is mounted, so the drawdown card simply does not exist in
  // the DOM until this fires.
  fireEvent.mouseDown(tab);
}

describe("risk page — drawdown utilisation", () => {
  beforeEach(() => {
    h.request.mockReset();
  });

  it("refuses to report utilisation when max drawdown is zero", async () => {
    // 0/0. The old code produced a green bar reading "0% used".
    await respond(payload(0, 0));
    await openPerformanceTab();

    await waitFor(() =>
      expect(screen.getByText(/no non-zero value, so utilisation against it is undefined/i)).toBeTruthy(),
    );
    // The reassuring green claim is exactly what must not appear.
    expect(screen.queryByText(/% used/)).toBeNull();
  });

  it("does not claim zero percent used when the division is undefined", async () => {
    await respond(payload(0, 0));
    await openPerformanceTab();

    await waitFor(() =>
      expect(screen.getByText(/not measured — max drawdown/i)).toBeTruthy(),
    );
    expect(document.body.textContent).not.toContain("0% used");
  });

  it("uses the real max drawdown as the denominator instead of flooring it at 1", async () => {
    // Worst drawdown ever: 0.5%. Currently 0.5% used. That is 100% of the
    // worst case — the floor of 1 made this read "50% used", halving the
    // realised drawdown an operator is looking at.
    await respond(payload(0.5, 0.5));
    await openPerformanceTab();

    await waitFor(() => expect(screen.getByText("100% used")).toBeTruthy());
    expect(screen.queryByText("50% used")).toBeNull();
  });

  it("reports a genuine partial utilisation", async () => {
    await respond(payload(3, 10));
    await openPerformanceTab();

    await waitFor(() => expect(screen.getByText("30% used")).toBeTruthy());
  });

  it("still renders the current and max drawdown figures themselves", async () => {
    // The guard applies to the utilisation RATIO only. The two drawdowns are
    // independently measured and must keep rendering.
    await respond(payload(2.5, 8));
    await openPerformanceTab();

    await waitFor(() => expect(screen.getByText(/Current Drawdown/)).toBeTruthy());
    expect(document.body.textContent).toContain("-2.5%");
    expect(document.body.textContent).toContain("-8.0%");
  });
});