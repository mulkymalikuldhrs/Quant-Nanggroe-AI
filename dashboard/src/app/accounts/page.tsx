"use client";

import React, { useCallback, useEffect, useState } from "react";
import { accountsApi, connectionsApi } from "@/lib/api-client";
import type {
  AccountLedgerRow,
  AccountsLedgerResponse,
  ConnectionRecord,
  ConnectionTestResult,
} from "@/lib/api-client";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pencil, Plus, RefreshCw, Radar, Trash2, X } from "lucide-react";

// Two independent authorities decide tradability:
//   account_policy  → may QNA trade this account at all?
//   operator flag   → did the operator explicitly enable it?
// This page shows both. A row that is policy-denied cannot be enabled here —
// the backend answers 409 and the switch is disabled rather than lying.

function explain(row: AccountLedgerRow): string {
  if (row.refusal_reason) return row.refusal_reason;
  return row.policy_reason;
}

type ConnectionForm = {
  name: string;
  type: "mt5" | "mt5x" | "direct_api";
  login: string;
  server: string;
  password: string;
  exchange: string;
  api_key: string;
  api_secret: string;
  terminal_path: string;
};

const EMPTY_FORM: ConnectionForm = {
  name: "",
  type: "mt5",
  login: "",
  server: "",
  password: "",
  exchange: "binance",
  api_key: "",
  api_secret: "",
  terminal_path: "",
};

function connectionTarget(c: ConnectionRecord): string {
  if (c.type === "direct_api") return c.exchange ?? "—";
  return [c.login, c.server].filter(Boolean).join(" · ") || "—";
}

