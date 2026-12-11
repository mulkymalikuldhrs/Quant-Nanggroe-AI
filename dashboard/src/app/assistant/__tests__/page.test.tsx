// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
import { render, screen, waitFor, act } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import AssistantPage from "../page";

const chat = vi.hoisted(() => vi.fn());
const chatLlm = vi.hoisted(() => vi.fn());
const streamChat = vi.hoisted(() => vi.fn());

// The real ApiError is needed for the page's `instanceof ApiError` narrowing —
// a plain mock object would take the "unknown error" branch and never reach the
// 501 handling. So it is re-implemented rather than replaced. Declared inside
// `vi.hoisted` because `vi.mock` is hoisted above module-level `class` bodies.
const { MockApiError } = vi.hoisted(() => {
  class MockApiError extends Error {
    status: number;
    body: unknown;
    retryable: boolean;
    constructor(message: string, status: number, body: unknown, retryable = false) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.body = body;
      this.retryable = retryable;
    }
  }
  return { MockApiError };
});

vi.mock("@/lib/api-client", () => ({
  assistantApi: {
    chat: (...a: unknown[]) => chat(...a),
    chatLlm: (...a: unknown[]) => chatLlm(...a),
  },
  streamAssistantChat: (...a: unknown[]) => streamChat(...a),
  ApiError: MockApiError,
}));

/** Envelope copied verbatim from assistant.py:294-298. Note what is NOT
 *  there: model, usage, latency_ms, cost_usd, is_mock. The provider computes
 *  all five and the route drops them. */
const LLM_REPLY = {
  reply: "Net P&L is +412.55 across 18 trades.",
  intent: "llm",
  source: "nim",
};

/** assistant.py:184-197 — the literal rule-router help text. */
const ROUTER_REPLY = {
  reply: "🤖 QNA Assistant Commands:\n\n  status / pnl       → System status + P&L",
  intent: "help",
};

const noModelBackend = () =>
  new MockApiError(
    "Server error (501).",
    501,
    { detail: "LLM backend unavailable: NIM provider: all backends failed. Use rule-based /chat." },
  );

