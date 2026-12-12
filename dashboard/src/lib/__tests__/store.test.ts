import { describe, it, expect, vi, beforeEach } from "vitest";
import { useAppStore } from "../store";

// Mock api-client globally
vi.mock("../api-client", () => ({
  apiRequest: vi.fn(),
  ApiError: class ApiError extends Error {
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
  },
  agentsApi: {
    activateKillSwitch: vi.fn(),
    resetKillSwitch: vi.fn(),
  },
  portfolioApi: {
    getSummary: vi.fn(),
    getRisk: vi.fn(),
  },
}));

import { ApiError, apiRequest, agentsApi, portfolioApi } from "../api-client";
const mockApiRequest = vi.mocked(apiRequest);
const mockGetSummary = vi.mocked(portfolioApi.getSummary);
const mockGetRisk = vi.mocked(portfolioApi.getRisk);
const mockActivate = vi.mocked(agentsApi.activateKillSwitch);
const mockReset = vi.mocked(agentsApi.resetKillSwitch);

// ═════════════════════════════════════════════════════════════════════
//  Store — Initial State
// ═════════════════════════════════════════════════════════════════════

describe("Initial state", () => {
  it("has default UI state", () => {
    const state = useAppStore.getState();
    expect(state.sidebarOpen).toBe(true);
    // `null`, not `false`. The backend has not been asked yet, and "not asked"
    // is not the same fact as "verified not halted". Defaulting this to false
    // is what rendered a green OPERATIONAL badge over a live level_3 halt on
    // any cold load, 502 or timeout -- the fail-open CANONICAL.md 5 forbids.
    expect(state.killSwitch).toBeNull();
    expect(state.activeAgents).toEqual([]);
    expect(state.selectedSymbol).toBe("EURUSD");
    expect(state.selectedExchange).toBe("mt5");
    expect(state.notifications).toEqual([]);
  });

  it("has empty data state", () => {
    const state = useAppStore.getState();
    expect(state.agents).toEqual([]);
    expect(state.portfolio).toBeNull();
    expect(state.portfolioRisk).toBeNull();
    expect(state.positions).toEqual([]);
    expect(state.systemHealth).toBeNull();
    expect(state.killSwitchStatus).toBeNull();
  });

  it("has empty real-time state", () => {
    const state = useAppStore.getState();
    expect(state.realtimePrices).toEqual({});
    expect(state.realtimeRegime).toBeNull();
    expect(state.realtimeRisk).toBeNull();
    expect(state.realtimePortfolio).toBeNull();
    expect(state.wsConnected).toBe(false);
  });

  it("has all loading states as default", () => {
    const state = useAppStore.getState();
    const endpoints = ["agents", "portfolio", "risk", "positions", "health", "killSwitch"];
    for (const ep of endpoints) {
      const ls = state.loadingStates[ep as keyof typeof state.loadingStates];
      expect(ls.loading).toBe(false);
      expect(ls.error).toBeNull();
      expect(ls.lastUpdated).toBeNull();
    }
  });
});

// ═════════════════════════════════════════════════════════════════════
//  Store — UI Actions
// ═════════════════════════════════════════════════════════════════════

describe("UI actions", () => {
  beforeEach(() => {
    useAppStore.setState({
      sidebarOpen: true,
      killSwitch: false,
      activeAgents: [],
      selectedSymbol: "EURUSD",
      selectedExchange: "mt5",
      notifications: [],
      loadingStates: {
        agents: { loading: false, error: null, lastUpdated: null },
        portfolio: { loading: false, error: null, lastUpdated: null },
        risk: { loading: false, error: null, lastUpdated: null },
        positions: { loading: false, error: null, lastUpdated: null },
        health: { loading: false, error: null, lastUpdated: null },
        killSwitch: { loading: false, error: null, lastUpdated: null },
      },
    });
    vi.clearAllMocks();
  });

  it("toggleSidebar flips sidebarOpen", () => {
    useAppStore.getState().toggleSidebar();
    expect(useAppStore.getState().sidebarOpen).toBe(false);

    useAppStore.getState().toggleSidebar();
    expect(useAppStore.getState().sidebarOpen).toBe(true);
  });

  it("toggleKillSwitch calls activate API and flips killSwitch", async () => {
    mockActivate.mockResolvedValueOnce({
      is_active: true,
      activated_at: "2025-01-01T00:00:00Z",
      activation_reason: "MANUAL",
      message: "Kill switch activated. All trading halted.",
    });

    await useAppStore.getState().toggleKillSwitch();
    expect(useAppStore.getState().killSwitch).toBe(true);
    expect(mockActivate).toHaveBeenCalledWith("MANUAL");
  });

  it("toggleKillSwitch calls reset API and flips killSwitch back", async () => {
    useAppStore.setState({ killSwitch: true });

    mockReset.mockResolvedValueOnce({
      is_active: false,
      activated_at: null,
      activation_reason: null,
      message: "Kill switch reset. Trading resumed.",
    });

    await useAppStore.getState().toggleKillSwitch();
    expect(useAppStore.getState().killSwitch).toBe(false);
    expect(mockReset).toHaveBeenCalled();
  });

  it("toggleKillSwitch marks the state unknown on API failure", async () => {
    mockActivate.mockRejectedValueOnce(new Error("Network error"));

    await useAppStore.getState().toggleKillSwitch();
    // Unknown, not `false`. Reverting to `false` after a failed write would
    // assert "verified not halted" from a request that never reached the
    // server -- the same false all-clear, reached a second way.
    expect(useAppStore.getState().killSwitch).toBeNull();
    expect(useAppStore.getState().loadingStates.killSwitch.error).toBe("Network error");
  });

  it("setActiveAgents updates the list", () => {
    useAppStore.getState().setActiveAgents(["trader", "risk"]);
    expect(useAppStore.getState().activeAgents).toEqual(["trader", "risk"]);
  });

  it("setSelectedSymbol updates symbol", () => {
    useAppStore.getState().setSelectedSymbol("ETH");
    expect(useAppStore.getState().selectedSymbol).toBe("ETH");
  });

  it("setSelectedExchange updates exchange", () => {
    useAppStore.getState().setSelectedExchange("ftx");
    expect(useAppStore.getState().selectedExchange).toBe("ftx");
  });
});

