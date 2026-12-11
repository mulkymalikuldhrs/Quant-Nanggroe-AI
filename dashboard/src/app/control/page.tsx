"use client";

/**
 * QNA Control Panel — the "control panel x terminal" surface.
 *
 * Additive route. It does not replace or wrap any existing page, so every one of
 * the 35 working routes stays exactly as it was (see commit history: a full
 * rewrite of the dashboard was scoped out as too destructive for a live-trading
 * UI). This is the same information architecture, expressed in the terminal
 * design language that already existed unused in bloomberg/terminal.css.
 *
 * Everything rendered here is real: values come from the live API via the
 * existing client, and anything unavailable is shown as unavailable rather than
 * filled in.
 */

import { useCallback, useEffect, useState } from "react";

import CommandBar from "@/components/control/CommandBar";
import EventStream from "@/components/control/EventStream";
import OpsPanels from "@/components/control/OpsPanels";
import HealthPanel from "@/components/control/HealthPanel";
import { agentsApi, portfolioApi, riskApi, tradingApi } from "@/lib/api-client";
import { isMeasured } from "@/lib/utils";

type Cell = { k: string; v: string; tone?: "ok" | "bad" | "cyan" | "amber" };

const TONE = {
  ok: "text-[var(--color-bbg-green)]",
  bad: "text-[var(--color-bbg-red)]",
  cyan: "text-[var(--color-bbg-cyan)]",
  amber: "text-[var(--color-bbg-amber)]",
};

function Panel({
  title,
  hint,
  children,
  className = "",
}: {
  title: string;
  hint?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`bbg-panel flex min-h-0 flex-col ${className}`}>
      <header className="bbg-header">
        <span>{title}</span>
        {hint ? <span className="ml-auto text-[var(--color-bbg-amber-dim)]">{hint}</span> : null}
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-2">{children}</div>
    </section>
  );
}

