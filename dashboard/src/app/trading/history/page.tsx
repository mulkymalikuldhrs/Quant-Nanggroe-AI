"use client";
export const dynamic = "force-dynamic";

import { useState, useEffect } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { cn } from "@/lib/utils";
import { AlertTriangle, BarChart3, History, RefreshCw, TrendingDown, TrendingUp } from "lucide-react";

// F13: the backend contract is TradeHistoryResponse (quant_nanggroe/api/routes/
// trade_history.py:55-59) — { trades, total_count, limit, filters }. The old
// { events, pagination, stats } shape existed nowhere, so `res.ok` was always
// true, the error branch never fired, and every stat card rendered a fabricated 0.
interface TradeDetailRow {
  id: string;
  ticket: number | null;
  symbol: string;
  side: "buy" | "sell";
  // volume and pnl_pct are genuinely unknown for journal-sourced rows (the
  // backend sends null on purpose, trade_history.py:38-40) — they must render
  // as an em dash, never as 0.
  volume: number | null;
  entry_price: number;
  exit_price: number;
  entry_time: string;
  exit_time: string;
  pnl: number;
  pnl_pct: number | null;
  commission: number;
  swap: number;
  strategy: string | null;
  broker: string | null;
  comment: string | null;
}

interface TradeHistoryEnvelope {
  trades: TradeDetailRow[];
  total_count: number;
  limit: number;
  filters: Record<string, unknown>;
}

// Only the filters the backend actually accepts (symbol, date_from, date_to,
// strategy, limit). `page`, `timeframe` and `traded` were previously sent and
// silently ignored by FastAPI.
const LIMIT_OPTIONS = [50, 100, 250, 500] as const;