async function type(input: HTMLElement, value: string) {
  await act(async () => {
    // React 19 + testing-library: set the value through the native setter so the
    // onChange handler actually fires.
    const setter = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype, "value",
    )!.set!;
    setter.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

async function click(name: RegExp) {
  await act(async () => {
    screen.getByRole("button", { name }).click();
  });
}

async function sendOnStream(text: string) {
  const view = render(<AssistantPage />);
  const input = screen.getByLabelText("Message") as HTMLInputElement;
  await act(async () => { input.focus(); });
  await type(input, text);
  await click(/^stream$/i);
  return view;
}

async function sendOnModel(text: string) {
  const view = render(<AssistantPage />);
  const input = screen.getByLabelText("Message") as HTMLInputElement;
  await act(async () => { input.focus(); });
  await type(input, text);
  await click(/^model$/i);
  return view;
}

describe("/assistant — real server-sent streaming", () => {
  beforeEach(() => {
    chat.mockReset();
    chatLlm.mockReset();
    streamChat.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders each delta as it arrives, before any terminal frame", async () => {
    // The central claim. After the FIRST delta and with the stream still open,
    // exactly the text the server sent so far is on screen. A page that
    // buffered the whole reply could not pass this; neither could one that
    // paced a pre-known string out on a timer.
    // The stream stays OPEN: only the first delta has been delivered and no
    // terminal frame has been sent. Nothing is pre-scripted behind the page.
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({ type: "delta", text: "Net " });
    });
    await sendOnStream("what is the P&L");

    expect(screen.getByText(/Net\s*$/)).toBeTruthy();
    // Still mid-stream: the caret is shown and the turn is marked streaming.
    expect(screen.getAllByText(/streaming/).length).toBeGreaterThan(0);
    // The stream has NOT ended, so the elapsed time must not be presented as a
    // completed measurement and no terminal state may be claimed.
    // The turn must still read as IN PROGRESS, not as a finished reply.
    expect(screen.queryByText(/model \(streamed\)/)).toBeNull();
    // Exactly one frame has been received so far — the count is a live
    // measurement of the wire, not a precomputed total.
    expect(screen.getByText("1 deltas received")).toBeTruthy();
  });

  it("concatenates deltas in arrival order into one turn", async () => {
    streamChat.mockImplementation(async (_m, _h, cb) => {
      for (const t of ["Net ", "P&L ", "is ", "+412.55", "."]) {
        await cb({ type: "delta", text: t });
      }
      await cb({ type: "done" });
    });
    await sendOnStream("what is the P&L");

    await waitFor(() => screen.getByText(/Net P&L is \+412\.55\./));
    // One turn, not one node per fragment.
    expect(screen.getAllByText(/Net P&L is \+412\.55\./)).toHaveLength(1);
    // And it reports how many frames actually came off the wire.
    expect(screen.getAllByText(/deltas received/).length).toBeGreaterThan(0);
  });

  it("shows nothing before the server sends its first delta", async () => {
    // A streaming page must not invent a placeholder reply. With the stream
    // open and silent, the turn exists but carries no text at all.
    let release: () => void = () => {};
    streamChat.mockImplementation(
      () => new Promise<void>((res) => { release = res; }),
    );
    await sendOnStream("what is the P&L");

    await waitFor(() => expect(screen.getAllByText(/streaming/).length).toBeGreaterThan(0));
    expect(screen.queryByText(/Net P&L/)).toBeNull();
    await act(async () => { release(); });
  });

  it("is not paced by a client-side timer", async () => {
    // The falsifiable canary. A simulated-typing implementation reveals text
    // behind setTimeout/setInterval; with fake timers installed and NEVER
    // advanced, such a page would sit forever showing nothing. Delivering
    // frames directly must render immediately regardless.
    vi.useFakeTimers();
    try {
      streamChat.mockImplementation(async (_m, _h, cb) => {
        await cb({ type: "delta", text: "P&L is " });
        await cb({ type: "delta", text: "+412.55" });
        await cb({ type: "done" });
      });
      render(<AssistantPage />);
      const input = screen.getByLabelText("Message") as HTMLInputElement;
      await type(input, "what is the P&L");
      await click(/^stream$/i);
      // No vi.advanceTimersByTime / runAllTimers — deliberately.
      expect(screen.getByText(/P&L is \+412\.55/)).toBeTruthy();
    } finally {
      vi.useRealTimers();
    }
  });

  it("sends only the last 8 prior turns, matching what the backend reads", async () => {
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({ type: "delta", text: "ok" });
      await cb({ type: "done" });
    });
    render(<AssistantPage />);
    const input = screen.getByLabelText("Message") as HTMLInputElement;
    for (let i = 0; i < 5; i++) {
      await type(input, `q${i}`);
      await click(/^stream$/i);
    }
    const lastCall = streamChat.mock.calls.at(-1) as unknown as [string, { role: string }[]];
    // assistant.py:283 takes body.history[-8:]; the page must not over-send
    // and imply more recall than the model gets.
    expect(lastCall[0]).toBe("q4");
    expect(lastCall[1]).toHaveLength(8);
  });
});

