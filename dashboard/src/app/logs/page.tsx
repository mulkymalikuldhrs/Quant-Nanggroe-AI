"use client";
export const dynamic = "force-dynamic";

/**
 * Logs — one screen for the two things an operator actually needs:
 *
 * 1. LIVE ACTIVITY from the WebSocket stream. It proves the process is alive
 *    and moving; a heartbeat is labelled as a heartbeat, not as "activity".
 * 2. BACKEND LOG TAIL from `GET /api/logs`, the same reader the Telegram
 *    bridge uses. Empty is rendered as "no log lines", never as a blank panel.
 *
 * Reads poll every 3 s while the tab is visible. Polling stops when hidden so a
 * forgotten tab does not keep hitting the backend forever.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Clock3, Copy, Download, FileText, Radio, RefreshCw, Search } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { logsApi } from "@/lib/api-client";
import type { RecentLogs } from "@/lib/api-client";
import { buildWsUrl, useWebSocket } from "@/lib/websocket";

const MAX_ACTIVITY = 100;
const STATUS_FILTERS = ["ALL", "ERROR", "WARN", "INFO", "OK", "DEBUG"] as const;
const TIME_WINDOWS = [
  { label: "All retained", seconds: 0 },
  { label: "Last 5m", seconds: 300 },
  { label: "Last 15m", seconds: 900 },
  { label: "Last 1h", seconds: 3600 },
] as const;

/**
 * Python log lines start with `YYYY-MM-DD HH:MM:SS,mmm`. Uvicorn's own access
 * lines carry no timestamp, so they are kept only when no window is selected —
 * guessing a time for them would silently hide or invent evidence.
 */
function lineTimestamp(line: string): number | null {
  const m = line.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})/);
  if (!m) return null;
  const parsed = Date.parse(`${m[1]}T${m[2]}`);
  return Number.isFinite(parsed) ? parsed : null;
}

function highlight(line: string, query: string) {
  if (!query) return line;
  const at = line.toLowerCase().indexOf(query.toLowerCase());
  if (at < 0) return line;
  return (
    <>
      {line.slice(0, at)}
      <mark className="rounded bg-amber-400/30 text-amber-100">{line.slice(at, at + query.length)}</mark>
      {line.slice(at + query.length)}
    </>
  );
}

interface ActivityLine {
  id: number;
  at: string;
  kind: string;
  detail: string;
}

function describeActivity(msg: unknown): { kind: string; detail: string } | null {
  if (!msg || typeof msg !== "object") return null;
  const m = msg as Record<string, unknown>;
  if (typeof m.type === "string") {
    if (m.type === "ping") return { kind: "heartbeat", detail: "ping" };
    if (m.type === "subscription") {
      const channels = Array.isArray(m.channels) ? m.channels.join(", ") : "—";
      return { kind: "subscription", detail: `${String(m.status ?? "—")} · ${channels}` };
    }
    return { kind: m.type, detail: JSON.stringify(m).slice(0, 240) };
  }
  const parts: string[] = [];
  if (m.regime) parts.push(`regime=${JSON.stringify(m.regime).slice(0, 80)}`);
  if (m.risk) parts.push(`risk=${JSON.stringify(m.risk).slice(0, 80)}`);
  if (m.portfolio) parts.push(`portfolio=${JSON.stringify(m.portfolio).slice(0, 80)}`);
  if (m.price !== undefined) parts.push(`price=${String(m.price)}`);
  return parts.length ? { kind: "push", detail: parts.join(" · ") } : null;
}

