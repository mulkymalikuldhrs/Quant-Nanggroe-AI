// @vitest-environment jsdom
// W3E / T6.5 — the market surface must not fabricate quotes.
//
// The backend returns 503 when exchange keys are missing (crypto) and the
// FX endpoint can also fail. This test drives the page through failures and
// pins that: error banners appear, unmeasured prices render as "—" rather
// than "$0.00", and no volume is invented.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import MarketPage from "../page";

const getSentiment = vi.hoisted(() => vi.fn());
const getCandles = vi.hoisted(() => vi.fn());
const getSignals = vi.hoisted(() => vi.fn());
const getCot = vi.hoisted(() => vi.fn());
const getEcon = vi.hoisted(() => vi.fn());
const getLiquidity = vi.hoisted(() => vi.fn());
const getCorrelation = vi.hoisted(() => vi.fn());
const getNews = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  marketApi: {
    getSentiment: () => getSentiment(),
    getCandles: (s: string, tf: string) => getCandles(s, tf),
    getSignals: () => getSignals(),
    getCot: () => getCot(),
    getEcon: () => getEcon(),
    getLiquidity: () => getLiquidity(),
    getCorrelation: () => getCorrelation(),
    getNews: () => getNews(),
  },
  brokersApi: { list: () => Promise.resolve({ accounts: [] }) },
}));

vi.mock("@/lib/websocket", () => ({ useRealtimeData: () => ({ connectionError: null, isConnected: false }) }));

vi.mock("@/lib/store", () => ({ useAppStore: () => ({ realtimePrices: {} }) }));

beforeEach(() => {
  getSentiment.mockRejectedValue(new Error("503"));
  getCandles.mockRejectedValue(new Error("Candles unavailable for EURUSD: raw MT5 fallback disabled"));
  getSignals.mockRejectedValue(new Error("Signals unavailable: REAL-ONLY mode: no MT5 account connected. PaperBroker removed — cannot trade on simulation."));
  getCot.mockRejectedValue(new Error("503"));
  getEcon.mockRejectedValue(new Error("503"));
  getLiquidity.mockRejectedValue(new Error("503"));
  getCorrelation.mockRejectedValue(new Error("503"));
  getNews.mockRejectedValue(new Error("503"));
});

describe("market surface honesty when all feeds are down", () => {
  it("shows error banners and never renders unmeasured amounts as $0.00", async () => {
    render(<MarketPage />);

    await waitFor(() => {
      const text = document.body.textContent ?? "";
      expect(text).toMatch(/Candles unavailable for EURUSD: raw MT5 fallback disabled/);
    });

    const text = document.body.textContent ?? "";
    // No fabricated zero prices
    expect(text).not.toContain("$0.00");
    // Unmeasured prices show em dash
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(1);
  });

  it("shows scanner unavailable message", async () => {
    render(<MarketPage />);

    await waitFor(() => {
      const text = document.body.textContent ?? "";
      expect(text).toMatch(/Signals unavailable: REAL-ONLY mode: no MT5 account connected/);
    });
  });
});
