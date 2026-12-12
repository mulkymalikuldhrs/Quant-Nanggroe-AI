"use client";

import { useEffect, useState } from "react";

import { healthApi, type SystemHealthResponse } from "@/lib/api-client";

export type HealthResponse = SystemHealthResponse;

/**
 * `trading_permitted` is optional in the wire type on purpose: this panel must
 * survive a response that predates the field. It is treated as DENIED when
 * absent -- a payload that cannot prove permission must never render as
 * healthy. See `const permitted = health.trading_permitted === true`.
 */

export function HealthPanel() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const body = await healthApi.getSystemHealth();
        if (!cancelled) {
          setHealth(body);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setHealth(null);
          setError(e instanceof Error ? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Fail safe: an error is not health.
  if (error) {
    return (
      <section
        aria-label="System health"
        className="rounded-lg border border-amber-500/40 bg-amber-500/5 p-4"
      >
        <h2 className="text-sm font-semibold text-amber-400">Health unavailable</h2>
        <p className="mt-1 font-mono text-xs text-muted-foreground">{error}</p>
        <p className="mt-2 text-xs text-muted-foreground">
          Unable to verify is not the same as healthy. Trading state is unknown.
        </p>
      </section>
    );
  }

  if (!health) {
    return (
      <section aria-label="System health" className="rounded-lg border p-4">
        <p className="text-xs text-muted-foreground">Loading health…</p>
      </section>
    );
  }

  const permitted = health.trading_permitted === true;
  const halted = health.status === "halted_no_validated_edge";

  return (
    <section aria-label="System health" className="rounded-lg border p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">System health</h2>
        <span
          data-testid="health-status"
          className={
            halted
              ? "rounded px-2 py-0.5 text-xs font-semibold text-amber-400"
              : health.status === "degraded"
                ? "rounded px-2 py-0.5 text-xs font-semibold text-red-400"
                : permitted
                  ? "rounded px-2 py-0.5 text-xs font-semibold text-emerald-400"
                  : "rounded px-2 py-0.5 text-xs font-semibold text-amber-400"
          }
        >
          {halted ? "HALTED — no validated edge" : health.status}
        </span>
      </div>

      {halted && (
        <p className="mt-2 text-xs text-amber-300">
          Trading is blocked: no strategy has passed out-of-sample validation.
          Position-opening is refused at every MT5 order path. Closing positions
          and attaching stops remain permitted. See docs/verdicts/TRADING_CAPITAL_VERDICT.md.
        </p>
      )}

      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
        <dt className="text-muted-foreground">Service</dt>
        <dd className="font-mono">{health.service}</dd>

        <dt className="text-muted-foreground">Trading permitted</dt>
        <dd className="font-mono" data-testid="trading-permitted">
          {permitted ? "yes" : "no"}
        </dd>

        {health.trading_permission_reason && (
          <>
            <dt className="text-muted-foreground">Permission reason</dt>
            <dd className="font-mono">{health.trading_permission_reason}</dd>
          </>
        )}

        <dt className="text-muted-foreground">Kill switch</dt>
        <dd className="font-mono">
          {/* Tri-state (M2, uiux-audit 2026-10-26): the backend can send null
              when state.json is unreadable (app.py fail-closed on unreadable).
              Collapsing null into "not active" showed an all-clear over a halt
              nobody could see — the same fail-open the sidebar foot had. */}
          {health.kill_switch_active == null
            ? "unknown (state unreadable)"
            : health.kill_switch_active
              ? `active — ${health.kill_switch_reason || "unspecified"}`
              : "not active"}
        </dd>
      </dl>
    </section>
  );
}

export default HealthPanel;