export default function AccountsPage() {
  const [data, setData] = useState<AccountsLedgerResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [connections, setConnections] = useState<ConnectionRecord[]>([]);
  const [connError, setConnError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState<ConnectionForm>(EMPTY_FORM);
  const [probe, setProbe] = useState<Record<string, ConnectionTestResult>>({});

  const load = useCallback(async () => {
    try {
      setData(await accountsApi.ledger());
      setError(null);
    } catch (e) {
      // A failed read says nothing about the ledger's contents.
      setData(null);
      setError(e instanceof Error ? e.message : String(e));
    }
    try {
      const r = await connectionsApi.list();
      setConnections(r.connections);
      setConnError(null);
    } catch (e) {
      setConnections([]);
      setConnError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const discover = async () => {
    setBusy("discover");
    setMsg(null);
    try {
      const r = await accountsApi.discover();
      setMsg(
        `Discovered ${r.discovered} account(s); ${r.new_accounts} new. ` +
          `None are enabled by discovery.`,
      );
      await load();
    } catch (e) {
      setMsg(`Discovery failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(null);
    }
  };

  const openAdd = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormOpen(true);
  };

  const openEdit = (c: ConnectionRecord) => {
    setEditing(c.id);
    setForm({
      name: c.name,
      type: c.type,
      login: c.login ? String(c.login) : "",
      server: c.server ?? "",
      password: "",
      exchange: c.exchange ?? "binance",
      api_key: "",
      api_secret: "",
      terminal_path: c.terminal_path ?? "",
    });
    setFormOpen(true);
  };

  const saveConnection = async () => {
    setBusy("connection-save");
    setMsg(null);
    const payload: Record<string, unknown> = {
      name: form.name.trim(),
      type: form.type,
    };
    if (form.type === "direct_api") {
      payload.exchange = form.exchange.trim().toLowerCase();
      if (form.api_key) payload.api_key = form.api_key;
      if (form.api_secret) payload.api_secret = form.api_secret;
    } else {
      payload.login = Number(form.login);
      payload.server = form.server.trim();
      if (form.terminal_path) payload.terminal_path = form.terminal_path.trim();
      if (form.password) payload.password = form.password;
    }
    try {
      if (editing) await connectionsApi.update(editing, payload);
      else await connectionsApi.add(payload);
      setMsg(
        editing
          ? "Connection updated. Secrets left blank were preserved."
          : "Connection stored. It is data_only and did not connect.",
      );
      setFormOpen(false);
      setEditing(null);
      setForm(EMPTY_FORM);
      await load();
    } catch (e) {
      setMsg(`Save failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(null);
    }
  };

  const runProbe = async (c: ConnectionRecord, mode: "test" | "monitor") => {
    setBusy(`${mode}:${c.id}`);
    setMsg(null);
    try {
      const r =
        mode === "test"
          ? await connectionsApi.test(c.id)
          : ((await connectionsApi.monitor(c.id)) as ConnectionTestResult);
      setProbe((prev) => ({ ...prev, [c.id]: r }));
    } catch (e) {
      setMsg(`${mode} ${c.id} failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(null);
    }
  };

  const activate = async (c: ConnectionRecord, role: "failover" | "primary" | "data_only") => {
    if (role !== "data_only") {
      const ok = window.confirm(
        `Allow ${c.name} to become an order destination (${role})? ` +
          "Trading permission, risk and kill-switch gates still apply.",
      );
      if (!ok) return;
    }
    setBusy(`activate:${c.id}`);
    setMsg(null);
    try {
      await connectionsApi.activate(c.id, role);
      await load();
    } catch (e) {
      setMsg(`Activation failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(null);
    }
  };

  const removeConnection = async (c: ConnectionRecord) => {
    if (!window.confirm(`Delete connection ${c.name}? Stored secrets are removed too.`)) return;
    setBusy(`delete:${c.id}`);
    setMsg(null);
    try {
      await connectionsApi.remove(c.id);
      await load();
    } catch (e) {
      setMsg(`Delete failed: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(null);
    }
  };

  const toggle = async (row: AccountLedgerRow, enabled: boolean) => {
    setBusy(`${row.broker}:${row.login}`);
    setMsg(null);
    try {
      await accountsApi.toggle(row.login, enabled, row.broker);
      await load();
    } catch (e) {
      setMsg(
        `${enabled ? "Enable" : "Disable"} ${row.broker}:${row.login} failed: ` +
          `${e instanceof Error ? e.message : String(e)}`,
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="p-6 space-y-4 animate-slide-up">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Accounts</h2>
          <p className="text-[10px] text-white/30">
            Every account QNA has ever seen. Effective tradability = policy verdict AND operator flag.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={discover} disabled={busy !== null}>
            <Radar className={`w-3.5 h-3.5 mr-1 ${busy === "discover" ? "animate-spin" : ""}`} />
            Discover
          </Button>
          <Button variant="ghost" size="sm" onClick={load} disabled={busy !== null}>
            <RefreshCw className={`w-3.5 h-3.5 mr-1 ${busy === "load" ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {msg && (
        <div className="text-sm text-amber-300 bg-amber-500/10 border border-amber-500/20 p-2 rounded">
          {msg}
        </div>
      )}

      {error && (
        <Card>
          <p className="text-sm text-red-300/90 py-4 text-center">
            Ledger not read — {error}. Its contents are unknown, not empty.
          </p>
        </Card>
      )}

      <Card>
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-white/70">Connections</h2>
            <p className="text-[10px] text-white/30 mt-0.5">
              Connectivity only — a connection does not grant trading permission. New entries are
              data-only until explicitly activated, and account policy still gates every order.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={openAdd} disabled={busy !== null}>
            <Plus className="w-3.5 h-3.5 mr-1" />
            Add
          </Button>
        </div>

        {connError && (
          <p className="text-sm text-red-300/90 bg-red-500/10 border border-red-500/20 p-2 rounded mb-3">
            Connections not read — {connError}. Contents are unknown, not empty.
          </p>
        )}

        {formOpen && (
          <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-3 mb-3 space-y-2">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <label className="text-[10px] uppercase tracking-wider text-white/30">
                Name
                <input
                  className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="main-demo"
                />
              </label>
              <label className="text-[10px] uppercase tracking-wider text-white/30">
                Type
                <select
                  className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                  value={form.type}
                  onChange={(e) =>
                    setForm({ ...form, type: e.target.value as ConnectionForm["type"] })
                  }
                >
                  <option value="mt5">mt5 (running terminal)</option>
                  <option value="mt5x">mt5x (gateway credential)</option>
                  <option value="direct_api">direct_api</option>
                </select>
              </label>
              {form.type === "direct_api" ? (
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  Exchange
                  <input
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.exchange}
                    onChange={(e) => setForm({ ...form, exchange: e.target.value })}
                    placeholder="binance"
                  />
                </label>
              ) : (
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  Login
                  <input
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    inputMode="numeric"
                    value={form.login}
                    onChange={(e) => setForm({ ...form, login: e.target.value })}
                    placeholder="214157"
                  />
                </label>
              )}
            </div>

            {form.type === "direct_api" ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  API key {editing && <span className="normal-case">(blank = keep)</span>}
                  <input
                    type="password"
                    autoComplete="off"
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.api_key}
                    onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                  />
                </label>
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  API secret {editing && <span className="normal-case">(blank = keep)</span>}
                  <input
                    type="password"
                    autoComplete="off"
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.api_secret}
                    onChange={(e) => setForm({ ...form, api_secret: e.target.value })}
                  />
                </label>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  Server
                  <input
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.server}
                    onChange={(e) => setForm({ ...form, server: e.target.value })}
                    placeholder="FundedElite"
                  />
                </label>
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  Password {editing && <span className="normal-case">(blank = keep)</span>}
                  <input
                    type="password"
                    autoComplete="off"
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                  />
                </label>
                <label className="text-[10px] uppercase tracking-wider text-white/30">
                  Terminal path
                  <input
                    className="mt-1 w-full rounded-md border border-white/[0.08] bg-black/30 px-2 py-1.5 text-xs text-white/80"
                    value={form.terminal_path}
                    onChange={(e) => setForm({ ...form, terminal_path: e.target.value })}
                    placeholder="C:\\Program Files\\MetaTrader 5\\terminal64.exe"
                  />
                </label>
              </div>
            )}

            <div className="flex items-center gap-2 pt-1">
              <Button
                size="sm"
                onClick={saveConnection}
                disabled={busy !== null || !form.name.trim()}
              >
                {editing ? "Save changes" : "Add connection"}
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setFormOpen(false);
                  setEditing(null);
                  setForm(EMPTY_FORM);
                }}
                disabled={busy !== null}
              >
                <X className="w-3.5 h-3.5 mr-1" />
                Cancel
              </Button>
            </div>
          </div>
        )}

        {!connError && connections.length === 0 ? (
          <p className="text-sm text-white/30 py-4 text-center">
            No connections configured. Adding one stores connectivity only — it does not enable
            trading or connect to a broker.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-[#0A0A0E]">
                <tr className="text-left text-[10px] uppercase tracking-wider text-white/30">
                  <th className="px-3 py-2">Connection</th>
                  <th className="px-3 py-2">Target</th>
                  <th className="px-3 py-2">Role</th>
                  <th className="px-3 py-2">Policy</th>
                  <th className="px-3 py-2">Secrets</th>
                  <th className="px-3 py-2">Probe</th>
                  <th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {connections.map((c) => {
                  const p = probe[c.id];
                  const balance = typeof p?.balance === "number" ? p.balance : null;
                  const equity = typeof p?.equity === "number" ? p.equity : null;
                  return (
                    <tr key={c.id} className="border-t border-white/[0.04] hover:bg-white/[0.02]">
                      <td className="px-3 py-2">
                        <div className="text-white/70">{c.name}</div>
                        <div className="font-mono text-[10px] text-white/30">
                          {c.type} · {c.id}
                        </div>
                      </td>
                      <td className="px-3 py-2 font-mono text-white/60">{connectionTarget(c)}</td>
                      <td className="px-3 py-2">
                        <Badge
                          variant={
                            c.role === "primary"
                              ? "warning"
                              : c.role === "failover"
                                ? "info"
                                : "default"
                          }
                          className="text-[10px]"
                        >
                          {c.role}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 max-w-[260px]">
                        <Badge
                          variant={c.policy?.may_trade ? "success" : "danger"}
                          className="text-[10px]"
                        >
                          {c.policy?.status ?? "unknown"}
                        </Badge>
                        <div className="text-[10px] text-white/30 mt-1">
                          {c.policy?.reason || "No policy verdict returned."}
                        </div>
                      </td>
                      <td className="px-3 py-2 text-[10px] text-white/40">
                        {c.has_password ? `password ····${c.password_last4 ?? ""}` : null}
                        {c.has_api_key ? `key ····${c.api_key_last4 ?? ""}` : null}
                        {c.has_api_secret ? `secret ····${c.api_secret_last4 ?? ""}` : null}
                        {!c.has_password && !c.has_api_key && !c.has_api_secret ? "none" : null}
                      </td>
                      <td className="px-3 py-2 text-[10px]">
                        {p ? (
                          <div>
                            <Badge variant={p.ok ? "success" : "danger"} className="text-[10px]">
                              {p.state}
                            </Badge>
                            {p.error && <div className="text-red-300/80 mt-1">{p.error}</div>}
                            {balance !== null && (
                              <div className="text-white/40 mt-1">balance {balance}</div>
                            )}
                            {equity !== null && (
                              <div className="text-white/40">equity {equity}</div>
                            )}
                          </div>
                        ) : (
                          <span className="text-white/30">not probed</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex items-center justify-end gap-1 flex-wrap">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => runProbe(c, "monitor")}
                            disabled={busy !== null}
                          >
                            Monitor
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => runProbe(c, "test")}
                            disabled={busy !== null}
                          >
                            Test
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => openEdit(c)}
                            disabled={busy !== null}
                            aria-label={`edit ${c.name}`}
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </Button>
                          {c.role === "data_only" ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => activate(c, "failover")}
                              disabled={busy !== null || !c.policy?.may_trade}
                            >
                              Activate
                            </Button>
                          ) : (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => activate(c, "data_only")}
                              disabled={busy !== null}
                            >
                              Deactivate
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => removeConnection(c)}
                            disabled={busy !== null}
                            aria-label={`delete ${c.name}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {!error && data && (
        <Card>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-white/70">
              {data.count} account(s) · {data.tradable_count} tradable
            </h2>
            {!data.any_tradable && (
              <Badge variant="warning" className="text-[10px]">
                no account is tradable
              </Badge>
            )}
          </div>

          {data.count === 0 ? (
            <p className="text-sm text-white/30 py-4 text-center">
              Ledger empty — connect a terminal or run Discover. Nothing has been enabled.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-[#0A0A0E]">
                  <tr className="text-left text-[10px] uppercase tracking-wider text-white/30">
                    <th className="px-3 py-2">Account</th>
                    <th className="px-3 py-2">Server</th>
                    <th className="px-3 py-2">Policy</th>
                    <th className="px-3 py-2">Operator</th>
                    <th className="px-3 py-2">Effective</th>
                    <th className="px-3 py-2">Why not</th>
                    <th className="px-3 py-2">Last seen</th>
                  </tr>
                </thead>
                <tbody>
                  {data.accounts.map((row) => {
                    const key = `${row.broker}:${row.login}`;
                    return (
                      <tr key={key} className="border-t border-white/[0.04] hover:bg-white/[0.02]">
                        <td className="px-3 py-2 font-mono text-white/70">
                          {row.broker}:{row.login}
                          {row.name ? <span className="text-white/40"> · {row.name}</span> : null}
                        </td>
                        <td className="px-3 py-2 text-white/60">{row.server || "—"}</td>
                        <td className="px-3 py-2">
                          <Badge
                            variant={row.policy_may_trade ? "success" : "danger"}
                            className="text-[10px]"
                          >
                            {row.policy_status}
                          </Badge>
                        </td>
                        <td className="px-3 py-2">
                          <label className="inline-flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              className="accent-cyan-500"
                              checked={row.operator_enabled}
                              disabled={busy !== null || (row.policy_status !== "tradable" && !row.operator_enabled)}
                              onChange={(e) => toggle(row, e.target.checked)}
                              aria-label={`operator enable ${key}`}
                            />
                            <span className="text-white/40">
                              {row.operator_enabled ? "enabled" : "off"}
                            </span>
                          </label>
                        </td>
                        <td className="px-3 py-2">
                          <Badge variant={row.tradable ? "success" : "default"} className="text-[10px]">
                            {row.tradable ? "TRADABLE" : "blocked"}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-white/40 max-w-[320px]">
                          {explain(row) || "—"}
                        </td>
                        <td className="px-3 py-2 text-white/30 font-mono text-[10px]">
                          {row.last_seen ? String(row.last_seen).slice(0, 16) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
