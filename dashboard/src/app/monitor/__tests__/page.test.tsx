// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import MonitorPage from "../page";

const getSummary = vi.hoisted(() => vi.fn());
const getSystemHealth = vi.hoisted(() => vi.fn());
const getDoctor = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  monitorApi: {
    getSummary: () => getSummary(),
    getAudit: async () => [],
    getTradeMonitor: async () => ({}),
  },
  healthApi: { getSystemHealth: () => getSystemHealth() },
  systemApi: { getDoctor: () => getDoctor() },
}));

// ── Fixtures, copied field-for-field from the handlers ───────────────
// routes/monitor.py::health()   -> { status, daemon_pid, state, timestamp }
// routes/monitor.py::risk()     -> { drawdown, kill_switch_active, overall_status, state_file, timestamp }
// routes/monitor.py::pnl()      -> { total_pnl, last_24h, last_7d, total_cycles, timestamp }
// routes/monitor.py::metrics()  -> { metrics: MetricSnapshot | null, timestamp }
// routes/monitor.py::regime()   -> { regime: string | null, timestamp }
// app.py::health_check()        -> { status, startup_complete, kill_switch_active,
//                                     kill_switch_reason, trading_permitted,
//                                     trading_permission_reason, execution_backend }

const HEALTHY = {
  status: "healthy",
  startup_complete: "True",
  service: "quant-nanggroe-ai",
  kill_switch_active: false,
  kill_switch_reason: "",
  trading_permitted: true,
  trading_permission_reason: "OOS_VALIDATED",
  execution_backend: "mt5",
};

function summary(over: Record<string, unknown> = {}) {
  return {
    health: {
      status: "healthy",
      daemon_pid: "4821",
      state: {
        timestamp: "2026-09-22T09:05:07.723319Z",
        total_value: 1000,
        cash_balance: 990,
        positions_count: 1,
        daily_pnl: 12.5,
        weekly_pnl: -3.25,
        drawdown: 0.01,
        regime: "ranging",
      },
      timestamp: "2026-09-22T09:05:08Z",
    },
    metrics: {
      metrics: {
        execution_latency_ms: 40.0,
        error_rate: 0.0,
        signal_freshness_sec: 12.5,
        pnl_per_cycle: 0.5,
        risk_score: 0.1,
        correlation: 0.25,
        system_health: 0.94,
        cycle_count: 7,
        timestamp: "2026-09-22T09:05:00+00:00",
      },
      timestamp: "2026-09-22T09:05:08Z",
    },
    pnl: { total_pnl: 25.0, last_24h: 12.5, last_7d: -3.25, total_cycles: 7, timestamp: "2026-09-22T09:05:08Z" },
    regime: { regime: "trending", timestamp: "2026-09-22T09:05:08Z" },
    risk: {
      drawdown: { current: 0.01, max: 0.04 },
      kill_switch_active: false,
      overall_status: "nominal",
      state_file: "paper_state/state.json",
      timestamp: "2026-09-22T09:05:08Z",
    },
    timestamp: "2026-09-22T09:05:08Z",
    ...over,
  };
}

async function settle(h: Record<string, unknown> | Error, s: unknown = summary()) {
  if (h instanceof Error) getSystemHealth.mockRejectedValue(h);
  else getSystemHealth.mockResolvedValue(h);
  getSummary.mockResolvedValue(s);
  render(<MonitorPage />);
  await waitFor(() => expect(getSystemHealth).toHaveBeenCalled());
  await waitFor(() => expect(getSummary).toHaveBeenCalled());
}

// The gate panels are compared on their whole textContent: a shut gate must
// not merely contain the word "SHUT" while also still reading "TRADING PERMITTED".
const gateText = async (testId: string) => (await screen.findByTestId(testId)).textContent ?? "";

