// @vitest-environment jsdom
/**
 * Events page — the empty / absent / failed distinction.
 *
 * The failure this guards against: a blank list that reads like "nothing happened".
 * Every assertion below checks that an unmeasured or undelivered state is LABELLED,
 * not silently rendered as absence of events.
 *
 * Payloads are copied verbatim from quant_nanggroe/api/routes/ws.py and
 * quant_nanggroe/api/routes/security.py.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  buildWsUrl: vi.fn(async () => "ws://localhost:8000/api/ws/stream?token=T"),
  useWebSocket: vi.fn(() => ({
    isConnected: false,
    connectionError: null as string | null,
    subscribe: vi.fn(),
  })),
  getEvents: vi.fn(),
}));

vi.mock("@/lib/websocket", () => ({
  buildWsUrl: h.buildWsUrl,
  useWebSocket: h.useWebSocket,
}));

vi.mock("@/lib/api-client", () => ({
  // The page calls securityApi.getEvents(); it declares the real envelope.
  securityApi: {
    getEvents: () => h.getEvents(),
  },
  apiRequest: (endpoint: string) => {
    if (endpoint !== "/api/security/events") {
      throw new Error(`unexpected endpoint: ${endpoint}`);
    }
    return h.getEvents();
  },
}));

import EventsPage from "../page";

/** Drive a fake socket: returns the options so the test can feed messages in. */
function socket(opts: { connected?: boolean; error?: string | null } = {}) {
  const rec = {
    isConnected: opts.connected ?? true,
    connectionError: opts.error ?? null,
    subscribe: vi.fn(),
    send: vi.fn(),
  };
  h.useWebSocket.mockReturnValue(rec as never);
  return rec;
}

function emit(msg: unknown) {
  const calls = h.useWebSocket.mock.calls as unknown as [
    string,
    { onMessage?: (d: unknown) => void },
  ][];
  const opts = calls.at(-1)?.[1];
  opts?.onMessage?.(msg);
}

// Real envelopes.
// security.py:38 — AuditLogger absent.
// security.py:54 — AuditLogger attached, zero entries.
const AUDIT_UNMEASURED = { events: [], total: 0, source: "none" };
const AUDIT_MEASURED_EMPTY = { events: [], total: 0, source: "audit_logger" };

beforeEach(() => {
  vi.clearAllMocks();
  h.buildWsUrl.mockResolvedValue("ws://localhost:8000/api/ws/stream?token=T");
  h.useWebSocket.mockReturnValue({
    isConnected: true,
    connectionError: null,
    subscribe: vi.fn(),
    send: vi.fn(),
  } as never);
  h.getEvents.mockResolvedValue(AUDIT_MEASURED_EMPTY);
});