export default function LogsPage() {
  // ── Live stream ────────────────────────────────────────────────────
  const [url, setUrl] = useState("");
  const [tokenError, setTokenError] = useState<string | null>(null);
  const [activity, setActivity] = useState<ActivityLine[]>([]);
  const nextId = useRef(0);

  useEffect(() => {
    let live = true;
    buildWsUrl()
      .then((u) => {
        if (live) setUrl(u);
      })
      .catch((e: unknown) => {
        if (live) setTokenError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      live = false;
    };
  }, []);

  const onMessage = useCallback((data: unknown) => {
    const described = describeActivity(data);
    if (!described) return;
    const line: ActivityLine = {
      id: nextId.current++,
      at: new Date().toISOString().slice(11, 19),
      ...described,
    };
    setActivity((prev) => [...prev.slice(-(MAX_ACTIVITY - 1)), line]);
  }, []);

  const { isConnected, connectionError, subscribe } = useWebSocket(url, {
    onMessage,
    onConnect: () => subscribe(["risk", "regime", "portfolio", "candles"], []),
  });

  // ── Log tail ───────────────────────────────────────────────────────
  const [logs, setLogs] = useState<RecentLogs | null>(null);
  const [logsError, setLogsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadedAt, setLoadedAt] = useState(0);
  const [status, setStatus] = useState<(typeof STATUS_FILTERS)[number]>("ALL");
  const [windowSeconds, setWindowSeconds] = useState<number>(0);
  const [query, setQuery] = useState("");
  const [categoryQuery, setCategoryQuery] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [copied, setCopied] = useState<number | null>(null);
  const [exportState, setExportState] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const result = await logsApi.recent({
        limit: 300,
        status: status === "ALL" ? undefined : status,
      });
      setLogs(result);
      setLogsError(null);
    } catch (e) {
      setLogs(null);
      setLogsError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
      setLoadedAt(Date.now());
    }
  }, [status]);

  useEffect(() => {
    // The tail is read on demand: reading and sorting log files is the
    // expensive part of this page, and the live pane already proves liveness.
    // The operator refreshes explicitly (or on filter change); a 3 s poll of
    // the whole tree was both stale and several hundred ms of backend work.
    void load();
  }, [load]);

  const doExport = useCallback(async () => {
    setExportState("exporting…");
    try {
      const result = await logsApi.exportToday();
      setExportState(
        result.throttled
          ? "already exported recently"
          : result.archive
            ? `archived: ${result.archive}`
            : "export complete",
      );
    } catch (e) {
      setExportState(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const lines = useMemo(() => logs?.lines ?? [], [logs]);
  const visible = useMemo(() => {
    const cutoff = windowSeconds > 0 && loadedAt > 0 ? loadedAt - windowSeconds * 1000 : 0;
    const needle = query.trim().toLowerCase();
    const category = categoryQuery.trim().toLowerCase();
    return lines
      .map((line, index) => ({ line, index }))
      .filter(({ line }) => {
        if (needle && !line.toLowerCase().includes(needle)) return false;
        if (category && !line.toLowerCase().includes(category)) return false;
        if (!cutoff) return true;
        const at = lineTimestamp(line);
        return at !== null && at >= cutoff;
      });
  }, [lines, windowSeconds, query, categoryQuery, loadedAt]);

  const copyLine = useCallback(async (index: number, line: string) => {
    try {
      await navigator.clipboard.writeText(line);
      setCopied(index);
      window.setTimeout(() => setCopied((v) => (v === index ? null : v)), 1500);
    } catch {
      setCopied(null);
    }
  }, []);

  const streamState = tokenError
    ? "token-error"
    : !url
      ? "connecting"
      : isConnected
        ? activity.length > 0
          ? "live"
          : "connected-empty"
        : "disconnected";

  return (
    <div className="space-y-4 animate-slide-up">
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <FileText className="w-5 h-5 text-purple-400" /> Logs &amp; Activity
        </h2>
        {streamState === "live" ? (
          <Badge variant="success" pulse live>Live</Badge>
        ) : streamState === "connected-empty" ? (
          <Badge variant="warning" live>Connected · no events yet</Badge>
        ) : (
          <Badge variant="danger" live>
            {tokenError ? "Auth failed" : streamState === "connecting" ? "Connecting" : "Disconnected"}
          </Badge>
        )}
        <div className="ml-auto flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5 mr-1" /> Refresh
          </Button>
          <Button variant="outline" size="sm" onClick={() => void doExport()}>
            <Download className="w-3.5 h-3.5 mr-1" /> Export today
          </Button>
        </div>
      </header>

      {exportState && (
        <p className="text-[11px] text-white/50 font-mono">{exportState}</p>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Radio className="w-4 h-4" /> Live activity
          </CardTitle>
        </CardHeader>
        <CardContent>
          {(connectionError || tokenError) && (
            <div role="alert" className="mb-3 flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{tokenError ?? connectionError}</span>
            </div>
          )}
          {activity.length === 0 ? (
            <p className="py-6 text-center text-xs text-white/40">
              {streamState === "connected-empty"
                ? "Stream connected; no activity reported yet."
                : "No activity reported — the stream is not connected."}
            </p>
          ) : (
            <div className="max-h-64 overflow-auto rounded-lg bg-black/40 p-2 font-mono text-[11px] leading-relaxed">
              {activity.map((line) => (
                <div key={line.id} className="flex gap-2 border-b border-white/5 py-0.5 last:border-0">
                  <span className="text-white/30">{line.at}</span>
                  <span className="text-purple-300">{line.kind}</span>
                  <span className="break-all text-white/70">{line.detail}</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="w-4 h-4" /> Backend log tail
            <span className="ml-2 text-[10px] font-normal text-white/40">
              {logs
                ? `${logs.files} file(s) · ${lines.length} line(s) retained · showing ${visible.length}`
                : "not loaded"}
              {logs?.truncated ? " · truncated at the server limit" : ""}
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="mb-3 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-[11px] leading-relaxed text-white/45">
            Scope: this is the tail of the most recent {logs?.limit ?? 300} matching lines from{" "}
            {logs ? `${logs.files} log file(s)` : "the log tree"}, not the whole log archive. A line
            without a leading timestamp is excluded once a time window is selected, because its time
            cannot be proven.
          </p>

          <div className="mb-3 flex flex-wrap items-center gap-1.5">
            <Clock3 className="w-3.5 h-3.5 text-white/35" aria-hidden="true" />
            {TIME_WINDOWS.map((option) => (
              <Button
                key={option.seconds}
                size="sm"
                variant={windowSeconds === option.seconds ? "default" : "outline"}
                className="h-7 px-2 text-[10px]"
                onClick={() => setWindowSeconds(option.seconds)}
              >
                {option.label}
              </Button>
            ))}
            <span className="mx-1 h-4 w-px bg-white/10" aria-hidden="true" />
            {STATUS_FILTERS.map((value) => (
              <Button
                key={value}
                size="sm"
                variant={status === value ? "default" : "outline"}
                className="h-7 px-2 text-[10px]"
                onClick={() => setStatus(value)}
              >
                {value}
              </Button>
            ))}
            <Button variant="outline" size="sm" className="h-7 px-2 text-[10px]" onClick={() => void load()}>
              <RefreshCw className="w-3 h-3 mr-1" /> Refresh tail
            </Button>
          </div>

          <div className="mb-3 grid gap-2 sm:grid-cols-2">
            <label className="relative block">
              <span className="sr-only">Search log lines</span>
              <Search className="pointer-events-none absolute left-2.5 top-2.5 w-3.5 h-3.5 text-white/30" aria-hidden="true" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search this tail…"
                className="w-full rounded-lg border border-white/10 bg-black/30 py-2 pl-8 pr-3 text-xs text-white placeholder:text-white/25 focus:border-purple-400/50 focus:outline-none"
              />
            </label>
            <label className="relative block">
              <span className="sr-only">Filter by category or logger name</span>
              <input
                value={categoryQuery}
                onChange={(event) => setCategoryQuery(event.target.value)}
                placeholder="Filter category / logger…"
                className="w-full rounded-lg border border-white/10 bg-black/30 px-3 py-2 text-xs text-white placeholder:text-white/25 focus:border-purple-400/50 focus:outline-none"
              />
            </label>
          </div>

          {logsError && (
            <div role="alert" className="mb-3 flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{logsError}</span>
            </div>
          )}
          {loading ? (
            <p className="py-6 text-center text-xs text-white/40">Loading…</p>
          ) : lines.length === 0 ? (
            <p className="py-6 text-center text-xs text-white/40">
              No log lines reported{status === "ALL" ? "" : ` for status ${status}`}. Logging may not have written yet.
            </p>
          ) : visible.length === 0 ? (
            <p className="py-6 text-center text-xs text-white/40">
              No line matches the current window, search and category filters. {lines.length} retained
              line(s) were checked.
            </p>
          ) : (
            <div className="max-h-[28rem] overflow-auto rounded-lg bg-black/40 p-2 font-mono text-[11px] leading-relaxed">
              {visible.map(({ line, index }) => {
                const isOpen = expanded === index;
                return (
                  <div key={`${index}-${line.slice(0, 24)}`} className="border-b border-white/5 py-1 last:border-0">
                    <div className="flex items-start gap-2">
                      <button
                        type="button"
                        className="min-w-0 flex-1 whitespace-pre-wrap break-all text-left text-white/70 hover:text-white/90"
                        aria-expanded={isOpen}
                        onClick={() => setExpanded(isOpen ? null : index)}
                      >
                        {highlight(line, query)}
                      </button>
                      <button
                        type="button"
                        className="shrink-0 rounded p-1 text-white/30 hover:bg-white/10 hover:text-white/70"
                        aria-label={copied === index ? "Copied" : "Copy this log line"}
                        onClick={() => void copyLine(index, line)}
                      >
                        <Copy className="w-3 h-3" />
                      </button>
                    </div>
                    {isOpen && (
                      <div className="mt-1 rounded border border-white/10 bg-black/50 p-2">
                        <div className="mb-1 flex items-center justify-between text-[10px] text-white/35">
                          <span>line {index + 1} of {lines.length} · full text</span>
                          <span>{copied === index ? "copied" : "click copy above"}</span>
                        </div>
                        <pre className="whitespace-pre-wrap break-all text-[11px] text-white/80">{line}</pre>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
