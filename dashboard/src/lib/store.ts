import { create } from "zustand";
import { ApiError, apiRequest, agentsApi, portfolioApi } from "./api-client";

// ── Types ───────────────────────────────────────────────────────────

interface AgentInfo {
  name: string;
  role: string;
  registered: boolean;
  status: "active" | "idle" | "error" | "offline";
}

interface PositionInfo {
  ticker: string;
  amount: number;
  avg_price: number;
  current_price: number;
  pnl: number;
}

interface PortfolioSummary {
  // Optional: an unmeasured total stays absent and renders "—". A measured 0
  // is still 0 and is printed as $0.00.
  total_value?: number;
  unrealized_pnl?: number;
  position_count: number;
  cash_balance?: number | null;
}

interface PortfolioRisk {
  var_95: number;
  max_drawdown: number;
  current_drawdown: number;
  daily_pnl_pct: number | null;
  risk_status: string;
}

interface KillSwitchStatus {
  /** `null` = unreadable, i.e. UNKNOWN. Never coerce this to `false`. */
  is_active: boolean | null;
  activated_at: string | null;
  activation_reason: string | null;
  message: string;
}

interface Notification {
  id: string;
  type: "info" | "warning" | "error" | "success";
  message: string;
  timestamp: number;
}

interface SystemHealth {
  // `status` is the backend's own verdict and is deliberately NOT normalised
  // to a boolean. The server distinguishes healthy / degraded /
  // halted_no_validated_edge, and collapsing that to "up" would erase the one
  // state an operator most needs to see.
  status: string;
  service: string;
  // "true" / "false" as strings -- that is what the API returns. Null when
  // the server did not say, which is different from saying "false".
  startup_complete: string | null;
  execution_backend: string | null;
  trading_permitted: boolean | null;
  // Why capital is NO-GO. `null` means /health did not explain — never
  // substitute "OK", which is the one reason that would be a lie.
  trading_permission_reason: string | null;
}

// ── Granular loading & error tracking ──────────────────────────────

interface EndpointState {
  loading: boolean;
  error: string | null;
  lastUpdated: number | null;
}

type EndpointName =
  | "agents" | "portfolio" | "risk" | "positions"
  | "health" | "killSwitch";

// ── Real-time data from WebSocket ──────────────────────────────────
//
// Aliased from lib/websocket rather than redeclared: a second copy of a wire
// shape is how these drifted from ws.py in the first place.

export type { WSRegime, WSRisk, WSPortfolio, WSTicker } from "./websocket";
import type { WSRegime, WSRisk, WSPortfolio, WSTicker } from "./websocket";

type RealtimePrices = Record<string, WSTicker>;
type RealtimeRegime = WSRegime;
type RealtimeRisk = WSRisk;
type RealtimePortfolio = WSPortfolio;

// ── Store Interface ────────────────────────────────────────────────

interface AppState {
  // UI state
  sidebarOpen: boolean;
  // `null` means NOT MEASURED -- the backend did not answer, or answered
  // without the field. It is deliberately distinct from `false`, which means
  // "verified not halted". Collapsing the two is how a failed read renders as
  // a green all-clear over a live halt.
  killSwitch: boolean | null;
  activeAgents: string[];
  selectedSymbol: string;
  selectedExchange: string;
  notifications: Notification[];

  // Data state
  agents: AgentInfo[];
  portfolio: PortfolioSummary | null;
  portfolioRisk: PortfolioRisk | null;
  positions: PositionInfo[];
  systemHealth: SystemHealth | null;
  killSwitchStatus: KillSwitchStatus | null;

  // WebSocket real-time data
  realtimePrices: RealtimePrices;
  realtimeRegime: RealtimeRegime | null;
  realtimeRisk: RealtimeRisk | null;
  realtimePortfolio: RealtimePortfolio | null;
  wsConnected: boolean;

  // Granular loading states
  loadingStates: Record<EndpointName, EndpointState>;

