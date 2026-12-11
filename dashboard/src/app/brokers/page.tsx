"use client";

import React, { useEffect, useState, useCallback } from "react";
import { brokersApi } from "@/lib/api-client";
import type {
  BrokerAccount, BrokerPositionsResponse, MT5AccountInfo,
  LedgerAccount,
} from "@/lib/api-client";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { RefreshCw } from "lucide-react";

// GATE-6 final: dark-tech rewrite (restored) + all-ever-connected ledger +
// live-discovered terminals. Single page, no extra components.

// account_ledger.py:20-27 and the on-disk data/account_ledger.json store
// {login, server, name, first_seen, trades, last_seen}. The client type
// LedgerAccount (api-client.ts:771-775) does not declare `trades` and declares a
// `total_pnl`/`total_trades` that the backend never writes. Narrow the real shape
// here rather than reading a field the payload does not carry.
type LedgerRow = LedgerAccount & { trades?: number };

// brokers.py:104-106 answers {"name", "offline": true, "state"} with HTTP 200 when
// MT5 is down; the client type MT5AccountInfo does not model that variant.
type AccountPayload = Partial<MT5AccountInfo> & { offline?: boolean; state?: string };

function BrokersContent() {
  const [accounts, setAccounts] = useState<BrokerAccount[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [ledger, setLedger] = useState<LedgerRow[]>([]);
  const [positions, setPositions] = useState<BrokerPositionsResponse | null>(null);
  const [info, setInfo] = useState<AccountPayload | null>(null);
  const [order, setOrder] = useState({ symbol: "EURUSD.vxc", side: "buy", quantity: 0.01, type: "market" });
  const [msg, setMsg] = useState("");
  // Per-endpoint failures. `Promise.all` on the account pair meant a 502 from
  // /positions also discarded a perfectly good account payload, and a silent
  // ledger catch rendered "Ledger empty" for an unreachable ledger.
  const [accountError, setAccountError] = useState<string | null>(null);
  const [positionsError, setPositionsError] = useState<string | null>(null);
  const [portfolio, setPortfolio] = useState<Record<string, unknown> | null>(null);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [portfolioPending, setPortfolioPending] = useState(false);
  const [positionsPending, setPositionsPending] = useState(false);
  const [accountPending, setAccountPending] = useState(false);
  const [ledgerError, setLedgerError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const list = await brokersApi.list();
      setAccounts(list.accounts);
      setSelected((prev) => prev || list.accounts[0]?.name || "");
    } catch (e) {
      setMsg(`List error: ${(e as Error).message}`);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadLedger = useCallback(async () => {
    try {
      const l = await brokersApi.ledger();
      setLedger((l.accounts ?? []) as LedgerRow[]);
      setLedgerError(null);
    } catch (e) {
      // "Ledger empty — connect a terminal" is a claim about the ledger's CONTENTS.
      // A failed read says nothing about its contents.
      setLedger([]);
      setLedgerError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const loadAccount = useCallback((name: string) => {
    setSelected(name);
    setInfo(null);
    setPositions(null);
    setAccountError(null);
    setPositionsError(null);
    setPortfolio(null);
    setPortfolioError(null);
    setPortfolioPending(true);
    setPositionsPending(true);
    setAccountPending(true);
    // Each endpoint settles independently. A slow or hung MT5 portfolio call
    // must not hold the account and positions payloads hostage, and a null
    // portfolio with no error must not read as an answer.
    brokersApi.portfolio(name)
      .then((pf) => setPortfolio(pf))
      .catch((e) => setPortfolioError(e instanceof Error ? e.message : String(e)))
      .finally(() => setPortfolioPending(false));
    brokersApi.account(name)
      .then((v) => setInfo(v))
      .catch((e) => setAccountError(e instanceof Error ? e.message : String(e)))
      .finally(() => setAccountPending(false));
    brokersApi.positions(name)
      .then((v) => setPositions(v))
      .catch((e) => setPositionsError(e instanceof Error ? e.message : String(e)))
      .finally(() => setPositionsPending(false));
  }, []);

  // Selecting an account is the only trigger: the previous build fetched only
  // on click, so the first render showed "terminal offline?" for a null state
  // nobody had queried.
  useEffect(() => { if (selected) loadAccount(selected); }, [selected, loadAccount]);

  useEffect(() => { refresh(); loadLedger(); }, [refresh, loadLedger]);

  return (
    <div className="p-6 space-y-4 animate-slide-up">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          Brokers — Multi-Account MT5
        </h2>
        <Button variant="ghost" size="sm" onClick={() => { refresh(); loadLedger(); }} disabled={loading}>
          <RefreshCw className={`w-3.5 h-3.5 mr-1 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {msg && <div className="text-sm text-amber-400 bg-amber-500/10 border border-amber-500/20 p-2 rounded">{msg}</div>}

      {/* Registered execution accounts */}
      <Card>
        <h2 className="text-sm font-semibold text-white/70 mb-1">Registered Accounts</h2>
        <p className="text-[10px] text-white/30 mb-3">Execution targets from config</p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
          {accounts.map((a) => (
            <button key={a.name} onClick={() => setSelected(a.name)}
              className={`text-left p-3 rounded-lg border transition-colors ${
                selected === a.name
                  ? "border-cyan-500/40 bg-white/[0.06]"
                  : "border-white/[0.06] bg-white/[0.02] hover:bg-white/[0.04]"
              }`}>
              <div className="font-semibold text-sm text-white/85">{a.name}</div>
              <div className="text-[10px] text-white/35">{a.role} · {a.state}</div>
              <div className="mt-1">
                <Badge variant={a.connected ? "success" : "danger"} className="text-[10px]">
                  {a.connected ? "● connected" : "○ offline"}
                </Badge>
              </div>
            </button>
          ))}
          {!accounts.length && (
            <div className="text-white/35 text-sm col-span-3">No MT5 accounts registered. Add to config/mt5_accounts.yaml (editable via /config).</div>
          )}
        </div>
      </Card>

      {/* GATE-6: every account EVER connected */}
      <Card>
        <h2 className="text-sm font-semibold text-white/70 mb-1">Account Ledger</h2>
        <p className="text-[10px] text-white/30 mb-3">
          {ledgerError
            ? "account(s) ever connected — not measured, /api/accounts/ledger failed"
            : `${ledger.length} account(s) ever connected — auto-detected from MT5 terminals`}
        </p>
        {ledgerError ? (
          <p className="text-sm text-red-300/90 py-4 text-center">
            Ledger not read — {ledgerError}. Its contents are unknown, not empty.
          </p>
        ) : ledger.length === 0 ? (
          <p className="text-sm text-white/30 py-4 text-center">
            Ledger empty — connect a terminal and QNA records it automatically.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-[#0A0A0E]">
                <tr className="text-left text-[10px] uppercase tracking-wider text-white/30">
                  <th className="px-3 py-2">Login</th>
                  <th className="px-3 py-2">Name</th>
                  <th className="px-3 py-2">Server</th>
                  <th className="px-3 py-2">Trades</th>
                  {/* No Total PnL column. The ledger (trading.py:558-563 ->
                      account_ledger.py:44-46 -> data/account_ledger.json) stores only
                      {name, first_seen, trades, last_seen} per account. There is no
                      total_pnl to read, so the column rendered a green "0.00" for every
                      account under a PnL header — a fabricated balance sheet entry. */}
                  <th className="px-3 py-2">First Seen</th>
                  <th className="px-3 py-2">Last Seen</th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((l) => (
                  <tr key={l.login} className="border-t border-white/[0.04] hover:bg-white/[0.02]">
                    <td className="px-3 py-2 font-mono text-white/70">{l.login}</td>
                    <td className="px-3 py-2 text-white/60">{l.name || "—"}</td>
                    <td className="px-3 py-2 text-white/60">{l.server}</td>
                    <td className="px-3 py-2 font-mono tabular-nums text-white/60">
                      {l.trades ?? "—"}
                    </td>
                    <td className="px-3 py-2 text-white/40 font-mono text-[10px]">{String(l.first_seen).slice(0, 16)}</td>
                    <td className="px-3 py-2 text-white/40 font-mono text-[10px]">{String(l.last_seen).slice(0, 16)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card>
            <h2 className="text-sm font-semibold text-white/70 mb-1">Account: {selected}</h2>
            <p className="text-[10px] text-white/30 mb-3">Live terminal data</p>
            {/* brokers.py:104-106 returns {"name", "offline": true, "state"} with
                HTTP 200 when MT5 cannot answer. `info` is then truthy but carries no
                balance/equity, so `info.balance ?? 0` showed a disconnected terminal
                as "Balance $0.00 / Equity $0.00" — a real-looking flat account.
                Branch on offline FIRST; `?? 0` would fabricate any other absent field. */}
            {info?.offline ? (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-200/90">
                MT5 terminal <span className="font-mono">{selected}</span> is offline
                {" "}({info.state ?? "unknown state"}). Balance, equity and margin were{" "}
                <span className="font-mono">not measured</span> — not zero.
              </div>
            ) : info ? (
              <div className="grid grid-cols-2 gap-2 text-sm bbg-cell">
                <Stat label="Login" value={info.login ?? "—"} />
                <Stat label="Server" value={info.server ?? "—"} />
                <Stat label="Balance" value={info.balance != null ? info.balance.toFixed(2) : "—"} />
                <Stat label="Equity" value={info.equity != null ? info.equity.toFixed(2) : "—"} />
                <Stat label="Margin" value={info.margin != null ? info.margin.toFixed(2) : "—"} />
                <Stat label="Free Margin" value={info.margin_free != null ? info.margin_free.toFixed(2) : "—"} />
                <Stat label="Margin Level" value={info.margin_level != null ? `${info.margin_level.toFixed(1)}%` : "—"} />
                <Stat label="Leverage" value={info.leverage != null ? "1:" + info.leverage : "—"} />
              </div>
            ) : accountError ? (
              <div className="text-red-300/90 text-sm">Account not read — {accountError}. Nothing measured.</div>
            ) : accountPending ? (
              <div className="text-white/35 text-sm">Account request in flight — snapshot UNKNOWN.</div>
            ) : <div className="text-white/35 text-sm">Account snapshot unavailable — nothing was returned.</div>}

            <h3 className="text-sm font-semibold mt-4 mb-2 text-white/60">Open Positions</h3>
            {positions?.positions?.length ? (
              <table className="w-full text-xs">
                <thead><tr className="text-left text-white/30 uppercase text-[10px] tracking-wider">
                  <th className="pb-1">Symbol</th><th>Side</th><th>Vol</th><th>Entry</th><th>Curr</th><th>PNL</th></tr></thead>
                <tbody>
                  {positions.positions.map((p, i) => (
                    <tr key={i} className="border-t border-white/[0.04]">
                      <td className="py-1.5 font-mono">{p.symbol}</td><td>{p.side}</td>
                      <td className="font-mono tabular-nums">{p.quantity}</td>
                      <td className="font-mono tabular-nums">{p.entry_price}</td>
                      <td className="font-mono tabular-nums">{p.current_price}</td>
                      <td className={`font-mono tabular-nums ${p.unrealized_pnl == null ? "text-white/30" : p.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {p.unrealized_pnl == null ? "—" : p.unrealized_pnl.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : positionsError ? (
              <div className="text-red-300/90 text-sm">Positions not read — {positionsError}. Open exposure is unknown, not flat.</div>
            ) : positions && "offline" in positions && positions.offline ? (
              <div className="text-amber-200/90 text-sm">Terminal offline — /positions returned offline with an empty list, so no exposure was measured.</div>
            ) : positionsPending ? (
              <div className="text-white/35 text-sm">Positions request in flight — open exposure is UNKNOWN.</div>
            ) : positions ? (
              <div className="text-white/35 text-sm">No open positions — the terminal answered with an empty list.</div>
            ) : (
              <div className="text-white/35 text-sm">Positions unavailable — nothing was returned, so exposure is UNKNOWN, not flat.</div>
            )}

            <h3 className="text-sm font-semibold mt-4 mb-2 text-white/60">Portfolio Snapshot</h3>
            {portfolioError ? (
              <div className="text-red-300/90 text-sm">Portfolio not read — {portfolioError}. Nothing measured.</div>
            ) : portfolio && portfolio.offline === true ? (
              <div className="text-amber-200/90 text-sm">Terminal offline — /portfolio returned offline. The portfolio was not measured.</div>
            ) : portfolio ? (
              <pre className="text-[10px] text-white/50 bg-white/[0.02] border border-white/[0.05] rounded p-2 overflow-x-auto max-h-48">
                {JSON.stringify(portfolio, null, 2)}
              </pre>
            ) : portfolioPending ? (
              <div className="text-white/35 text-sm">Portfolio request in flight — no response yet; the portfolio is UNKNOWN.</div>
            ) : (
              <div className="text-white/35 text-sm">Portfolio not loaded.</div>
            )}
          </Card>

          <Card>
            <h2 className="text-sm font-semibold text-white/70 mb-1">Execute Order — DISABLED</h2>
            <p className="text-[10px] text-white/30 mb-3">Capital NO-GO: order entry is display-only.</p>
            <div role="note" className="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200/90">
              Live order entry is blocked until the owner authorizes an account and amount and every
              admission gate passes. The backend route still enforces its own gates; this form never sends.
            </div>
            <div className="space-y-3">
              <Input placeholder="Symbol (e.g. EURUSD.vxc)" value={order.symbol} disabled
                onChange={(e) => setOrder({ ...order, symbol: e.target.value })} />
              <div className="flex gap-2">
                <Select value={order.side} disabled onChange={(e) => setOrder({ ...order, side: e.target.value })}
                  options={[{ value: "buy", label: "BUY" }, { value: "sell", label: "SELL" }]} />
                <Select value={order.type} disabled onChange={(e) => setOrder({ ...order, type: e.target.value })}
                  options={[{ value: "market", label: "MARKET" }, { value: "limit", label: "LIMIT" }, { value: "stop", label: "STOP" }]} />
              </div>
              <Input type="number" step="0.01" placeholder="Volume (lots)" disabled
                value={order.quantity}
                onChange={(e) => setOrder({ ...order, quantity: parseFloat(e.target.value) || 0 })} />
              <Button variant="primary" className="w-full" disabled title="Capital NO-GO — order entry disabled">
                ORDER ENTRY DISABLED
              </Button>
              <p className="text-[10px] text-white/25">
                Symbol auto-resolved against the terminal&apos;s real catalog (any broker suffix).
              </p>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="bg-white/[0.03] border border-white/[0.05] rounded p-2">
      <div className="text-[10px] uppercase tracking-wider text-white/30">{label}</div>
      <div className="font-mono tabular-nums text-white/80 text-sm">{value}</div>
    </div>
  );
}

export default function BrokersPage() {
  return (
    <ErrorBoundary>
      <BrokersContent />
    </ErrorBoundary>
  );
}
