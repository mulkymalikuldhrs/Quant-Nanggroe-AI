// @vitest-environment jsdom
/**
 * One percentage, one rendering.
 *
 * Percentages arrive as FRACTIONS from the backend (portfolio.py:253 computes
 * win_rate as wins/trades; the backtest summary reports total_return and
 * win_rate the same way). Several pages scaled them by hand:
 *
 *     `${(v * 100).toFixed(1)}%`
 *
 * which is correct arithmetic but a SECOND formatting convention sitting beside
 * the shared `formatPercent`. Two conventions for one quantity is a reading
 * hazard on a risk dashboard: the same metric renders as "+12.3%" on one page
 * and "12.3%" on another, and a reader cannot tell whether the difference is
 * data, rounding, or a page-specific habit.
 *
 * `formatPercent(x, decimals, includeSign)` already owns decimals, sign display
 * and the null → "—" rule. These tests pin the migration contract so the
 * hand-rolled form cannot creep back in beside it.
 *
 * The migrations themselves are behavioural no-ops for measured values — these
 * assert the shared helper's rules hold for every migrated call site's shape,
 * so migrating a page cannot silently change what an operator reads.
 */

import { describe, expect, it } from "vitest";

import { formatPercent } from "@/lib/utils";

describe("formatPercent — the one rule every percentage obeys", () => {
  it("scales the fraction the caller already multiplied by 100", () => {
    // Call sites pass `v * 100`; 0.123 → 12.30%. The helper does NOT scale a
    // second time — that would be the 100x bug this whole seam exists to
    // prevent.
    expect(formatPercent(12.3, 2, false)).toBe("12.30%");
    expect(formatPercent(12.3, 1, false)).toBe("12.3%");
    expect(formatPercent(50, 1, false)).toBe("50.0%");
  });

  it("omits the plus sign when the call site asks for an unsigned figure", () => {
    // Backtest Total Return and Win Rate migrated with includeSign=false, so a
    // +8% return reads "8.00%" — matching what those cards showed before.
    expect(formatPercent(8, 2, false)).toBe("8.00%");
    // A loss still shows its sign. Suppressing "+" must never suppress "-".
    expect(formatPercent(-8, 2, false)).toBe("-8.00%");
  });

  it("keeps a measured zero rendering as a real zero", () => {
    // "0.0%" means measured-and-flat. "—" means not measured. They must never
    // be interchangeable, which is the property the whole audit turned on.
    expect(formatPercent(0, 1, false)).toBe("0.0%");
    expect(formatPercent(0, 1, false)).not.toBe("—");
  });

  it("renders an unmeasured percentage as an em dash, never 0.00%", () => {
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
    expect(formatPercent(NaN)).toBe("—");
    expect(formatPercent(Infinity)).toBe("—");
  });

  it("matches the hand-rolled form for every value a migrated site renders", () => {
    // The migration must be an identity transform on measured values: if a
    // migrated page prints a different glyph than it did before, the migration
    // was a behaviour change wearing a refactor's clothes.
    const measured = [0, 0.4, 1.2, 9.95, 12.3, 99.999, -0.5, -12.3, 100];
    for (const v of measured) {
      const scaled = v * 100;
      expect(formatPercent(scaled, 1, false)).toBe(`${scaled.toFixed(1)}%`);
    }
  });

  it("keeps negative zero from printing a spurious minus sign", () => {
    // -0.001 * 100 is -0.1, but a value that rounds to zero must read "0.0%",
    // not "-0.0%", which looks like a small measured loss.
    expect(formatPercent(-0.0001 * 100, 1, false)).toBe("0.0%");
  });
});