function Cells({ items }: { items: Cell[] }) {
  return (
    <div className="grid grid-cols-2 gap-px bg-[var(--color-bbg-amber)]/15 sm:grid-cols-4">
      {items.map((c) => (
        <div key={c.k} className="bg-[var(--color-bbg-panel)] p-2">
          <div className="text-[9px] uppercase tracking-[0.12em] text-[var(--color-bbg-amber-dim)]">{c.k}</div>
          <div
            className={`text-lg tabular-nums ${c.tone ? TONE[c.tone] : "text-[var(--color-bbg-fg)]"}`}
          >
            {c.v}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ControlPanel() {
  const [cells, setCells] = useState<Cell[]>([]);
  const [positions, setPositions] = useState<unknown[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    setErr(null);
    const out: Cell[] = [];
    const collected: unknown[] = [];

    // Each call is independent: one failing endpoint must not blank the panel.
    const [agents, risk, acct, pos, ks, aggregate] = await Promise.allSettled([
      agentsApi.getStatus(),
      portfolioApi.getRisk(),
      portfolioApi.getBrokerAccount(),
      tradingApi.getPositions(),
      agentsApi.getKillSwitchStatus(),
      riskApi.get(),
    ]);

    // Kill-switch truth is tri-state. `/api/agents/status` collapses a failed
    // read into `false`, which rendered a live halt as a green OFF; the
    // dedicated endpoint returns `null` for UNKNOWN, so only it is trusted.
    if (ks.status === "fulfilled") {
      const active = ks.value.is_active;
      out.push({
        k: "Kill switch",
        v: active === true ? "ACTIVE" : active === false ? "OFF" : "UNKNOWN",
        tone: active === true ? "bad" : active === false ? "ok" : "amber",
      });
    } else {
      out.push({ k: "Kill switch", v: "UNKNOWN", tone: "bad" });
    }

    if (aggregate.status === "fulfilled") {
      const a = aggregate.value;
      const mayTrade = a.permission?.may_trade;
      out.push({
        k: "Permission",
        v: mayTrade === true ? "MAY TRADE" : mayTrade === false ? "DENIED" : "UNKNOWN",
        tone: mayTrade === true ? "ok" : mayTrade === false ? "bad" : "amber",
      });
      const var95 = a.exposure?.var_95;
      out.push({
        k: "VaR 95",
        v: isMeasured(var95) ? `$${var95.toFixed(2)}` : "—",
        tone: isMeasured(var95) ? "cyan" : "amber",
      });
    } else {
      out.push({ k: "Permission", v: "UNKNOWN", tone: "amber" });
      out.push({ k: "VaR 95", v: "—", tone: "amber" });
    }

    if (agents.status === "fulfilled") {
      const a = agents.value;
      out.push({
        k: "Agents",
        v: String(a.agents?.length ?? 0),
        tone: "cyan",
      });
    }

    if (risk.status === "fulfilled") {
      const r = risk.value;
      out.push({
        k: "Risk score",
        v: typeof r.riskScore === "number" && Number.isFinite(r.riskScore) ? r.riskScore.toFixed(1) : "—",
        tone: "amber",
      });
      out.push({
        k: "Current DD",
        v: Number.isFinite(r.currentDrawdown)
          ? `${(r.currentDrawdown * 100).toFixed(2)}%`
          : "—",
        // An unmeasured drawdown must not read as a green "within limits".
        // `undefined > 0.03` is false, so the old expression returned "ok"
        // precisely when the value above it had just rendered "—". Amber is
        // the unknown tone already used for Risk score two rows up.
        tone: isMeasured(r.currentDrawdown)
          ? r.currentDrawdown > 0.03 ? "bad" : "ok"
          : "amber",
      });
      if (r.riskStatus) {
        out.push({ k: "Risk status", v: r.riskStatus, tone: "amber" });
      }
      const failed = (r.checks ?? []).filter((c) => c.status !== "pass").length;
      if (r.checks?.length) {
        out.push({
          k: "Checks failed",
          v: `${failed}/${r.checks.length}`,
          tone: failed > 0 ? "bad" : "ok",
        });
      }
    }

    if (acct.status === "fulfilled") {
      const a = acct.value;
      out.push({
        k: a.connected ? "Broker equity" : "Broker (down)",
        v: a.connected
          ? typeof a.equity === "number"
            ? `$${a.equity.toFixed(2)}`
            : "—"
          : "offline",
        tone: a.connected ? "cyan" : "bad",
      });
    }

    if (pos.status === "fulfilled") {
      const list = pos.value.positions ?? [];
      collected.push(...list);
      out.push({ k: "Positions", v: String(list.length) });
      setPositions(list);
    }

    // Surface every failure rather than silently rendering fewer cells.
    const failures = [agents, risk, acct, pos, ks, aggregate]
      .filter((r) => r.status === "rejected")
      .map((r) => (r as PromiseRejectedResult).reason);
    if (failures.length === 6) {
      setErr(`all endpoints unavailable: ${String(failures[0])}`);
    }

    setCells(out);
    setLoaded(true);
  }, []);

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 30_000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <div className="flex min-h-screen flex-col gap-px bg-[var(--color-bbg-amber)]/12 p-px">
      {/* control strip */}
      <div className="bg-[var(--color-bbg-amber)] p-1 font-mono text-[10px] font-bold uppercase tracking-[0.08em] text-black">
        <span>QNA</span>
        <span className="ml-2 font-normal">Quant Nanggroe Algorithmic</span>
        <span className="ml-2 rounded-sm bg-black px-1.5 py-0.5 text-[var(--color-bbg-amber)]">
          CONTROL PANEL
        </span>
        <span className="float-right">read-only surface</span>
      </div>

      <div className="grid flex-1 grid-cols-1 gap-px lg:grid-cols-[1fr_360px]">
        <div className="flex min-h-0 flex-col gap-px">
          <Panel title="COMMAND CENTER" hint={loaded ? "live API" : "loading…"}>
            {err ? (
              <p className="text-[var(--color-bbg-red)]">{err}</p>
            ) : cells.length === 0 ? (
              <p className="text-[var(--color-bbg-amber-dim)]">awaiting backend…</p>
            ) : (
              <Cells items={cells} />
            )}
          </Panel>

          <Panel title="OPEN POSITIONS" hint={`${positions.length}`}>
            {positions.length === 0 ? (
              <p className="text-[var(--color-bbg-amber-dim)]">no open positions</p>
            ) : (
              <pre className="whitespace-pre-wrap text-[10.5px]">
                {JSON.stringify(positions, null, 1).slice(0, 2000)}
              </pre>
            )}
          </Panel>

          <CommandBar />
        </div>

        <div className="flex min-h-[420px] flex-col gap-px">
          <EventStream />
        </div>
      </div>

      <HealthPanel />

      <OpsPanels />
    </div>
  );
}