// ═════════════════════════════════════════════════════════════════════
//  Store — Notifications
// ═════════════════════════════════════════════════════════════════════

describe("Notifications", () => {
  it("addNotification appends to list", () => {
    useAppStore.getState().addNotification({
      id: "n1",
      type: "info",
      message: "hello",
      timestamp: 100,
    });

    expect(useAppStore.getState().notifications).toHaveLength(1);
    expect(useAppStore.getState().notifications[0].message).toBe("hello");
  });

  it("clearNotifications empties list", () => {
    useAppStore.getState().addNotification({
      id: "n1",
      type: "info",
      message: "test",
      timestamp: 100,
    });
    useAppStore.getState().clearNotifications();
    expect(useAppStore.getState().notifications).toEqual([]);
  });

  it("caps notifications at MAX_NOTIFICATIONS (50)", () => {
    for (let i = 0; i < 60; i++) {
      useAppStore.getState().addNotification({
        id: `n${i}`,
        type: "info",
        message: `msg ${i}`,
        timestamp: i,
      });
    }
    expect(useAppStore.getState().notifications.length).toBeLessThanOrEqual(50);
    // Oldest notification should be removed (first ones start at index 10-11)
    const msgs = useAppStore.getState().notifications.map((n) => n.message);
    expect(msgs).not.toContain("msg 0");
    expect(msgs).toContain("msg 59");
  });
});

// ═════════════════════════════════════════════════════════════════════
//  Store — WebSocket Real-Time Updates
// ═════════════════════════════════════════════════════════════════════

