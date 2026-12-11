"use client";

import { useEffect, useRef, useState } from "react";
import { marketApi, tradingApi, portfolioApi, assistantApi } from "@/lib/api-client";
import type { Position, RiskData, AssistantChatReply } from "@/lib/api-client";
import { useRealtimeData } from "@/lib/websocket";
import { useAppStore } from "@/lib/store";
import {
  TerminalLayout,
  TerminalPricesPanel,
  TerminalPositionsPanel,
  TerminalRiskPanel,
  TerminalAssistantPanel,
  TerminalOrderBookPanel,
} from "@/components/terminal";
import LatencyBadge from "@/components/intel/LatencyBadge";
import FearGreedCard from "@/components/intel/FearGreedCard";
import EconCalendar from "@/components/intel/EconCalendar";

const MACRO_DRAWER_KEY = "qna.terminal.macro-drawer";

export default function TerminalPage() {
  const { isConnected } = useRealtimeData();
  const realtimePrices = useAppStore((s) => s.realtimePrices);
  const realtimeRisk = useAppStore((s) => s.realtimeRisk);

  const [macroOpen, setMacroOpen] = useState(false);
  const assistantSlotRef = useRef<HTMLDivElement>(null);

  const [positions, setPositions] = useState<Position[]>([]);
  const [risk, setRisk] = useState<RiskData | null>(null);
  const [positionsError, setPositionsError] = useState<string | null>(null);
  const [riskError, setRiskError] = useState<string | null>(null);
  const [priceError, setPriceError] = useState<string | null>(null);
  const [bookNote, setBookNote] = useState<string>("");
  const updateRealtimePrices = useAppStore((s) => s.updateRealtimePrices);

  // REST seed: the panel advertises "WS DOWN — REST SEED", but nothing ever
  // called the REST endpoint, so `priceError` could never be set and an empty
  // panel blamed either the WS or a seed that was never attempted. Only seed
  // while the socket is down; once connected the WS feed owns the keys.
  useEffect(() => {
    if (isConnected) return;
    let cancelled = false;
    const seed = async () => {
      const symbols = ["EURUSD", "XAUUSD"];
      const settled = await Promise.allSettled(symbols.map((s) => marketApi.getPrice(s)));
      if (cancelled) return;
      const next: Record<string, { price: number; change_24h: number | null }> = {};
      let firstError: unknown = null;
      settled.forEach((r, i) => {
        if (r.status === "fulfilled") {
          next[symbols[i]] = {
            price: r.value.price,
            change_24h: typeof r.value.changePercent === "number" ? r.value.changePercent : null,
          };
        } else if (firstError === null) {
          firstError = r.reason;
        }
      });
      if (Object.keys(next).length > 0) {
        updateRealtimePrices(next);
        setPriceError(null);
      } else if (firstError !== null) {
        setPriceError(firstError instanceof Error ? firstError.message : String(firstError));
      }
    };
    void seed();
    return () => { cancelled = true; };
  }, [isConnected, updateRealtimePrices]);

  const [agentInput, setAgentInput] = useState("");
  const [agentBusy, setAgentBusy] = useState(false);
  const [agentLog, setAgentLog] = useState<
    { role: "you" | "qna" | "err"; text: string; intent?: string }[]
  >([]);
  const [agentError, setAgentError] = useState<string | null>(null);

  const runAgent = async (message: string) => {
    const trimmed = message.trim();
    if (!trimmed || agentBusy) return;
    setAgentBusy(true);
    setAgentError(null);
    setAgentLog((l) => [...l, { role: 'you', text: trimmed }]);
    try {
      const res: AssistantChatReply = await assistantApi.chat(trimmed);
      setAgentLog((l) => [...l, { role: 'qna', text: res.reply, intent: res.intent }]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setAgentError(msg);
      setAgentLog((l) => [...l, { role: 'err', text: msg }]);
    } finally {
      setAgentBusy(false);
    }
  }

  useEffect(() => {
    // realtimePrices effect retained from prior state
  }, [realtimePrices]);

  // Read persisted drawer state after mount — reading in useState init would
  // make the server render disagree with a stored "open" (hydration mismatch).
  useEffect(() => {
    try {
      setMacroOpen(localStorage.getItem(MACRO_DRAWER_KEY) === "open");
    } catch {
      /* localStorage unavailable — drawer stays closed */
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(MACRO_DRAWER_KEY, macroOpen ? "open" : "closed");
    } catch {
      /* persist is best-effort */
    }
  }, [macroOpen]);

  // '/' focuses the assistant command bar (its input ref is internal, so we
  // reach it through the slot wrapper). Escape closes the macro drawer.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing =
        !!t &&
        (t.tagName === "INPUT" ||
          t.tagName === "TEXTAREA" ||
          t.tagName === "SELECT" ||
          t.isContentEditable);
      if (e.key === "/" && !typing) {
        e.preventDefault();
        assistantSlotRef.current?.querySelector("input")?.focus();
      }
      if (e.key === "Escape") setMacroOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const [pos, r] = await Promise.allSettled([
        tradingApi.getPositions(),
        portfolioApi.getRisk(),
      ]);
      if (cancelled) return;
      if (pos.status === "fulfilled") {
        setPositions(pos.value.positions || []);
        setPositionsError(null);
      } else {
        setPositions([]);
        setPositionsError(
          pos.reason instanceof Error ? pos.reason.message : String(pos.reason),
        );
      }
      if (r.status === "fulfilled") {
        setRisk(r.value);
        setRiskError(null);
      } else {
        setRisk(null);
        setRiskError(r.reason instanceof Error ? r.reason.message : String(r.reason));
      }
    };
    load();
    const id = setInterval(load, 15000);
    return () => { cancelled = true; clearInterval(id); };
  }, []);

  const var95 = risk?.var95 ?? null;
  const cvar95 = risk?.cvar95 ?? null;
  const drawdown = realtimeRisk ? realtimeRisk.drawdown : (risk?.currentDrawdown ?? null);
  const kill = realtimeRisk
    ? (realtimeRisk.kill_switch_active == null
        ? "unknown"
        : realtimeRisk.kill_switch_active ? "ACTIVE" : "clear")
    : (risk?.riskStatus ?? "unknown");
  const prices = realtimePrices;

  useEffect(() => {
    let cancelled = false;
    marketApi.getOrderBook("EURUSD", 10).then(() => {
      if (!cancelled) setBookNote("");
    }).catch((e) => {
      if (!cancelled) setBookNote(e instanceof Error ? e.message : "no book");
    });
    return () => { cancelled = true; };
  }, []);

  const assistantFooter = (
    <div className="px-2 pb-2 text-[10px] text-white/25">
      /api/assistant/chat_llm (real model) answers 501 on this host — no
      model backend configured. That is a deployment fact, not an empty
      reply, so no model output is shown.
    </div>
  );

  return (
    <div className="relative">
      <TerminalLayout
        header={
          <div className="bbg-header">
            QNA BLOOMBERG TERMINAL — QUANTITATIVE —{" "}
            <span className="bbg-blink">█</span>{" "}
            <LatencyBadge />
            <button
              onClick={() => setMacroOpen((o) => !o)}
              className="ml-2 bg-black text-[#FFA500] px-2 py-0.5 border border-black/40 hover:bg-[#CC8400] hover:text-black"
              aria-expanded={macroOpen}
              aria-controls="macro-drawer"
            >
              MACRO+
            </button>
            <span className="ml-auto">
              F1 HELP F2 TRADING F3 PORT F4 RISK F5 MARKET / CMD ESC DRAWER
            </span>
          </div>
        }
      primary={
        <TerminalPricesPanel
          prices={prices}
          isConnected={isConnected}
          priceError={priceError}
        />
      }
      secondary={
        <TerminalPositionsPanel
          positions={positions}
          positionsError={positionsError}
        />
      }
      tertiary={
        <TerminalRiskPanel
          var95={var95}
          cvar95={cvar95}
          drawdown={drawdown}
          kill={kill}
          isConnected={isConnected}
          realtimeRisk={realtimeRisk}
          riskError={riskError}
        />
      }
      assistant={
        <div ref={assistantSlotRef}>
          <TerminalAssistantPanel
            log={agentLog}
            busy={agentBusy}
            error={agentError}
            onCommand={runAgent}
            footer={assistantFooter}
          />
        </div>
      }
      orderbook={
        <TerminalOrderBookPanel note={bookNote || undefined} />
      }
      />
      {macroOpen && (
        <aside
          id="macro-drawer"
          className="fixed inset-y-0 right-0 z-50 w-[22rem] max-w-full bg-black border-l border-[#FFA500]/30 p-2 space-y-2 overflow-y-auto"
        >
          <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#FFA500]">
            MACRO / NEWS
            <button
              onClick={() => setMacroOpen(false)}
              className="bg-[#0A0A0A] border border-[#FFA500]/30 px-2 py-0.5 text-[#FFA500] hover:bg-[#FFA500] hover:text-black"
            >
              ESC ✕
            </button>
          </div>
          <div className="origin-top scale-95 space-y-2">
            <FearGreedCard />
            <EconCalendar />
          </div>
        </aside>
      )}
    </div>
  );
}
