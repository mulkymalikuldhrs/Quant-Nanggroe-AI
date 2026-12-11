// @vitest-environment jsdom
/**
 * Regression guard for the EventStream WebSocket auth bug.
 *
 * History: EventStream once connected via getWsBaseUrl(), which does NOT append
 * the auth token. The backend rejects an unauthenticated socket with 403, so the
 * live event stream silently never connected. The fix was to await buildWsUrl().
 *
 * The component holds the url in state, starting as "" and resolving to the
 * authenticated url asynchronously. So the invariant is NOT "the first call is
 * authenticated" - it is that no call EVER uses the unauthenticated base url,
 * and that it settles on the authenticated one.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";

const AUTH_URL = "ws://localhost:8000/api/ws/stream?token=REAL_TOKEN";
const BARE_URL = "ws://localhost:8000/api/ws/stream";

const h = vi.hoisted(() => ({
  buildWsUrl: vi.fn(async () => "PLACEHOLDER"),
  getWsBaseUrl: vi.fn(() => "PLACEHOLDER"),
  useWebSocket: vi.fn(),
}));

vi.mock("@/lib/websocket", () => ({
  buildWsUrl: h.buildWsUrl,
  getWsBaseUrl: h.getWsBaseUrl,
  useWebSocket: h.useWebSocket,
}));

import EventStream from "@/components/control/EventStream";

/** Every url the component ever handed to useWebSocket, in call order. */
const urlsSeen = () => h.useWebSocket.mock.calls.map((c) => c[0] as string);

describe("EventStream websocket auth", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.buildWsUrl.mockResolvedValue(AUTH_URL);
    h.getWsBaseUrl.mockReturnValue(BARE_URL);
    h.useWebSocket.mockReturnValue({});
  });

  it("never connects using the unauthenticated base url", async () => {
    render(<EventStream />);
    await waitFor(() => expect(h.buildWsUrl).toHaveBeenCalled());

    // The whole point of the fix: the unauthenticated helper is never used.
    expect(h.getWsBaseUrl).not.toHaveBeenCalled();

    // And no url handed to the socket is the bare, token-less base.
    expect(urlsSeen().filter(Boolean)).not.toContain(BARE_URL);
  });

  it("settles on the authenticated url containing the token", async () => {
    render(<EventStream />);
    await waitFor(() =>
      expect(urlsSeen().some((u) => u.includes("token=REAL_TOKEN"))).toBe(true),
    );
    // The last url handed over is the authenticated one.
    expect(urlsSeen().at(-1)).toBe(AUTH_URL);
  });

  it("does not fall back to a bare url when the token lookup fails", async () => {
    h.buildWsUrl.mockRejectedValue(new Error("no token"));
    render(<EventStream />);

    // The component should report the failure rather than silently falling back
    // to an unauthenticated socket.
    await waitFor(() => expect(screen.getByText(/token unavailable/i)).toBeTruthy());
    expect(urlsSeen().filter(Boolean)).not.toContain(BARE_URL);
  });
});

describe("EventStream message rendering", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.buildWsUrl.mockResolvedValue(AUTH_URL);
    h.useWebSocket.mockReturnValue({});
  });

  it("renders messages delivered over the socket", async () => {
    let onMessage: ((d: unknown) => void) | null = null;
    h.useWebSocket.mockImplementation((_url: string, opts: { onMessage?: (d: unknown) => void }) => {
      onMessage = opts?.onMessage ?? null;
      return {};
    });

    render(<EventStream />);
    await waitFor(() => expect(onMessage).toBeTruthy());

    await act(async () => { onMessage?.({ level: "info", message: "risk check passed" }); });

    await waitFor(() => expect(screen.getByText(/risk check passed/i)).toBeTruthy());
  });

  it("survives a malformed payload and still accepts the next valid one", async () => {
    let onMessage: ((d: unknown) => void) | null = null;
    h.useWebSocket.mockImplementation((_url: string, opts: { onMessage?: (d: unknown) => void }) => {
      onMessage = opts?.onMessage ?? null;
      return {};
    });

    render(<EventStream />);
    await waitFor(() => expect(onMessage).toBeTruthy());

    // Must not throw - this is a live operator surface.
    await act(async () => { onMessage?.(null); });
    await act(async () => { onMessage?.(undefined); });
    await act(async () => { onMessage?.({ unexpected: { deeply: ["nested"] } }); });

    await act(async () => { onMessage?.({ level: "info", message: "still alive" }); });
    await waitFor(() => expect(screen.getByText(/still alive/i)).toBeTruthy());
  });
});