describe("WebSocket real-time actions", () => {
  beforeEach(() => {
    useAppStore.setState({
      realtimePrices: {},
      realtimeRegime: null,
      realtimeRisk: null,
      realtimePortfolio: null,
      wsConnected: false,
      portfolio: null,
      killSwitch: false,
    });
  });

  it("updateRealtimePrices merges new prices", () => {
    useAppStore.getState().updateRealtimePrices({ BTC: { price: 65000, change_24h: 2.5 } });
    expect(useAppStore.getState().realtimePrices.BTC?.price).toBe(65000);

    useAppStore.getState().updateRealtimePrices({ ETH: { price: 3400, change_24h: -1.2 } });
    expect(useAppStore.getState().realtimePrices.BTC?.price).toBe(65000);
    expect(useAppStore.getState().realtimePrices.ETH?.price).toBe(3400);

    // Overwrite existing
    useAppStore.getState().updateRealtimePrices({ BTC: { price: 65500, change_24h: 3.0 } });
    expect(useAppStore.getState().realtimePrices.BTC?.price).toBe(65500);
  });

  it("updateRealtimeRegime sets regime", () => {
    // ws.py:263
    useAppStore.getState().updateRealtimeRegime({ market: "bullish", regime_score: 0.75, available: true });
    expect(useAppStore.getState().realtimeRegime?.market).toBe("bullish");
    expect(useAppStore.getState().realtimeRegime?.regime_score).toBe(0.75);
    expect(useAppStore.getState().realtimeRegime?.available).toBe(true);
  });

  it("updateRealtimeRisk sets risk and auto-updates killSwitch", () => {
    // ws.py:344-348. The kill switch is read from kill_switch_active — the name
    // the server sends. It used to read `kill_switch`, which is never on the
    // wire, so this flag was permanently false no matter what was reported.
    useAppStore.getState().updateRealtimeRisk({
      kill_switch_active: true, daily_pnl: -12.5, drawdown: 0.021,
    });
    expect(useAppStore.getState().realtimeRisk?.kill_switch_active).toBe(true);
    expect(useAppStore.getState().killSwitch).toBe(true);

    useAppStore.getState().updateRealtimeRisk({
      kill_switch_active: false, daily_pnl: 0, drawdown: 0,
    });
    expect(useAppStore.getState().killSwitch).toBe(false);
  });

  it("updateRealtimePortfolio sets portfolio and derived summary", () => {
    // ws.py:363-367
    useAppStore.getState().updateRealtimePortfolio({
      total_value: 1000000,
      position_count: 7,
      unrealized_pnl: 15000,
    });

    expect(useAppStore.getState().realtimePortfolio?.total_value).toBe(1000000);
    expect(useAppStore.getState().realtimePortfolio?.position_count).toBe(7);
    expect(useAppStore.getState().realtimePortfolio?.unrealized_pnl).toBe(15000);

    // Derived portfolio summary — the WS payload carries no cash split
    expect(useAppStore.getState().portfolio?.total_value).toBe(1000000);
    expect(useAppStore.getState().portfolio?.unrealized_pnl).toBe(15000);
    expect(useAppStore.getState().portfolio?.position_count).toBe(7);
    expect(useAppStore.getState().portfolio?.cash_balance).toBeUndefined();
  });

  it("setWsConnected updates connection status", () => {
    useAppStore.getState().setWsConnected(true);
    expect(useAppStore.getState().wsConnected).toBe(true);

    useAppStore.getState().setWsConnected(false);
    expect(useAppStore.getState().wsConnected).toBe(false);
  });
});

// ═════════════════════════════════════════════════════════════════════
//  Store — API Fetch Actions
// ═════════════════════════════════════════════════════════════════════

