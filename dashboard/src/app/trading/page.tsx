"use client";
export const dynamic = "force-dynamic";

import { useState, useEffect, useMemo, useCallback } from "react";
import Link from "next/link";
import nextDynamic from "next/dynamic";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Dialog } from "@/components/ui/dialog";
import { StatusCard } from "@/components/shared/status-card";
import { DataTable } from "@/components/shared/data-table";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { TradeFeedbackPanel } from "@/components/trading/TradeFeedbackPanel";
import { Tooltip } from "@/components/ui/tooltip";
import { useRealtimeData } from "@/lib/websocket";
import { useAppStore } from "@/lib/store";
import { cn, formatCurrency, formatPercent, formatPrice, pnlColor, isMeasured } from "@/lib/utils";
import { brokersApi, marketApi, tradingApi } from "@/lib/api-client";
import type { MT5AccountInfo, BrokerPositionsResponse, OrderType, PendingOrder, TradeDetail, TradeHistoryResponse } from "@/lib/api-client";
import {
  ArrowLeftRight, Send, RefreshCw, Wallet, TrendingUp, Activity,
  Plug, Unplug, Settings, BarChart3, Globe, X, AlertTriangle,
  BookOpen, ListOrdered, Star, Clock, ChevronDown, ChevronRight,
  Keyboard, Percent, DollarSign, SlidersHorizontal, Eye,
} from "lucide-react";

// The declared api-client types predate the backend's `offline` envelope, so the
// two shapes below are narrowed at this page's boundary rather than inline-cast
// at each use. `/api/brokers/{name}/account` answers 200 with {offline:true} when
// MT5 is down (brokers.py:104-106), and `/positions` sets offline:true on a
// successful-but-empty reply (brokers.py:118).
type AccountInfoWithOffline = MT5AccountInfo & { offline?: boolean };
type PositionsWithOffline = BrokerPositionsResponse & { offline?: boolean };

// ponytail: FX first — backend serves MT5 FX, crypto 503s with no exchange keys
const WATCHLIST_DEFAULT = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"];

// ponytail: isolated symbol state + MT5/Binance guard + OrderFlow wiring
const OrderFlowMap = nextDynamic(() => import("@/components/OrderFlowMap"), { ssr: false } as never);

function isFxSymbol(s: string): boolean {
  const base = s.replace(".vxc", "").replace("/", "").replace("-", "");
  return /^(EURUSD|GBPUSD|USDJPY|XAUUSD|XAGUSD|AAPL|AUDUSD|USDCAD|USDCHF|NZDUSD|EURGBP)$/.test(base) || /^[A-Z]{6}$/.test(base);
}
function isCryptoSymbol(s: string): boolean {
  return s.includes("-") || s.includes("/") || /^(BTC|ETH|SOL|BNB)/.test(s);
}
function getSymbolTick(s: string): number {
  if (s.includes("JPY")) return 0.001;
  if (isCryptoSymbol(s)) return 0.01;
  return 0.00001;
}
function useTradingSymbol(initial: string) {
  const [symbol, setSymbol] = useState(initial);
  const normalized = useMemo(() => symbol.trim().toUpperCase(), [symbol]);
  const isFx = useMemo(() => isFxSymbol(normalized), [normalized]);
  const isCrypto = useMemo(() => isCryptoSymbol(normalized), [normalized]);
  const tick = useMemo(() => getSymbolTick(normalized), [normalized]);
  const set = useCallback((v: string) => setSymbol(v.toUpperCase()), []);
  return { symbol: normalized, raw: symbol, setSymbol: set, isFx, isCrypto, tick };
}
// F32: this list advertised Esc, ↑/↓ and Ctrl+C, none of which had a handler.
// Every row here now corresponds to a real keydown branch in the shortcuts
// effect below — if you add one, wire it there too.
const KEYBOARD_SHORTCUTS = [
  { key: "F1", action: "Toggle Buy/Sell" },
  { key: "Ctrl+Enter", action: "Submit order" },
  { key: "Esc", action: "Close open dialog" },
  { key: "↑/↓", action: "Step number inputs" },
];

interface BrokerAccountUI {
  id: string; name: string; broker: string;
  type: "mt5" | "crypto" | "ibkr" | "simulated";
  status: "connected" | "disconnected" | "error";
  // F8: the backend returns {"offline": true} with HTTP 200 when MT5 is down
  // (brokers.py:105-106). That is a truthy-but-empty object, so `?? 0` turned a
  // DISCONNECTED terminal into "$0.00 balance". These are null when the terminal
  // did not report them, and null renders as an em dash, not a zero.
  balance: number | null; equity: number | null; margin: number | null;
  marginLevel: number | null; leverage: number | null;
  currency: string; server: string; login: string;
  offline: boolean;
}

interface PositionUI {
  id: string; symbol: string; side: "long" | "short";
  quantity: number; entryPrice: number; currentPrice: number;
  pnl: number; pnlPercent: number; stopLoss: number; takeProfit: number;
  broker: string; account: string; timestamp: string;
  trailingStop: boolean; ticket?: number | null;
}

interface OrderBookLevel {
  price: number; size: number; total: number;
}

// F43: the real shape of GET /api/market/ticks/{symbol} — a recorded tick has
// bid/ask/mid and a unix timestamp, and carries NO size or aggressor side.
// The old TradeTick interface invented `size` and `side`, which is why it could
// never be populated from any real response.
interface TickTapeRow {
  symbol: string; bid: number; ask: number; mid: number; ts: number;
}

function computeEstimatedCost(side: string, qty: number, price: number): number {
  return qty * price;
}

function computeRiskPercent(entry: number, stop: number, qty: number, balance: number, side: string): number | null {
  // No stop-loss = the risk is UNBOUNDED, not zero. Returning 0 here rendered
  // "Risk: 0.00%" on an order with no protection (M4, uiux-audit 2026-10-26);
  // the render path already displays null as "—", so surface unmeasured.
  if (!stop || !balance) return null;
  const riskPerUnit = side === "buy" ? entry - stop : stop - entry;
  return (riskPerUnit * qty / balance) * 100;
}

