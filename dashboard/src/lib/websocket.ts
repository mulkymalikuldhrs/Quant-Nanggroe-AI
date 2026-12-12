"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useAppStore } from "./store";
import { apiRequest } from "./api-client";

// ── Types ───────────────────────────────────────────────────────────

export type WSChannel = "price" | "regime" | "risk" | "portfolio" | "candles";

export interface WSSubscription {
  channels: WSChannel[];
  symbols: string[];
}

export interface CandleCloseEvent {
  id: string;
  type: "trade" | "signal" | "system";
  symbol: string;
  timeframe: string;
  signal: string;
  confidence: number;
  traded: boolean;
  duration_ms?: number;
  error?: string;
  timestamp: string;
}

/** A live price ticker for one symbol. ws.py:222-226. */
export interface WSTicker {
  price: number;
  /** ws.py:222-226 sends `change_24h` only for a symbol it has a prior close
   *  for. Declared `number` here while the wire can send `null` — which made
   *  `null >= 0` type-check as a green gain and then threw on `.toFixed()`.
   *  Consumers must narrow with `isMeasured` before comparing or formatting. */
  change_24h: number | null;
  /** ws.py:225 sends `volume`; the ticker interface below used to omit it
   *  entirely while every consumer read it. */
  volume?: number;
}

/** ws.py:234-263 `_get_regime`. `available` is fail-closed bookkeeping: it is
 *  false when neither market_engine nor risk_mgr answered, and the server then
 *  still sends `market: "neutral"`. A consumer that renders `market` without
 *  reading `available` turns an unmeasured regime into a measured neutral one. */
export interface WSRegime {
  market: string;
  regime_score: number;
  available: boolean;
}

/** ws.py:311-348 `_get_risk`. There is no `var_95` here — the server sends
 *  `kill_switch_active`, `daily_pnl` and `drawdown` only. */
export interface WSRisk {
  kill_switch_active: boolean;
  daily_pnl: number;
  drawdown: number;
}

/** ws.py:354-381 `_get_portfolio`. `position_count` is a number (the server
 *  calls `len()`); it is not a list, and the WS payload carries no cash split. */
export interface WSPortfolio {
  total_value: number;
  position_count: number;
  unrealized_pnl: number;
}

export interface WSMessage {
  type?: string;
  timestamp?: string;
  price?: Record<string, WSTicker>;
  regime?: WSRegime;
  risk?: WSRisk;
  portfolio?: WSPortfolio;
  data?: CandleCloseEvent;
  [key: string]: unknown;
}

interface UseWebSocketOptions {
  onMessage?: (data: WSMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  autoReconnect?: boolean;
  maxReconnectInterval?: number;
}

// ── Reconnect with exponential backoff ────────────────────────────

const BASE_RECONNECT_MS = 1000;
const MAX_RECONNECT_MS = 30000;
const JITTER_MAX = 1000;

function getReconnectDelay(attempt: number): number {
  const exponential = Math.min(
    BASE_RECONNECT_MS * Math.pow(2, attempt),
    MAX_RECONNECT_MS,
  );
  const jitter = Math.random() * JITTER_MAX;
  return exponential + jitter;
}

// ── WS URL + JWT auth ─────────────────────────────────────────────
// Backend closes with code 4001 unless ?token= carries a valid JWT.

export function getWsBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_WS_URL ||
    (typeof window !== "undefined"
      ? `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/api/ws/stream`
      : "ws://localhost:8000/api/ws/stream")
  );
}

interface WsToken {
  token: string;
  expiresAtMs: number;
}

let wsTokenCache: WsToken | null = null;

export function invalidateWsToken(): void {
  wsTokenCache = null;
}

function stripWsToken(url: string): string {
  try {
    const parsed = new URL(url);
    parsed.searchParams.delete("token");
    return parsed.toString();
  } catch {
    return url;
  }
}

async function fetchWsToken(): Promise<WsToken> {
  const data = await apiRequest<{ token: string; expires_at: number }>(
    "/api/auth/token",
    { method: "POST", deduplicate: false },
  );
  wsTokenCache = { token: data.token, expiresAtMs: data.expires_at * 1000 };
  return wsTokenCache;
}