describe("fetch actions", () => {
  beforeEach(() => {
    mockApiRequest.mockReset();
    mockGetSummary.mockReset();
    mockGetRisk.mockReset();
    useAppStore.setState({
      agents: [],
      portfolio: null,
      portfolioRisk: null,
      positions: [],
      systemHealth: null,
      loadingStates: {
        agents: { loading: false, error: null, lastUpdated: null },
        portfolio: { loading: false, error: null, lastUpdated: null },
        risk: { loading: false, error: null, lastUpdated: null },
        positions: { loading: false, error: null, lastUpdated: null },
        health: { loading: false, error: null, lastUpdated: null },
        killSwitch: { loading: false, error: null, lastUpdated: null },
      },
      globalLoading: false,
    });
  });

  it("fetchAgents — success updates agents and clears loading", async () => {
    const agentData = {
      agents: [{ name: "Trader", role: "execution", registered: true, status: "active" as const }],
      kill_switch_active: false,
    };
    mockApiRequest.mockResolvedValueOnce(agentData);

    const promise = useAppStore.getState().fetchAgents();
    // Should be loading during fetch
    expect(useAppStore.getState().loadingStates.agents.loading).toBe(true);
    await promise;

    expect(useAppStore.getState().agents).toEqual(agentData.agents);
    expect(useAppStore.getState().killSwitch).toBe(false);
    expect(useAppStore.getState().loadingStates.agents.loading).toBe(false);
    expect(useAppStore.getState().loadingStates.agents.error).toBeNull();
    expect(useAppStore.getState().loadingStates.agents.lastUpdated).not.toBeNull();
  });

  it("fetchAgents — failure sets error state", async () => {
    mockApiRequest.mockRejectedValueOnce(new Error("Connection refused"));

    await useAppStore.getState().fetchAgents();

    expect(useAppStore.getState().agents).toEqual([]);
    expect(useAppStore.getState().loadingStates.agents.loading).toBe(false);
    expect(useAppStore.getState().loadingStates.agents.error).toBe("Connection refused");
  });

  it("fetchPortfolio — success updates portfolio", async () => {
    // ponytail: store consumes portfolioApi normalizer output (camelCase boundary shape)
    mockGetSummary.mockResolvedValueOnce({
      totalValue: 500000,
      dayPnl: 0,
      totalPnl: 25000,
      positions: [],
      allocation: [],
      cashBalance: 100000,
    });

    await useAppStore.getState().fetchPortfolio();

    expect(useAppStore.getState().portfolio?.total_value).toBe(500000);
    expect(useAppStore.getState().portfolio?.unrealized_pnl).toBe(25000);
    expect(useAppStore.getState().loadingStates.portfolio.loading).toBe(false);
  });

  it("fetchPortfolioRisk — success updates risk", async () => {
    mockGetRisk.mockResolvedValueOnce({
      var95: -5000,
      // var99 is not returned by /api/portfolio/risk. Omitted rather than faked.
      cvar95: 0,
      maxDrawdown: -10,
      currentDrawdown: -2.1,
      dailyPnlPct: 0.5,
      riskStatus: "low",
      // kelly_fraction and risk_score are not returned by /api/portfolio/risk
      // either. The mapper now maps them to undefined; supplying 0 here would
      // assert the very fabrication this suite exists to prevent.
      checks: [],
      correlationMatrix: [],
      correlationLabels: [],
    });

    await useAppStore.getState().fetchPortfolioRisk();

    expect(useAppStore.getState().portfolioRisk?.var_95).toBe(-5000);
    expect(useAppStore.getState().portfolioRisk?.risk_status).toBe("low");
  });

  it("fetchPositions — success updates positions", async () => {
    const position = { ticker: "BTC", amount: 2.5, avg_price: 65000, current_price: 67000, pnl: 5000 };
    mockApiRequest.mockResolvedValueOnce({ positions: [position] });

    await useAppStore.getState().fetchPositions();

    expect(useAppStore.getState().positions).toHaveLength(1);
    expect(useAppStore.getState().positions[0].ticker).toBe("BTC");
  });

  it("fetchHealth — success updates system health", async () => {
    mockApiRequest.mockResolvedValueOnce({ status: "ok", service: "api" });

    await useAppStore.getState().fetchHealth();

    expect(useAppStore.getState().systemHealth?.status).toBe("ok");
    expect(useAppStore.getState().systemHealth?.service).toBe("api");
  });

  it("fetchHealth — a 503 body is a measurement, not an unread answer", async () => {
    // /health answers 503 when degraded or NO-GO. Treating the status code as
    // "no reading" left the HUD at UNRATED and hid the capital reason, which
    // is the fail-open this console exists to prevent.
    mockApiRequest.mockRejectedValueOnce(
      new ApiError("Server error (503).", 503, {
        status: "degraded",
        service: "qna-api",
        startup_complete: "True",
        execution_backend: "unavailable",
        trading_permitted: false,
        trading_permission_reason: "NO_STRATEGY_VALIDATED",
      }),
    );

    await useAppStore.getState().fetchHealth();

    const health = useAppStore.getState().systemHealth;
    expect(health?.trading_permitted).toBe(false);
    expect(health?.trading_permission_reason).toBe("NO_STRATEGY_VALIDATED");
    expect(health?.execution_backend).toBe("unavailable");
  });

  it("fetchHealth — a 503 with no readable body stays unread", async () => {
    mockApiRequest.mockRejectedValueOnce(new ApiError("Bad gateway", 503, null));

    await useAppStore.getState().fetchHealth();

    expect(useAppStore.getState().systemHealth).toBeNull();
    expect(useAppStore.getState().loadingStates.health.error).toBe("Bad gateway");
  });

  it("fetchKillSwitchStatus — success updates kill switch", async () => {
    mockApiRequest.mockResolvedValueOnce({
      is_active: true,
      activated_at: "2026-07-13T00:00:00Z",
      activation_reason: "drawdown limit",
      message: "Auto-halt",
    });

    await useAppStore.getState().fetchKillSwitchStatus();

    expect(useAppStore.getState().killSwitch).toBe(true);
    expect(useAppStore.getState().killSwitchStatus?.is_active).toBe(true);
    expect(useAppStore.getState().killSwitchStatus?.activation_reason).toBe("drawdown limit");
  });

  it("refreshAll — runs all fetches in parallel and clears global loading", async () => {
    mockApiRequest
      .mockResolvedValueOnce({ agents: [], kill_switch_active: false })
      .mockResolvedValueOnce({ positions: [] })
      .mockResolvedValueOnce({ status: "ok", service: "api" })
      .mockResolvedValueOnce({ is_active: false, activated_at: null, activation_reason: null, message: "ok" });
    // ponytail: portfolio/risk route via portfolioApi normalizer, not raw apiRequest
    mockGetSummary.mockResolvedValueOnce({
      totalValue: 0, dayPnl: 0, totalPnl: 0, positions: [], allocation: [],
    });
    mockGetRisk.mockResolvedValueOnce({
      var95: 0, cvar95: 0, maxDrawdown: 0, currentDrawdown: 0,
      // kelly_fraction / risk_score absent by design — see the fixture at :356.
      checks: [], correlationMatrix: [], correlationLabels: [],
    });

    await useAppStore.getState().refreshAll();

    expect(useAppStore.getState().globalLoading).toBe(false);
    expect(mockApiRequest).toHaveBeenCalledTimes(4);
    expect(mockGetSummary).toHaveBeenCalledTimes(1);
    expect(mockGetRisk).toHaveBeenCalledTimes(1);
  });
});