function TradeHistoryContent() {
  const [data, setData] = useState<TradeHistoryEnvelope | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filterSymbol, setFilterSymbol] = useState("");
  const [symbolDraft, setSymbolDraft] = useState("");
  const [filterStrategy, setFilterStrategy] = useState("");
  const [strategyDraft, setStrategyDraft] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [limit, setLimit] = useState<number>(50);

  const load = async () => {
    setError(null);
    try {
      const params = new URLSearchParams({ limit: String(limit) });
      if (filterSymbol) params.set("symbol", filterSymbol);
      if (filterStrategy) params.set("strategy", filterStrategy);
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      // The backend serves this at /api/trading/history; the Next proxy
      // forwards /api/* verbatim. There is no app/api/trade-history handler,
      // so the old /api/trade-history path reached FastAPI as a 404.
      const res = await fetch(`/api/trading/history?${params.toString()}`, { cache: "no-store" });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${res.status}`);
      }
      const json = (await res.json()) as TradeHistoryEnvelope;
      // Fail-closed shape check: an envelope missing `trades` means we are not
      // looking at the documented contract, so it is an error, not an empty list.
      if (!json || !Array.isArray(json.trades)) {
        throw new Error("Unrecognised /api/trading/history response — expected { trades, total_count, limit }");
      }
      setData({
        trades: json.trades,
        // total_count is len(trades) after the backend's own limit, so it is a
        // measurement of THIS response, not of the whole ledger.
        total_count: typeof json.total_count === "number" ? json.total_count : json.trades.length,
        limit: typeof json.limit === "number" ? json.limit : limit,
        filters: json.filters ?? {},
      });
    } catch (e) {
      setData(null);
      setError(e instanceof Error ? e.message : "Trade history unavailable");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    load();
    const iv = setInterval(load, 15000);
    return () => clearInterval(iv);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [limit, filterSymbol, filterStrategy, dateFrom, dateTo]);

  const trades = data?.trades ?? [];

  // ── Derived stats — every one is measured from the rows actually returned.
  // On error `data` is null, so every derived value is undefined and renders an
  // em dash rather than a fabricated 0.
  const closedCount = data ? trades.length : undefined;
  const winCount = data ? trades.filter(t => t.pnl > 0).length : undefined;
  const lossCount = data ? trades.filter(t => t.pnl < 0).length : undefined;
  const totalPnl = data ? trades.reduce((s, t) => s + t.pnl, 0) : undefined;
  // A percentage return needs a lot size, which the journal does not record, so
  // pnl_pct is null on those rows. Average only the rows that actually reported
  // one, and surface the coverage so a partial average never reads as complete.
  const pnlPctKnown = data ? trades.filter(t => t.pnl_pct != null) : [];
  const avgPnlPct = pnlPctKnown.length > 0
    ? pnlPctKnown.reduce((s, t) => s + (t.pnl_pct as number), 0) / pnlPctKnown.length
    : undefined;
  const bestTrade = data ? trades.reduce<TradeDetailRow | null>((b, t) => (b === null || t.pnl > b.pnl ? t : b), null) : null;
  const worstTrade = data ? trades.reduce<TradeDetailRow | null>((w, t) => (w === null || t.pnl < w.pnl ? t : w), null) : null;
  const lastExit = data && trades.length > 0
    ? trades.reduce((a, b) => (new Date(a.exit_time) >= new Date(b.exit_time) ? a : b))
    : null;
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-lg bg-purple-500/20 flex items-center justify-center">
            <History className="h-4 w-4 text-purple-400" />
          </div>
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Trade History</h2>
            <p className="text-sm text-muted-foreground">Closed trades from the canonical trade journal</p>
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={load} aria-label="Refresh trade history" disabled={loading}>
          <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 flex items-start gap-2">
          <AlertTriangle className="h-4 w-4 text-red-400 mt-0.5 shrink-0" />
          <div>
            <span className="text-sm text-red-400">{error}</span>
            <p className="text-xs text-red-400/70 mt-1">
              Trade history could not be read, so every figure below is unmeasured. An empty
              history and an unreadable one are not the same state.
            </p>
          </div>
        </div>
      )}

      {/* Stats — all derived from the returned rows; `data === null` on error, so
          every value falls through to an em dash rather than a fabricated 0. */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <History className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Trades Returned</span>
            </div>
            <div className="text-2xl font-bold">{closedCount ?? "—"}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingUp className="h-4 w-4 text-profit" />
              <span className="text-xs text-muted-foreground">Winners</span>
            </div>
            <div className="text-2xl font-bold text-profit">{winCount ?? "—"}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingDown className="h-4 w-4 text-loss" />
              <span className="text-xs text-muted-foreground">Losers</span>
            </div>
            <div className="text-2xl font-bold text-loss">{lossCount ?? "—"}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <BarChart3 className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Net P&amp;L</span>
            </div>
            <div className={cn("text-2xl font-bold", totalPnl == null ? "" : totalPnl >= 0 ? "text-profit" : "text-loss")}>
              {totalPnl == null ? "—" : `${totalPnl >= 0 ? "+" : ""}${totalPnl.toFixed(2)}`}
            </div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingUp className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Best Trade</span>
            </div>
            <div className={cn("text-2xl font-bold", bestTrade ? "text-profit" : "")}>
              {bestTrade ? `+${bestTrade.pnl.toFixed(2)}` : "—"}
            </div>
            <p className="text-[10px] text-muted-foreground mt-0.5">
              {bestTrade ? bestTrade.symbol : (closedCount === 0 ? "no trades in range" : "unmeasured")}
            </p>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingDown className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Worst Trade</span>
            </div>
            <div className={cn("text-2xl font-bold", worstTrade && worstTrade.pnl < 0 ? "text-loss" : "")}>
              {worstTrade ? worstTrade.pnl.toFixed(2) : "—"}
            </div>
            <p className="text-[10px] text-muted-foreground mt-0.5">
              {worstTrade ? worstTrade.symbol : (closedCount === 0 ? "no trades in range" : "unmeasured")}
            </p>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingUp className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Avg Return</span>
            </div>
            <div className={cn("text-2xl font-bold", avgPnlPct == null ? "" : avgPnlPct >= 0 ? "text-profit" : "text-loss")}>
              {avgPnlPct == null ? "—" : `${avgPnlPct >= 0 ? "+" : ""}${avgPnlPct.toFixed(2)}%`}
            </div>
            {/* Coverage is stated because the journal records no lot size, so
                pnl_pct is null on many rows and the average is over a subset. */}
            <p className="text-[10px] text-muted-foreground mt-0.5">
              {data == null ? "unmeasured"
                : avgPnlPct == null ? "no rows reported a % return"
                : `over ${pnlPctKnown.length} of ${trades.length} trades`}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Filters — exactly the fields the backend accepts:
          symbol, date_from, date_to, strategy, limit. */}
      <Card className="border-border/50 bg-card/50">
        <CardContent className="p-4 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <Input
              label="Symbol"
              value={symbolDraft}
              placeholder="EURUSD"
              onChange={e => setSymbolDraft(e.target.value.toUpperCase())}
              onKeyDown={e => { if (e.key === "Enter") setFilterSymbol(symbolDraft.trim()); }}
            />
            <Input
              label="Strategy"
              value={strategyDraft}
              placeholder="exact name"
              onChange={e => setStrategyDraft(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter") setFilterStrategy(strategyDraft.trim()); }}
            />
            <Input label="From (date)" type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} />
            <Input label="To (date)" type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} />
            <div className="space-y-1.5">
              <span className="block text-[11px] font-medium text-white/40 uppercase tracking-[0.08em]">Max rows</span>
              <select
                value={limit}
                onChange={e => setLimit(Number(e.target.value))}
                className="w-full h-9 rounded-xl bg-white/[0.04] border border-white/[0.08] text-xs text-white/80 px-3"
              >
                {LIMIT_OPTIONS.map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </div>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <Button size="sm" variant="primary" onClick={() => { setFilterSymbol(symbolDraft.trim()); setFilterStrategy(strategyDraft.trim()); }}>
              Apply filters
            </Button>
            {(filterSymbol || filterStrategy || dateFrom || dateTo || limit !== 50) && (
              <Button size="sm" variant="ghost" onClick={() => {
                setSymbolDraft(""); setStrategyDraft("");
                setFilterSymbol(""); setFilterStrategy("");
                setDateFrom(""); setDateTo(""); setLimit(50);
              }}>
                Clear
              </Button>
            )}
            {filterSymbol && (
              <Badge variant="info" className="gap-1">
                symbol: {filterSymbol}
                <button aria-label="Clear symbol filter" onClick={() => { setFilterSymbol(""); setSymbolDraft(""); }} className="ml-1 hover:text-white">×</button>
              </Badge>
            )}
            {filterStrategy && (
              <Badge variant="info" className="gap-1">
                strategy: {filterStrategy}
                <button aria-label="Clear strategy filter" onClick={() => { setFilterStrategy(""); setStrategyDraft(""); }} className="ml-1 hover:text-white">×</button>
              </Badge>
            )}
          </div>
          <p className="text-[10px] text-muted-foreground">
            The backend returns at most <span className="font-mono">{data?.limit ?? "—"}</span> rows and sets
            <span className="font-mono"> total_count</span> to the length of that page, so counts below describe
            the returned page only — there is no server-side pagination to page through.
          </p>
        </CardContent>
      </Card>

      {/* Closed trades */}
      <Card className="border-border/50 bg-card/50">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Closed Trades</CardTitle>
          <CardDescription className="text-xs">
            {closedCount == null
              ? "unmeasured — history unavailable"
              : `${closedCount} trade${closedCount === 1 ? "" : "s"} returned${lastExit ? ` · last exit ${new Date(lastExit.exit_time).toLocaleString()}` : ""}`}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {error ? (
            <div className="text-center py-12 text-muted-foreground">
              <AlertTriangle className="h-8 w-8 mx-auto mb-3 opacity-40 text-red-400" />
              <p className="text-sm text-red-400">Trade history unavailable</p>
              <p className="text-xs mt-1">
                Nothing is displayed here because nothing could be read. This is not an empty history.
              </p>
            </div>
          ) : loading && !data ? (
            <div className="space-y-2">
              {[1, 2, 3, 4].map(i => (
                <div key={i} className="h-12 rounded-lg bg-muted/30 animate-pulse" />
              ))}
            </div>
          ) : trades.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground">
              <History className="h-8 w-8 mx-auto mb-3 opacity-30" />
              <p className="text-sm">No trades recorded</p>
              <p className="text-xs mt-1">
                The journal returned zero closed trades
                {filterSymbol || filterStrategy || dateFrom || dateTo ? " for the current filters" : ""}.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {trades.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center gap-3 rounded-lg border border-border/30 p-3 hover:bg-muted/30 transition-colors"
                >
                  <button
                    onClick={() => { setSymbolDraft(t.symbol); setFilterSymbol(t.symbol); }}
                    className="font-mono text-sm font-medium min-w-[80px] text-left hover:text-blue-400 transition-colors"
                  >
                    {t.symbol || "—"}
                  </button>
                  <Badge variant={t.side === "buy" ? "success" : "danger"} size="sm">
                    {t.side.toUpperCase()}
                  </Badge>
                  <span className="text-xs text-muted-foreground font-mono min-w-[90px]">
                    {t.entry_price.toFixed(5)} → {t.exit_price.toFixed(5)}
                  </span>
                  {/* volume is null on journal-sourced rows — the journal records
                      no lot size (trade_history.py:38-40), so this is an em dash,
                      not a zero-lot trade. */}
                  <span className="text-xs text-muted-foreground font-mono min-w-[60px]">
                    {t.volume == null ? <span title="lot size not recorded in the journal">vol —</span> : `${t.volume} lots`}
                  </span>
                  <span className={cn("text-xs font-medium font-mono min-w-[70px]", t.pnl > 0 ? "text-profit" : t.pnl < 0 ? "text-loss" : "text-muted-foreground")}>
                    {t.pnl > 0 ? "+" : ""}{t.pnl.toFixed(2)}
                  </span>
                  <span className="text-xs text-muted-foreground font-mono min-w-[60px]">
                    {t.pnl_pct == null ? <span title="percentage return needs a lot size, which the journal does not record">% —</span> : `${t.pnl_pct.toFixed(2)}%`}
                  </span>
                  {t.strategy && (
                    <Badge variant="default" size="sm" className="text-[10px]">{t.strategy}</Badge>
                  )}
                  {t.ticket != null && (
                    <span className="text-[10px] text-muted-foreground font-mono">#{t.ticket}</span>
                  )}
                  <span className="text-xs text-muted-foreground ml-auto text-right">
                    {new Date(t.exit_time).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function TradeHistoryPage() {
  return (
    <ErrorBoundary>
      <TradeHistoryContent />
    </ErrorBoundary>
  );
}
