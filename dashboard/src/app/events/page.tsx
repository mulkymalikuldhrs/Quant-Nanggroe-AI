"use client";
export const dynamic = "force-dynamic";

/**
 * Events — the two real event surfaces the backend actually has.
 *
 * 1. WEBSOCKET  /api/ws/stream (quant_nanggroe/api/routes/ws.py)
 *    Real, and real enough to build on. It emits:
 *      {type:"ping"}                                       heartbeat, every 10s
 *      {type:"subscription", status:"confirmed"|"unsubscribed", channels, symbols}
 *      {type:"channels", available:[...]}                  on list_channels
 *      {type:"candle", data:<CandleCloseEvent>}            candle-close bus, 'candles' channel
 *      {timestamp, price?, regime?, risk?, portfolio?}      500ms push, per subscribed channel
 *    It does NOT emit trade fills, order events, alerts or error notices.
 *
 * 2. REST AUDIT /api/security/events (routes/security.py:33-54)
 *    {events:[...], total:n, source:"audit_logger"|"none"}
 *
 * HONESTY RULES ENFORCED HERE
 * - An empty feed renders "no events reported", never a silent blank list that
 *   reads like "nothing happened".
 * - lib/websocket.ts's WSMessage is the single declaration of these shapes and
 *   matches the handler: regime is {market, regime_score, available}, risk is
 *   {kill_switch_active, daily_pnl, drawdown}, portfolio is {total_value,
 *   position_count, unrealized_pnl}. These are imported, not redeclared — a
 *   local copy is exactly how the two drifted apart before.
 * - regime carries an explicit `available` flag from the backend (ws.py:241). A payload
 *   where available is false is shown as "not reported", NOT as a neutral regime.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Radio, RefreshCw, Unplug } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartCard } from "@/components/shared/chart-card";
import { buildWsUrl, useWebSocket } from "@/lib/websocket";
import type { WSChannel, WSPortfolio, WSRegime, WSRisk } from "@/lib/websocket";
import { securityApi } from "@/lib/api-client";
import type { SecurityEvent, SecurityEventsSource } from "@/lib/api-client";

const NOT_REPORTED = "—";
const MAX_LINES = 200;

const CHANNELS: WSChannel[] = ["candles", "risk", "regime", "portfolio"];
// ── WS payload shapes ────────────────────────────────────────────────
// Declared once in lib/websocket.ts and imported above, so a backend rename
// breaks compilation here instead of silently rendering `undefined`.
type WsRegime = WSRegime;
type WsRisk = WSRisk;
type WsPortfolio = WSPortfolio;

interface StreamLine {
  id: number;
  ts: string;
  kind: string;
  detail: string;
}

function describe(msg: unknown): { kind: string; detail: string } | null {
  if (!msg || typeof msg !== "object") return null;
  const m = msg as Record<string, unknown>;
  const t = m.type;

  // Heartbeat. Counted and shown as such — it proves liveness, not activity.
  if (t === "ping") return { kind: "heartbeat", detail: "ping" };

  if (t === "subscription") {
    // An empty array is a measured "nothing subscribed", NOT an absent field.
    const ch = Array.isArray(m.channels) && m.channels.length > 0
      ? m.channels.join(", ")
      : "none (empty list from server)";
    const sy = Array.isArray(m.symbols) && m.symbols.length > 0
      ? m.symbols.join(", ")
      : "none (empty list from server)";
    return { kind: "subscription", detail: `${String(m.status)} — channels: ${ch}, symbols: ${sy}` };
  }

  if (t === "channels") {
    const a = Array.isArray(m.available) ? m.available.join(", ") : NOT_REPORTED;
    return { kind: "channels", detail: `available: ${a}` };
  }

  if (t === "candle") {
    const d = (m.data ?? {}) as Record<string, unknown>;
    const parts = [
      String(d.symbol ?? NOT_REPORTED),
      String(d.timeframe ?? NOT_REPORTED),
      `signal=${String(d.signal ?? NOT_REPORTED)}`,
      `conf=${typeof d.confidence === "number" ? d.confidence.toFixed(2) : NOT_REPORTED}`,
      `traded=${d.traded === true}`,
    ];
    if (typeof d.error === "string" && d.error) parts.push(`error=${d.error}`);
    return { kind: "candle", detail: parts.join(" · ") };
  }

  if (typeof t === "string" && t !== undefined) {
    return { kind: t, detail: JSON.stringify(m).slice(0, 200) };
  }

  // Periodic push: {timestamp, price?, regime?, risk?, portfolio?}
  const bits: string[] = [];
  if (m.regime) {
    const r = m.regime as WsRegime;
    bits.push(
      `regime=${r.market ?? NOT_REPORTED}` +
      (r.available === false ? " (NOT REPORTED — no regime source)" : ` score=${r.regime_score ?? NOT_REPORTED}`),
    );
  }
  if (m.risk) {
    const r = m.risk as WsRisk;
    bits.push(
      `kill_switch=${r.kill_switch_active} daily_pnl=${r.daily_pnl ?? NOT_REPORTED} drawdown=${r.drawdown ?? NOT_REPORTED}`,
    );
  }
  if (m.portfolio) {
    const p = m.portfolio as WsPortfolio;
    bits.push(
      `value=${p.total_value ?? NOT_REPORTED} positions=${p.position_count ?? NOT_REPORTED} unrealized=${p.unrealized_pnl ?? NOT_REPORTED}`,
    );
  }
  if (m.price) {
    const pr = m.price as Record<string, { price?: number; change_24h?: number }>;
    bits.push(
      Object.entries(pr)
        .map(([s, v]) => `${s}=${v?.price ?? NOT_REPORTED}`)
        .join(" "),
    );
  }
  if (bits.length === 0) return { kind: "other", detail: JSON.stringify(m).slice(0, 200) };
  return { kind: "push", detail: bits.join(" · ") };
}

export default function EventsPage() {
  const [lines, setLines] = useState<StreamLine[]>([]);
  const nextId = useRef(1);
  const boxRef = useRef<HTMLDivElement |null>(null);
  const stick = useRef(true);

  const [url, setUrl] = useState("");
  const [tokenError, setTokenError] = useState<string | null>(null);

  const push = useCallback((kind: string, detail: string) => {
    setLines((prev) => {
      const next = prev.length >= MAX_LINES ? prev.slice(prev.length - MAX_LINES + 1) : prev.slice();
      next.push({
        id: nextId.current++,
        ts: new Date().toLocaleTimeString("en-GB", { hour12: false }),
        kind,
        detail,
      });
      return next;
    });
  }, []);

  useEffect(() => {
    let live = true;
    buildWsUrl()
      .then((u) => {
        if (live) setUrl(u);
      })
      .catch((e: unknown) => setTokenError(e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, []);

  const onMessage = useCallback(
    (data: unknown) => {
      const d = describe(data);
      if (d) push(d.kind, d.detail);
    },
    [push],
  );

  const { isConnected, connectionError, subscribe } = useWebSocket(url, {
    onMessage,
    onConnect: () => subscribe(CHANNELS, []),
  });

  // Only auto-scroll while the operator is parked at the bottom.
  useEffect(() => {
    const el = boxRef.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lines]);

  // ── REST audit feed ────────────────────────────────────────────────────
  const [audit, setAudit] = useState<{ events: SecurityEventRow[]; total: number; source: SecurityEventsSource } | null>(null);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [auditLoading, setAuditLoading] = useState(true);

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    try {
      // securityApi.getEvents now declares the real envelope
      // ({events, total, source}) that routes/security.py:34-54 sends, so
      // `source` — the field separating "unmeasured" from "measured and quiet"
      // — is no longer hidden behind a bare-array type.
      const res = await securityApi.getEvents();
      setAudit({
        events: Array.isArray(res.events) ? res.events : [],
        total: typeof res.total === "number" ? res.total : 0,
        source: res.source ?? NOT_REPORTED,
      });
      setAuditError(null);
    } catch (e) {
      setAudit(null);
      setAuditError(e instanceof Error ? e.message : String(e));
    } finally {
      setAuditLoading(false);
    }
  }, []);


  useEffect(() => {
    void loadAudit();
  }, [loadAudit]);
  // source:"none" means the AuditLogger was never attached — an UNMEASURED feed,
  // which is a different state from a measured empty one.
  const auditUnmeasured = audit?.source === "none";
  const auditRows = useMemo(() => audit?.events ?? [], [audit]);

  const streamState = (() => {
    if (tokenError) return "token-error" as const;
    if (!url) return "connecting" as const;
    if (!isConnected) return "disconnected" as const;
    if (lines.length === 0) return "connected-empty" as const;
    return "live" as const;
  })();

  return (
    <div className="space-y-4 animate-slide-up">
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Radio className="w-5 h-5 text-purple-400" /> Events
        </h2>
        {streamState === "live" ? (
          <Badge variant="success" pulse live>Live</Badge>
        ) : streamState === "connected-empty" ? (
          <Badge variant="warning" live>Connected · no events</Badge>
        ) : (
          <Badge variant="danger" live>
            {tokenError ? "Auth failed" : streamState === "connecting" ? "Connecting" : "Disconnected"}
          </Badge>
        )}
      </header>

      {/* ── Websocket stream ───────────────────────────────────────────── */}
      <Card padding="md" className="flex flex-col min-h-0">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Radio className="w-4 h-4" /> WebSocket stream
          </CardTitle>
        </CardHeader>
        <CardContent>
          {(connectionError || tokenError) && (
            <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 mb-3 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
              <div>
                <p className="text-sm text-red-300">
                  Socket not delivering — {tokenError ?? connectionError}
                </p>
                <p className="text-xs text-red-300/60 mt-1">
                  An empty feed below is therefore NOT evidence that nothing happened. The
                  stream failed to deliver.
                </p>
              </div>
            </div>
          )}

          <div
            ref={boxRef}
            onScroll={(e) => {
              const el = e.currentTarget;
              stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
            }}
            className="h-72 overflow-auto rounded border border-white/10 bg-black/20 p-2 font-mono text-[11px] leading-relaxed"
          >
            {lines.length === 0 ? (
              <p className="text-amber-400/90" data-testid="stream-empty">
                {streamState === "connected-empty" ? (
                  <>
                    <strong>No events reported.</strong> The socket is open and subscribed to{" "}
                    <span className="font-mono">{CHANNELS.join(", ")}</span>, and the server has
                    sent nothing since connecting. This is an empty stream, not a healthy
                    quiet market.
                  </>
                ) : streamState === "connecting" ? (
                  "Connecting…"
                ) : (
                  <>
                    <strong>No events received — stream not connected.</strong> Nothing below
                    this point is measured.
                  </>
                )}
              </p>
            ) : (
              lines.map((l) => (
                <div key={l.id} className="flex gap-2 whitespace-pre-wrap break-all">
                  <span className="shrink-0 text-white/30">{l.ts}</span>
                  <span className="shrink-0 text-amber-400/80">{l.kind}</span>
                  <span className="text-white/70">{l.detail}</span>
                </div>
              ))
            )}
          </div>
          <p className="text-[11px] text-white/35 mt-2">
            {lines.length} line{lines.length === 1 ? "" : "s"} received. The backend emits
            heartbeats, subscription receipts, candle-close events and 500 ms channel pushes —
            it does not emit trade fills, order updates or alerts. Line count here is a
            received-message count, not an event count.
          </p>
        </CardContent>
      </Card>

      {/* ── REST audit feed ────────────────────────────────────────────── */}
      <ChartCard
        title="Audit log"
        subtitle="GET /api/security/events — the only REST event feed in the API"
        action={
          <Button size="sm" variant="ghost" onClick={() => void loadAudit()} disabled={auditLoading} aria-label="Refresh audit events">
            <RefreshCw className={`w-3 h-3 ${auditLoading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        }
      >
        {auditError && (
          <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 mb-3 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
            <p className="text-sm text-red-300">/api/security/events failed — {auditError}</p>
          </div>
        )}

        {!auditError && audit && auditUnmeasured ? (
          <p className="text-amber-400/90 text-xs" data-testid="audit-unmeasured">
            <strong>Not measured.</strong> The backend returned{" "}
            <span className="font-mono">source: &quot;none&quot;</span>, meaning no AuditLogger is attached
            to the app (routes/security.py:37-38). This is an unconnected logger, which is a
            different state from a logger that recorded nothing.
          </p>
        ) : !auditError && audit && auditRows.length === 0 ? (
          <p className="text-amber-400/90 text-xs" data-testid="audit-empty">
            <strong>No events reported.</strong> The AuditLogger is attached and returned{" "}
            <span className="font-mono">total: {audit.total}</span> with zero rows — measured and
            empty.
          </p>
        ) : auditError ? (
          <p className="text-white/30 text-xs">Not loaded — request failed (see above).</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-white/40 border-b border-white/10">
                  <th className="py-1 pr-3 font-normal">Time</th>
                  <th className="py-1 pr-3 font-normal">Severity</th>
                  <th className="py-1 pr-3 font-normal">Source</th>
                  <th className="py-1 pr-3 font-normal">Message</th>
                  <th className="py-1 font-normal">Detail</th>
                </tr>
              </thead>
              <tbody>
                {auditRows.map((e, i) => (
                  <tr key={e.id || i} className="border-b border-white/5">
                    <td className="py-1 pr-3 text-white/50">{e.timestamp || NOT_REPORTED}</td>
                    <td
                      className={
                        e.severity === "critical"
                          ? "py-1 pr-3 text-red-400"
                          : e.severity === "warning"
                            ? "py-1 pr-3 text-amber-400"
                            : "py-1 pr-3 text-white/60"
                      }
                    >
                      {e.severity || NOT_REPORTED}
                    </td>
                    <td className="py-1 pr-3 text-white/50">{e.type || NOT_REPORTED}</td>
                    <td className="py-1 pr-3 text-white/80">{e.message || NOT_REPORTED}</td>
                    <td className="py-1 text-white/40">{e.detail || NOT_REPORTED}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>

      <p className="text-[11px] text-white/30 flex items-start gap-2">
        <Unplug className="w-3 h-3 mt-0.5 shrink-0" />
        The WS push loop calls <span className="font-mono">_get_portfolio()</span> unconditionally
        every 500 ms (ws.py:404), and that helper raises when no exchange manager is present.
        With MT5 offline the loop therefore throws every cycle and the stream carries heartbeats
        but no channel data. An empty feed is expected in that state — it is not a clean bill of
        health.
      </p>
    </div>
  );
}

// The audit envelope is declared once in lib/api-client.ts as
// SecurityEventsResponse (matching routes/security.py:34-54). It used to be
// copied here locally because the shared client claimed a bare array.
type SecurityEventRow = SecurityEvent;