describe("monitor page — the trading gate", () => {
  beforeEach(() => {
    getSummary.mockReset();
    getSystemHealth.mockReset();
    getDoctor.mockReset();
    getDoctor.mockResolvedValue({ ok: true, finding_count: 0, auto_fixable_count: 0, findings: [], available_fixes: [], market_calendar: null, timestamp: "2026-09-22T09:05:08Z" });
  });

  it("renders the gate as SHUT with the backend reason when trading is denied", async () => {
    await settle({
      ...HEALTHY,
      status: "halted_no_validated_edge",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });

    const gate = await gateText("permission-gate");
    expect(gate).toContain("TRADING NOT PERMITTED");
    expect(gate).toContain("SHUT");
    expect(gate).toContain("NO_STRATEGY_VALIDATED");
    expect(gate).not.toContain("TRADING PERMITTED");
  });

  it("treats an ABSENT trading_permitted as unknown, never as permitted", async () => {
    const { trading_permitted, trading_permission_reason, ...noGate } = HEALTHY;
    void trading_permitted;
    void trading_permission_reason;
    await settle({ ...noGate, status: "degraded" });

    const gate = await gateText("permission-gate");
    expect(gate).toContain("PERMISSION UNKNOWN");
    expect(gate).not.toContain("TRADING PERMITTED");
    expect(gate).not.toContain("TRADING NOT PERMITTED");
  });

  it("reports an UNKNOWN gate when /health fails, not a shut or open one", async () => {
    await settle(new Error("network down"));

    const gate = await gateText("permission-gate");
    expect(gate).toContain("PERMISSION UNKNOWN");
    expect(gate).not.toContain("TRADING NOT PERMITTED");
    expect(gate).not.toContain("TRADING PERMITTED");
    expect(await screen.findByText(/GET \/health failed/)).toBeTruthy();
  });

  it("says the kill switch is ACTIVE, with its reason, when it is engaged", async () => {
    await settle({ ...HEALTHY, status: "degraded", kill_switch_active: true, kill_switch_reason: "DAILY_LOSS_LIMIT" });

    const ks = await gateText("kill-switch");
    expect(ks).toContain("KILL SWITCH ACTIVE");
    expect(ks).toContain("HALT");
    expect(ks).toContain("DAILY_LOSS_LIMIT");
  });

  it("says the kill switch is NOT ACTIVE only on an explicit false", async () => {
    await settle(HEALTHY);

    const ks = await gateText("kill-switch");
    expect(ks).toContain("KILL SWITCH NOT ACTIVE");
    expect(ks).toContain("OFF");
  });

  it("reports an UNKNOWN kill switch when /health fails", async () => {
    await settle(new Error("network down"));

    const ks = await gateText("kill-switch");
    expect(ks).toContain("KILL SWITCH UNKNOWN");
    expect(ks).not.toContain("KILL SWITCH ACTIVE");
    expect(ks).not.toContain("KILL SWITCH NOT ACTIVE");
  });
});