describe("/assistant — provider unavailable vs real error", () => {
  beforeEach(() => {
    chat.mockReset();
    chatLlm.mockReset();
    streamChat.mockReset();
  });

  it("shows an unreachable provider as unavailable, with no invented reply", async () => {
    // The route's error frame. Nothing may be rendered as a model answer.
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({
        type: "error",
        error: "stream failed: NIM provider: all streaming backends failed",
      });
    });
    await sendOnStream("what is the P&L");

    await waitFor(() => screen.getByText(/all streaming backends failed/));
    // Labelled as a failure, and never dressed as a reply.
    expect(screen.getAllByText(/stream failed/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Net P&L/)).toBeNull();
    // The streaming tile reports unavailability rather than a fake zero.
    expect(screen.getByText(/unavailable/)).toBeTruthy();
  });

  it("surfaces the server's status frame verbatim when no backend exists", async () => {
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({ type: "status", detail: "no model backend: no API key" });
      await cb({ type: "error", error: "LLM backend unavailable: no API key" });
    });
    await sendOnStream("what is the P&L");

    await waitFor(() => screen.getByText(/no model backend: no API key/));
  });

  it("keeps deltas already received when the stream dies mid-flight", async () => {
    // The partial text was REALLY sent and is not retracted — but it is never
    // presented as a finished reply.
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({ type: "delta", text: "Net P&L is +412.55" });
      await cb({ type: "error", error: "connection reset" });
    });
    await sendOnStream("what is the P&L");

    await waitFor(() => screen.getByText(/connection reset/));
    expect(screen.getAllByText(/deltas received/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Net P&L is \+412\.55/)).toBeTruthy();
    expect(screen.getAllByText(/stream failed/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/1 deltas received/).length).toBeGreaterThan(0);
  });

  it("reports a stream that never opened as a request failure", async () => {
    // No route / proxy down — different from a stream that started and failed.
    streamChat.mockRejectedValue(new MockApiError("Stream request failed (404).", 404, null));
    await sendOnStream("what is the P&L");

    await waitFor(() => screen.getByText(/The request failed\./));
    // A stream that never opened must not still be presented as in progress.
    expect(screen.queryByText(/^streaming$/)).toBeNull();
  });

  it("retries a failed stream on the stream endpoint, not the buffered one", async () => {
    streamChat.mockImplementation(async (_m, _h, cb) => {
      await cb({ type: "error", error: "connection reset" });
    });
    await sendOnStream("what is the P&L");
    await waitFor(() => expect(screen.getAllByText(/stream failed/).length).toBeGreaterThan(0));

    await click(/retry on model/i);
    // Still a stream — a retry must not silently downgrade to the buffered path.
    expect(streamChat.mock.calls.length).toBe(2);
    expect(chatLlm).not.toHaveBeenCalled();
  });

  it("declares the streaming capability rather than implying it", async () => {
    render(<AssistantPage />);
    expect(screen.getAllByText(/text\/event-stream/i).length).toBeGreaterThan(0);
    // The honest framing is kept: the page says it renders only what the
    // server sends, and that a dead backend is reported as a failure.
    expect(screen.getByText(/only after the server sends it/i)).toBeTruthy();
  });
});

describe("/assistant — measurement discipline", () => {
  beforeEach(() => {
    chat.mockReset();
    chatLlm.mockReset();
    streamChat.mockReset();
  });

  it("renders 501 on the buffered path as a measurement, not a silent fallback", async () => {
    chatLlm.mockRejectedValue(noModelBackend());
    await sendOnModel("what is the P&L");

    // The backend's own sentence is surfaced verbatim.
    expect(screen.getByText(/LLM backend unavailable/)).toBeTruthy();
    // It is NOT dressed up as a transport failure.
    expect(screen.queryByText(/^Request failed —/)).toBeNull();
    // And critically: the router must NOT have been silently substituted.
    expect(chat).not.toHaveBeenCalled();
  });

  it("labels a router answer as the router, never as the model", async () => {
    chat.mockResolvedValue(ROUTER_REPLY);
    render(<AssistantPage />);
    const input = screen.getByLabelText("Message") as HTMLInputElement;
    await type(input, "help");
    await click(/^router$/i);

    await waitFor(() =>
      expect(screen.getByText(/QNA Assistant Commands/)).toBeTruthy(),
    );
    expect(screen.getAllByText(/intent router/).length).toBeGreaterThan(0);
    expect(screen.queryAllByText(/^model$/)).toHaveLength(0);
    expect(chatLlm).not.toHaveBeenCalled();
  });

  it("renders a dash, not a zero, for telemetry the backend computes but never sends", async () => {
    const view = render(<AssistantPage />);
    // model / usage / latency_ms / cost_usd are dropped by assistant.py:294-298.
    // They are ABSENT from the wire, so the tile must not claim a measurement.
    expect(view.container.textContent).toContain("not sent");
    expect(view.container.textContent).not.toMatch(/Model telemetry\s*0/);
  });

  it("reports a real failed request as failed", async () => {
    chatLlm.mockRejectedValue(new MockApiError("Server error (503).", 503, null, true));
    await sendOnModel("what is the P&L");
    expect(screen.getByText(/Request failed — Server error \(503\)/)).toBeTruthy();
  });
});
