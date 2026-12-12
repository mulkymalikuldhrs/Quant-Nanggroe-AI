// @vitest-environment jsdom
/**
 * Scheduler page — envelope-honesty tests.
 *
 * Every payload below is copied verbatim from quant_nanggroe/api/routes/scheduler.py.
 * The point of each case is that a state the backend did NOT measure must not be
 * rendered as a measured zero / benign idle.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const getStatus = vi.hoisted(() => vi.fn());
const start = vi.hoisted(() => vi.fn());
const stop = vi.hoisted(() => vi.fn());
const triggerCycle = vi.hoisted(() => vi.fn());
const retryFlatten = vi.hoisted(() => vi.fn());
const getSessionFlatten = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  schedulerApi: {
    getStatus: () => getStatus(),
    start: (...a: unknown[]) => start(...a),
    stop: () => stop(),
    triggerCycle: (...a: unknown[]) => triggerCycle(...a),
    retryFlatten: () => retryFlatten(),
    getSessionFlatten: () => getSessionFlatten(),
  },
}));

import SchedulerPage from "../page";

// ── Real envelopes, routes/scheduler.py:15-28 ──────────────────────────
const NEVER_STARTED = { running: false, reason: "not started" };
const RUNNING = { running: true, interval_minutes: 15, symbols: ["EURUSD.vx", "XAUUSD.vx"] };
const HANDLER_THREW = { running: false, error: "no attribute '_default_scheduler'" };
const RUNNING_DYNAMIC = { running: true, interval_minutes: 5, symbols: null };

async function settle() {
  render(<SchedulerPage />);
  await waitFor(() => expect(getStatus).toHaveBeenCalled());
}

beforeEach(() => {
  vi.clearAllMocks();
  getStatus.mockResolvedValue(NEVER_STARTED);
  getSessionFlatten.mockResolvedValue({ boundary: null, flatten_attempted_for_boundary: false, runs: 0 });
  retryFlatten.mockResolvedValue({ status: "skipped", reason: "nothing unverifiable to re-attempt", flatten: {} });
});

describe("scheduler status envelope", () => {
  it("renders a never-started scheduler as Not started, using the backend reason", async () => {
    getStatus.mockResolvedValue(NEVER_STARTED);
    await settle();
    expect(await screen.findByText("Not started")).toBeTruthy();
    expect(screen.getByText(/not started/)).toBeTruthy();
  });

  it("renders a 200 carrying `error` as FAILED, never as an idle scheduler", async () => {
    // This is the whole exercise: routes/scheduler.py:27-28 swallows the exception
    // and returns HTTP 200 with running:false. That looks identical to "not started"
    getStatus.mockResolvedValue(HANDLER_THREW);
    await settle();
    expect(await screen.findByText("Failed")).toBeTruthy();
    expect(screen.queryByText("Not started")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("HTTP 200 carrying an error");
    // It must not be dressed as a stopped/idle job.
    expect(screen.queryByText("Stopped")).toBeNull();
  });

  it("renders a thrown request as failed and marks every field unread", async () => {
    getStatus.mockRejectedValue(new Error("NetworkError when attempting to fetch resource"));
    await settle();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("NetworkError");
    expect(alert.textContent).toContain("not zero and not idle");
    // Regression: a backend-down request used to fall through the badge chain to
    // "Stopped" — a healthy-looking amber state for a failed check. Found by
    // loading the page against a dead backend, not by a unit test.
    expect(screen.getByText("Unavailable")).toBeTruthy();
    expect(screen.queryByText("Stopped")).toBeNull();
    expect(screen.queryByText("Not started")).toBeNull();
  });

  it("renders a running scheduler with its measured interval and symbols", async () => {
    getStatus.mockResolvedValue(RUNNING);
    await settle();
    expect(await screen.findByText("Running")).toBeTruthy();
    expect(screen.getByText("15 min")).toBeTruthy();
    expect(screen.getByText("EURUSD.vx, XAUUSD.vx")).toBeTruthy();
  });

  it("distinguishes symbols:null (auto-discover) from symbols absent (not reported)", async () => {
    getStatus.mockResolvedValue(RUNNING_DYNAMIC);
    const { unmount } = render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    // null is a real mode: PipelineScheduler reads None as "discover from MT5".
    expect(await screen.findByText("auto-discover (MT5)")).toBeTruthy();
    unmount();

    // undefined means the field was never sent — must be an em dash, not a mode.
    getStatus.mockResolvedValue({ running: true, interval_minutes: 15 });
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalledTimes(2));
    // Scope cell only: interval is measured here, last-run/next-due are always blank.
    const jobsTable = screen.getByRole("table", { name: /scheduler jobs/i });
    // scope + last-run + next-due are all blank; interval is measured (15 min).
    expect(within(jobsTable).getAllByText("—")).toHaveLength(3);
    expect(within(jobsTable).getByText("15 min")).toBeTruthy();
  });

  it("renders last-run and next-due as not reported, never derived from the interval", async () => {
    // A "next due" computed from an unmeasured start would be a number the backend
    // never measured. Two em dashes are the honest answer.
    getStatus.mockResolvedValue(RUNNING);
    await settle();
    await screen.findByText("Running");
    const dashes = await screen.findAllByText("—");
    expect(await screen.findByText(/no scheduler endpoint returns a timestamp/i)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\d{2}:\d{2}:\d{2}/);
  });

  it("shows the measured interval but never a fake 0 when the field is absent", async () => {
    getStatus.mockResolvedValue({ running: true, symbols: ["EURUSD.vx"] });
    await settle();
    await screen.findByText("Running");
    const dashes = screen.getAllByText("—");
    expect(dashes.length).toBeGreaterThanOrEqual(3); // interval + last run + next due
    expect(screen.queryByText("0 min")).toBeNull();
  });
});

describe("scheduler control actions", () => {
  it("renders a start whose response has no status field as UNKNOWN, not as done", async () => {
    // A 200 with no verb proves nothing about whether the scheduler started.
    getStatus.mockResolvedValue(NEVER_STARTED);
    start.mockResolvedValue({});
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /start/i })).click();
    await waitFor(() => expect(start).toHaveBeenCalled());
    expect(await screen.findByText(/No status field in response/)).toBeTruthy();
    expect(screen.queryByText(/reported "started"/)).toBeNull();
  });

  it("renders status:error as a failure with the backend message", async () => {
    getStatus.mockResolvedValue(NEVER_STARTED);
    start.mockResolvedValue({ status: "error", error: "interval_minutes must be >= 1" });
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /start/i })).click();
    await waitFor(() => expect(start).toHaveBeenCalled());
    expect(await screen.findByText(/interval_minutes must be >= 1/)).toBeTruthy();
  });

  it("renders a 403 role-guard rejection as failed, not as a completed stop", async () => {
    getStatus.mockResolvedValue(RUNNING);
    stop.mockRejectedValue(new Error("API Error: 403 Forbidden"));
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /stop/i })).click();
    await waitFor(() => expect(stop).toHaveBeenCalled());
    expect(await screen.findByText(/403 Forbidden/)).toBeTruthy();
    expect(screen.queryByText(/reported "stopped"/)).toBeNull();
  });

  it("shows a measured zero success count as zero against a real total", async () => {
    getStatus.mockResolvedValue(RUNNING);
    // total:2, success_count:0 — a measured zero, must read as measured.
    triggerCycle.mockResolvedValue({
      total: 2,
      success_count: 0,
      results: [
        { symbol: "EURUSD.vx", success: false, signal: "hold", confidence: 0, reason: "no spread" },
        { symbol: "XAUUSD.vx", success: false, signal: "hold", confidence: 0, reason: "" },
      ],
    });
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /run one cycle/i })).click();
    await waitFor(() => expect(triggerCycle).toHaveBeenCalled());
    expect(await screen.findByText(/0 of 2 symbols succeeded/)).toBeTruthy();

    const table = screen.getByRole("table", { name: /last cycle results/i });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows.filter((r) => within(r).queryByText("failed"))).toHaveLength(2);
    expect(screen.queryByText("success")).toBeNull();
    // Empty reason is not reported, not blank.
    expect(within(rows[2]).getByText("—")).toBeTruthy();
  });

  it("reports an empty results array explicitly instead of rendering a blank list", async () => {
    getStatus.mockResolvedValue(RUNNING);
    triggerCycle.mockResolvedValue({ total: 0, success_count: 0, results: [] });
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /run one cycle/i })).click();
    await waitFor(() => expect(triggerCycle).toHaveBeenCalled());
    expect(await screen.findByText(/No per-symbol results returned/)).toBeTruthy();
  });
});

describe("session flatten — unread is not an empty book", () => {
  it("renders a 503 read as a failed read, not as 'nothing to flatten'", async () => {
    getStatus.mockResolvedValue(NEVER_STARTED);
    getSessionFlatten.mockRejectedValue(new Error("HTTP 503: kill switch not initialised — no session-flatten state"));
    await settle();
    expect(await screen.findByText(/session-flatten unread/)).toBeTruthy();
    expect(screen.queryByText(/^yes$/)).toBeNull();
  });

  it("renders a role refusal on retry as failed, never as a completed flatten", async () => {
    getStatus.mockResolvedValue(NEVER_STARTED);
    getSessionFlatten.mockResolvedValue({ boundary: null, flatten_attempted_for_boundary: false, runs: 0 });
    retryFlatten.mockRejectedValue(new Error("HTTP 403: Trader+ role required to retry flatten"));
    render(<SchedulerPage />);
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    (await screen.findByRole("button", { name: /retry flatten/i })).click();
    await waitFor(() => expect(retryFlatten).toHaveBeenCalled());
    expect(await screen.findByText(/403: Trader\+ role required/)).toBeTruthy();
    expect(screen.queryByText(/Backend reported "flattened"/)).toBeNull();
  });
});

describe("competing scheduler loops", () => {
  it("does not claim which loop is active — the backend never reports it", async () => {
    getStatus.mockResolvedValue(RUNNING);
    await settle();
    await screen.findByText("Running");
    const text = document.body.textContent ?? "";
    // The page must state that active-loop is unrepresented, not assert one is live.
    expect(text).toContain("which one is live is not reported");
    expect(text).toContain("run_batch");
    expect(text).toContain("pipeline.run()");
    // And it must not render a badge naming a winning loop.
    expect(text).not.toMatch(/candle scheduler (is )?active/i);
  });
});