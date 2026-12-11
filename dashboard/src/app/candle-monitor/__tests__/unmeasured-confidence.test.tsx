// @vitest-environment jsdom
/**
 * Candle monitor — an unreported confidence must not read as a real one.
 *
 * The page assigns the raw response body straight to state
 * (`setData(json)` after `res.json()`), with no normalisation at the
 * boundary, so every field is whatever the server chose to send. A candle the
 * strategy had no opinion about carries no confidence, and the old types
 * declared `confidence: number` — so `null * 100` silently produced a
 * confident "0%" average, and `null.toFixed(0)` in the event row threw.
 *
 * On a signal dashboard this is the most dangerous kind of wrong number:
 * "0% confidence" reads as "the model looked and had no conviction", when
 * the truth is "the model was never asked".
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  buildWsUrl: vi.fn(async () => "ws://localhost:8000/api/ws/stream?token=T"),
  useWebSocket: vi.fn(() => ({
    isConnected: false,
    connectionError: null as string | null,
    subscribe: vi.fn(),
  })),
  json: vi.fn(),
}));

vi.mock("@/lib/websocket", () => ({
  buildWsUrl: h.buildWsUrl,
  useWebSocket: h.useWebSocket,
}));

// The page reads its payload with a raw `fetch("/api/candle-monitor?…")` and
// assigns `res.json()` straight to state — there is no api-client hop to mock.
// Stubbing global fetch is therefore the only faithful seam.
vi.stubGlobal("fetch", vi.fn(async () => ({
  ok: true,
  status: 200,
  json: async () => h.json(),
})));

vi.mock("@/lib/api-client", () => ({ apiRequest: () => h.json() }));

import CandleMonitorPage from "../page";

/** Envelope shape copied from routes/candle_monitor.py. `avg_confidence` is
 *  null when no event carried one — the case under test. */
function envelope(avgConfidence: number | null, eventConfidence: number | null) {
  return {
    status: {
      running: true,
      symbols: ["EURUSD"],
      timeframes: ["M15"],
      total_events: 1,
      last_event: "2026-10-01T00:00:00Z",
      uptime_seconds: 60,
    },
    events: [
      {
        symbol: "EURUSD",
        timeframe: "M15",
        timestamp: "2026-10-01T00:00:00Z",
        signal: "buy",
        confidence: eventConfidence,
        traded: false,
        notified: false,
        error: null,
        duration_ms: 5,
      },
    ],
    tf_performance: {
      M15: {
        total: 1,
        traded: 0,
        avg_confidence: avgConfidence,
        signals: { buy: 1, sell: 0, hold: 0 },
      },
    },
    symbol_performance: {
      EURUSD: {
        total: 1,
        traded: 0,
        avg_confidence: avgConfidence,
        signals: { buy: 1, sell: 0, hold: 0 },
      },
    },
    pagination: { page: 1, pages: 1, total: 1 },
  };
}

function respondWith(body: unknown) {
  h.json.mockResolvedValue(body);
}

async function renderPage() {
  const result = render(<CandleMonitorPage />);
  // The page polls on mount; wait for the payload to land.
  await waitFor(() => expect(h.json).toHaveBeenCalled());
  return result;
}

describe("candle monitor — confidence that was never measured", () => {
  beforeEach(() => {
    h.json.mockReset();
    h.buildWsUrl.mockClear();
    h.useWebSocket.mockClear();
  });

  it("renders a page when the average confidence is null", async () => {
    respondWith(envelope(null, null));
    const { container } = await renderPage();

    // With the guard removed, `null.toFixed` in the event row throws and the
    // whole page is replaced by the error boundary.
    expect(container.textContent).not.toContain("NaN");
    expect(container.textContent).toContain("EURUSD");
  });

  it("does not render a null average confidence as 0%", async () => {
    respondWith(envelope(null, null));
    const { container } = await renderPage();

    // `null * 100` is 0, so the unfixed code printed a confident "0%".
    // The average row must now be an em dash.
    expect(container.textContent).not.toContain("Avg conf: 0%");
  });

  it("still renders a real average confidence as a percentage", async () => {
    // The fix must not swallow a real measurement.
    respondWith(envelope(0.72, 0.81));
    const { container } = await renderPage();

    expect(container.textContent).toContain("Avg conf: 72%");
    expect(container.textContent).toContain("81%");
  });

  it("keeps a measured zero confidence distinct from an absent one", async () => {
    // 0% means "looked and had no conviction" — a real, meaningful reading.
    // "—" means never measured. Conflating them is the defect.
    respondWith(envelope(0, 0));
    const { container } = await renderPage();

    expect(container.textContent).toContain("Avg conf: 0%");
  });
});