// Single URL builder shared by every WS consumer (dashboard, candle-monitor).
export async function buildWsUrl(base?: string): Promise<string> {
  const baseUrl = base ?? getWsBaseUrl();
  if (!wsTokenCache || Date.now() >= wsTokenCache.expiresAtMs - 60_000) {
    await fetchWsToken();
  }
  if (!wsTokenCache) throw new Error("WS auth token unavailable");
  const sep = baseUrl.includes("?") ? "&" : "?";
  return `${baseUrl}${sep}token=${encodeURIComponent(wsTokenCache.token)}`;
}

// ── WebSocket Hook ─────────────────────────────────────────────────

export function useWebSocket(
  url: string,
  options: UseWebSocketOptions = {},
) {
  const {
    autoReconnect = true,
    maxReconnectInterval = MAX_RECONNECT_MS,
  } = options;

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<NodeJS.Timeout | null>(null);
  const reconnectAttemptRef = useRef(0);
  const onMessageRef = useRef(options.onMessage);
  const onConnectRef = useRef(options.onConnect);
  const onDisconnectRef = useRef(options.onDisconnect);

  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<WSMessage | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  // Keep callback refs current
  useEffect(() => {
    onMessageRef.current = options.onMessage;
    onConnectRef.current = options.onConnect;
    onDisconnectRef.current = options.onDisconnect;
  });

  // Track subscriptions for state recovery on reconnect
  const subscribedChannels = useRef<{ channels: WSChannel[]; symbols: string[] } | null>(null);

  // Declared before the connect effect: onopen re-subscribes, so `send` must
  // exist when that closure is created. It only touches wsRef and is stable.
  const send = useCallback((data: unknown) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  useEffect(() => {
    if (!url) return;
    let cancelled = false;

    async function connect() {
      if (cancelled) return;

      // Close existing connection
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }

      setConnectionError(null);

      // The token is minted once by the caller. A reconnect must rebuild the
      // URL, otherwise an expired token (or one signed before an API restart)
      // is retried forever. buildWsUrl re-mints only when the cache is stale.
      let target = url;
      if (url.includes("token=")) {
        try {
          target = await buildWsUrl(stripWsToken(url));
        } catch (error) {
          if (cancelled) return;
          const msg = error instanceof Error ? error.message : "Unknown error";
          setConnectionError(`Connection failed: ${msg}`);
          if (autoReconnect) {
            const delay = getReconnectDelay(reconnectAttemptRef.current);
            reconnectAttemptRef.current += 1;
            reconnectTimerRef.current = setTimeout(() => void connect(), delay);
          }
          return;
        }
      }
      if (cancelled) return;

      try {
        const ws = new WebSocket(target);
        let opened = false;

        ws.onopen = () => {
          if (cancelled) return;
          opened = true;
          setIsConnected(true);
          setConnectionError(null);
          reconnectAttemptRef.current = 0;
          onConnectRef.current?.();

          // State recovery: re-subscribe previous channels on reconnect
          if (subscribedChannels.current) {
            send({
              action: "subscribe",
              channels: subscribedChannels.current.channels,
              symbols: subscribedChannels.current.symbols,
            });
          }
        };

        ws.onmessage = (event) => {
          if (cancelled) return;
          try {
            const data = JSON.parse(event.data) as WSMessage;

            // Respond to server heartbeat pings
            if (data.type === "ping") {
              ws.send(JSON.stringify({ action: "pong" }));
              return;
            }

            setLastMessage(data);
            onMessageRef.current?.(data);
          } catch {
            // Ignore non-JSON messages
          }
        };

        ws.onclose = (event) => {
          if (cancelled || wsRef.current !== ws) return;
          setIsConnected(false);
          onDisconnectRef.current?.();

          const authFailure = event.code === 4001 || event.code === 4003;
          // A handshake rejected before open (e.g. HTTP 403 from a token
          // signed by a previous API process) is also an auth failure, but
          // surfaces as 1006. Drop the cache so the retry re-mints.
          if (authFailure || !opened) invalidateWsToken();

          if (autoReconnect && !cancelled) {
            const delay = getReconnectDelay(reconnectAttemptRef.current);
            reconnectAttemptRef.current += 1;
            setConnectionError(
              authFailure
                ? "WS authentication failed — refreshing token"
                : `Disconnected (code: ${event.code}). Reconnecting in ${Math.round(delay / 1000)}s...`,
            );
            reconnectTimerRef.current = setTimeout(() => void connect(), delay);
          } else {
            setConnectionError(
              authFailure ? "WS authentication failed" : `Disconnected (code: ${event.code})`,
            );
          }
        };

        ws.onerror = () => {
          if (cancelled) return;
          setConnectionError("WebSocket connection error");
          ws.close();
        };

        wsRef.current = ws;
      } catch (error) {
        if (cancelled) return;
        const msg = error instanceof Error ? error.message : "Unknown error";
        setConnectionError(`Connection failed: ${msg}`);
        if (autoReconnect && !cancelled) {
          const delay = getReconnectDelay(reconnectAttemptRef.current);
          reconnectAttemptRef.current += 1;
          reconnectTimerRef.current = setTimeout(connect, delay);
        }
      }
    }

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      wsRef.current?.close();
    };
  }, [url, autoReconnect, maxReconnectInterval]);

  const subscribe = useCallback(
    (channels: WSChannel[], symbols: string[] = ["EURUSD.vx", "XAUUSD.vx"]) => {
      subscribedChannels.current = { channels, symbols };
      send({
        action: "subscribe",
        channels,
        symbols,
      });
    },
    [send],
  );

  const unsubscribe = useCallback(
    (channels: WSChannel[], symbols: string[] = []) => {
      if (subscribedChannels.current) {
        subscribedChannels.current = {
          channels: subscribedChannels.current.channels.filter(c => !channels.includes(c)),
          symbols: subscribedChannels.current.symbols.filter(s => !symbols.includes(s)),
        };
      }
      send({
        action: "unsubscribe",
        channels,
        symbols,
      });
    },
    [send],
  );

  const ping = useCallback(() => {
    send({ action: "ping" });
  }, [send]);

  return {
    isConnected,
    lastMessage,
    connectionError,
    send,
    subscribe,
    unsubscribe,
    ping,
  };
}

