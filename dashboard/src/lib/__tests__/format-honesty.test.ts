/**
 * A number nobody measured must never render as a real zero.
 *
 * `formatCurrency` returned `$0.00` and `formatPercent` returned `0.00%` for any
 * non-finite input — and `null` is non-finite. The backend reports an
 * unmeasured figure as `null`; the dashboard turned it into a confident zero.
 *
 * The failure mode is not cosmetic. An unmeasured balance reading `$0.00` is
 * indistinguishable from a wiped-out account, and an unmeasured drawdown
 * reading `0.00%` is indistinguishable from a flat one. A reader cannot tell
 * "nobody checked" from "checked, and it is fine".
 *
 * `formatPrice`, `formatVolume` and `formatCompact` already rendered `—`. These
 * tests pin that all five agree, and pin the other half of the rule: a genuinely
 * measured 0.0 must STILL render as 0 — otherwise the fix destroys information
 * and every dashboard fills with em dashes.
 */
import { describe, expect, it } from "vitest";

import {
  formatChange,
  formatCompact,
  formatCurrency,
  formatPercent,
  formatPrice,
  formatVolume,
} from "../utils";

describe("unmeasured numbers are not zeros", () => {
  it("formatCurrency renders an em dash, not $0.00", () => {
    expect(formatCurrency(null)).toBe("$—");
    expect(formatCurrency(undefined)).toBe("$—");
    expect(formatCurrency(NaN)).toBe("$—");
  });

  it("formatPercent renders an em dash, not 0.00%", () => {
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
    expect(formatPercent(NaN)).toBe("—");
  });

  it("formatChange renders an em dash, not a neutral 0.00", () => {
    // A neutral-coloured 0.00 asserts the value did not move. Nothing moved it;
    // nobody measured it.
    expect(formatChange(null).text).toBe("—");
    expect(formatChange(undefined).text).toBe("—");
  });

  it("the three honest formatters stay honest", () => {
    expect(formatPrice(null)).toBe("$—");
    expect(formatVolume(null)).toBe("—");
    expect(formatCompact(null)).toBe("—");
  });
});

describe("a genuinely measured zero is still a zero", () => {
  it("formatCurrency keeps a real 0", () => {
    expect(formatCurrency(0)).toBe("$0.00");
  });

  it("formatPercent keeps a real 0", () => {
    expect(formatPercent(0)).toBe("0.00%");
  });

  it("formatChange keeps a real 0", () => {
    expect(formatChange(0).text).toBe("0.00");
  });

  it("unmeasured and measured-zero are distinguishable", () => {
    // This is the property the defect destroyed. Assert it directly so a future
    // "simplification" back to one code path fails loudly.
    expect(formatCurrency(null)).not.toBe(formatCurrency(0));
    expect(formatPercent(null)).not.toBe(formatPercent(0));
    expect(formatChange(null).text).not.toBe(formatChange(0).text);
  });
});

describe("measured values are unaffected", () => {
  it("keeps magnitude scaling", () => {
    expect(formatCurrency(2_500_000)).toBe("$2.50M");
    expect(formatCurrency(1234.5)).toBe("$1.2K");
    expect(formatCompact(1_500_000)).toBe("1.50M");
    expect(formatVolume(2_000)).toBe("2.0K");
  });

  it("keeps signs", () => {
    expect(formatCurrency(-250.75)).toBe("-$250.75");
    expect(formatChange(1.25).text).toBe("+1.25");
    expect(formatChange(-1.25).text).toBe("-1.25");
    expect(formatPercent(3.5)).toBe("+3.50%");
    expect(formatPercent(-3.5)).toBe("-3.50%");
  });

  it("keeps profit/loss colouring", () => {
    expect(formatChange(1.25).className).toBe("text-profit");
    expect(formatChange(-1.25).className).toBe("text-loss");
    expect(formatChange(0).className).toBe("text-neutral");
  });

  it("keeps price precision by magnitude", () => {
    expect(formatPrice(1.0875)).toBe("$1.09");
    expect(formatPrice(2500)).toBe("$2,500.00");
  });
});