  // Aggregate loading
  globalLoading: boolean;

  // Actions — UI
  toggleSidebar: () => void;
  toggleKillSwitch: () => Promise<void>;
  setActiveAgents: (agents: string[]) => void;
  setSelectedSymbol: (symbol: string) => void;
  setSelectedExchange: (exchange: string) => void;
  addNotification: (notification: Notification) => void;
  clearNotifications: () => void;

  // Actions — WebSocket real-time updates
  updateRealtimePrices: (prices: RealtimePrices) => void;
  updateRealtimeRegime: (regime: RealtimeRegime) => void;
  updateRealtimeRisk: (risk: RealtimeRisk) => void;
  updateRealtimePortfolio: (portfolio: RealtimePortfolio) => void;
  setWsConnected: (connected: boolean) => void;

  // Actions — API calls
  fetchAgents: () => Promise<void>;
  fetchPortfolio: () => Promise<void>;
  fetchPortfolioRisk: () => Promise<void>;
  fetchPositions: () => Promise<void>;
  fetchHealth: () => Promise<void>;
  fetchKillSwitchStatus: () => Promise<void>;
  refreshAll: () => Promise<void>;
}

// ── Helpers ────────────────────────────────────────────────────────

const defaultEndpointState = (): EndpointState => ({
  loading: false,
  error: null,
  lastUpdated: null,
});

const MAX_NOTIFICATIONS = 50;

// ── Store ──────────────────────────────────────────────────────────

