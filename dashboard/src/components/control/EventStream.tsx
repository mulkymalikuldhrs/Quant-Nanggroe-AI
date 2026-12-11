"use client";

/**
 * Live event stream — the "terminal" half of the control panel.
 *
 * Reuses the existing websocket client (lib/websocket.ts) rather than opening a
 * second socket. Read-only: it subscribes to channels and renders whatever the
 * backend actually sends. Nothing here synthesises a value.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { buildWsUrl, useWebSocket } from "@/lib/websocket";

export type StreamLevel = "info" | "ok" | "warn" | "error" | "trade";

export interface StreamLine {
  id: number;
  ts: string;
  level: StreamLevel;
  channel: string;
  text: string;
}

const MAX_LINES = 300;

/** Map an arbitrary WS payload to a display line. Unknown shapes are shown as
 *  raw JSON rather than being dropped or silently reinterpreted. */
function describe(msg: unknown): { level: StreamLevel; channel: string; text: string } {
  if (msg && typeof msg === "object") {
    const m = msg as Record<string, unknown>;
    const channel = String(m.channel ?? m.type ?? "ws");
    if (typeof m.symbol === "string" && typeof m.price === "number") {
      return {
        level: "info",
        channel,
        text: `${m.symbol} ${m.price}`,
      };
    }
    return { level: "info", channel, text: JSON.stringify(m).slice(0, 160) };
  }
  return { level: "info", channel: "ws", text: String(msg).slice(0, 160) };
}

export default function EventStream() {
  const [lines, setLines] = useState<StreamLine[]>([]);
  const nextId = useRef(1);
  const boxRef = useRef<HTMLDivElement | null>(null);
  const stick = useRef(true);

  const push = useCallback((level: StreamLevel, channel: string, text: string) => {
    const line: StreamLine = {
      id: nextId.current++,
      ts: new Date().toLocaleTimeString("en-GB", { hour12: false }),
      level,
      channel,
      text,
    };
    setLines((prev) => {
      const next = prev.length >= MAX_LINES ? prev.slice(prev.length - MAX_LINES + 1) : prev.slice();
      next.push(line);
      return next;
    });
  }, []);

  const onMessage = useCallback(
    (data: unknown) => {
      const d = describe(data);
      push(d.level, d.channel, d.text);
    },
    [push],
  );

  // buildWsUrl() is async and appends the auth token. getWsBaseUrl() does NOT,
  // and the backend rejects an unauthenticated socket with 403 — use the former.
  // Same useState/useEffect shape as the dashboard root page.
  const [url, setUrl] = useState("");
  useEffect(() => {
    let live = true;
    buildWsUrl()
      .then((u) => {
        if (live) setUrl(u);
      })
      .catch((e: unknown) =>
        push("error", "ws", `token unavailable: ${String(e)}`),
      );
    return () => {
      live = false;
    };
  }, [push]);

  const { isConnected, connectionError } = useWebSocket(url, {
    onMessage,
    onConnect: () => push("ok", "ws", "connected"),
    onDisconnect: () => push("warn", "ws", "disconnected"),
  });

  useEffect(() => {
    if (connectionError) push("error", "ws", connectionError);
  }, [connectionError, push]);

  // auto-scroll only while the operator is parked at the bottom
  useEffect(() => {
    const el = boxRef.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lines]);

  return (
    <section className="bbg-panel flex min-h-0 flex-col" aria-label="Live event stream">
      <header className="bbg-header">
        <span>STREAM</span>
        <span className={isConnected ? "text-[#00C805]" : "text-[#FF2F2F]"}>
          {isConnected ? "LIVE" : "DOWN"}
        </span>
        <span className="ml-auto text-[#CC8400]">{lines.length}</span>
      </header>

      <div
        ref={boxRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
        }}
        className="min-h-0 flex-1 overflow-auto p-2 font-mono text-[11px] leading-relaxed"
      >
        {lines.length === 0 ? (
          <p className="text-[#CC8400]">
            waiting for events{isConnected ? "" : " — socket not connected"}…
          </p>
        ) : (
          lines.map((l) => (
            <div key={l.id} className="flex gap-2 whitespace-pre-wrap break-all">
              <span className="shrink-0 text-[#CC8400]">{l.ts}</span>
              <span
                className={
                  l.level === "error"
                    ? "text-[#FF2F2F]"
                    : l.level === "warn"
                      ? "text-[#FFA500]"
                      : l.level === "ok"
                        ? "text-[#00C805]"
                        : "text-[#E8E8E8]"
                }
              >
                {l.channel}
              </span>
              <span className="text-[#E8E8E8]">{l.text}</span>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
