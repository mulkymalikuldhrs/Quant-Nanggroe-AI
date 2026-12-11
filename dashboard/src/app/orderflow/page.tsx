"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { StatusCard } from "@/components/shared/status-card";
import { AlertCircle, Radio, RefreshCw } from "lucide-react";
import {
  orderFlowApi,
  schedulerApi,
  type OrderBookResponse,
  type TickPoint,
} from "@/lib/api-client";

/**
 * FINDING: order-flow data IS measured by this backend. The premise that
 * orderflow/ might have to become an "unavailable" page does not hold, so
 * this is a real view of real depth rather than an apology. Two endpoints
 * back it:
 *
 *   GET /api/market/orderbook/{symbol} → orderbook.py:74  get_orderbook
 *       Resolves Binance REST → CCXT → an MT5 market-book fallback for
 *       FX/metals, and raises 503 only when every upstream source failed.
 *   GET /api/market/ticks/{symbol}     → market.py:348    get_ticks
 *       Tick-tape replay from data/ticks.db (TickStore). Fail-closed: the
 *       route returns [] when the tape has no coverage.
 *
 * What was actually fabricated before, and what replaces it:
 *
 *   mid: 1.0875 / 1.2750 / 157.5 / ...  → nothing. The old page shipped a
 *     ten-instrument table of invented mid prices and tick sizes that the
 *     backend never sent. Those were pure drawing. Price now comes only from
 *     `mid_price`, and the instrument list comes from the running
 *     scheduler's own `symbols` field, or from what the operator types.
 *
 * Three distinct states are kept distinct here, because collapsing any of
 * them into a number is how a dead feed comes to look like a flat market:
 *
 *   unmeasured  a 503, or a failed request           → "unavailable" + reason
 *   no levels   a 200 whose bids and asks are empty   → "no levels returned"
 *   measured 0  depth genuinely zero                  → "0"
 */

// UI-only knobs. Not measurements — nothing here is read as data.
const MAX_LEVELS = 15; // ladder rows per side
const TAPE_ROWS = 20; // tape rows shown
const TAPE_WINDOW_S = 3600; // replay window handed to /api/market/ticks
const POLL_MS = 3000;

const NOT_MEASURED = "—";

type Source = "pending" | "ok" | "unavailable" | "empty";

interface State {
  /** The 200-with-no-levels case is its own state: not an error, not depth. */
  source: Source;
  book: OrderBookResponse | null;
  /** Failure detail. Populated only when source === "unavailable". */
  error: string | null;
  ticks: TickPoint[];
  tickWindow: { start: number; end: number } | null;
  fetchedAt: number | null;
}

/**
 * Price display precision. This is presentation only and is NOT an exchange
 * tick size — the backend sends no tick size, and the old page's per-symbol
 * `tick` column implied one it had never measured. Precision here is derived
 * from the magnitude of the price actually returned.
 */
function priceDecimals(p: number): number {
  if (p >= 1000) return 2;
  if (p >= 100) return 3;
  if (p >= 1) return 5;
  return 6;
}

function fmtPrice(p: number | undefined | null): string {
  if (p === undefined || p === null || !Number.isFinite(p)) return NOT_MEASURED;
  return p.toFixed(priceDecimals(p));
}

/** Measured quantities are not prices; 2dp fixed reads better in a table. */
function fmtQty(q: number | undefined | null): string {
  if (q === undefined || q === null || !Number.isFinite(q)) return NOT_MEASURED;
  return q.toFixed(2);
}

