/**
 * The measurement gate the dashboard now runs before every comparison and
 * every `.toFixed()`.
 *
 * These exist because of one recurring pair of bugs, both of which are
 * invisible in review because each line looks fine on its own:
 *
 *   `change_24h >= 0 ? green : red`   — `null >= 0` is TRUE in JavaScript, so
 *                                       an unreported change rendered as a
 *                                       MEASURED GAIN.
 *   `Math.abs(null).toFixed(2)`       — then threw a TypeError, taking the
 *                                       whole route down instead of one cell.
 *
 * `isMeasured` is the single guard that closes both, and the existing
 * the fraction-vs-percent class, where `0.42` printed as "0.42%" instead of
 * "42.0%" — understating a win rate by 100x.
 */

import { describe, expect, it } from "vitest";
import { isMeasured, formatPercent, formatCurrency } from "@/lib/utils";

describe("isMeasured — the gate that must run before comparing or formatting", () => {
  it("accepts a real measurement, including zero", () => {
    // 0 is the value most often mistaken for "missing". It is a measurement.
    expect(isMeasured(0)).toBe(true);
    expect(isMeasured(-2.5)).toBe(true);
    expect(isMeasured(1e9)).toBe(true);
  });

  it("rejects null and undefined, which would otherwise compare as zero", () => {
    // The whole point: `null >= 0` is true, and `Number.isFinite(null)` is
    // false only by coercion. Both must fail here.
    expect(isMeasured(null)).toBe(false);
    expect(isMeasured(undefined)).toBe(false);
  });

  it("rejects values that would render as a plausible-looking number", () => {
    // NaN renders as the literal string "NaN" in a table cell; Infinity as
    // "Infinity". Neither is a measurement and both read as data.
    expect(isMeasured(NaN)).toBe(false);
    expect(isMeasured(Infinity)).toBe(false);
    expect(isMeasured(-Infinity)).toBe(false);
  });

  it("rejects numeric strings, so a stringly-typed field cannot pass the gate", () => {
    // `"0"` is truthy and `"0.5" >= 0` is true. Letting a string through
    // would re-open the exact hole this closes, one layer up.
    expect(isMeasured("0")).toBe(false);
    expect(isMeasured("1.5")).toBe(false);
  });

  it("narrows the type so a guarded value needs no cast to format", () => {
    const raw: unknown = 0.42;
    if (isMeasured(raw)) {
      // Compiles without `as number`; this is the reason the helper is a
      // type guard and not a plain boolean.
      expect(raw.toFixed(2)).toBe("0.42");
    } else {
      throw new Error("expected a measured value");
    }
  });
});

describe("existing formatters keep rejecting unmeasured values", () => {
  it("renders currency and percent as em dash for null", () => {
    // Regression guard on the helpers the pages format through.
    expect(formatCurrency(null)).toBe("$—");
    expect(formatPercent(null)).toBe("—");
  });

  it("renders a measured zero as a real zero, not an em dash", () => {
    expect(formatCurrency(0)).toBe("$0.00");
    expect(formatPercent(0)).toBe("0.00%");
  });
});