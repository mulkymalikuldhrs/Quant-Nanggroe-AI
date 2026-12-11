// @vitest-environment jsdom
/**
 * A connected broker is not a reported balance.
 *
 * `BrokerAccount` declares `balance?: number` and `profit?: number` —
 * OPTIONAL. The hero label read:
 *
 *     `live MT5 ${login} · bal $${(broker?.balance ?? 0).toFixed(2)} · …`
 *
 * on the branch `brokerLive = broker?.connected === true`. So MT5 answering
 * with `{connected: true}` but no numerics produced a confident "bal $0.00"
 * and "float $0.00" — on the hero line, in the live-trading surface, saying a
 * broker account holds exactly nothing.
 *
 * The file already knew better two lines above: `heroValue` is deliberately
 * typed `number | undefined` so an absent figure reaches StatusCard as "—".
 * The label then undid that work two lines later.
 *
 * The distinction these tests pin down: `connected` is evidence that MT5
 * ANSWERED, not that it reported the numerics. And a measured 0 is a real
 * measurement — a flat account genuinely worth nothing must still render
 * "$0.00". Hiding real zeros is its own defect.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  broker: null as unknown,
  summary: {
    positions: [],
    total_value: 0,
    total_pnl: 0,
    total_pnl_pct: 0,
    day_pnl: 0,
    day_pnl_pct: 0,
    allocation: [],
  } as unknown,
}));

vi.mock("@/lib/api-client", () => ({
  portfolioApi: {
    getSummary: () => Promise.resolve(h.summary),
    getPerformance: () => Promise.resolve({
      totalTrades: 0, winRate: 0, profitFactor: 0, avgWin: 0, avgLoss: 0,
      largestWin: 0, largestLoss: 0, maxDrawdown: 0, sharpe: 0,
    }),
    getEquityCurve: () => Promise.resolve({ points: [] }),
    getRisk: () => Promise.resolve(null),
    getBrokerAccount: () => Promise.resolve(h.broker),
  },
  brokersApi: { list: () => Promise.resolve({ accounts: [] }) },
}));
vi.mock("@/lib/store", () => ({
  useAppStore: () => ({ realtimePortfolio: null }),
}));

import PortfolioPage from "../page";

async function renderWith(broker: unknown) {
  h.broker = broker;
  render(<PortfolioPage />);
  await waitFor(() =>
    expect(document.body.textContent).toContain("live MT5"),
    { timeout: 4000 },
  );
  return document.body.textContent ?? "";
}

describe("portfolio hero — connected is not the same as reported", () => {
  beforeEach(() => {
    h.summary = {
      positions: [], total_value: 0, total_pnl: 0, total_pnl_pct: 0,
      day_pnl: 0, day_pnl_pct: 0, allocation: [],
    };
  });

  it("shows an em dash, never $0.00, when connected without numerics", async () => {
    // The exact shape the audit described: MT5 answered, sent no figures.
    const text = await renderWith({ connected: true, login: "•••" });

    expect(text).not.toContain("bal $0.00");
    expect(text).not.toContain("float $0.00");
    expect(text).toContain("bal —");
    expect(text).toContain("float —");
  });

  it("shows an em dash when profit alone is missing", async () => {
    const text = await renderWith({ connected: true, login: "•••", balance: 5000 });

    expect(text).toContain("bal $5000.00");
    expect(text).toContain("float —");
  });

  // ── Controls: a fix that hides real measurements is its own defect. ────

  it("control: a real balance still renders", async () => {
    const text = await renderWith({
      connected: true, login: "•••", balance: 12345.67, profit: -42.5,
    });

    expect(text).toContain("bal $12345.67");
    expect(text).toContain("float $-42.50");
    expect(text).not.toContain("bal —");
  });

  it("control: a measured zero balance IS a measurement and still renders $0.00", async () => {
    // A genuinely empty broker account is a real, reportable state. Collapsing
    // it into "unknown" would be its own lie.
    const text = await renderWith({
      connected: true, login: "•••", balance: 0, profit: 0,
    });

    expect(text).toContain("bal $0.00");
    expect(text).toContain("float $0.00");
    expect(text).not.toContain("bal —");
  });

  it("control: a NaN balance is unmeasured, not zero", async () => {
    const text = await renderWith({
      connected: true, login: "•••", balance: NaN, profit: NaN,
    });

    expect(text).not.toContain("bal $0.00");
    expect(text).toContain("bal —");
  });

  it("does not take the live branch at all when the broker is not connected", async () => {
    // Baseline: without `connected: true` the page uses the engine summary and
    // says which source it used, so a "not measured" claim never appears.
    h.broker = null;
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.queryByText(/live MT5/)).toBeNull());

    expect(document.body.textContent).not.toContain("live MT5");
  });
});