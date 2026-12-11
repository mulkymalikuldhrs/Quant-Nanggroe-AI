// @vitest-environment jsdom
// Component test needs a DOM; global vitest env is "node" by design.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import WalkForwardPage from "../page";

/**
 * `summary()` reports `avg_train_sharpe: None` and `decay: None` for a fold
 * whose training window starts at bar 0 — there is no in-sample reference, so
 * there is no figure. That null used to travel the whole chain and detonate at
 * the very end:
 *
 *   summary() -> route -> JSON null -> `s.avg_train_sharpe.toFixed(2)`
 *
 * The cell guarded with `=== undefined`, which JSON null does not satisfy, so
 * `null.toFixed(2)` threw a TypeError that took down the ENTIRE status table —
 * not one cell. And `decayed()` answers False when no fold has a training
 * reference, so the falsy branch rendered a green "OK" for a comparison that was
 * never made: the exact claim the registry refused to make.
 *
 * These tests pin both halves: nothing throws, and no unmeasured value is
 * presented as a confident one.
 */

const getStrategies = vi.hoisted(() => vi.fn());
const walkForwardStatus = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  apiRequest: vi.fn(async () => ({})),
  backtestApi: {
    getStrategies: (...a: unknown[]) => getStrategies(...a),
    walkForwardStatus: (...a: unknown[]) => walkForwardStatus(...a),
    runWalkForward: vi.fn(),
    batchWalkForward: vi.fn(),
  },
  strategiesApi: {},
  healthApi: {
    getSystemHealth: async () => ({
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    }),
  },
  agentsApi: { getKillSwitchStatus: async () => ({ is_active: true, current_level: "level_3" }) },
}));

/** A strategy whose folds all lack a training reference: nulls all the way down. */
const UNKNOWN_DECAY = {
  strategy: "no_train_reference",
  status: "active",
  n_windows: 2,
  avg_train_sharpe: null, // <- the null that used to crash the table
  avg_test_sharpe: 2.0,
  decay: null,
  stability: 0.5,
  decayed: null, // <- was false, which rendered a green OK
};
const DECAYED = {
  strategy: "genuinely_decayed",
  status: "active",
  n_windows: 2,
  avg_train_sharpe: 3.5,
  avg_test_sharpe: 1.0,
  decay: 2.5,
  stability: 0,
  decayed: true,
};
const HEALTHY = {
  strategy: "genuinely_healthy",
  status: "active",
  n_windows: 3,
  avg_train_sharpe: 1.0,
  avg_test_sharpe: 2.25,
  decay: -1.25,
  stability: 0.1,
  decayed: false,
};

const openRegistryTab = async () => {
  render(<WalkForwardPage />);
  // Radix only mounts the ACTIVE panel; the status table is behind the third
  // tab. Selecting it by role (not by text) is the same path a user takes.
  const tab = await screen.findByRole("tab", { name: "Registry Status" });
  fireEvent.mouseDown(tab);
  fireEvent.click(tab);
  return await screen.findByRole("tabpanel", { name: "Registry Status" });
};

/** StatusCard root carries `double-bezel`; title, value and subtitle are
 *  siblings inside it. ("Decayed" also names a table column, so search the card
 *  grid only — a page-wide getByText would match both and throw.) */
const cardText = (title: string): string =>
  screen
    .getAllByText(title)
    .map((el) => el.closest("div.double-bezel")?.textContent ?? "")
    .find((t) => t.includes(title)) ?? "";

/** The table row for one strategy, resolved inside the panel so the strategy
 *  list above (which repeats the same names) cannot be matched by mistake. */
const rowText = (panel: HTMLElement, strategy: string): string =>
  within(panel).getByText(strategy).closest("tr")?.textContent ?? "";

const rowCells = (panel: HTMLElement, strategy: string): string[] =>
  Array.from(within(panel).getByText(strategy).closest("tr")?.querySelectorAll("td") ?? [])
    .map((td) => td.textContent ?? "");

describe("walk-forward registry status — null figures do not crash or lie", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getStrategies.mockResolvedValue([{ id: "no_train_reference", name: "no_train_reference" }]);
    walkForwardStatus.mockResolvedValue({
      total_strategies: 3,
      validated: 3,
      decayed: 1,
      decayed_unknown: 1,
      strategies: [UNKNOWN_DECAY, DECAYED, HEALTHY],
      status: "ok",
    });
  });

  it("renders the whole table instead of throwing on a null toFixed", async () => {
    const panel = await openRegistryTab();
    // The pre-fix page threw `TypeError: Cannot read properties of null` here,
    // which unmounted the table via the ErrorBoundary — so NONE of these rows
    // existed. All three must now be present together.
    expect(within(panel).getByText("no_train_reference")).toBeTruthy();
    expect(within(panel).getByText("genuinely_decayed")).toBeTruthy();
    expect(within(panel).getByText("genuinely_healthy")).toBeTruthy();
    // A null metric renders the em dash, never "0.00".
    expect(rowText(panel, "no_train_reference")).toContain("—");
  });

  it("shows an unmeasured Sharpe as a dash, not as a fabricated 0.00", async () => {
    const panel = await openRegistryTab();
    const cells = rowCells(panel, "no_train_reference");
    // IS Sharpe is null -> "—". OOS is a real 2.0 -> "2.00". Neither is "0.00".
    expect(cells[2]).toBe("—");
    expect(cells[3]).toBe("2.00");
    expect(cells.join(" ")).not.toContain("0.00");
  });

  it("names an undecidable strategy UNKNOWN instead of a green OK", async () => {
    const panel = await openRegistryTab();
    const cells = rowCells(panel, "no_train_reference");
    const badge = cells[cells.length - 1] ?? "";
    expect(badge).toContain("UNKNOWN");
    // "UNKNOWN" must not contain the substring "OK" that a real verdict renders.
    expect(badge).not.toContain("OK");
  });

  it("keeps a measured verdict honest: OK green, DECAYED red", async () => {
    const panel = await openRegistryTab();
    const healthy = rowText(panel, "genuinely_healthy");
    const decayed = rowText(panel, "genuinely_decayed");
    expect(healthy).toContain("OK");
    expect(decayed).toContain("DECAYED");
    // A real measurement still shows its numbers, not a dash.
    expect(healthy).toContain("2.25");
  });

  it("reports the unknown count and refuses a whole-registry green all-clear", async () => {
    render(<WalkForwardPage />);
    // "0 decayed" over a registry holding an undecidable row is not a clean
    // bill of health, so the card names the gap instead of going green.
    await waitFor(() => expect(cardText("Decayed")).toContain("UNKNOWN"));
    const decayed = cardText("Decayed");
    expect(decayed).toContain("1 UNKNOWN");
    expect(decayed).toMatch(/1 of 2 decidable/);
  });
});