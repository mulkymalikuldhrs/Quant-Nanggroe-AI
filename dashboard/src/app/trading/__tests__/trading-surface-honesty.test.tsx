// @vitest-environment jsdom
// W3E / T6.2 — the trading surface must not invent account numbers.
//
// The backend answers 200 with `{offline: true}` when MT5 is down
// (`routes/brokers.py:104-106`) and marks an empty position reply offline too
// (`brokers.py:118`). Rendered as zero, that reads exactly like a wiped account.
// This test drives the page through that exact response and pins three facts:
// the offline notice is shown, every unmeasured amount is an em dash rather
// than `$0.00`, and the position list is labelled non-authoritative.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import TradingPage from "../page";

const listBrokers = vi.hoisted(() => vi.fn());
const getAccount = vi.hoisted(() => vi.fn());
const getPositions = vi.hoisted(() => vi.fn());
const getPrice = vi.hoisted(() => vi.fn());
const getOrderBook = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  brokersApi: {
    list: () => listBrokers(),
    account: (n: string) => getAccount(n),
    positions: (n: string) => getPositions(n),
    placeOrder: vi.fn(),
    closePosition: vi.fn(),
    modifyPosition: vi.fn(),
  },
  marketApi: {
    getPrice: (s: string) => getPrice(s),
    getOrderBook: (s: string, d: number) => getOrderBook(s, d),
  },
}));

vi.mock("@/lib/websocket", () => ({ useRealtimeData: () => ({ connectionError: null }) }));

vi.mock("@/lib/store", () => ({
  useAppStore: () => ({ realtimePrices: {} }),
}));

// OrderFlowMap is a heavy client-only chart; it cannot contribute to this
// contract and would only add render time.
vi.mock("next/dynamic", () => ({ default: () => () => null }));

beforeEach(() => {
  listBrokers.mockResolvedValue({
    accounts: [{ name: "mt5-a", role: "MT5", connected: true }],
  });
  getAccount.mockResolvedValue({ offline: true });
  getPositions.mockResolvedValue({ offline: true, positions: [] });
  getPrice.mockRejectedValue(new Error("503 no exchange keys"));
  getOrderBook.mockRejectedValue(new Error("503 no exchange keys"));
});

describe("trading surface honesty under an offline broker", () => {
  it("shows the offline notice and never renders an unmeasured amount as $0.00", async () => {
    render(<TradingPage />);

    await waitFor(() => {
      expect(screen.getByText(/MT5 did not report account data/)).toBeTruthy();
    });

    const text = document.body.textContent ?? "";
    expect(text).not.toContain("$0.00");
    // Balance, equity and margin are all unknown; each must be an em dash.
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(3);
  });

  it("labels an offline position list as non-authoritative", async () => {
    render(<TradingPage />);

    await waitFor(() => {
      const text = document.body.textContent ?? "";
      expect(text).toMatch(/position list is not authoritative/);
    });
  });
});
