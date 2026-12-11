"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ChartCard } from "@/components/shared/chart-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { channelsApi } from "@/lib/api-client";
import type { Channel, TelegramBridgeStatus } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import {
  MessageSquare,
  Send,
  Settings,
  Wifi,
  WifiOff,
  RefreshCw,
  AlertCircle,
  Terminal,
  ShieldCheck,
} from "lucide-react";

const CHANNEL_ICONS: Record<string, string> = {
  discord: "🎮", slack: "💼", telegram: "✈️", whatsapp: "📱", email: "📧",
};

function statusTone(ok: boolean, unknown = false): string {
  if (unknown) return "text-white/40";
  return ok ? "text-emerald-400" : "text-amber-400";
}

function ChannelsContent() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedChannelId, setSelectedChannelId] = useState("");
  const [message, setMessage] = useState("");
  const [sendState, setSendState] = useState<string | null>(null);
  const [armedSend, setArmedSend] = useState(false);
  const [armedRestart, setArmedRestart] = useState(false);
  const [bridge, setBridge] = useState<TelegramBridgeStatus | null>(null);
  const [bridgeError, setBridgeError] = useState<string | null>(null);

  const loadBridge = useCallback(async () => {
    try {
      setBridge(await channelsApi.telegramBridge());
      setBridgeError(null);
    } catch (e) {
      setBridgeError(e instanceof Error ? e.message : "Bridge status unavailable");
    }
  }, []);

  const loadChannels = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await channelsApi.list();
      setChannels(data);
      if (data.length > 0) setSelectedChannelId((prev) => prev || data[0].id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Channels unavailable");
      setChannels([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadChannels(); }, [loadChannels]);

  // The bridge status is cheap and changes on inbound messages; poll it while
  // the page is open so the delivery log is realtime without a websocket.
  useEffect(() => {
    loadBridge();
    const timer = setInterval(loadBridge, 5000);
    return () => clearInterval(timer);
  }, [loadBridge]);

  const channel = channels.find((c) => c.id === selectedChannelId) || channels[0];
  const activeCount = channels.filter((c) => c.status === "connected").length;

  if (loading) return (
    <div className="space-y-4 animate-slide-up">
      <div className="h-8 w-48 rounded-lg bg-white/5 animate-pulse" />
      <div className="h-24 rounded-xl bg-white/5 animate-pulse" />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 h-64 rounded-xl bg-white/5 animate-pulse" />
        <div className="h-64 rounded-xl bg-white/5 animate-pulse" />
      </div>
    </div>
  );

  const sendMessage = async () => {
    if (!channel || !message.trim()) return;
    // An outbound send is a real external delivery. First click arms it.
    if (!armedSend) { setArmedSend(true); return; }
    setArmedSend(false);
    setSendState("Sending...");
    try {
      await channelsApi.sendMessage(channel.id, message.trim());
      setSendState("✓ Sent");
      setMessage("");
    } catch (e) {
      setSendState(`✗ ${e instanceof Error ? e.message : "send failed"}`);
    }
    setTimeout(() => setSendState(null), 4000);
  };

  const restartBridge = async () => {
    if (!armedRestart) { setArmedRestart(true); return; }
    setArmedRestart(false);
    try {
      setBridge(await channelsApi.restartTelegramBridge());
      setBridgeError(null);
    } catch (e) {
      setBridgeError(e instanceof Error ? e.message : "Bridge restart failed");
    }
  };

  const lastTs = bridge?.last_update_ts
    ? new Date(bridge.last_update_ts * 1000).toLocaleTimeString()
    : "never";

  return (
    <div className="space-y-4 animate-slide-up">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <MessageSquare className="w-5 h-5 text-cyan-400" />
          Notification Channels
        </h2>
        <p className="text-sm text-white/40 mt-0.5">
          {activeCount} of {channels.length} channels configured · inbound commands are read-only
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={loadChannels}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {channels.map((ch) => (
          <button key={ch.id} onClick={() => setSelectedChannelId(ch.id)}
            className={cn(
              "flex items-center gap-2 px-4 py-2 rounded-lg border transition-[color,background-color,border-color,opacity] text-sm",
              selectedChannelId === ch.id
                ? "bg-cyan-500/10 border-cyan-500/30 text-cyan-400"
                : "bg-white/[0.02] border-white/5 text-white/40 hover:bg-white/[0.04]",
            )}
          >
            <span>{CHANNEL_ICONS[ch.id] || "📡"}</span>
            <span>{ch.name}</span>
            <div className={cn("w-2 h-2 rounded-full", ch.status === "connected" ? "bg-emerald-500" : ch.status === "error" ? "bg-red-500" : "bg-gray-500")} />
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <ChartCard title={`${channel?.name || "Channel"} Messages`} subtitle="Outbound notification" className="lg:col-span-2">
          <div className="flex flex-col justify-center items-center min-h-[260px] text-center gap-2">
            <Send className="w-8 h-8 text-white/15" />
            <p className="text-sm text-white/40">
              {channels.length === 0
                ? "No channel credentials yet. Add Telegram under Config → Credentials."
                : "Outbound delivery uses the same bot credential the inbound bridge reads."}
            </p>
            <p className="text-[11px] text-white/25 font-mono">
              Inbound command history is below; outbound sends are audited server-side.
            </p>
          </div>
          <div className="mt-4 flex gap-2">
            <Input placeholder="Type a message..." className="flex-1" value={message}
              onChange={(e) => { setMessage(e.target.value); setArmedSend(false); }}
              onKeyDown={(e) => { if (e.key === "Enter") sendMessage(); }} />
            <Button variant="glow" size="sm" onClick={sendMessage} disabled={!message.trim()}>
              <Send className="w-3.5 h-3.5 mr-1" /> {armedSend ? "Confirm send" : "Send"}
            </Button>
          </div>
          {sendState && <p className="mt-2 text-[11px] font-mono text-white/50">{sendState}</p>}
        </ChartCard>

        <ChartCard title="Configuration" subtitle={`${channel?.name || ""} settings`}>
          <div className="space-y-3">
            <div className="flex items-center justify-between p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <span className="text-sm text-white/60">Status</span>
              <div className="flex items-center gap-2">
                {channel?.status === "connected" ? (
                  <><Wifi className="w-3.5 h-3.5 text-emerald-400" /><span className="text-xs text-emerald-400">Connected</span></>
                ) : (
                  <><WifiOff className="w-3.5 h-3.5 text-white/30" /><span className="text-xs text-white/30">Disconnected</span></>
                )}
              </div>
            </div>
            {channel?.config && Object.entries(channel.config).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between gap-3">
                <span className="text-xs text-white/40 capitalize">{key.replace(/_/g, " ")}</span>
                <span className="text-xs font-mono text-white/70 text-right break-all">
                  {Array.isArray(value) ? value.join(", ") : String(value)}
                </span>
              </div>
            ))}
            <p className="text-[11px] text-white/30 leading-relaxed">
              Channel configuration is not editable here: the old Save button called an endpoint
              that stored nothing. Credentials live in the credential store.
            </p>
            <Link href="/config" className="block">
              <Button variant="glow" className="w-full" size="sm">
                <Settings className="w-3.5 h-3.5 mr-1" /> Open Config → Credentials
              </Button>
            </Link>
          </div>
        </ChartCard>
      </div>

      <ChartCard
        title="Telegram Command Bridge"
        subtitle="Inbound commands answered through the authenticated backend API"
      >
        <div className="flex flex-wrap items-center gap-2 mb-4">
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={loadBridge}>
            <RefreshCw className="w-3 h-3 mr-1" /> Refresh
          </Button>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={restartBridge}>
            <Wifi className="w-3 h-3 mr-1" /> {armedRestart ? "Confirm restart" : "Restart bridge"}
          </Button>
          <span className="text-[11px] font-mono text-white/30">
            last inbound: {lastTs} · handled {bridge?.handled ?? 0} · rejected {bridge?.rejected ?? 0}
          </span>
        </div>

        {bridgeError && (
          <p className="mb-3 text-xs text-amber-400">Bridge status unavailable: {bridgeError}</p>
        )}

        {bridge && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
            <StatusCell label="Configured" ok={bridge.configured} unknown={false} />
            <StatusCell label="Polling" ok={bridge.running} unknown={false} />
            <StatusCell label="Token verified" ok={bridge.verified} unknown={!bridge.configured} />
            <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <p className="text-[10px] uppercase tracking-wide text-white/30">Bots / chats</p>
              <p className="text-sm font-mono text-white/70 mt-1">
                {bridge.bots.length} / {bridge.chats}
              </p>
            </div>
          </div>
        )}

        {bridge && bridge.problems.length > 0 && (
          <div className="mb-4 p-3 rounded-lg bg-amber-500/5 border border-amber-500/20">
            <p className="text-xs text-amber-400 flex items-center gap-1 mb-1">
              <AlertCircle className="w-3.5 h-3.5" /> Bridge not active
            </p>
            <ul className="text-[11px] text-white/50 list-disc pl-4 space-y-0.5">
              {bridge.problems.map((p) => <li key={p}>{p}</li>)}
            </ul>
          </div>
        )}
        {bridge?.last_error && (
          <p className="mb-4 text-[11px] font-mono text-red-400/80">last error: {bridge.last_error}</p>
        )}

        <div className="rounded-lg border border-white/[0.05] overflow-hidden">
          <div className="grid grid-cols-[80px_90px_1fr_70px] gap-2 px-3 py-2 bg-white/[0.03] text-[10px] uppercase tracking-wide text-white/30">
            <span>Time</span><span>Bot</span><span>Detail</span><span>Result</span>
          </div>
          {!bridge || bridge.log.length === 0 ? (
            <p className="px-3 py-8 text-center text-xs text-white/30">
              No inbound activity yet. Send <span className="font-mono text-white/50">/help</span> from
              an allowlisted chat to exercise the bridge.
            </p>
          ) : (
            <div className="max-h-72 overflow-y-auto divide-y divide-white/[0.04]">
              {[...bridge.log].reverse().map((ev, i) => (
                <div key={`${ev.ts}-${i}`} className="grid grid-cols-[80px_90px_1fr_70px] gap-2 px-3 py-2 text-[11px] font-mono">
                  <span className="text-white/35">{new Date(ev.ts * 1000).toLocaleTimeString()}</span>
                  <span className="text-white/60 flex items-center gap-1">
                    <Terminal className="w-3 h-3 text-cyan-400/60" />{ev.bot || "—"}
                  </span>
                  <span className="text-white/60 truncate">
                    {ev.kind === "command" ? `/${ev.command}` : ev.reason || ev.kind}
                    {ev.chat ? <span className="text-white/25"> · {ev.chat}</span> : null}
                  </span>
                  <span className={statusTone(ev.kind === "command" && ev.ok !== false, ev.kind === "error")}>
                    {ev.kind === "command" ? (ev.ok === false ? "failed" : "ok") : ev.kind}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="mt-4 flex items-start gap-2 text-[11px] text-white/35">
          <ShieldCheck className="w-4 h-4 text-emerald-400/50 shrink-0" />
          <p>
            Read-only by construction: the bridge refuses close/buy/sell/order verbs and never
            reaches a broker. It answers only allowlisted chat ids; an empty allowlist authorizes nobody.
            Set credentials in <Link href="/config" className="text-cyan-400 hover:underline">Config → Credentials</Link>
            {" "}(<span className="font-mono">channels.telegram.bot_token</span>, <span className="font-mono">chat_id</span>).
          </p>
        </div>
      </ChartCard>
    </div>
  );
}

function StatusCell({ label, ok, unknown }: { label: string; ok: boolean; unknown: boolean }) {
  return (
    <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
      <p className="text-[10px] uppercase tracking-wide text-white/30">{label}</p>
      <p className={cn("text-sm font-medium mt-1", statusTone(ok, unknown))}>
        {unknown ? "unknown" : ok ? "yes" : "no"}
      </p>
    </div>
  );
}

export default function ChannelsPage() {
  return (
    <ErrorBoundary>
      <ChannelsContent />
    </ErrorBoundary>
  );
}