function TradingDashboardContent() {
  useRealtimeData();
  const { realtimePrices } = useAppStore();

  // F37: activeAccount is a SELECTION, not a fetch dependency. The old code
  // auto-selected inside the fetch effect, which closed over the initial "" —
  // so the selector never recovered. The resolved account is derived below.
  const [activeAccount, setActiveAccount] = useState("");
  const { symbol: orderSymbol, setSymbol: setOrderSymbol, isFx, isCrypto, tick: symbolTick } = useTradingSymbol("EURUSD");
  const [orderSide, setOrderSide] = useState<"buy" | "sell">("buy");
  const [orderType, setOrderType] = useState("market");
  const [orderQty, setOrderQty] = useState("0.01");
  const [orderPrice, setOrderPrice] = useState("");
  const [orderSL, setOrderSL] = useState("");
  const [orderTP, setOrderTP] = useState("");
  const [loading, setLoading] = useState(true);
  const [orderMsg, setOrderMsg] = useState("");
  const [accounts, setAccounts] = useState<BrokerAccountUI[]>([]);
  const [positions, setPositions] = useState<PositionUI[]>([]);
  const [restPrices, setRestPrices] = useState<Record<string, { price: number; change: number | null }>>({});
  const [previewOpen, setPreviewOpen] = useState(false);
  const [closePosId, setClosePosId] = useState<string | null>(null);
  const [closePercent, setClosePercent] = useState("100");
  const [modifyPosId, setModifyPosId] = useState<string | null>(null);
  const [newSL, setNewSL] = useState("");
  const [newTP, setNewTP] = useState("");
  const [showShortcuts, setShowShortcuts] = useState(false);
  const [orderBookOpen, setOrderBookOpen] = useState(true);
  const [watchlist, setWatchlist] = useState<string[]>(() => {
    if (typeof window === "undefined") return WATCHLIST_DEFAULT;
    try { const stored = localStorage.getItem("qna-watchlist"); return stored ? JSON.parse(stored) : WATCHLIST_DEFAULT; }
    catch { return WATCHLIST_DEFAULT; }
  });
  const [newWatchSymbol, setNewWatchSymbol] = useState("");
  const [orderBook, setOrderBook] = useState<{ bids: OrderBookLevel[]; asks: OrderBookLevel[] } | null>(null);
  const [orderBookError, setOrderBookError] = useState<string | null>(null);
  // F7: a total broker outage used to land in `catch { /* empty state */ }` and
  // then render as "Win Rate 0.0% / 0 of 0 positions" — indistinguishable from a
  // genuinely flat account. brokerError is a first-class state; while it is set,
  // every broker-derived figure renders as an em dash and the page fails closed.
  const [brokerError, setBrokerError] = useState<string | null>(null);
  // Positions are per-account; a failure on ONE account must not be papered over
  // by the other account's rows, so failures are tracked per account name.
  const [posErrors, setPosErrors] = useState<Record<string, string>>({});
  // F43: the tick tape that actually backs the Time & Sales panel.
  const [tape, setTape] = useState<TickTapeRow[]>([]);
  const [tapeError, setTapeError] = useState<string | null>(null);
  const [tapeLoading, setTapeLoading] = useState(true);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setBrokerError(null);
    try {
      const list = await brokersApi.list();
      if (!list.accounts?.length) {
        setAccounts([]);
        setPositions([]);
        setBrokerError("No broker accounts are registered. Nothing to measure.");
        return;
      }
      const infoResults = await Promise.allSettled(list.accounts.map(b => brokersApi.account(b.name)));
      const posResults = await Promise.allSettled(list.accounts.map(b => brokersApi.positions(b.name)));

      const uiAccounts: BrokerAccountUI[] = list.accounts.map((b, i) => {
        const info = infoResults[i].status === "fulfilled"
          ? (infoResults[i] as PromiseFulfilledResult<AccountInfoWithOffline>).value
          : null;
        // F8: branch on `offline` FIRST. The 200-with-{offline:true} response is
        // a real backend answer meaning "MT5 is down", so balance/equity/margin
        // are null (em dash), never 0. A reported 0 balance stays a 0.
        const offline = info?.offline === true || info == null;
        const num = (v: unknown): number | null =>
          typeof v === "number" && Number.isFinite(v) ? v : null;
        return {
          id: b.name, name: b.name, broker: b.role || b.name, type: "mt5" as const,
          status: b.connected ? "connected" as const : "disconnected" as const,
          offline,
          balance: offline ? null : num(info?.balance),
          equity: offline ? null : num(info?.equity),
          margin: offline ? null : num(info?.margin),
          marginLevel: offline ? null : num(info?.margin_level),
          leverage: offline ? null : num(info?.leverage),
          currency: info?.currency ?? "USD",
          server: info?.server ?? "", login: info?.login?.toString() ?? "",
        };
      });
      setAccounts(uiAccounts);

      const nextPosErrors: Record<string, string> = {};
      const allPositions: PositionUI[] = [];
      posResults.forEach((res, i) => {
        const brokerName = list.accounts[i].name;
        if (res.status === "rejected") {
          nextPosErrors[brokerName] = res.reason instanceof Error ? res.reason.message : "positions request failed";
          return;
        }
        const body: PositionsWithOffline = res.value;
        // brokers.py:118 also sets offline:true on a successful-but-empty reply.
        if (body.offline) {
          nextPosErrors[brokerName] = "broker reported offline — position list is not authoritative";
          return;
        }
        for (const p of body.positions || []) {
          allPositions.push({
            id: `${brokerName}-${p.symbol}`, symbol: p.symbol,
            side: (p.side === "short" ? "short" : "long") as "long" | "short",
            quantity: p.quantity, entryPrice: p.entry_price,
            currentPrice: p.current_price, pnl: p.unrealized_pnl,
            pnlPercent: p.entry_price > 0
              ? ((p.current_price - p.entry_price) / p.entry_price) * 100 * (p.side === "short" ? -1 : 1)
              : 0,
            stopLoss: (p as { stop_loss?: number | null }).stop_loss ?? 0,
            takeProfit: (p as { take_profit?: number | null }).take_profit ?? 0,
            broker: brokerName, account: brokerName,
            timestamp: new Date().toISOString(), trailingStop: false,
            ticket: (p as { ticket?: number | null }).ticket ?? null,
          });
        }
      });
      setPosErrors(nextPosErrors);
      setPositions(allPositions);
    } catch (e) {
      setAccounts([]);
      setPositions([]);
      setBrokerError(e instanceof Error ? e.message : "Broker data unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const iv = setInterval(fetchData, 15000);
    return () => clearInterval(iv);
  }, [fetchData]);

  useEffect(() => {
    if (Object.keys(realtimePrices).length > 0) return;
    let cancelled = false;
    const load = async () => {
      const res = await Promise.allSettled(watchlist.map(s => marketApi.getPrice(s)));
      if (cancelled) return;
      // `change` is nullable, matching the WebSocket path just above (which was
      // already fixed with isMeasured). `?? 0` here invented a flat 0.00% for a
      // quote the REST endpoint reported without one, and it rendered GREEN at
      // the consumer — "measured, and it did not move" — for a day-change the
      // backend never sent. One path in this file guarded, one did not; they are
      // now the same. A real measured 0 still renders as 0.00%.
      const next: Record<string, { price: number; change: number | null }> = {};
      res.forEach((r, i) => {
        if (r.status === "fulfilled" && r.value.price != null) {
          next[watchlist[i]] = {
            price: r.value.price,
            change: isMeasured(r.value.change) ? r.value.change : null,
          };
        }
      });
      setRestPrices(next);
    };
    load();
    const id = setInterval(load, 15000);
    return () => { cancelled = true; clearInterval(id); };
  }, [realtimePrices, watchlist]);

  // REAL-ONLY: order book from /api/market/orderbook/{symbol} (Binance→CCXT→MT5 book).
  // Fail-closed empty on 503 — never fabricated.
  useEffect(() => {
    let cancelled = false;
    marketApi.getOrderBook(orderSymbol, 20).then((ob) => {
      if (cancelled) return;
      const map = (lv: { price: number; quantity: number; total: number | null }[]) =>
        lv.map((l) => ({ price: l.price, size: l.quantity, total: l.total ?? l.price * l.quantity }));
      setOrderBook({ bids: map(ob.bids ?? []), asks: map(ob.asks ?? []) });
      setOrderBookError(null);
    }).catch((e) => {
      if (cancelled) return;
      setOrderBook(null);
      setOrderBookError(e instanceof Error ? e.message : "Order book unavailable");
    });
    return () => { cancelled = true; };
  }, [orderSymbol]);

  // F43: real tick tape. GET /api/market/ticks/{symbol} (market.py:348-368)
  // replays the CandleScheduler's recording for a window; it returns [] when the
  // recorder has no coverage, which is a MEASURED absence, so the panel says so
  // rather than wearing a "Live" badge over an invented list. The window is the
  // last 5 minutes of wall clock — a real time range, not a fabricated one.
  useEffect(() => {
    let cancelled = false;
    const loadTape = async () => {
      setTapeLoading(true);
      const endTs = Math.floor(Date.now() / 1000);
      const startTs = endTs - 300;
      try {
        const res = await fetch(
          `/api/market/ticks/${orderSymbol}?start_ts=${startTs}&end_ts=${endTs}&limit=200`,
          { cache: "no-store" },
        );
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const rows = (await res.json()) as TickTapeRow[];
        if (cancelled) return;
        // The backend fails closed to [] on a read error, so an empty array is a
        // genuine "no coverage" and is rendered as such — never as live data.
        setTape(Array.isArray(rows) ? rows.slice(-200).reverse() : []);
        setTapeError(null);
      } catch (e) {
        if (cancelled) return;
        setTape([]);
        setTapeError(e instanceof Error ? e.message : "tick tape unavailable");
      } finally {
        if (!cancelled) setTapeLoading(false);
      }
    };
    loadTape();
    const id = setInterval(loadTape, 5000);
    return () => { cancelled = true; clearInterval(id); };
  }, [orderSymbol]);

  // F37: derive the active account rather than assigning it from inside a
  // mount-once effect. `activeAccount` is now purely the operator's choice and
  // defaults to the first account whenever it is unset or no longer present.
  const resolvedAccount = accounts.find(a => a.id === activeAccount) ?? accounts[0];
  const activeAcct = resolvedAccount;
  const accountPositions = positions.filter(p => p.account === resolvedAccount?.id);
  // F7: positions for the active account are only trustworthy if that account's
  // position request succeeded. While it did not, this is unknown, not empty.
  const activePositionsFailed = resolvedAccount ? !!posErrors[resolvedAccount.id] : true;
  const positionsUnmeasured = !!brokerError || activePositionsFailed;

  const connectedAccounts = accounts.filter(a => a.status === "connected");
  // Sums are only meaningful when every connected account reported figures; an
  // offline account contributes an unknown, so the total is unknown, not short.
  const anyAccountOffline = connectedAccounts.some(a => a.equity == null || a.balance == null);
  const totalEquity = anyAccountOffline ? null : connectedAccounts.reduce((s, a) => s + (a.equity as number), 0);
  const totalBalance = anyAccountOffline ? null : connectedAccounts.reduce((s, a) => s + (a.balance as number), 0);
  const totalMargin = anyAccountOffline ? null : connectedAccounts.reduce((s, a) => s + (a.margin ?? 0), 0);
  const totalPnl = positionsUnmeasured ? null : positions.reduce((s, p) => s + p.pnl, 0);
  const winningPos = positionsUnmeasured ? null : positions.filter(p => p.pnl > 0).length;
  // F7: zero positions is a MEASUREMENT and renders 0.0%. An unmeasured position
  // list is a different state and renders an em dash.
  const winRate = positionsUnmeasured ? null
    : positions.length > 0 ? (winningPos as number) / positions.length * 100 : 0;
  const avgRR = positionsUnmeasured ? null
    : positions.length > 0 ? positions.reduce((s, p) => s + Math.abs(p.pnlPercent), 0) / positions.length : 0;
  const openPnl = totalPnl;
  // "0/0 positions" is only assertable when the list was actually measured.
  const positionsSubtitle = positionsUnmeasured
    ? (brokerError ? "broker unavailable" : "position list unmeasured")
    : `${winningPos}/${positions.length} positions`;

  const qtyNum = parseFloat(orderQty) || 0;
  // No quote means the price is UNMEASURED, not zero. The old `|| 0` fallback
  // turned a failed market-data request into "Est. Cost: $0.00" — an order that
  // looks free. Null flows to "—" and blocks price-bearing order types.
  const typedPrice = orderPrice.trim() === "" ? NaN : Number.parseFloat(orderPrice);
  const restPrice = restPrices[orderSymbol]?.price;
  const priceNum: number | null = Number.isFinite(typedPrice)
    ? typedPrice
    : typeof restPrice === "number" && Number.isFinite(restPrice) && restPrice > 0
      ? restPrice
      : null;
  const slNum = parseFloat(orderSL) || 0;
  const tpNum = parseFloat(orderTP) || 0;
  const estimatedCost =
    priceNum == null || qtyNum <= 0 ? null : computeEstimatedCost(orderSide, qtyNum, priceNum);
  // F8 follow-on: an offline account has no balance, so the risk percentage has
  // no denominator. `|| 1` used to silently divide by $1 and print a huge fake
  // risk figure. It is now unknown.
  const riskPercent = activeAcct?.balance && priceNum != null
    ? computeRiskPercent(priceNum, slNum, qtyNum, activeAcct.balance, orderSide)
    : null;
  // MT5/Binance split guard: FX->MT5 only, crypto->Binance only
  const orderFlowGuard = useMemo(() => {
    if (isCrypto && activeAcct?.type === "mt5") return "Crypto symbol on MT5 — route to Binance or use FX";
    if (isFx && activeAcct?.type === "crypto") return "FX symbol on crypto — route to MT5";
    return null;
  }, [isCrypto, isFx, activeAcct?.type]);

  const addToWatchlist = () => {
    if (!newWatchSymbol || watchlist.includes(newWatchSymbol)) return;
    const next = [...watchlist, newWatchSymbol.toUpperCase()];
    setWatchlist(next);
    localStorage.setItem("qna-watchlist", JSON.stringify(next));
    setNewWatchSymbol("");
  };

  const removeFromWatchlist = (sym: string) => {
    const next = watchlist.filter(s => s !== sym);
    setWatchlist(next);
    localStorage.setItem("qna-watchlist", JSON.stringify(next));
  };

  const submitOrder = async () => {
    if (!activeAcct) return;
    if (orderFlowGuard) { setOrderMsg(`✗ ${orderFlowGuard}`); setTimeout(() => setOrderMsg(""), 4000); return; }
    // F31 — FAIL CLOSED. POST /api/brokers/{name}/order reads exactly
    // {symbol, side, type, quantity, price, stop_price, notes} (brokers.py:145-155).
    // It has NO stop_loss and NO take_profit field, and the MT5 adapter's
    // order_send request never sets sl/tp either (mt5_broker.py:527-538) — so
    // the old `stopLoss`/`takeProfit` keys were discarded on the way to the
    // broker and the position went out UNPROTECTED while the form said
    // "Stop Loss: 1.0850". Protection is only reachable AFTER a fill, via
    // POST /api/brokers/{name}/modify {ticket, stop_loss, take_profit}.
    // Sending an order that silently drops a stop is worse than not sending it,
    // so this blocks rather than degrades.
    if (slNum > 0 || tpNum > 0) {
      setOrderMsg("✗ Blocked: this order endpoint cannot carry a stop loss or take profit. Submitting would open the position unprotected. Clear the fields and submit, then apply Modify SL/TP once the ticket exists.");
      return;
    }
    if (qtyNum <= 0) {
      setOrderMsg("✗ Blocked: quantity must be greater than zero.");
      return;
    }
    if (orderType !== "market" && (priceNum == null || priceNum <= 0)) {
      setOrderMsg(`✗ Blocked: ${orderType.replace("_", " ")} orders require a price.`);
      return;
    }
    setOrderMsg("Placing order...");
    try {
      const body: Record<string, unknown> = {
        symbol: orderSymbol, side: orderSide, type: orderType as OrderType,
        quantity: qtyNum,
      };
      // Which key the broker reads depends on the order type:
      //   limit / stop_limit -> `price` (the limit fill price)
      //   stop / stop_limit  -> `stop_price` (the trigger). MT5's BUY STOP takes
      //     its pending price from stop_price and RAISES if it is None
      //     (mt5_broker.py:498-503), so the old code — which sent `price` for
      //     stop orders — 502'd with "Stop price required" on every stop order.
      if (orderType === "limit" || orderType === "stop_limit") body.price = priceNum as number;
      if (orderType === "stop" || orderType === "stop_limit") body.stop_price = priceNum as number;
      await brokersApi.placeOrder(activeAcct.name, body);
      setOrderMsg(`✓ Order placed on ${activeAcct.name} — unprotected; set SL/TP via Modify once the ticket appears.`);
      setPreviewOpen(false);
    } catch (e) {
      setOrderMsg(`✗ ${e instanceof Error ? e.message : "Order failed"}`);
    }
    setTimeout(() => setOrderMsg(""), 8000);
  };

  const closePosition = async (pos: PositionUI, pct: number) => {
    if (!activeAcct) return;
    try {
      if (pos.ticket == null) {
        throw new Error("No ticket for position — cannot close via broker");
      }
      const volume = pct < 100 ? pos.quantity * (pct / 100) : undefined;
      await brokersApi.closePosition(activeAcct.name, pos.ticket, volume);
      setOrderMsg(`✓ Closed ${pct}% of ${pos.symbol}`);
      setClosePosId(null);
    } catch (e) {
      setOrderMsg(`✗ Close failed: ${e instanceof Error ? e.message : "error"}`);
    }
    setTimeout(() => setOrderMsg(""), 5000);
  };

  const flattenAllPositions = async () => {
    if (!activeAcct) return;
    if (accountPositions.length === 0) return;
    if (!window.confirm(`Close all ${accountPositions.length} open position(s) on ${activeAcct.name}?`)) return;
    let closed = 0;
    let failed: string | null = null;
    for (const pos of accountPositions) {
      if (pos.ticket == null) {
        failed = `${pos.symbol}: no ticket`;
        break;
      }
      try {
        await brokersApi.closePosition(activeAcct.name, pos.ticket);
        closed += 1;
      } catch (e) {
        failed = `${pos.symbol} #${pos.ticket}: ${e instanceof Error ? e.message : "error"}`;
        break;
      }
    }
    setOrderMsg(
      failed
        ? `✗ Flatten stopped after ${closed}/${accountPositions.length} — ${failed}`
        : `✓ Flattened ${closed} position(s) on ${activeAcct.name}`,
    );
    setTimeout(() => setOrderMsg(""), 8000);
  };

  const openModify = (pos: PositionUI) => {
    setModifyPosId(pos.id);
    setNewSL(pos.stopLoss ? String(pos.stopLoss) : "");
    setNewTP(pos.takeProfit ? String(pos.takeProfit) : "");
  };

  const modifySLTP = async (pos: PositionUI) => {
    if (!activeAcct) return;
    try {
      if (pos.ticket == null) {
        throw new Error("No ticket for position — cannot modify via broker");
      }
      const sl = newSL.trim() === "" ? null : parseFloat(newSL);
      const tp = newTP.trim() === "" ? null : parseFloat(newTP);
      if (sl !== null && (isNaN(sl) || sl <= 0)) throw new Error("Invalid SL");
      if (tp !== null && (isNaN(tp) || tp <= 0)) throw new Error("Invalid TP");
      await brokersApi.modifyPosition(activeAcct.name, pos.ticket, sl, tp);
      setOrderMsg(`✓ SL/TP updated for ${pos.symbol}`);
      setModifyPosId(null);
    } catch (e) {
      setOrderMsg(`✗ Modify failed: ${e instanceof Error ? e.message : "error"}`);
    }
    setTimeout(() => setOrderMsg(""), 5000);
  };

  // ponytail: no trailing-stop endpoint on broker API — toggle removed (was local-only lie).
  // Use Modify SL/TP (brokersApi.modifyPosition → /{name}/modify) for real protection.

  // Keyboard shortcuts — every entry in KEYBOARD_SHORTCUTS is handled here (F32).
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // F32: Esc now really closes the topmost dialog.
      if (e.key === "Escape") {
        if (previewOpen) { setPreviewOpen(false); return; }
        if (closePosId) { setClosePosId(null); return; }
        if (modifyPosId) { setModifyPosId(null); return; }
      }
      // F32: Ctrl+Enter submits the order the same way the Confirm button does.
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        if (previewOpen) { submitOrder(); return; }
        if (activeAcct && !orderFlowGuard) setPreviewOpen(true);
        return;
      }
      if (e.key === "F1") { e.preventDefault(); setOrderSide(s => s === "buy" ? "sell" : "buy"); }
      if (e.key === "ArrowUp" && e.target instanceof HTMLInputElement) {
        const inp = e.target as HTMLInputElement;
        if (inp.type === "number") { inp.stepUp(); inp.dispatchEvent(new Event("input", { bubbles: true })); }
      }
      if (e.key === "ArrowDown" && e.target instanceof HTMLInputElement) {
        const inp = e.target as HTMLInputElement;
        if (inp.type === "number") { inp.stepDown(); inp.dispatchEvent(new Event("input", { bubbles: true })); }
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  });

