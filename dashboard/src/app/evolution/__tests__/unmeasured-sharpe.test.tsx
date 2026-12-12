// @vitest-environment jsdom
/**
 * Evolution registry — an unmeasured Sharpe must not be coloured as a failure.
 *
 * The Sharpe cell rendered its text and its colour from two different
 * expressions:
 *
 *     <span className={cn(..., (row.sharpe ?? 0) >= 0.5 ? "text-emerald-400"
 *                                                    : "text-red-400")}>
 *       {row.sharpe?.toFixed(2) ?? "—"}
 *     </span>
 *
 * With no Sharpe the cell correctly printed "—" while the class said
 * `text-red-400`. A strategy that was never evaluated therefore looked
 * identical, in colour, to one that WAS evaluated and scored below 0.5.
 *
 * On a strategy registry, red means "we ran it and it failed" — an actionable
 * verdict about a strategy. Absence means nobody ran it — a verdict about the
 * pipeline. Only the first one is red, and only the second one is an em dash.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));

vi.mock("@/lib/api-client", () => ({
  apiRequest: (endpoint: string) => h.request(endpoint),
}));

import EvolutionPage from "../page";

/** Snapshot row as EvolutionStatus sends it. `sharpe: null` is the case under
 *  test — the backend reports null rather than 0 for a strategy it has not
 *  scored. */
function snapshot(name: string, sharpe: number | null) {
  return {
    strategy_name: name,
    enabled: true,
    win_rate: sharpe == null ? null : 50,
    profit_factor: sharpe == null ? null : 1.2,
    trade_count: sharpe == null ? 0 : 10,
    timeframe: "1h",
    sharpe,
    sortino: sharpe,
  };
}

async function respondWith(rows: unknown[]) {
  // Every evolution endpoint answers `{ success, data }` (evolution/page.tsx:129)
  // and the strategies list is read from `.data`, not from the bare array.
  h.request.mockImplementation((endpoint: string) => {
    if (endpoint.startsWith("/api/evolution/strategies")) {
      return Promise.resolve({ success: true, data: rows });
    }
    if (endpoint.startsWith("/api/evolution/status")) {
      return Promise.resolve({
        success: true,
        data: { generation: 0, total_strategies: rows.length, active: 0, mutations: 0 },
      });
    }
    if (endpoint.startsWith("/api/evolution/config")) {
      return Promise.resolve({ success: true, data: {} });
    }
    return Promise.resolve({ success: true, data: [] });
  });

  const { container } = render(<EvolutionPage />);
  await waitFor(() => expect(h.request).toHaveBeenCalled());
  return container;
}

/** The mono cell whose whole text is exactly the value under test. */
function sharpeCell(container: Element, value: string): HTMLElement | null {
  const cells = Array.from(container.querySelectorAll("span")).filter(
    (el) => el.textContent === value && el.className.includes("font-mono"),
  );
  return (cells[0] as HTMLElement | undefined) ?? null;
}

describe("evolution registry — Sharpe colour tracks measurement, not absence", () => {
  beforeEach(() => {
    h.request.mockReset();
  });

  it("does not colour an unmeasured Sharpe as a failure", async () => {
    const container = await respondWith([snapshot("untested-strategy", null)]);

    // The cell shows the em dash; the class must not say red.
    const cell = sharpeCell(container, "—");
    expect(cell).not.toBeNull();
    expect(cell!.className).not.toContain("text-red-400");
  });

  it("still colours a measured weak Sharpe as a failure", async () => {
    // The fix must not soften a real negative verdict: 0.10 WAS measured and
    // it IS below the threshold, so red is correct and must survive.
    const container = await respondWith([snapshot("weak-strategy", 0.1)]);

    const cell = sharpeCell(container, "0.10");
    expect(cell).not.toBeNull();
    expect(cell!.className).toContain("text-red-400");
  });

  it("still colours a measured strong Sharpe as healthy", async () => {
    const container = await respondWith([snapshot("good-strategy", 1.4)]);

    const cell = sharpeCell(container, "1.40");
    expect(cell).not.toBeNull();
    expect(cell!.className).toContain("text-emerald-400");
  });

  it("renders the strategy name so an absent Sharpe is not mistaken for a load failure", async () => {
    // Guards against "fixing" this by dropping the row entirely: the strategy
    // exists in the registry, it just has no score yet.
    const container = await respondWith([snapshot("untested-strategy", null)]);

    expect(container.textContent).toContain("untested-strategy");
  });
});