export default function OrderFlowPage() {
  const [symbolInput, setSymbolInput] = useState("");
  const [symbol, setSymbol] = useState<string | null>(null);
  const [state, setState] = useState<State>({
    source: "pending",
    book: null,
    error: null,
    ticks: [],
    tickWindow: null,
    fetchedAt: null,
  });
  const [loading, setLoading] = useState(true);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [suggestError, setSuggestError] = useState(false);

  // The instrument list is a real backend field, not a hardcoded table:
  // GET /api/scheduler/status returns the symbols the running scheduler is
  // actually configured for. When it fails the operator still types a symbol.
  useEffect(() => {
    let cancelled = false;
    schedulerApi
      .getStatus()
      .then((s) => {
        if (cancelled) return;
        setSuggestions(Array.isArray(s.symbols) ? s.symbols : []);
        setSuggestError(false);
      })
      .catch(() => {
        if (cancelled) return;
        setSuggestions([]);
        setSuggestError(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const load = useCallback(async () => {
    if (!symbol) return;
    const end = Math.floor(Date.now() / 1000);
    const start = end - TAPE_WINDOW_S;

    // Depth and tape are independent sources: a dead tape must not blank the
    // book, and vice versa. Each settles on its own.
    const [bookResult, tickResult] = await Promise.allSettled([
      orderFlowApi.getOrderBook(symbol, MAX_LEVELS),
      orderFlowApi.getTicks(symbol, start, end, 5000),
    ]);

    setState(() => {
      let source: Source;
      let error: string | null = null;
      if (bookResult.status === "rejected") {
        source = "unavailable";
        error =
          bookResult.reason instanceof Error
            ? bookResult.reason.message
            : String(bookResult.reason);
      } else {
        const b = bookResult.value;
        // A 200 with no levels on either side is the backend saying "I have
        // no book", not "the book is flat at zero". Rendering that as
        // mid 0.00 would be the single worst lie this page could tell.
        source =
          b.bids.length === 0 && b.asks.length === 0 ? "empty" : "ok";
      }

      const ticks =
        tickResult.status === "fulfilled" && Array.isArray(tickResult.value)
          ? tickResult.value
          : [];

      return {
        source,
        book: bookResult.status === "fulfilled" ? bookResult.value : null,
        error,
        ticks,
        tickWindow: tickResult.status === "fulfilled" ? { start, end } : null,
        fetchedAt: Date.now(),
      };
    });
    setLoading(false);
  }, [symbol]);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setState({
      source: "pending",
      book: null,
      error: null,
      ticks: [],
      tickWindow: null,
      fetchedAt: null,
    });
    load();
    const iv = setInterval(load, POLL_MS);
    return () => clearInterval(iv);
  }, [symbol, load]);

  const book = state.book;
  const hasLevels =
    state.source === "ok" &&
    book !== null &&
    (book.bids.length > 0 || book.asks.length > 0);

  // `mid_price` is the arithmetic mean of best bid/ask (orderbook.py:135) and
  // is sent as 0.0 when either side is empty. That 0.0 is NOT a price
  // anyone measured, so it must not reach the screen as 0.00000.
  const mid =
    hasLevels && book.mid_price > 0 ? book.mid_price : undefined;
  const spread = hasLevels && book.spread > 0 ? book.spread : undefined;
  const spreadPct =
    hasLevels && book.spread_pct > 0 ? book.spread_pct : undefined;

  // Depth totals are sums the backend computes over the levels it actually
  // received (orderbook.py:116-130). Zero is a real measurement here — a
  // book can legitimately carry no size — so it is shown as 0, and only the
  // ratio below needs guarding.
  const bidDepth = hasLevels ? book.bid_depth : undefined;
  const askDepth = hasLevels ? book.ask_depth : undefined;
  const totalDepth =
    bidDepth !== undefined && askDepth !== undefined
      ? bidDepth + askDepth
      : undefined;

  // Imbalance is undefined when total depth is zero. 0/0 is not 50/50, and
  // rendering it as 50% would invent a balanced book out of no size at all.
  const imbalance =
    totalDepth !== undefined && totalDepth > 0
      ? (bidDepth! / totalDepth) * 100
      : undefined;

  const bids = useMemo(
    () => (book?.bids ?? []).slice(0, MAX_LEVELS),
    [book],
  );
  const asks = useMemo(
    () => (book?.asks ?? []).slice(0, MAX_LEVELS),
    [book],
  );

  const maxQty = useMemo(
    () =>
      Math.max(
        ...bids.map((l) => l.quantity),
        ...asks.map((l) => l.quantity),
      ),
    [bids, asks],
  );

  const tape = useMemo(
    () => state.ticks.slice(-TAPE_ROWS).reverse(),
    [state.ticks],
  );

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const s = symbolInput.trim();
    if (s && s !== symbol) setSymbol(s);
  }

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Radio className="w-5 h-5 text-emerald-400" /> Order Flow
          </h2>
          <p className="text-sm text-white/40 mt-1">
            Level 2 depth and tick tape for{" "}
            <span className="font-mono text-white/70">
              {symbol ?? "no symbol selected"}
            </span>
          </p>
        </div>
        <form onSubmit={submit} className="flex items-center gap-2">
          <input
            value={symbolInput}
            onChange={(e) => setSymbolInput(e.target.value)}
            placeholder="symbol, e.g. EURUSD"
            aria-label="Symbol"
            className="px-2.5 py-1 bg-white/[0.04] border border-white/[0.06] rounded text-xs text-white font-mono placeholder:text-white/25 focus:outline-none focus:border-white/20"
          />
          <button
            type="submit"
            disabled={!symbolInput.trim()}
            className="px-2.5 py-1 bg-white/[0.04] border border-white/[0.06] rounded text-xs text-white/70 hover:bg-white/[0.08] disabled:opacity-40 disabled:hover:bg-white/[0.04] transition-colors"
          >
            Load
          </button>
          <button
            onClick={load}
            disabled={!symbol}
            aria-label="Refresh order flow"
            className="p-1.5 rounded-lg bg-white/[0.04] border border-white/[0.06] text-white/40 hover:text-white disabled:opacity-40 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </form>
      </div>

      {suggestions.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-white/25">scheduler symbols:</span>
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => {
                setSymbolInput(s);
                setSymbol(s);
              }}
              className={`px-2 py-0.5 rounded border transition-colors font-mono ${
                symbol === s
                  ? "border-white/25 text-white bg-white/[0.06]"
                  : "border-white/[0.06] text-white/50 hover:text-white"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      )}
      {suggestError && (
        <p className="text-[11px] text-amber-300/70">
          Symbol suggestions unavailable: GET /api/scheduler/status did not
          respond. Enter a symbol manually.
        </p>
      )}

      {!symbol && (
        <Card>
          <CardContent>
            <p className="text-sm text-white/50 py-6 text-center">
              Select or enter a symbol to read its depth and tape.
            </p>
          </CardContent>
        </Card>
      )}

      {symbol && state.source === "unavailable" && (
        <div
          role="alert"
          className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
          <div className="text-xs">
            <p className="text-red-300 font-medium">
              No depth feed for {symbol}. The backend exhausted Binance REST,
              CCXT and the MT5 book fallback.
            </p>
            <p className="text-red-200/60 mt-1 font-mono">{state.error}</p>
            <p className="text-red-200/40 mt-1">
              This is unmeasured, not zero. Nothing below is inferred from it.
            </p>
          </div>
        </div>
      )}

      {symbol && state.source === "empty" && (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 text-amber-400 mt-0.5 shrink-0" />
          <div className="text-xs text-amber-200/80">
            The backend returned a book for {symbol} with no bid or ask levels.
            Price and depth are unmeasured — not 0.
          </div>
        </div>
      )}

      {symbol && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <StatusCard
              title="Mid"
              value={fmtPrice(mid)}
              format="text"
              icon={<Radio className="w-4 h-4" />}
              subtitle="orderbook.mid_price"
            />
            <StatusCard
              title="Spread"
              value={spread === undefined ? NOT_MEASURED : fmtPrice(spread)}
              format="text"
              subtitle={
                spreadPct === undefined
                  ? "orderbook.spread"
                  : `${spreadPct.toFixed(4)}% · orderbook.spread_pct`
              }
            />
            <StatusCard
              title="Bid depth"
              value={bidDepth === undefined ? NOT_MEASURED : String(bidDepth)}
              format="text"
              subtitle="orderbook.bid_depth"
            />
            <StatusCard
              title="Ask depth"
              value={askDepth === undefined ? NOT_MEASURED : String(askDepth)}
              format="text"
              subtitle="orderbook.ask_depth"
            />
            <StatusCard
              title="Imbalance"
              value={
                imbalance === undefined ? NOT_MEASURED : `${imbalance.toFixed(1)}%`
              }
              format="text"
              subtitle={
                totalDepth === 0
                  ? "bid / total — no size on either side"
                  : "bid / total depth"
              }
            />
          </div>

          {/* Only rendered when the ratio is defined: a zero-total book has
              no imbalance to show, and 0/0 is not 50/50. */}
          {imbalance !== undefined && (
            <div className="h-2 flex rounded overflow-hidden text-[10px] font-mono">
              <div className="bg-emerald-600/70" style={{ width: `${imbalance}%` }} />
              <div
                className="bg-rose-600/70"
                style={{ width: `${100 - imbalance}%` }}
              />
            </div>
          )}

          {/* The ladder only renders once a book actually arrived. Under a 503
              an empty table reading "No bid levels" would look like a measured
              zero on each side, which is the exact failure this page must not
              produce. The tape below is independent and still renders. */}
          {book !== null && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Bids</CardTitle>
                  <CardDescription>
                    {book?.source ? `source: ${book.source}` : "source: "}
                    {state.fetchedAt
                      ? ` · ${new Date(state.fetchedAt).toLocaleTimeString()}`
                      : ""}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {bids.length === 0 ? (
                  <EmptyRows label="No bid levels" />
                ) : (
                  <div className="font-mono text-xs">
                    <div className="grid grid-cols-3 text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.04]">
                      <span>price</span>
                      <span className="text-right">size</span>
                      <span className="text-right">depth</span>
                    </div>
                    {bids.map((l, i) => (
                      <div
                        key={`b-${i}`}
                        className="relative grid grid-cols-3 py-[3px]"
                      >
                        <div
                          className="absolute inset-0 bg-emerald-500/[0.08]"
                          style={{
                            width: `${maxQty > 0 ? (l.quantity / maxQty) * 100 : 0}%`,
                          }}
                        />
                        <span className="relative text-emerald-400">
                          {fmtPrice(l.price)}
                        </span>
                        <span className="relative text-right text-white/60">
                          {fmtQty(l.quantity)}
                        </span>
                        <span className="relative text-right text-white/30">
                          {l.total === null || l.total === undefined
                            ? NOT_MEASURED
                            : fmtPrice(l.total)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Asks</CardTitle>
                  <CardDescription>
                    levels reported by the backend, highest first
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {asks.length === 0 ? (
                  <EmptyRows label="No ask levels" />
                ) : (
                  <div className="font-mono text-xs">
                    <div className="grid grid-cols-3 text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.04]">
                      <span>price</span>
                      <span className="text-right">size</span>
                      <span className="text-right">depth</span>
                    </div>
                    {asks.map((l, i) => (
                      <div
                        key={`a-${i}`}
                        className="relative grid grid-cols-3 py-[3px]"
                      >
                        <div
                          className="absolute inset-0 bg-rose-500/[0.08]"
                          style={{
                            width: `${maxQty > 0 ? (l.quantity / maxQty) * 100 : 0}%`,
                            marginLeft: "auto",
                          }}
                        />
                        <span className="relative text-rose-400">
                          {fmtPrice(l.price)}
                        </span>
                        <span className="relative text-right text-white/60">
                          {fmtQty(l.quantity)}
                        </span>
                        <span className="relative text-right text-white/30">
                          {l.total === null || l.total === undefined
                            ? NOT_MEASURED
                            : fmtPrice(l.total)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
          )}

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Tick tape</CardTitle>
                <CardDescription>
                  Replay from data/ticks.db over the last{" "}
                  {TAPE_WINDOW_S / 60} minutes
                  {state.tickWindow
                    ? ` · ${new Date(
                        state.tickWindow.start * 1000,
                      ).toLocaleTimeString()} → ${new Date(
                        state.tickWindow.end * 1000,
                      ).toLocaleTimeString()}`
                    : ""}
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              {state.tickWindow === null ? (
                <p className="text-xs text-red-300/80 py-3">
                  Tape request failed — GET /api/market/ticks did not respond.
                  Unmeasured.
                </p>
              ) : state.ticks.length === 0 ? (
                <p className="text-xs text-white/40 py-3">
                  The tape recorded no ticks in this window. That is missing
                  coverage, not an absence of trading.
                </p>
              ) : (
                <>
                  <p className="text-[11px] text-white/30 mb-2">
                    {state.ticks.length} tick
                    {state.ticks.length === 1 ? "" : "s"} recorded · showing
                    most recent {Math.min(TAPE_ROWS, state.ticks.length)}
                  </p>
                  <div className="font-mono text-xs">
                    <div className="grid grid-cols-4 text-[10px] text-white/30 uppercase tracking-wider pb-1 border-b border-white/[0.04]">
                      <span>time</span>
                      <span className="text-right">bid</span>
                      <span className="text-right">ask</span>
                      <span className="text-right">mid</span>
                    </div>
                    {tape.map((t, i) => (
                      <div
                        key={`t-${t.ts}-${i}`}
                        className="grid grid-cols-4 py-[3px] text-white/60"
                      >
                        <span className="text-white/40">
                          {new Date(t.ts * 1000).toLocaleTimeString()}
                        </span>
                        <span className="text-right text-emerald-400/80">
                          {fmtPrice(t.bid)}
                        </span>
                        <span className="text-right text-rose-400/80">
                          {fmtPrice(t.ask)}
                        </span>
                        <span className="text-right">{fmtPrice(t.mid)}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

function EmptyRows({ label }: { label: string }) {
  return (
    <p className="text-xs text-white/30 py-4 font-mono">{label}</p>
  );
}