describe("monitor page — failure is never empty-and-healthy", () => {
  beforeEach(() => {
    getSummary.mockReset();
    getSystemHealth.mockReset();
    getDoctor.mockReset();
    getDoctor.mockResolvedValue({ ok: true, finding_count: 0, auto_fixable_count: 0, findings: [], available_fixes: [], market_calendar: null, timestamp: "2026-09-22T09:05:08Z" });
  });

  it("renders a failed /api/monitor/summary as failed, and keeps the gate verdict", async () => {
    getSummary.mockRejectedValue(new Error("502"));
    getSystemHealth.mockResolvedValue(HEALTHY);
    render(<MonitorPage />);

    await waitFor(() => expect(getSummary).toHaveBeenCalled());
    expect(await screen.findByText(/GET \/api\/monitor\/summary failed/)).toBeTruthy();
    expect(await screen.findByTestId("degradation-count")).toHaveProperty("textContent", "1");
    // A failed monitor pane must not poison a genuinely healthy root gate...
    expect(await gateText("permission-gate")).toContain("TRADING PERMITTED");
    // ...nor leave the failed pane reading as an idle, zero-degradation engine.
    expect(screen.queryByText(/No degradation reported/)).toBeNull();
  });

  it("renders every unreadable monitor metric as an em dash, not as zero", async () => {
    // state.json missing: monitor/risk returns null drawdown and null
    // kill_switch_active with overall_status "state_unavailable".
    await settle(HEALTHY, {
      health: { status: "degraded", daemon_pid: null, state: {}, timestamp: "2026-09-22T09:05:08Z" },
      metrics: { metrics: null, timestamp: "2026-09-22T09:05:08Z" },
      pnl: { total_pnl: 0.0, last_24h: 0.0, last_7d: 0.0, total_cycles: 0, timestamp: "2026-09-22T09:05:08Z" },
      regime: { regime: null, timestamp: "2026-09-22T09:05:08Z" },
      risk: {
        drawdown: { current: null, max: null },
        kill_switch_active: null,
        overall_status: "state_unavailable",
        state_file: "paper_state/state.json",
        timestamp: "2026-09-22T09:05:08Z",
      },
    });

    expect(await screen.findByTestId("drawdown-current")).toHaveProperty("textContent", "—");
    expect(screen.getByTestId("drawdown-max")).toHaveProperty("textContent", "—");
    expect(screen.getByTestId("metric-system-health")).toHaveProperty("textContent", "—");
    expect(screen.getByTestId("total-value")).toHaveProperty("textContent", "—");
    expect(screen.getByTestId("positions-count")).toHaveProperty("textContent", "—");
  });

  it("renders a genuinely measured zero as 0 and flags the unmeasured totals", async () => {
    await settle(HEALTHY, {
      pnl: { total_pnl: 0.0, last_24h: 0.0, last_7d: 0.0, total_cycles: 0, timestamp: "2026-09-22T09:05:08Z" },
    });

    expect(await screen.findByTestId("total-cycles")).toHaveProperty("textContent", "0");
    // zero cycles recorded is not a flat account — it is an unmeasured one.
    expect(await screen.findByText(/totals below are unmeasured, not flat/)).toBeTruthy();
  });

  it("raises a degradation for a missing daemon PID, a missing state file and a missing snapshot", async () => {
    await settle(HEALTHY, {
      health: { status: "degraded", daemon_pid: null, state: {}, timestamp: "2026-09-22T09:05:08Z" },
      metrics: { metrics: null, timestamp: "2026-09-22T09:05:08Z" },
      pnl: { total_pnl: 0.0, last_24h: 0.0, last_7d: 0.0, total_cycles: 3, timestamp: "2026-09-22T09:05:08Z" },
      regime: { regime: "ranging", timestamp: "2026-09-22T09:05:08Z" },
      risk: {
        drawdown: { current: null, max: null },
        kill_switch_active: null,
        overall_status: "state_unavailable",
        state_file: "paper_state/state.json",
        timestamp: "2026-09-22T09:05:08Z",
      },
    });

    expect(await screen.findByTestId("degradation-count")).toHaveProperty("textContent", "3");
    expect(await screen.findByText("Daemon PID absent")).toBeTruthy();
    expect(screen.getByText("state.json unreadable")).toBeTruthy();
    expect(screen.getByText("No MonitorHub snapshot")).toBeTruthy();
  });

  it("raises a degradation when the execution backend is unavailable", async () => {
    await settle({ ...HEALTHY, status: "degraded", execution_backend: "unavailable" });

    expect(await screen.findByText("Execution backend unavailable")).toBeTruthy();
  });

  it("does not label monitor/risk's hardcoded kill-switch field as a measurement", async () => {
    await settle(HEALTHY);

    // state.json has no kill-switch key, so monitor/risk always sends false.
    // Showing that as a clean "not active" would present a constant as a
    // reading; the root /health gate above is the real verdict.
    const row = (await screen.findByText(/\(unverified\)/)).textContent ?? "";
    // The raw backend value is still shown, but it is marked as unproven.
    expect(row).toContain("FALSE");
    expect(row).not.toContain("ACTIVE");
  });

  it("reports a failed doctor probe as UNKNOWN, not as zero findings", async () => {
    getDoctor.mockRejectedValue(new Error("HTTP 502"));
    await settle(HEALTHY);

    expect(await screen.findByText(/GET \/api\/system\/doctor failed/)).toBeTruthy();
    expect(screen.getAllByText("UNKNOWN").length).toBeGreaterThan(0);
  });

  it("reports a measured metric snapshot verbatim on a healthy poll", async () => {
    await settle(HEALTHY);

    expect(await screen.findByTestId("metric-system-health")).toHaveProperty("textContent", "0.9400");
    expect(screen.getByTestId("positions-count")).toHaveProperty("textContent", "1");
    expect(screen.getByTestId("drawdown-current")).toHaveProperty("textContent", "$0.0100");
  });
});
