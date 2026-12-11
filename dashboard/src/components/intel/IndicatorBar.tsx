"use client";

// ponytail: one bar, four chips, one poll. Short/unmeasured input renders "—",
// never 0 — same F14 rule as the cards on the page.

import { useEffect, useState } from "react";
import apiRequest from "@/lib/api-client";
import {
  bollingerBands,
  isSqueezed,
  rsi,
  supertrend,
} from "@/lib/indicators";

type CandleStick = { time: string; open: number; high: number; low: number; close: number };

const fetchCandles = (symbol: string) =>
  apiRequest<CandleStick[]>(
    `/api/market/candles/${symbol.replace(/\//g, "-")}?timeframe=1h&limit=100`,
  );

export default function IndicatorBar({ symbol }: { symbol: string }) {
  const [state, setState] = useState<{
    rsi: null | number;
    st: null | { dir: 1 | -1 };
    squeeze: null | boolean;
    bbw: null | number;
  }>({ rsi: null, st: null, squeeze: null, bbw: null });

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const candles = (await fetchCandles(symbol)).filter((c) =>
          [c.open, c.high, c.low, c.close].every(Number.isFinite),
        );
        if (!alive) return;
        const closes = candles.map((c) => c.close);
        const r14 = rsi(closes, 14);
        const st = supertrend(candles, 3, 14);
        const bb = bollingerBands(closes, 20, 2);
        const lastRsi = r14 ? r14[r14.length - 1] : null;
        const lastSt = st ? st[st.length - 1] : null;
        const lastWidth = bb ? bb[bb.length - 1]?.width ?? null : null;
        setState({
          rsi: typeof lastRsi === "number" ? lastRsi : null,
          st: lastSt ? { dir: lastSt.direction } : null,
          squeeze: bb ? isSqueezed(closes, bb) : null,
          bbw: typeof lastWidth === "number" ? lastWidth : null,
        });
      } catch {
        if (alive) setState({ rsi: null, st: null, squeeze: null, bbw: null });
      }
    };
    void tick();
    const int = setInterval(tick, 15_000);
    return () => {
      alive = false;
      clearInterval(int);
    };
  }, [symbol]);

  const chip = (
    label: string,
    value: string,
    tone: "neutral" | "up" | "down" | "warn" = "neutral",
  ) => (
    <span
      className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
        tone === "up"
          ? "text-emerald-400 border-emerald-400/20 bg-emerald-400/5"
          : tone === "down"
            ? "text-red-400 border-red-400/20 bg-red-400/5"
            : tone === "warn"
              ? "text-amber-400 border-amber-400/20 bg-amber-400/5"
              : "text-white/50 border-white/[0.06] bg-white/[0.02]"
      }`}
    >
      {label} {value}
    </span>
  );

  const rsiVal = state.rsi == null ? null : Number(state.rsi.toFixed(1));
  const stVal = state.st ? (state.st.dir === 1 ? "▲" : "▼") : null;
  // A squeeze is a bounded-period ranking: needs >= 70 candles (BB 20 + rank
  // window 50). Fewer than that is UNMEASURED, not "no squeeze".
  const sqzVal = state.squeeze == null ? null : state.squeeze ? "SQZ" : "—";
  const bbwVal = state.bbw == null ? null : `${(state.bbw * 100).toFixed(1)}%`;

  return (
    <div
      className="flex flex-wrap items-center gap-1.5"
      aria-label={`${symbol} indicators (1h)`}
      aria-live="polite"
    >
      {chip(
        "RSI14",
        rsiVal == null ? "—" : rsiVal.toFixed(1),
        rsiVal == null ? "neutral" : rsiVal > 70 ? "down" : rsiVal < 30 ? "up" : "neutral",
      )}
      {chip(
        "ST",
        stVal ?? "—",
        stVal == null ? "neutral" : stVal === "▲" ? "up" : "down",
      )}
      {chip("SQZ", sqzVal ?? "—", state.squeeze == null ? "neutral" : state.squeeze ? "warn" : "neutral")}
      {chip("BBW", bbwVal ?? "—", "neutral")}
    </div>
  );
}