export const useAppStore = create<AppState>((set, get) => ({
  // ── Initial UI state ──────────────────────────────────────────
  sidebarOpen: true,
  killSwitch: null,
  activeAgents: [],
  selectedSymbol: "EURUSD",
  selectedExchange: "mt5",
  notifications: [],

  // ── Initial data state ────────────────────────────────────────
  agents: [],
  portfolio: null,
  portfolioRisk: null,
  positions: [],
  systemHealth: null,
  killSwitchStatus: null,

  // ── Initial real-time state ───────────────────────────────────
  realtimePrices: {},
  realtimeRegime: null,
  realtimeRisk: null,
  realtimePortfolio: null,
  wsConnected: false,

  // ── Initial loading states ────────────────────────────────────
  loadingStates: {
    agents: defaultEndpointState(),
    portfolio: defaultEndpointState(),
    risk: defaultEndpointState(),
    positions: defaultEndpointState(),
    health: defaultEndpointState(),
    killSwitch: defaultEndpointState(),
  },

  globalLoading: false,

  // ── UI Actions ────────────────────────────────────────────────
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  toggleKillSwitch: async () => {
    const current = get().killSwitch;
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        killSwitch: { ...s.loadingStates.killSwitch, loading: true, error: null },
      },
    }));
    try {
      const data = current
        ? await agentsApi.resetKillSwitch()
        : await agentsApi.activateKillSwitch("MANUAL");
      set((s) => ({
        killSwitch: data.is_active ?? null,
        killSwitchStatus: {
          is_active: data.is_active,
          activated_at: data.activated_at ?? null,
          activation_reason: data.activation_reason ?? null,
          message: data.message ?? "",
        },
        loadingStates: {
          ...s.loadingStates,
          killSwitch: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to toggle kill switch";
      set((s) => ({
        // A failed refresh leaves the previous value, which then reads as a
        // current measurement. Unknown is the honest state.
        killSwitch: null,
        loadingStates: {
          ...s.loadingStates,
          killSwitch: {
            loading: false,
            error: message,
            lastUpdated: s.loadingStates.killSwitch.lastUpdated,
          },
        },
      }));
      get().addNotification({
        id: `killswitch-error-${Date.now()}`,
        type: "error",
        message,
        timestamp: Date.now(),
      });
    }
  },
  setActiveAgents: (agents) => set({ activeAgents: agents }),
  setSelectedSymbol: (symbol) => set({ selectedSymbol: symbol }),
  setSelectedExchange: (exchange) => set({ selectedExchange: exchange }),

  addNotification: (notification) =>
    set((s) => ({
      notifications: [
        ...s.notifications.slice(-(MAX_NOTIFICATIONS - 1)),
        notification,
      ],
    })),

  clearNotifications: () => set({ notifications: [] }),

  // ── WebSocket real-time actions ───────────────────────────────
  updateRealtimePrices: (prices) =>
    set((s) => ({
      realtimePrices: { ...s.realtimePrices, ...prices },
    })),

  updateRealtimeRegime: (regime) =>
    set({ realtimeRegime: regime }),

  updateRealtimeRisk: (risk) =>
    set({
      realtimeRisk: risk,
      // ws.py:345 sends `kill_switch_active`. The old `risk.kill_switch` read
      // undefined on every single message, so this line drove the dashboard
      // kill switch to false no matter what the backend reported.
      killSwitch: risk.kill_switch_active ?? null,
    }),

  updateRealtimePortfolio: (portfolio) =>
    set({
      realtimePortfolio: portfolio,
      // ws.py:363-367 sends total_value / position_count / unrealized_pnl and
      // no cash split. Derive only from fields the backend actually reports.
      portfolio: portfolio
        ? {
            total_value: portfolio.total_value,
            unrealized_pnl: portfolio.unrealized_pnl,
            position_count: portfolio.position_count,
          }
        : get().portfolio,
    }),

  setWsConnected: (connected) => set({ wsConnected: connected }),

  // ── API actions with granular loading/error tracking ──────────
  fetchAgents: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        agents: { ...s.loadingStates.agents, loading: true, error: null },
      },
    }));
    try {
      const data = await apiRequest<{ agents: AgentInfo[]; kill_switch_active: boolean }>(
        "/api/agents/status",
      );
      set((s) => ({
        agents: data.agents || [],
        killSwitch: data.kill_switch_active ?? null,
        loadingStates: {
          ...s.loadingStates,
          agents: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      set((s) => ({
      killSwitch: null,
        loadingStates: {
          ...s.loadingStates,
          agents: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load agents",
            lastUpdated: s.loadingStates.agents.lastUpdated,
          },
        },
      }));
    }
  },

  fetchPortfolio: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        portfolio: { ...s.loadingStates.portfolio, loading: true, error: null },
      },
    }));
    try {
      // ponytail: snake→camel already normalized in portfolioApi.getSummary (boundary);
      // store only reshapes camel→legacy snake shape — no || masks here.
      const summary = await portfolioApi.getSummary();
      set((s) => ({
        portfolio: {
          total_value: summary.totalValue,
          unrealized_pnl: summary.totalPnl,
          position_count: summary.positions.length,
          cash_balance: summary.cashBalance ?? null,
        },
        loadingStates: {
          ...s.loadingStates,
          portfolio: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      set((s) => ({
        loadingStates: {
          ...s.loadingStates,
          portfolio: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load portfolio",
            lastUpdated: s.loadingStates.portfolio.lastUpdated,
          },
        },
      }));
    }
  },

  fetchPortfolioRisk: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        risk: { ...s.loadingStates.risk, loading: true, error: null },
      },
    }));
    try {
      // ponytail: normalized in portfolioApi.getRisk (boundary); store only reshapes.
      // dailyPnlPct/riskStatus absent backend-side → explicit 0/"unknown", never masked.
      const data = await portfolioApi.getRisk();
      set((s) => ({
        portfolioRisk: {
          var_95: data.var95,
          max_drawdown: data.maxDrawdown,
          current_drawdown: data.currentDrawdown,
          daily_pnl_pct: data.dailyPnlPct ?? null,
          risk_status: data.riskStatus ?? "unknown",
        },
        loadingStates: {
          ...s.loadingStates,
          risk: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      set((s) => ({
        loadingStates: {
          ...s.loadingStates,
          risk: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load risk",
            lastUpdated: s.loadingStates.risk.lastUpdated,
          },
        },
      }));
    }
  },

  fetchPositions: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        positions: { ...s.loadingStates.positions, loading: true, error: null },
      },
    }));
    try {
      const data = await apiRequest<{ positions: PositionInfo[] }>("/api/trading/positions");
      set((s) => ({
        positions: data.positions || [],
        loadingStates: {
          ...s.loadingStates,
          positions: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      set((s) => ({
        loadingStates: {
          ...s.loadingStates,
          positions: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load positions",
            lastUpdated: s.loadingStates.positions.lastUpdated,
          },
        },
      }));
    }
  },

  fetchHealth: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        health: { ...s.loadingStates.health, loading: true, error: null },
      },
    }));
    type HealthBody = {
      status: string;
      service: string;
      startup_complete?: string;
      execution_backend?: string;
      trading_permitted?: boolean;
      trading_permission_reason?: string;
    };
    const apply = (data: HealthBody, warning: string | null) => {
      set((s) => ({
        systemHealth: {
          status: data.status,
          service: data.service,
          startup_complete: data.startup_complete ?? null,
          execution_backend: data.execution_backend ?? null,
          trading_permitted: data.trading_permitted ?? null,
          trading_permission_reason: data.trading_permission_reason ?? null,
        },
        loadingStates: {
          ...s.loadingStates,
          health: { loading: false, error: warning, lastUpdated: Date.now() },
        },
      }));
    };
    try {
      apply(await apiRequest<HealthBody>("/health"), null);
    } catch (err) {
      // /health answers 503 *with a body* when the engine is degraded or
      // capital is NO-GO. That body is a measurement, not a failure: dropping
      // it made the HUD read UNRATED and hid the exact reason an operator
      // needs. Only a 503 whose body is unreadable counts as unread.
      if (err instanceof ApiError && err.status === 503) {
        const body = err.body as Partial<HealthBody> | null;
        if (body && typeof body.status === "string" && typeof body.service === "string") {
          apply(body as HealthBody, err.message);
          return;
        }
      }
      set((s) => ({
        loadingStates: {
          ...s.loadingStates,
          health: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load health",
            lastUpdated: s.loadingStates.health.lastUpdated,
          },
        },
      }));
    }
  },

  fetchKillSwitchStatus: async () => {
    set((s) => ({
      loadingStates: {
        ...s.loadingStates,
        killSwitch: { ...s.loadingStates.killSwitch, loading: true, error: null },
      },
    }));
    try {
      const data = await apiRequest<KillSwitchStatus>("/api/agents/kill-switch/status");
      set((s) => ({
        killSwitchStatus: {
          is_active: data.is_active,
          activated_at: data.activated_at,
          activation_reason: data.activation_reason,
          message: data.message,
        },
        killSwitch: data.is_active ?? null,
        loadingStates: {
          ...s.loadingStates,
          killSwitch: { loading: false, error: null, lastUpdated: Date.now() },
        },
      }));
    } catch (err) {
      set((s) => ({
        // Unknown, not stale. See the note in toggleKillSwitch's catch.
        killSwitch: null,
        loadingStates: {
          ...s.loadingStates,
          killSwitch: {
            loading: false,
            error: err instanceof Error ? err.message : "Failed to load kill switch",
            lastUpdated: s.loadingStates.killSwitch.lastUpdated,
          },
        },
      }));
    }
  },

  // ── Refresh all with parallel execution ──────────────────────
  refreshAll: async () => {
    set({ globalLoading: true });
    await Promise.allSettled([
      get().fetchAgents(),
      get().fetchPortfolio(),
      get().fetchPortfolioRisk(),
      get().fetchPositions(),
      get().fetchHealth(),
      get().fetchKillSwitchStatus(),
    ]);
    set({ globalLoading: false });
  },
}));
