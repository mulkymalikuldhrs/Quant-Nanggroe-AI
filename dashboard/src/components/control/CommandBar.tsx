"use client";

/**
 * Persistent command surface — the "control" half of the control panel.
 *
 * READ-ONLY BY DEFAULT. Commands that would place, modify or close a trade are
 * refused outright here: this bar is an observation tool, not an execution
 * surface. Live order routing stays on the explicit broker paths behind the
 * backend's own risk gate. Anything not in the allow-list is rejected rather
 * than guessed at.
 */

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { agentsApi, portfolioApi, strategiesApi, tradingApi } from "@/lib/api-client";

type Verdict = { ok: boolean; msg: string };

/** Read-only verbs. Everything else is refused. */
const READ_ONLY = new Set([
  "help",
  "status",
  "risk",
  "portfolio",
  "positions",
  "strategies",
  "perf",
  "equity",
  "account",
  "orders",
  "history",
]);

/** Verbs that would move money or change live state — refused in this surface. */
const REFUSED = new Set([
  "buy",
  "sell",
  "close",
  "order",
  "kill",
  "reset",
  "start",
  "stop",
  "deploy",
]);

const HELP = [
  "help              show this list",
  "status            agent + kill-switch state",
  "risk              risk budget (config vs constitution)",
  "portfolio         account summary",
  "positions         open positions",
  "orders            open orders",
  "history           trade history",
  "strategies        strategy performance (all)",
  "perf              portfolio performance",
  "equity            equity curve",
  "account           broker account",
  "go <route>        jump to a dashboard route",
  "",
  "REFUSED here: buy · sell · close · order · kill · reset · start · stop · deploy",
  "Live execution stays on the explicit broker path behind the backend risk gate.",
];

export default function CommandBar() {
  const router = useRouter();
  const [cmd, setCmd] = useState("");
  const [out, setOut] = useState<Verdict>({ ok: true, msg: "" });
  const [busy, setBusy] = useState(false);

  const run = useCallback(async () => {
    const raw = cmd.trim();
    if (!raw) return;
    const verb = raw.split(/\s+/)[0].toLowerCase();

    if (REFUSED.has(verb)) {
      setOut({
        ok: false,
        msg: `refused: '${verb}' mutates live state — not permitted from the command bar.`,
      });
      return;
    }

    if (verb === "help") {
      setOut({ ok: true, msg: HELP.join("\n") });
      return;
    }

    if (verb === "go") {
      const dest = raw.split(/\s+/)[1] ?? "";
      if (!dest.startsWith("/")) {
        setOut({ ok: false, msg: "usage: go /route" });
        return;
      }
      router.push(dest);
      setOut({ ok: true, msg: `→ ${dest}` });
      return;
    }

    if (!READ_ONLY.has(verb)) {
      setOut({ ok: false, msg: `unknown verb '${verb}' — try 'help'` });
      return;
    }

    setBusy(true);
    try {
      const map: Record<string, () => Promise<unknown>> = {
        status: () => agentsApi.getStatus(),
        risk: () => portfolioApi.getRisk(),
        portfolio: () => portfolioApi.getSummary(),
        positions: () => tradingApi.getPositions(),
        strategies: () => strategiesApi.performanceAll(),
        perf: () => portfolioApi.getPerformance(),
        equity: () => portfolioApi.getEquityCurve(),
        account: () => portfolioApi.getBrokerAccount(),
        orders: () => tradingApi.getOrders(),
        history: () => tradingApi.getHistory(),
      };
      const data = await map[verb]();
      const text =
        typeof data === "string" ? data : JSON.stringify(data, null, 1).slice(0, 700);
      setOut({ ok: true, msg: text });
    } catch (e) {
      setOut({ ok: false, msg: `failed: ${e instanceof Error ? e.message : String(e)}` });
    } finally {
      setBusy(false);
    }
  }, [cmd, router]);

  return (
    <section className="bbg-panel" aria-label="Command bar">
      <header className="bbg-header">
        <span>COMMAND</span>
        <span className="ml-auto text-[#CC8400]">read-only</span>
      </header>

      <div className="p-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void run();
          }}
          className="flex items-center gap-2 border border-[#FFA500]/30 bg-[#121214] px-2 py-1"
        >
          <span className="font-bold text-[#00C805]">qna ▸</span>
          <input
            value={cmd}
            onChange={(e) => setCmd(e.target.value)}
            placeholder="try: help · risk · status · go /trading"
            aria-label="command"
            className="flex-1 bg-transparent font-mono text-xs text-[#E8E8E8] outline-none"
            disabled={busy}
          />
          <button
            type="submit"
            disabled={busy}
            className="bg-[#FFA500] px-2 py-0.5 text-[10px] font-bold text-black disabled:opacity-50"
          >
            {busy ? "…" : "RUN"}
          </button>
        </form>

        {out.msg ? (
          <pre
            className={`mt-2 max-h-40 overflow-auto whitespace-pre-wrap p-2 text-[10.5px] leading-snug ${
              out.ok
                ? "border border-[#00C805]/25 bg-[#00C805]/5 text-[#00C805]"
                : "border border-[#FF2F2F]/30 bg-[#FF2F2F]/5 text-[#FF2F2F]"
            }`}
          >
            {out.msg}
          </pre>
        ) : (
          <p className="mt-2 text-[10.5px] text-[#CC8400]">
            REFUSED here: buy · sell · close · order · kill · reset · start · stop
          </p>
        )}
      </div>
    </section>
  );
}
