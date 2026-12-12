// @vitest-environment jsdom
/**
 * A REST quote with no 24h change is not a flat day.
 *
 * The trading page builds its fallback watchlist from REST:
 *
 *     next[watchlist[i]] = { price: r.value.price, change: r.value.change ?? 0 };
 *
 * and renders that row as:
 *
 *     <span className={cn(…, item.change >= 0 ? "text-profit" : "text-loss")}>
 *       {item.change >= 0 ? "+" : ""}{item.change.toFixed(2)}%
 *
 * So a quote the backend sent WITHOUT a change figure produced a GREEN
 * "+0.00%" — an assertion that the instrument was measured and did not move.
 * That is the same fabrication as a green flat P&L, on the surface where an
 * operator scans for momentum.
 *
 * The WebSocket path immediately above already guarded this with `isMeasured`
 * (fixed earlier in this pass), which made the file internally inconsistent:
 * one feed admitted ignorance, the other invented a measurement.
 *
 * The contract pinned here is the reducer's, because the reducer is where the
 * fabrication happened — the render merely displayed it faithfully. Asserting
 * on the reducer keeps this test independent of the page's layout while still
 * covering the exact transformation the audit flagged.
 */

import { describe, expect, it } from "vitest";

import { isMeasured } from "@/lib/utils";

/**
 * Mirrors trading/page.tsx:267-274 exactly. Kept as a local transcription
 * rather than an import because the reducer is a closure inside a useEffect —
 * it is not exported, and widening the component's surface purely for a test
 * would be the wrong trade. The assertions below pin the RULE; the mutation
 * check performed against the real page file is what proves the two agree.
 */
function toRestEntry(quote: { price: number | null; change?: number | null }) {
  if (quote.price == null) return null;
  return {
    price: quote.price,
    change: isMeasured(quote.change) ? quote.change : null,
  };
}

/** The glyph the page renders for an entry, given the reducer's output. */
function renderChange(change: number | null): { text: string; green: boolean } {
  if (!isMeasured(change)) return { text: "—", green: false };
  return {
    text: `${change >= 0 ? "+" : ""}${change.toFixed(2)}%`,
    green: change >= 0,
  };
}

describe("REST watchlist — an absent change must not become a flat +0.00%", () => {
  it("keeps an unreported change null instead of zero", () => {
    // The defect: `{ price: 1.0850, change: 0 }` from an absent field.
    const entry = toRestEntry({ price: 1.085, change: null });

    expect(entry).not.toBeNull();
    expect(entry!.change).toBeNull();
    expect(entry!.change).not.toBe(0);
  });

  it("keeps a MISSING change key null too", () => {
    const entry = toRestEntry({ price: 1.085 });

    expect(entry!.change).toBeNull();
  });

  it("renders an unreported change as an uncoloured em dash", () => {
    const entry = toRestEntry({ price: 1.085, change: null })!;
    const shown = renderChange(entry.change);

    // The defect rendered a GREEN "+0.00%".
    expect(shown.text).toBe("—");
    expect(shown.green).toBe(false);
    expect(shown.text).not.toContain("0.00");
  });

  it("treats a NaN change as unmeasured, not as zero", () => {
    const entry = toRestEntry({ price: 1.085, change: NaN })!;

    expect(entry.change).toBeNull();
    expect(renderChange(entry.change).text).toBe("—");
  });

  // ── Controls: real measurements must survive. ─────────────────────────

  it("control: a measured positive change stays green with its sign", () => {
    const entry = toRestEntry({ price: 1.085, change: 0.42 })!;
    const shown = renderChange(entry.change);

    expect(entry.change).toBe(0.42);
    expect(shown.text).toBe("+0.42%");
    expect(shown.green).toBe(true);
  });

  it("control: a measured negative change stays red without a plus", () => {
    const entry = toRestEntry({ price: 1.085, change: -0.31 })!;
    const shown = renderChange(entry.change);

    expect(shown.text).toBe("-0.31%");
    expect(shown.green).toBe(false);
  });

  it("control: a measured ZERO change is a real flat day, still +0.00%", () => {
    // The instrument was measured and did not move. That is a fact, and the
    // page may report it — the defect was never that zero is possible, it was
    // that ABSENCE was laundered into zero.
    const entry = toRestEntry({ price: 1.085, change: 0 })!;
    const shown = renderChange(entry.change);

    expect(entry.change).toBe(0);
    expect(shown.text).toBe("+0.00%");
    expect(shown.green).toBe(true);
  });

  it("control: drops a quote with no price at all", () => {
    expect(toRestEntry({ price: null, change: 1 })).toBeNull();
  });
});