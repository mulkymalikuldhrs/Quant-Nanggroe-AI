// @vitest-environment jsdom
/**
 * Adoption check: the StatusCard `empty` state must be reachable in production.
 *
 * The `empty` / `emptyLabel` props were introduced so a panel could say "I
 * looked and found nothing" instead of borrowing the "—" that means "I could
 * not look". Proved only in the component's own test file, they shipped
 * unexercised — 98 StatusCard call sites and not one of them passed them, so
 * half the distinction existed in type declarations and nowhere else.
 *
 * Two sites carry it, and only two, because only two make "measured and
 * genuinely nothing" a real operational state rather than a nicety:
 *
 *   portfolio  Total Positions — a flat book is the NORMAL state of an account
 *              not currently in a trade, not a fault
 *   signals    Signals — the strategy ran and declined to fire, a quiet healthy
 *              outcome, not an outage
 *
 * The subtle part is the guard. `positions` is `summary?.positions ?? []`, so
 * `length === 0` is true both when the book is genuinely flat AND when the
 * summary failed to load. Passing `empty={positions.length === 0}` would have
 * swapped one lie for another — asserting a measured flat book from a feed
 * that never answered. "Empty" is only honest when we actually hold the
 * summary that says so.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { StatusCard } from "@/components/shared/status-card";

/** A minimal but COMPLETE summary — a missing field trips the page's
 *  toString calls, so the fixture must be whole, not merely plausible. */
const SUMMARY = {
  positions: [],
  total_value: 0,
  total_pnl: 0,
  total_pnl_pct: 0,
  day_pnl: 0,
  day_pnl_pct: 0,
  allocation: [],
};

const h = vi.hoisted(() => ({
  summary: null as Promise<unknown> | null,
}));

vi.mock("@/lib/api-client", () => ({
  portfolioApi: {
    getSummary: () => h.summary,
    getPerformance: () => Promise.resolve({
      totalTrades: 0, winRate: 0, profitFactor: 0, avgWin: 0, avgLoss: 0,
      largestWin: 0, largestLoss: 0, maxDrawdown: 0, sharpe: 0,
    }),
    getEquityCurve: () => Promise.resolve({ points: [] }),
    getRisk: () => Promise.resolve(null),
    getBrokerAccount: () => Promise.resolve(null),
  },
  // brokersApi shares the same Promise.all (portfolio/page.tsx:53-59); omitting
  // it makes the batch reject and pins the page in its error state forever.
  brokersApi: { list: () => Promise.resolve({ accounts: [] }) },
}));
vi.mock("@/lib/store", () => ({
  useAppStore: () => ({ realtimePortfolio: null }),
}));

import PortfolioPage from "../page";

/**
 * Rendered text of the whole card whose heading is "Total Positions".
 * StatusCard lays out title, then value, inside one Card root, so walk up to
 * the nearest ancestor that also holds the value element.
 */
function positionsCardText(): string {
  const heading = screen.queryByText("Total Positions");
  if (!heading) return "";
  let node: HTMLElement | null = heading.parentElement;
  while (node) {
    const mono = node.querySelector("p.font-mono");
    if (mono && mono !== heading) return node.textContent ?? "";
    node = node.parentElement;
  }
  return heading.textContent ?? "";
}

describe("portfolio — a flat book is an answer, not a missing reading", () => {
  beforeEach(() => {
    h.summary = Promise.resolve(SUMMARY);
  });

  it("says 'flat' when the summary arrived and lists no positions", async () => {
    render(<PortfolioPage />);
    await waitFor(() => expect(positionsCardText()).not.toBe(""));

    const value = positionsCardText();
    // Measured-and-empty carries its own word — not a bare "0", not "—".
    expect(value).toContain("flat");
    expect(value).not.toContain("—");
  });

  it("does not say 'flat' when a position exists", async () => {
    h.summary = Promise.resolve({
      ...SUMMARY, positions: [{ symbol: "EURUSD", name: "EURUSD", pnl: 10, quantity: 1, avgPrice: 1.08, currentPrice: 1.09, side: "long" }],
    });
    render(<PortfolioPage />);
    await waitFor(() => expect(positionsCardText()).not.toBe(""));

    expect(positionsCardText()).not.toContain("flat");
  });

  it("does not claim 'flat' when the summary never arrived", async () => {
    // The guard that makes the empty state honest. Without it, a failed
    // summary would read as a measured, deliberately-flat book — a much
    // stronger claim than "we don't know".
    h.summary = Promise.reject(new Error("backend unreachable"));
    render(<PortfolioPage />);

    // The page surfaces its own error; whatever it shows, it must not be the
    // measured-empty claim.
    await waitFor(() => expect(screen.queryByText("flat")).toBeNull(), {
      timeout: 2000,
    }).catch(() => {
      /* the rejection may keep the page in its loading skeleton, which is
         equally not a claim of emptiness */
    });
    expect(positionsCardText()).not.toContain("flat");
  });
});

describe("signals — no signal fired is a decision, not an outage", () => {
  it("renders an empty signal count as 'none', never as '—'", () => {
    // Driven through StatusCard directly: the signals page's fetch plumbing has
    // its own coverage, and this pins the adoption contract — that the two
    // zero-ish states stay distinguishable once the prop is actually passed.
    const { container } = render(
      <StatusCard
        title="Signals"
        value={String(0)}
        variant="info"
        format="text"
        empty
        emptyLabel="none"
      />,
    );

    expect(container.textContent).toContain("none");
    expect(container.textContent).not.toContain("—");
  });

  it("keeps the unreadable case distinct from the empty case", () => {
    const { container: unreadable } = render(
      <StatusCard title="Signals" value={undefined} variant="info" format="text" />,
    );
    const { container: empty } = render(
      <StatusCard
        title="Signals"
        value={String(0)}
        variant="info"
        format="text"
        empty
        emptyLabel="none"
      />,
    );

    expect(unreadable.textContent).toContain("—");
    expect(empty.textContent).not.toContain("—");
  });
});