// ── Pre-configured Hook for QNA Dashboard ─────────────────────────

export function useRealtimeData() {
  const [wsUrl, setWsUrl] = useState("");

  // Resolve JWT-authenticated WS URL once; retry while backend is down.
  useEffect(() => {
    let cancelled = false;
    let timer: NodeJS.Timeout | null = null;
    const resolve = () => {
      buildWsUrl()
        .then((u) => {
          if (!cancelled) setWsUrl(u);
        })
        .catch(() => {
          if (!cancelled) timer = setTimeout(resolve, 5000);
        });
    };
    resolve();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  const addNotification = useAppStore((s) => s.addNotification);

  const onMessage = useCallback(
    (data: WSMessage) => {
      const store = useAppStore.getState();

      // Update store with real-time data
      if (data.price) {
        store.updateRealtimePrices(data.price);
      }
      if (data.regime) {
        store.updateRealtimeRegime(data.regime);
      }
      if (data.risk) {
        store.updateRealtimeRisk(data.risk);
      }
      if (data.portfolio) {
        store.updateRealtimePortfolio(data.portfolio);
      }

      // Auto-subscribe to channels when connecting
      if (data.type === "pong") {
        // Already subscribed — no action needed
      }
    },
    [addNotification],
  );

  const onConnect = useCallback(() => {
    useAppStore.getState().setWsConnected(true);
    addNotification({
      id: `ws-connect-${Date.now()}`,
      type: "success",
      message: "Real-time connection established",
      timestamp: Date.now(),
    });
  }, [addNotification]);

  const onDisconnect = useCallback(() => {
    useAppStore.getState().setWsConnected(false);
    addNotification({
      id: `ws-disconnect-${Date.now()}`,
      type: "warning",
      message: "Real-time connection lost — reconnecting...",
      timestamp: Date.now(),
    });
  }, [addNotification]);

  const ws = useWebSocket(wsUrl, {
    onMessage,
    onConnect,
    onDisconnect,
    autoReconnect: true,
  });

  // Subscribe to all channels when connected
  const prevConnected = useRef(false);
  useEffect(() => {
    if (ws.isConnected && !prevConnected.current) {
      // Subscribe to all available channels
      ws.subscribe(["price", "regime", "risk", "portfolio"], ["EURUSD.vxc", "XAUUSD.vxc"]);
    }
    prevConnected.current = ws.isConnected;
  }, [ws.isConnected, ws.subscribe]);

  return {
    isConnected: ws.isConnected,
    lastMessage: ws.lastMessage,
    connectionError: ws.connectionError,
    subscribe: ws.subscribe,
    unsubscribe: ws.unsubscribe,
    ping: ws.ping,
  };
}