describe("audit feed — three distinct empty states", () => {
  it("renders source:none as NOT MEASURED, not as an empty log", async () => {
    // security.py:37-38 returns this when no AuditLogger is attached. An
    // unconnected logger is not a logger that recorded nothing.
    h.getEvents.mockResolvedValue(AUDIT_UNMEASURED);
    render(<EventsPage />);
    const el = await screen.findByTestId("audit-unmeasured");
    expect(el.textContent).toContain("Not measured");
    // The rendered prose quotes the literal source value the backend returned.
    expect(el.textContent).toContain('source: "none"');
    expect(screen.queryByTestId("audit-empty")).toBeNull();
  });

  it("renders an attached-but-empty logger as measured and empty", async () => {
    h.getEvents.mockResolvedValue(AUDIT_MEASURED_EMPTY);
    render(<EventsPage />);
    const el = await screen.findByTestId("audit-empty");
    expect(el.textContent).toContain("No events reported");
    expect(el.textContent).toContain("total: 0");
    expect(within(el).queryByText("Not measured")).toBeNull();
    expect(screen.queryByTestId("audit-unmeasured")).toBeNull();
  });

  it("renders a failed audit request as failed, never as zero events", async () => {
    h.getEvents.mockRejectedValue(new Error("API Error: 503 Service Unavailable"));
    render(<EventsPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("503 Service Unavailable");
    // Neither "no events" nor "not measured" — the request outcome is unknown.
    expect(screen.queryByTestId("audit-empty")).toBeNull();
    expect(screen.queryByTestId("audit-unmeasured")).toBeNull();
    expect(screen.getByText(/Not loaded — request failed/)).toBeTruthy();
  });

  it("renders measured rows and shows absent fields as em dashes", async () => {
    h.getEvents.mockResolvedValue({
      events: [
        {
          id: "a1",
          type: "risk",
          severity: "critical",
          message: "kill switch engaged",
          timestamp: "2026-09-30T10:00:00Z",
          detail: "",
          agent: "risk",
        },
      ],
      total: 1,
      source: "audit_logger",
    });
    render(<EventsPage />);
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(within(rows[1]).getByText("critical")).toBeTruthy();
    // detail is "" — absent, not measured-empty.
    expect(within(rows[1]).getByText("—")).toBeTruthy();
  });
});

describe("websocket feed — empty is not success", () => {
  it("says 'no events reported' when connected but nothing arrived", async () => {
    socket({ connected: true });
    render(<EventsPage />);
    const el = await screen.findByTestId("stream-empty");
    expect(el.textContent).toContain("No events reported");
    // Crucially it must NOT read as a clean, quiet system.
    expect(el.textContent).toContain("not a healthy quiet market");
    expect(screen.getByText("Connected · no events")).toBeTruthy();
  });

  it("says the stream is not connected rather than showing an empty feed", async () => {
    socket({ connected: false, error: "Disconnected (code: 4001). Reconnecting in 1s..." });
    render(<EventsPage />);
    const el = await screen.findByTestId("stream-empty");
    expect(el.textContent).toContain("stream not connected");
    expect(el.textContent).toContain("Nothing below this point is measured");
    // The failure banner must state that empty ≠ nothing happened.
    expect(screen.getByRole("alert").textContent).toContain("NOT evidence that nothing happened");
  });

  it("reports an auth token failure as failed, not as an idle stream", async () => {
    h.buildWsUrl.mockRejectedValue(new Error("WS auth token unavailable"));
    socket({ connected: false, error: "WS authentication failed" });
    render(<EventsPage />);
    expect(await screen.findByText("Auth failed")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("WS auth token unavailable");
  });
});

describe("websocket payload rendering — real ws.py shapes", () => {
  it("renders regime.available:false as NOT REPORTED, not as a neutral reading", async () => {
    // ws.py:241 sets available:false when neither market_engine nor risk_mgr is
    // available. Rendering that as "neutral" would be reporting a fabricated calm.
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({
      timestamp: "2026-09-30T10:00:00+00:00",
      regime: { market: "neutral", regime_score: 0.5, available: false },
    });
    const line = await screen.findByText(/NOT REPORTED — no regime source/);
    expect(line.textContent).toContain("regime=neutral");
  });

  it("renders the real risk fields, not the mismatched WSMessage fields", async () => {
    // ws.py:341-347 emits kill_switch_active/daily_pnl/drawdown.
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({
      timestamp: "2026-09-30T10:00:01+00:00",
      risk: { kill_switch_active: true, daily_pnl: 0, drawdown: 0.0123 },
    });
    const line = await screen.findByText(/kill_switch=true/);
    // daily_pnl:0 is MEASURED zero and must render as 0, not as an em dash.
    expect(line.textContent).toContain("daily_pnl=0");
    expect(line.textContent).toContain("drawdown=0.0123");
  });

  it("renders a candle-close event from the real bus payload", async () => {
    // candle_scheduler.py:598-609 publish shape.
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({
      type: "candle",
      data: {
        id: "EURUSD.vx:M15:2026-09-30T10:00:00",
        type: "trade",
        symbol: "EURUSD.vx",
        timeframe: "M15",
        signal: "buy",
        confidence: 0.82,
        traded: true,
        duration_ms: 431.2,
        error: "",
        timestamp: "2026-09-30T10:00:00",
      },
    });
    const line = await screen.findByText(/EURUSD\.vx · M15/);
    expect(line.textContent).toContain("conf=0.82");
    expect(line.textContent).toContain("traded=true");
    expect(screen.getByText("candle")).toBeTruthy();
    // Once events exist, the empty state is gone.
    expect(screen.queryByTestId("stream-empty")).toBeNull();
  });

  it("surfaces an error carried on a candle event rather than dropping it", async () => {
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({
      type: "candle",
      data: {
        symbol: "XAUUSD.vx",
        timeframe: "H1",
        signal: "hold",
        confidence: 0,
        traded: false,
        error: "MT5 not connected",
        timestamp: "2026-09-30T10:05:00",
      },
    });
    const line = await screen.findByText(/error=MT5 not connected/);
    // confidence:0 is a measured zero.
    expect(line.textContent).toContain("conf=0.00");
  });

  it("renders a heartbeat as a heartbeat, not as a market event", async () => {
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({ type: "ping" });
    expect(await screen.findByText("heartbeat")).toBeTruthy();
    // The footer must warn that the line count is not an event count.
    expect(screen.getByText(/not an event count/)).toBeTruthy();
  });

  it("renders a subscription receipt with the confirmed channels", async () => {
    socket({ connected: true });
    render(<EventsPage />);
    await screen.findByTestId("stream-empty");
    emit({ type: "subscription", status: "confirmed", channels: ["candles", "risk"], symbols: [] });
    const line = await screen.findByText(/confirmed — channels: candles, risk/);
    expect(line.textContent).toContain("symbols: none (empty list from server)");
  });
});