// MT5 full-transaction state
const [historyTab, setHistoryTab] = useState<"closed" | "pending">("closed");
const [tradeHistory, setTradeHistory] = useState<TradeDetail[]>([]);
const [historyLoading, setHistoryLoading] = useState(false);
const [historyError, setHistoryError] = useState<string | null>(null);
const [historyFilter, setHistoryFilter] = useState({ symbol: "", dateFrom: "", dateTo: "" });
const [selectedTrade, setSelectedTrade] = useState<TradeDetail | null>(null);

// MT5 history fetch — uses /api/trade_history/history with MT5 fallback
useEffect(() => {
  const cancelled = false;
  const loadHistory = async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const params = new URLSearchParams();
      if (historyFilter.symbol) params.set("symbol", historyFilter.symbol);
      if (historyFilter.dateFrom) params.set("date_from", historyFilter.dateFrom);
      if (historyFilter.dateTo) params.set("date_to", historyFilter.dateTo);
      const res = await fetch(`/api/trading/history?${params.toString()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: TradeHistoryResponse = await res.json();
      if (!cancelled) {
        setTradeHistory(data.trades ?? []);
        setHistoryError(null);
      }
    } catch (e) {
      if (!cancelled) {
        setTradeHistory([]);
        setHistoryError(e instanceof Error ? e.message : "history unavailable");
      }
    } finally {
      if (!cancelled) setHistoryLoading(false);
    }
  };
  loadHistory();
}, [historyFilter.symbol, historyFilter.dateFrom, historyFilter.dateTo]);

const [pendingOrders, setPendingOrders] = useState<PendingOrder[]>([]);
const [pendingLoading, setPendingLoading] = useState(false);
const [pendingError, setPendingError] = useState<string | null>(null);

// `/api/trading/orders` is closed trade history, so it cannot populate this
// tab. `/api/trading/pending` reads the execution manager's own open-order
// set, and cancel targets the order id that `/pending` returned.
const loadPendingOrders = useCallback(async () => {
  setPendingLoading(true);
  try {
    const data = await tradingApi.getPendingOrders();
    setPendingOrders(data.orders ?? []);
    setPendingError(null);
  } catch (e) {
    setPendingOrders([]);
    setPendingError(e instanceof Error ? e.message : "pending orders unavailable");
  } finally {
    setPendingLoading(false);
  }
}, []);

useEffect(() => {
  void loadPendingOrders();
}, [activeAcct, loadPendingOrders]);

const cancelPendingOrder = async (orderId: string) => {
  try {
    const result = await tradingApi.cancelOrder(orderId);
    if (!result.success) {
      setOrderMsg(`Cancel refused for ${orderId}`);
      return;
    }
    setOrderMsg(`Cancel submitted for ${orderId}`);
    await loadPendingOrders();
  } catch (e) {
    setOrderMsg(e instanceof Error ? e.message : "cancel failed");
  }
};
const positionColumns = [
    { key: "symbol", label: "Symbol", render: (r: PositionUI) => <span className="font-medium text-white">{r.symbol}</span>, width: "90px" },
    { key: "side", label: "Side", sortable: true, render: (r: PositionUI) => (
      <Badge variant={r.side === "long" ? "success" : "danger"} size="sm">{r.side.toUpperCase()}</Badge>
    ), width: "55px" },
    { key: "quantity", label: "Qty", align: "right" as const, render: (r: PositionUI) => <span className="font-mono">{r.quantity}</span>, width: "65px" },
    { key: "entryPrice", label: "Entry", align: "right" as const, render: (r: PositionUI) => <span className="font-mono text-white/60">{formatPrice(r.entryPrice, "$")}</span>, width: "85px" },
    { key: "currentPrice", label: "Current", align: "right" as const, render: (r: PositionUI) => <span className="font-mono">{formatPrice(r.currentPrice, "$")}</span>, width: "85px" },
    { key: "pnl", label: "P&L", align: "right" as const, sortable: true, render: (r: PositionUI) => (
      <span className={cn("font-mono font-medium transition-colors duration-300", pnlColor(r.pnl))}>{formatCurrency(r.pnl)}</span>
    ), width: "100px" },
    { key: "pnlPercent", label: "P&L %", align: "right" as const, render: (r: PositionUI) => (
      <span className={cn("font-mono text-xs", pnlColor(r.pnlPercent))}>{formatPercent(r.pnlPercent)}</span>
    ), width: "70px" },
    { key: "sl", label: "SL", align: "right" as const, render: (r: PositionUI) => (
      <span className="font-mono text-xs text-white/50">{r.stopLoss ? r.stopLoss.toFixed(5) : "—"}</span>
    ), width: "80px" },
    { key: "actions", label: "", render: (r: PositionUI) => (
      <div className="flex items-center gap-1">
        <Tooltip content="Modify SL/TP">
          <button onClick={() => openModify(r)}
            className="p-1 rounded hover:bg-cyan-500/10 text-white/30 hover:text-cyan-400 transition-colors">
            <SlidersHorizontal className="w-3.5 h-3.5" />
          </button>
        </Tooltip>
        <Tooltip content="Close position">
          <button onClick={() => { setClosePosId(r.id); setClosePercent("100"); }}
            className="p-1 rounded hover:bg-loss/10 text-white/30 hover:text-loss transition-colors">
            <X className="w-3.5 h-3.5" />
          </button>
        </Tooltip>
      </div>
    ), width: "40px" },
  ];

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <ArrowLeftRight className="w-5 h-5 text-emerald-400" />
            Live Trading
          </h2>
          <p className="text-sm text-white/40">Multi-broker execution • Cross-broker routing • Real-time monitoring</p>
        </div>
        <div className="flex items-center gap-2">
          <div
            className="relative"
            onMouseEnter={() => setShowShortcuts(true)}
            onMouseLeave={() => setShowShortcuts(false)}
            onFocus={() => setShowShortcuts(true)}
            onBlur={() => setShowShortcuts(false)}
          >
            <Button
              variant="ghost" size="sm" className="h-8 w-8 p-0"
              aria-label="Show keyboard shortcuts"
              aria-expanded={showShortcuts}
              onClick={() => setShowShortcuts(v => !v)}
            >
              <Keyboard className="w-3.5 h-3.5" />
            </Button>
            {showShortcuts && (
              <div className="absolute right-0 top-full mt-2 z-50 w-56 p-3 rounded-xl glass-strong animate-slide-down">
                <p className="text-[10px] text-white/40 uppercase tracking-wider mb-2">Shortcuts</p>
                {KEYBOARD_SHORTCUTS.map(s => (
                  <div key={s.key} className="flex items-center justify-between py-1">
                    <kbd className="text-[10px] px-1.5 py-0.5 rounded bg-white/[0.06] text-white/60 font-mono">{s.key}</kbd>
                    <span className="text-[10px] text-white/40">{s.action}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          {/* F28: this button had no onClick and no href, so it did nothing.
              /config is where MT5 account credentials live. */}
          <Link
            href="/config"
            className="inline-flex items-center justify-center gap-1.5 h-8 px-3 text-xs font-medium rounded-xl border border-transparent text-white/40 hover:text-white/60 hover:bg-white/[0.04] transition-[color,background-color,border-color,opacity] duration-200"
          >
            <span className="w-5 h-5 flex items-center justify-center opacity-70"><Settings className="w-3.5 h-3.5" /></span>
            Broker Config
          </Link>
          {/* F29: this used to call refreshAll(), which refetches
              agents/portfolio/risk/health — none of the broker data this page
              renders. It now re-runs this page's own broker fetch. */}
          <Button
            variant="secondary" size="sm"
            onClick={() => { fetchData(); }}
            disabled={loading}
            aria-label="Refresh broker accounts and positions"
          >
            <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
          </Button>
        </div>
      </div>

      {/* Account Selector — Enhanced */}
      <Card className="p-2">
        <div className="flex items-center gap-2 overflow-x-auto">
          {accounts.map(acc => (
            <button
              key={acc.id}
              onClick={() => setActiveAccount(acc.id)}
              className={cn(
                "flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs transition-[color,background-color,border-color,opacity] duration-200 whitespace-nowrap flex-1 min-w-[160px]",
                resolvedAccount?.id === acc.id
                  ? "bg-white/[0.08] border border-white/[0.12] text-white"
                  : "text-white/40 hover:text-white/60 hover:bg-white/[0.03] border border-transparent",
              )}
            >
              <div className={cn(
                "w-2 h-2 rounded-full shrink-0",
                acc.status === "connected" ? "bg-profit shadow-[0x0_6px_rgba(52,211,153,0.5)]" :
                acc.status === "error" ? "bg-loss" : "bg-white/20",
              )} />
              <div className="text-left min-w-0">
                <div className="flex items-center gap-1.5">
                  <p className="font-medium text-xs">{acc.name}</p>
                  <span className="text-[9px] text-white/30 font-mono">{acc.login}</span>
                </div>
                <p className="text-[9px] text-white/30 truncate">{acc.server} · {acc.currency}</p>
              </div>
              <div className="ml-auto text-right">
                {/* F8: an offline terminal reports no equity and no margin. It
                    must not read as "$0.00" next to a green "connected" dot. */}
                {acc.offline ? (
                  <span className="font-mono text-[11px] text-amber-400/80 block" title="MT5 did not report account data">
                    offline
                  </span>
                ) : (
                  <>
                    <span className="font-mono text-[11px] text-emerald-400 block">
                      {acc.equity == null ? "—" : formatCurrency(acc.equity)}
                    </span>
                    <span className="text-[9px] text-white/20">
                      M: {acc.margin == null ? "—" : formatCurrency(acc.margin)}
                    </span>
                  </>
                )}
              </div>
            </button>
          ))}
        </div>
      </Card>

      {/* F7: fail-closed banner. A broker outage is NOT a flat account, and it is
          not an empty position list — it is an absence of measurement. */}
      {brokerError && (
        <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-red-400 font-medium">Broker data unavailable — trading is fail-closed</p>
            <p className="text-xs text-red-400/70 mt-0.5">
              {brokerError} Positions, P&amp;L, win rate and account figures below are unmeasured and render as
              “—”. No position shown is a flat position; it is a missing reading.
            </p>
          </div>
          <Button variant="ghost" size="sm" className="shrink-0" onClick={() => { fetchData(); }} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
          </Button>
        </div>
      )}
      {!brokerError && activePositionsFailed && (
        <div role="alert" className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-400 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-amber-400 font-medium">
              Positions unmeasured for {activeAcct?.name ?? "the active account"}
            </p>
            <p className="text-xs text-amber-400/70 mt-0.5">
              {posErrors[resolvedAccount?.id ?? ""] ?? "the position request did not complete"} — the tables
              below show no rows because none could be read, not because the account is flat.
            </p>
          </div>
        </div>
      )}

      {/* Aggregated Stats Bar: asymmetric hero + pair */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* F7 + StatusCard change-prop defect: `change` is rendered through
            formatPercent(Math.abs(change)), so passing a CURRENCY there printed
            "+500.00%" in green beside a -$500.00 loss. P&L is carried as the
            value only; no percent is asserted from a currency. */}
        <StatusCard title="Total P&L"
          value={totalPnl == null ? "—" : totalPnl}
          variant={totalPnl == null ? "default" : totalPnl >= 0 ? "success" : "danger"}
          format="currency" icon={<Wallet className="w-4 h-4" />} loading={loading}
          subtitle={totalPnl == null ? "unmeasured" : "unrealized"} className="col-span-2" />
        <StatusCard title="Win Rate"
          value={winRate == null ? "—" : `${winRate.toFixed(1)}%`}
          format="text" variant="info"
          icon={<TrendingUp className="w-4 h-4" />} subtitle={positionsSubtitle} loading={loading} />
        <StatusCard title="Avg R:R"
          value={avgRR == null ? "—" : avgRR.toFixed(2)}
          format="text" variant="default"
          icon={<BarChart3 className="w-4 h-4" />}
          subtitle={avgRR == null ? "unmeasured" : "mean |P&L %| per position"} loading={loading} />
        <StatusCard title="Open P&L" value={openPnl == null ? "—" : openPnl}
          variant={openPnl == null ? "default" : openPnl >= 0 ? "success" : "danger"} format="currency"
          icon={<Activity className="w-4 h-4" />} loading={loading}
          subtitle={openPnl == null ? "unmeasured" : undefined} className="col-span-2 md:col-span-2" />
      </div>

      {/* Consolidated account totals across every CONNECTED account. An offline
          account contributes an unknown, so the totals are unknown too — they are
          not "the total of the accounts that happened to answer". */}
      {connectedAccounts.length > 0 && (
        <div className="grid grid-cols-3 gap-3">
          <div className="bbg-cell">
            <p className="text-[10px] text-white/30 mb-0.5">Total Equity</p>
            <p className={cn("text-sm font-mono font-bold", totalEquity == null ? "text-white/30" : "text-white")}>
              {totalEquity == null ? "—" : formatCurrency(totalEquity)}
            </p>
          </div>
          <div className="bbg-cell">
            <p className="text-[10px] text-white/30 mb-0.5">Total Balance</p>
            <p className={cn("text-sm font-mono font-bold", totalBalance == null ? "text-white/30" : "text-white")}>
              {totalBalance == null ? "—" : formatCurrency(totalBalance)}
            </p>
          </div>
          <div className="bbg-cell">
            <p className="text-[10px] text-white/30 mb-0.5">Total Margin</p>
            <p className={cn("text-sm font-mono", totalMargin == null ? "text-white/30" : "text-white")}>
              {totalMargin == null ? "—" : formatCurrency(totalMargin)}
            </p>
          </div>
        </div>
      )}

      {/* Main Trading Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Left Column — Order Entry */}
        <div className="space-y-4">
          {activeAcct && (
            <Card>
              <CardHeader>
                <CardTitle>{activeAcct.name}</CardTitle>
                {/* F8: a 200 response carrying {offline:true} means MT5 did not
                    answer. That must not render as a green "Connected" with a
                    $0.00 balance, so `offline` is checked first and wins. */}
                {activeAcct.offline ? (
                  <Badge variant="warning" size="sm">
                    <><Unplug className="w-3 h-3 mr-1" /> Terminal offline</>
                  </Badge>
                ) : (
                  <Badge variant={activeAcct.status === "connected" ? "success" : "danger"} size="sm">
                    {activeAcct.status === "connected" ? <><Plug className="w-3 h-3 mr-1" /> Connected</> : <><Unplug className="w-3 h-3 mr-1" /> Disconnected</>}
                  </Badge>
                )}
              </CardHeader>
              <CardContent>
                {activeAcct.offline && (
                  <div className="mb-3 p-2 rounded-lg bg-amber-500/10 border border-amber-500/20">
                    <p className="text-[11px] text-amber-400">
                      MT5 did not report account data. Balance, equity and margin below are unknown,
                      not zero.
                    </p>
                  </div>
                )}
                <div className="grid grid-cols-2 gap-2">
                  <div className="bbg-cell">
                    <p className="text-[10px] text-white/30 mb-0.5">Balance</p>
                    <p className="text-sm font-mono font-bold text-white">
                      {activeAcct.balance == null ? "—" : formatCurrency(activeAcct.balance)}
                    </p>
                  </div>
                  <div className="bbg-cell">
                    <p className="text-[10px] text-white/30 mb-0.5">Equity</p>
                    <p className="text-sm font-mono font-bold text-white">
                      {activeAcct.equity == null ? "—" : formatCurrency(activeAcct.equity)}
                    </p>
                  </div>
                  <div className="bbg-cell">
                    <p className="text-[10px] text-white/30 mb-0.5">Margin</p>
                    <p className="text-sm font-mono text-white">
                      {activeAcct.margin == null ? "—" : formatCurrency(activeAcct.margin)}
                    </p>
                  </div>
                  <div className="bbg-cell">
                    <p className="text-[10px] text-white/30 mb-0.5">Margin Lvl</p>
                    {/* An unmeasured margin level is not 0%, and 0% would paint
                        the red "margin call" state on an account nobody measured. */}
                    <p className={cn(
                      "text-sm font-mono font-bold",
                      activeAcct.marginLevel == null ? "text-white/30"
                        : activeAcct.marginLevel > 300 ? "text-profit"
                        : activeAcct.marginLevel > 100 ? "text-warning" : "text-loss",
                    )}>
                      {activeAcct.marginLevel == null ? "—" : `${activeAcct.marginLevel.toFixed(1)}%`}
                    </p>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2 text-[10px] text-white/20 font-mono">
                  <Globe className="w-3 h-3" /> {activeAcct.login || "—"}@{activeAcct.server || "—"} · 1:{activeAcct.leverage ?? "—"}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Order Entry */}
          <Card>
            <CardHeader>
              <CardTitle>Quick Order</CardTitle>
              <Badge variant="info" size="sm">Smart Routing</Badge>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {/* Side Toggle */}
                <div className="flex gap-2">
                  <button
                    className={cn("flex-1 py-2.5 rounded-xl text-sm font-bold transition-[color,background-color,border-color,opacity] duration-200",
                      orderSide === "buy"
                        ? "bg-profit text-white border border-profit shadow-[0_0_12px_rgba(52,211,153,0.15)]"
                        : "bg-white/[0.03] text-white/30 border border-white/[0.06] hover:border-white/[0.12]",
                    )}
                    onClick={() => setOrderSide("buy")}
                  >
                    BUY
                  </button>
                  <button
                    className={cn("flex-1 py-2.5 rounded-xl text-sm font-bold transition-[color,background-color,border-color,opacity] duration-200",
                      orderSide === "sell"
                        ? "bg-loss text-white border border-loss shadow-[0_0_12px_rgba(248,113,113,0.15)]"
                        : "bg-white/[0.03] text-white/30 border border-white/[0.06] hover:border-white/[0.12]",
                    )}
                    onClick={() => setOrderSide("sell")}
                  >
                    SELL
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <Input label="Symbol" value={orderSymbol} onChange={e => setOrderSymbol(e.target.value.toUpperCase())} />
                  {/* F30: OCO and OTO were offered here but the backend OrderType
                      enum has neither (types/orders.py:16-24), so brokers.py:146
                      raised and the request 502'd only AFTER the operator filled
                      in a six-field form. Removed. The remaining four are all
                      real enum members — no gap is left in the list. */}
                  <Select label="Type" value={orderType} onChange={e => setOrderType(e.target.value)}
                    options={[
                      { value: "market", label: "Market" },
                      { value: "limit", label: "Limit" },
                      { value: "stop", label: "Stop" },
                      { value: "stop_limit", label: "Stop Limit" },
                    ]}
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <Input label="Quantity" type="number" step="0.01" min="0" value={orderQty} onChange={e => setOrderQty(e.target.value)} />
                  {(orderType === "limit" || orderType === "stop" || orderType === "stop_limit") && (
                    <Input
                      label={orderType === "stop" ? "Stop trigger price" : "Limit price"}
                      type="number" step="0.00001" value={orderPrice} onChange={e => setOrderPrice(e.target.value)}
                      placeholder={orderType === "stop" ? "Sent as stop_price" : "Sent as price"} />
                  )}
                </div>

                {/* F31: SL/TP are collected but the entry endpoint cannot carry
                    them, so the form says so up front and submitOrder blocks.
                    Protection is applied after the fill via Modify SL/TP. */}
                <div className="space-y-2">
                  <div className="grid grid-cols-2 gap-2">
                    <Input label="Stop Loss" type="number" step="0.00001" value={orderSL} onChange={e => setOrderSL(e.target.value)}
                      placeholder={orderSide === "buy" ? "Below entry" : "Above entry"} className="text-loss/80" />
                    <Input label="Take Profit" type="number" step="0.00001" value={orderTP} onChange={e => setOrderTP(e.target.value)}
                      placeholder={orderSide === "buy" ? "Above entry" : "Below entry"} className="text-profit/80" />
                  </div>
                  <p className="text-[10px] text-amber-400/80 leading-relaxed">
                    This order endpoint has no stop-loss or take-profit field, so submitting with either set is
                    blocked. Submit the entry, then apply protection from the position row&rsquo;s
                    Modify&nbsp;SL/TP action once a ticket exists.
                  </p>
                </div>

                {/* Estimated Cost & Risk */}
                <div className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/[0.04] text-[11px]">
                  <div className="flex items-center gap-1.5 text-white/40">
                    <DollarSign className="w-3 h-3" />
                    <span>Est. Cost:</span>
                    <span className="font-mono text-white/70" title={estimatedCost == null ? "no quote and no quantity — cost is unmeasured" : undefined}>
                      {estimatedCost == null ? "—" : formatCurrency(estimatedCost)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 text-white/40">
                    <Percent className="w-3 h-3" />
                    <span>Risk:</span>
                    {/* F8 follow-on: no balance means no denominator, so the risk
                        percentage is unknown — not 0.00% on an offline account. */}
                    <span className={cn(
                      "font-mono",
                      riskPercent == null ? "text-white/30"
                        : riskPercent > 2 ? "text-loss" : riskPercent > 0.5 ? "text-warning" : "text-white/70",
                    )}>
                      {riskPercent == null ? "—" : `${riskPercent.toFixed(2)}%`}
                    </span>
                  </div>
                </div>

                {orderFlowGuard && (
                  <div className="p-2 rounded bg-amber-500/10 border border-amber-500/20 text-[11px] text-amber-400">{orderFlowGuard}</div>
                )}
                {/* Submit + Preview */}
                <div className="flex gap-2">
                  <Button
                    className={cn("flex-1 h-11 text-sm font-bold",
                      orderSide === "buy" ? "bg-profit text-black hover:brightness-110" : "bg-loss text-white hover:brightness-110",
                    )}
                    icon={<Send className="w-4 h-4" />}
                    iconPosition="left"
                    onClick={() => setPreviewOpen(true)}
                  >
                    Preview {orderSide === "buy" ? "BUY" : "SELL"}
                  </Button>
                </div>
                {orderMsg && (
                  <p className="text-[11px] text-center text-white/50 mt-1">{orderMsg}</p>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Watchlist */}
          <Card>
            <CardHeader>
              <CardTitle>Watchlist</CardTitle>
              <Badge variant="info" size="sm"><Star className="w-3 h-3 mr-1" />{watchlist.length}</Badge>
            </CardHeader>
            <CardContent>
              <div className="space-y-1">
                {watchlist.map(symbol => {
                  const wsPrice = realtimePrices[symbol];
                  const restItem = restPrices[symbol];
                  const price = wsPrice?.price ?? restItem?.price;
                  // `?? 0` here made an unreported 24h change render as a green
                  // "+0.00%" gain. A measured 0 is "flat"; an absent one is unknown.
                  const change = wsPrice?.change_24h ?? restItem?.change;
                  return (
                    <div key={symbol} className="flex items-center justify-between p-1.5 rounded-lg hover:bg-white/[0.02] group">
                      <div className="flex items-center gap-2">
                        <button onClick={() => removeFromWatchlist(symbol)}
                          className="opacity-0 group-hover:opacity-100 transition-opacity text-white/20 hover:text-loss">
                          <X className="w-3 h-3" />
                        </button>
                        <span className="text-xs font-mono text-white/70">{symbol}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {price != null ? <span className="text-xs font-mono text-white">{formatPrice(price, "$")}</span> : <span className="text-xs text-white/20">—</span>}
                        {price != null && (
                          isMeasured(change) ? (
                            <span className={cn("text-[10px] font-mono w-14 text-right", change >= 0 ? "text-profit" : "text-loss")}>
                              {change >= 0 ? "+" : ""}{change.toFixed(2)}%
                            </span>
                          ) : (
                            <span className="text-[10px] font-mono w-14 text-right text-white/25" title="Backend reported no 24h change">—</span>
                          )
                        )}
                      </div>
                    </div>
                  );
                })}
                <div className="flex gap-1 pt-1">
                  <Input placeholder="Add symbol..." value={newWatchSymbol} onChange={e => setNewWatchSymbol(e.target.value.toUpperCase())}
                    onKeyDown={e => { if (e.key === "Enter") addToWatchlist(); }} className="h-7 text-[10px]" />
                  <Button variant="ghost" size="sm" className="h-7 w-7 p-0 shrink-0" onClick={addToWatchlist}>
                    <TrendingUp className="w-3 h-3" />
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Column — Positions & Market Data */}
        <div className="xl:col-span-2 space-y-4">
          {/* Positions Table */}
          <Card>
            <CardHeader>
              <CardTitle>Open Positions</CardTitle>
              <div className="flex items-center gap-2">
                {/* F7: "0 positions" is only assertable when the list was read.
                    While it was not, the count and the P&L badge both read
                    "unmeasured" rather than "0 positions / $0.00". */}
                <span className="text-[11px] text-white/30">
                  {positionsUnmeasured ? "count unmeasured" : `${accountPositions.length} positions`}
                </span>
                {!positionsUnmeasured && accountPositions.length > 0 && activeAcct ? (
                  <Button size="sm" variant="danger" onClick={flattenAllPositions}>
                    Flatten all
                  </Button>
                ) : null}
                {totalPnl == null ? (
                  <Badge variant="default" size="sm">P&amp;L —</Badge>
                ) : (
                  <Badge variant={totalPnl >= 0 ? "success" : "danger"} size="sm">
                    {totalPnl >= 0 ? "+" : ""}{formatCurrency(totalPnl)}
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent>
              {positionsUnmeasured && !loading ? (
                <div className="text-center py-10" role="alert">
                  <AlertTriangle className="w-6 h-6 mx-auto mb-2 opacity-40 text-amber-400" />
                  <p className="text-sm text-amber-400">Position list could not be read</p>
                  <p className="text-xs text-white/40 mt-1">
                    No rows are shown because none were retrieved. This is not an account with no positions.
                  </p>
                </div>
              ) : (
                <DataTable columns={positionColumns} data={accountPositions}
                  keyExtractor={p => p.id} loading={loading} emptyMessage="No open positions" />
              )}
            </CardContent>
          </Card>

          {/* Close Position Dialog */}
          <Dialog open={!!closePosId} onClose={() => setClosePosId(null)} title="Close Position">
            {(() => {
              const pos = positions.find(p => p.id === closePosId);
              if (!pos) return null;
              return (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs text-white/60">
                    <span>{pos.symbol} ({pos.side.toUpperCase()})</span>
                    <span className="font-mono">{formatCurrency(pos.pnl)}</span>
                  </div>
                  <Input label="Close %" type="number" min="1" max="100" value={closePercent}
                    onChange={e => setClosePercent(e.target.value)} />
                  <div className="flex gap-2">
                    {[25, 50, 75, 100].map(pct => (
                      <Button key={pct} variant={closePercent === String(pct) ? "primary" : "secondary"} size="sm"
                        onClick={() => setClosePercent(String(pct))}>{pct}%</Button>
                    ))}
                  </div>
                  <div className="flex gap-2 pt-2">
                    <Button variant="ghost" className="flex-1" onClick={() => setClosePosId(null)}>Cancel</Button>
                    <Button variant="danger" className="flex-1" onClick={() => closePosition(pos, parseFloat(closePercent) || 100)}>
                      Close {closePercent}%
                    </Button>
                  </div>
                </div>
              );
            })()}
          </Dialog>

          {/* Modify SL/TP Dialog — real broker modify via brokersApi.modifyPosition */}
          <Dialog open={!!modifyPosId} onClose={() => setModifyPosId(null)} title="Modify SL / TP">
            {(() => {
              const pos = positions.find(p => p.id === modifyPosId);
              if (!pos) return null;
              return (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs text-white/60">
                    <span>{pos.symbol} ({pos.side.toUpperCase()})</span>
                    <span className="font-mono">{formatCurrency(pos.entryPrice)} entry</span>
                  </div>
                  <Input label="Stop Loss (price)" type="number" step="0.00001" value={newSL}
                    onChange={e => setNewSL(e.target.value)} placeholder="leave empty to keep" />
                  <Input label="Take Profit (price)" type="number" step="0.00001" value={newTP}
                    onChange={e => setNewTP(e.target.value)} placeholder="leave empty to keep" />
                  <div className="flex gap-2 pt-2">
                    <Button variant="ghost" className="flex-1" onClick={() => setModifyPosId(null)}>Cancel</Button>
                    <Button variant="primary" className="flex-1" onClick={() => modifySLTP(pos)}>
                      Save SL/TP
                    </Button>
                  </div>
                </div>
              );
            })()}
          </Dialog>

          {/* Order Preview Dialog */}
          <Dialog open={previewOpen} onClose={() => setPreviewOpen(false)} title="Order Preview">
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2 rounded bg-white/[0.03]">
                  <span className="text-white/30 block">Symbol</span>
                  <span className="font-mono text-white/80">{orderSymbol}</span>
                </div>
                <div className="p-2 rounded bg-white/[0.03]">
                  <span className="text-white/30 block">Side</span>
                  <Badge variant={orderSide === "buy" ? "success" : "danger"} size="sm" className="mt-0.5">{orderSide.toUpperCase()}</Badge>
                </div>
                <div className="p-2 rounded bg-white/[0.03]">
                  <span className="text-white/30 block">Type</span>
                  <span className="font-mono text-white/80 capitalize">{orderType.replace("_", " ")}</span>
                </div>
                <div className="p-2 rounded bg-white/[0.03]">
                  <span className="text-white/30 block">Quantity</span>
                  <span className="font-mono text-white/80">{qtyNum}</span>
                </div>
                {orderType !== "market" && (
                  <div className="p-2 rounded bg-white/[0.03]">
                    <span className="text-white/30 block">
                      {orderType === "stop" ? "Stop trigger (stop_price)" : "Limit price (price)"}
                    </span>
                    <span className="font-mono text-white/80">
                      {priceNum != null && priceNum > 0 ? formatPrice(priceNum, "$") : "—"}
                    </span>
                  </div>
                )}
                <div className="p-2 rounded bg-white/[0.03]">
                  <span className="text-white/30 block">Est. Cost</span>
                  <span className="font-mono text-white/80" title={estimatedCost == null ? "no quote and no quantity — cost is unmeasured" : undefined}>
                    {estimatedCost == null ? "—" : formatCurrency(estimatedCost)}
                  </span>
                </div>
              </div>

              {/* F31: an SL/TP set on this form cannot be transmitted, so the
                  preview says so and the Confirm button is disabled rather than
                  letting the operator believe a stop is attached. */}
              {(slNum > 0 || tpNum > 0) && (
                <div role="alert" className="p-2 rounded border border-amber-500/30 bg-amber-500/10">
                  <p className="text-xs text-amber-400 font-medium">
                    Stop loss {slNum > 0 ? formatPrice(slNum, "$") : "—"} / Take profit{" "}
                    {tpNum > 0 ? formatPrice(tpNum, "$") : "—"} will NOT be sent
                  </p>
                  <p className="text-[10px] text-amber-400/70 mt-1">
                    POST /api/brokers/&#123;name&#125;/order has no stop_loss or take_profit field. Submitting is
                    blocked rather than sending an unprotected order. Clear these and submit the entry, then set
                    protection with Modify SL/TP once a ticket exists.
                  </p>
                </div>
              )}
              {slNum > 0 && (
                <div className="flex items-center justify-between text-xs p-2 rounded bg-white/[0.03]">
                  <span className="text-white/40">Risk % of Account</span>
                  <span className={cn(
                    "font-mono font-bold",
                    riskPercent == null ? "text-white/30"
                      : riskPercent > 2 ? "text-loss" : riskPercent > 0.5 ? "text-warning" : "text-profit",
                  )}>
                    {riskPercent == null ? "—" : `${riskPercent.toFixed(2)}%`}
                  </span>
                </div>
              )}
              <div className="flex gap-2 pt-2">
                <Button variant="ghost" className="flex-1" onClick={() => setPreviewOpen(false)}>Cancel</Button>
                <Button
                  variant={orderSide === "buy" ? "primary" : "danger"}
                  className="flex-1"
                  onClick={submitOrder}
                  disabled={slNum > 0 || tpNum > 0}
                  title={slNum > 0 || tpNum > 0
                    ? "Blocked: this endpoint cannot transmit a stop loss or take profit"
                    : undefined}
                >
                  Confirm {orderSide.toUpperCase()}
                </Button>
              </div>
            </div>
          </Dialog>

          {/* Market Data Tabs */}
          <Tabs defaultValue="orderflow">
            <TabsList>
              <TabsTrigger value="orderflow"><Activity className="w-3.5 h-3.5 mr-1.5" />OrderFlow</TabsTrigger>
              <TabsTrigger value="orderbook"><BookOpen className="w-3.5 h-3.5 mr-1.5" />Order Book</TabsTrigger>
              <TabsTrigger value="trades"><ListOrdered className="w-3.5 h-3.5 mr-1.5" />Time & Sales</TabsTrigger>
              <TabsTrigger value="prices"><BarChart3 className="w-3.5 h-3.5 mr-1.5" />Prices</TabsTrigger>
            </TabsList>
            <TabsContent value="orderflow">
              <Card>
                <CardContent className="p-0 overflow-hidden">
                  <div className="h-[360px]">
                    <OrderFlowMap symbol={orderSymbol} tick={symbolTick} initialMid={priceNum || 0} />
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            {/* Order Book / DOM */}
            <TabsContent value="orderbook">
              <Card>
                <CardHeader>
                  <CardTitle>Depth of Market</CardTitle>
                  <div className="flex items-center gap-2">
                    {orderBookError && <span className="text-[10px] text-amber-400/70 font-mono">live book unavailable</span>}
                  <button onClick={() => setOrderBookOpen(!orderBookOpen)}
                    className="text-white/30 hover:text-white/50 transition-colors">
                    {orderBookOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                  </button>
                  </div>
                </CardHeader>
                {orderBookOpen && (
                  <CardContent>
                    <div className="grid grid-cols-2 gap-4">
                      {/* Bids */}
                      <div>
                        <div className="flex items-center justify-between text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.06] mb-1">
                          <span>Bids</span>
                          <span className="text-profit">Size</span>
                          <span>Total</span>
                        </div>
                        <div className="space-y-[1px] max-h-[180px] overflow-y-auto">
                          {(orderBook?.bids ?? []).map((level, i) => (
                            <div key={i} className="flex items-center justify-between text-[11px] font-mono relative">
                              <div className="absolute right-0 top-0 bottom-0 bg-profit/5"
                                style={{ width: `${(level.total / (orderBook?.bids[orderBook.bids.length - 1]?.total || 1)) * 100}%` }} />
                              <span className="text-profit/90 z-10 relative">{level.price.toFixed(2)}</span>
                              <span className="text-white/60 z-10 relative">{level.size.toFixed(3)}</span>
                              <span className="text-white/30 z-10 relative">{level.total.toFixed(3)}</span>
                            </div>
                          ))}
                          {!orderBook?.bids?.length && (
                            <p className="text-[10px] text-white/20 py-4 text-center">No order book data</p>
                          )}
                        </div>
                      </div>
                      {/* Asks */}
                      <div>
                        <div className="flex items-center justify-between text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.06] mb-1">
                          <span>Asks</span>
                          <span className="text-loss">Size</span>
                          <span>Total</span>
                        </div>
                        <div className="space-y-[1px] max-h-[180px] overflow-y-auto">
                          {(orderBook?.asks ?? []).map((level, i) => (
                            <div key={i} className="flex items-center justify-between text-[11px] font-mono relative">
                              <div className="absolute right-0 top-0 bottom-0 bg-loss/5"
                                style={{ width: `${(level.total / (orderBook?.asks[orderBook.asks.length - 1]?.total || 1)) * 100}%` }} />
                              <span className="text-loss/90 z-10 relative">{level.price.toFixed(2)}</span>
                              <span className="text-white/60 z-10 relative">{level.size.toFixed(3)}</span>
                              <span className="text-white/30 z-10 relative">{level.total.toFixed(3)}</span>
                            </div>
                          ))}
                          {!orderBook?.asks?.length && (
                            <p className="text-[10px] text-white/20 py-4 text-center">No order book data</p>
                          )}
                        </div>
                      </div>
                    </div>
                  </CardContent>
                )}
              </Card>
            </TabsContent>

            {/* Time & Sales — F43: this sat under a "Live" badge while `trades`
                was initialised to [] and never assigned, so it was permanently an
                empty list wearing a live badge. It is now fed by the real tick
                tape at GET /api/market/ticks/{symbol} (market.py:348-368), which
                fails closed to [] when the recorder has no coverage for the
                window. "Live" is now earned by an actual reading. */}
            <TabsContent value="trades">
              <Card>
                <CardHeader>
                  <CardTitle>Time &amp; Sales</CardTitle>
                  {tapeError ? (
                    <Badge variant="warning" size="sm"><Clock className="w-3 h-3 mr-1" />No feed</Badge>
                  ) : tapeLoading ? (
                    <Badge variant="default" size="sm"><Clock className="w-3 h-3 mr-1" />Loading</Badge>
                  ) : tape.length > 0 ? (
                    <Badge variant="success" size="sm" pulse><Clock className="w-3 h-3 mr-1" />Live</Badge>
                  ) : (
                    <Badge variant="default" size="sm"><Clock className="w-3 h-3 mr-1" />No ticks recorded</Badge>
                  )}
                </CardHeader>
                <CardContent>
                  <div className="max-h-[240px] overflow-y-auto">
                    <div className="flex items-center justify-between text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.06] mb-1 px-1">
                      <span>Time</span><span>Bid</span><span>Ask</span>
                    </div>
                    {tapeError ? (
                      <div className="text-center py-8">
                        <AlertTriangle className="w-6 h-6 mx-auto mb-2 opacity-40 text-amber-400" />
                        <p className="text-xs text-amber-400">Tick tape unavailable</p>
                        <p className="text-[10px] text-white/30 mt-1">{tapeError}</p>
                      </div>
                    ) : tape.length === 0 ? (
                      <p className="text-[11px] text-white/30 py-8 text-center">
                        {tapeLoading
                          ? "Loading recorded ticks…"
                          : "No ticks recorded for this symbol in the last 5 minutes."}
                      </p>
                    ) : (
                      <div className="space-y-[1px]">
                        {tape.map((t, i) => (
                          <div key={`${t.ts}-${i}`} className="flex items-center justify-between text-[11px] font-mono px-1 py-[1px] hover:bg-white/[0.02]">
                            <span className="text-white/30 w-20">{new Date(t.ts * 1000).toLocaleTimeString()}</span>
                            <span className="text-profit/90 w-20 text-right">{t.bid.toFixed(5)}</span>
                            <span className="text-loss/90 w-20 text-right">{t.ask.toFixed(5)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            {/* Live Prices (existing) */}
            <TabsContent value="prices">
              <Card>
                <CardHeader>
                  <CardTitle>Live Prices</CardTitle>
                  {/* The badge was `variant="success" pulse` unconditionally, so a
                      REST-only feed — no WebSocket at all — rendered the same
                      pulsing green as a live socket. The label changed; the
                      colour never did. */}
                  <Badge variant={Object.keys(realtimePrices).length > 0 ? "success" : "warning"} size="sm" pulse>
                    {Object.keys(realtimePrices).length > 0 ? "WS LIVE" : "REST — no websocket feed"}
                  </Badge>
                </CardHeader>
                <CardContent>
                  {Object.keys(realtimePrices).length > 0 ? (
                    <div className="space-y-1.5">
                      {Object.entries(realtimePrices).map(([symbol, data]) => (
                        <div key={symbol} className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                          <span className="text-xs font-mono text-white/70">{symbol}</span>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-mono text-white">${data.price.toLocaleString()}</span>
                            {isMeasured(data.change_24h) ? (
                              <span className={cn("text-[10px] font-mono", data.change_24h >= 0 ? "text-profit" : "text-loss")}>
                                {data.change_24h >= 0 ? "+" : ""}{data.change_24h.toFixed(2)}%
                              </span>
                            ) : (
                              <span className="text-[10px] font-mono text-white/25" title="Backend reported no 24h change">—</span>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      {watchlist.map(symbol => {
                        const item = restPrices[symbol];
                        if (!item) return null;
                        return (
                          <div key={symbol} className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                            <span className="text-xs font-mono text-white/70">{symbol}</span>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-mono text-white">${item.price.toLocaleString()}</span>
                              {/* An absent change must not be coloured: it is
                                  not a flat day, it is an unreported one. The
                                  green "+0.00%" this used to show was the
                                  `?? 0` at the mapper arriving here intact. */}
                              <span className={cn("text-[10px] font-mono",
                                !isMeasured(item.change) ? "text-white/20"
                                  : item.change >= 0 ? "text-profit" : "text-loss")}>
                                {isMeasured(item.change)
                                  ? `${item.change >= 0 ? "+" : ""}${item.change.toFixed(2)}%`
                                  : "—"}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>

          {/* MT5 Transaction History */}
          <Card>
            <CardHeader>
              <CardTitle>Transaction History</CardTitle>
              <Tabs defaultValue="closed" onValueChange={(value) => setHistoryTab(value as "closed" | "pending")}>
                <TabsList className="h-8">
                  <TabsTrigger value="closed">Closed Trades</TabsTrigger>
                  <TabsTrigger value="pending">Pending Orders</TabsTrigger>
                </TabsList>
              </Tabs>
            </CardHeader>
            <CardContent>
              {historyTab === "closed" && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Input placeholder="Filter symbol..." value={historyFilter.symbol}
                      onChange={e => setHistoryFilter(f => ({ ...f, symbol: e.target.value.toUpperCase() }))}
                      className="h-8 text-xs w-40" />
                    <Input type="date" value={historyFilter.dateFrom}
                      onChange={e => setHistoryFilter(f => ({ ...f, dateFrom: e.target.value }))}
                      className="h-8 text-xs w-36" />
                    <Input type="date" value={historyFilter.dateTo}
                      onChange={e => setHistoryFilter(f => ({ ...f, dateTo: e.target.value }))}
                      className="h-8 text-xs w-36" />
                    {historyLoading && <Badge variant="default" size="sm">Loading</Badge>}
                  </div>
                  {historyError && (
                    <div className="p-2 rounded bg-amber-500/10 border border-amber-500/20 text-xs text-amber-400">
                      {historyError}
                    </div>
                  )}
                  <DataTable
                    columns={[
                      { key: "id", label: "Ticket", render: (r: TradeDetail) => <span className="font-mono text-white/70">{r.ticket ?? r.id}</span>, width: "80px" },
                      { key: "symbol", label: "Symbol", render: (r: TradeDetail) => <span className="font-medium text-white">{r.symbol}</span>, width: "80px" },
                      { key: "side", label: "Side", render: (r: TradeDetail) => (
                        <Badge variant={r.side === "buy" ? "success" : "danger"} size="sm">{r.side.toUpperCase()}</Badge>
                      ), width: "55px" },
                      { key: "volume", label: "Volume", align: "right" as const, render: (r: TradeDetail) => (
                        <span className="font-mono text-xs">{r.volume != null ? r.volume.toFixed(2) : "—"}</span>
                      ), width: "70px" },
                      { key: "entry_price", label: "Entry", align: "right" as const, render: (r: TradeDetail) => (
                        <span className="font-mono text-xs text-white/60">{formatPrice(r.entry_price, "$")}</span>
                      ), width: "85px" },
                      { key: "exit_price", label: "Exit", align: "right" as const, render: (r: TradeDetail) => (
                        <span className="font-mono text-xs text-white/60">{r.exit_price != null ? formatPrice(r.exit_price, "$") : "—"}</span>
                      ), width: "85px" },
                      { key: "pnl", label: "P&L", align: "right" as const, sortable: true, render: (r: TradeDetail) => (
                        <span className={cn("font-mono text-xs", r.pnl == null ? "text-white/30" : pnlColor(r.pnl))}>
                          {r.pnl == null ? "—" : formatCurrency(r.pnl)}
                        </span>
                      ), width: "90px" },
                      { key: "commission", label: "Commission", align: "right" as const, render: (r: TradeDetail) => (
                        <span className="font-mono text-xs text-white/50">{r.commission ? formatCurrency(r.commission) : "—"}</span>
                      ), width: "90px" },
                      { key: "entry_time", label: "Entry Time", render: (r: TradeDetail) => (
                        <span className="text-xs text-white/50">{r.entry_time.toLocaleString()}</span>
                      ), width: "120px" },
                      { key: "exit_time", label: "Exit Time", render: (r: TradeDetail) => (
                        <span className="text-xs text-white/50">{r.exit_time ? r.exit_time.toLocaleString() : "—"}</span>
                      ), width: "120px" },
                      { key: "strategy", label: "Strategy", render: (r: TradeDetail) => (
                        <span className="text-xs text-white/60">{r.strategy ?? "—"}</span>
                      ), width: "90px" },
                      { key: "actions", label: "", render: (r: TradeDetail) => (
                        <div className="flex items-center gap-1">
                          <Button variant="ghost" size="sm" className="h-6 w-6 p-0"
                            onClick={() => setSelectedTrade(r)}>
                            <BookOpen className="w-3 h-3" />
                          </Button>
                        </div>
                      ), width: "40px" },
                    ]}
                    data={tradeHistory}
                    keyExtractor={r => r.id}
                    loading={historyLoading}
                    emptyMessage={historyError ? "History unavailable" : "No closed trades"}
                  />
                </div>
              )}
              {historyTab === "pending" && (
                <div className="space-y-2">
                  {pendingLoading && <p className="text-xs text-white/30 py-2">Loading pending orders...</p>}
                  {pendingError && (
                    <p className="text-xs text-amber-400 py-2">Pending orders unavailable — {pendingError}</p>
                  )}
                  {!pendingLoading && !pendingError && pendingOrders.length === 0 && (
                    <p className="text-xs text-white/30 py-4 text-center">No pending orders</p>
                  )}
                  {!pendingLoading && !pendingError && pendingOrders.length > 0 && (
                    pendingOrders.map(po => (
                      <div key={po.id} className="flex items-center justify-between p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.04]">
                        <div>
                          <p className="text-xs font-medium text-white/70">{po.symbol} pending order #{po.ticket ?? po.id}</p>
                          <p className="text-[10px] text-white/30">
                            {po.side.toUpperCase()} {po.quantity} @ {po.price == null ? "market" : po.price} · {po.status}
                          </p>
                        </div>
                        <Button variant="danger" size="sm" className="h-7 text-xs"
                          onClick={() => void cancelPendingOrder(po.id)}>Cancel</Button>
                      </div>
                    ))
                  )}
                </div>
              )}
            </CardContent>
          </Card>
          {/* Cross-Broker Status */}
          <Card>
            <CardHeader>
              <CardTitle>Cross-Broker Status</CardTitle>
              <Badge variant="success" size="sm"><Globe className="w-3 h-3 mr-1" /> Multi-Broker</Badge>
            </CardHeader>
            <CardContent>
              {brokerError ? (
                <p className="text-xs text-red-400 py-2">
                  Broker status could not be read — {brokerError}
                </p>
              ) : (
                <div className="space-y-2">
                  {accounts.map(acc => (
                    <div key={acc.id} className="flex items-center justify-between p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.04]">
                      <div className="flex items-center gap-2.5">
                        <div className={cn("w-2 h-2 rounded-full",
                          acc.status === "connected" ? "bg-profit" : acc.status === "error" ? "bg-loss" : "bg-white/20",
                        )} />
                        <div>
                          <p className="text-xs font-medium text-white/70">{acc.name}</p>
                          <p className="text-[10px] text-white/30">{acc.broker} · {acc.login || "—"}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        {/* F8: an offline terminal has no equity to print. */}
                        <span className="text-xs font-mono text-white/50">
                          {acc.equity == null ? "—" : formatCurrency(acc.equity)}
                        </span>
                        <Badge
                          variant={acc.offline ? "warning" : acc.status === "connected" ? "success" : "warning"}
                          size="sm" className="text-[9px]"
                        >
                          {acc.offline ? "offline" : acc.status}
                        </Badge>
                      </div>
                    </div>
                  ))}
                  {accounts.length === 0 && (
                    <p className="text-xs text-white/30 py-2">No broker accounts registered.</p>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
      <div className="mt-4">
        <TradeFeedbackPanel />
      </div>
    </div>
  );
}

export default function TradingPage() {
  return (
    <ErrorBoundary>
      <TradingDashboardContent />
    </ErrorBoundary>
  );
}