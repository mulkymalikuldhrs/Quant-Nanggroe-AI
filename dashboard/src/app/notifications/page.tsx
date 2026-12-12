"use client";
export const dynamic = "force-dynamic";

import { useState, useEffect } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { ProvenanceBadge } from "@/components/shared/provenance-badge";
import { cn } from "@/lib/utils";
import { Bell, RefreshCw, TrendingUp, AlertTriangle, Zap, Clock, Filter } from "lucide-react";

interface Notification {
  id: string;
  type: "trade" | "signal" | "alert" | "system";
  symbol?: string;
  timeframe?: string;
  message: string;
  signal?: string;
  confidence?: number;
  traded?: boolean;
  timestamp: string;
}

interface NotificationStats {
  total: number;
  trades: number;
  signals: number;
  alerts: number;
  system: number;
  last_hour: number;
  last_24h: number;
}

// The route reads a local state file, not the live backend. The counts above are
// measured from that file; these fields say how old the reading is, so a
// stopped daemon cannot render a page that looks current and is not.
interface Provenance {
  source: "live" | "file" | "proxy";
  file?: string;
  written_at?: string;
  age_seconds?: number;
  stale: boolean;
  note: string;
}

const TYPE_COLORS: Record<string, string> = {
  trade: "bg-emerald-500/20 text-emerald-400 border-emerald-500/30",
  signal: "bg-blue-500/20 text-blue-400 border-blue-500/30",
  alert: "bg-amber-500/20 text-amber-400 border-amber-500/30",
  system: "bg-slate-500/20 text-slate-400 border-slate-500/30",
};

const TYPE_ICONS: Record<string, string> = {
  trade: "💰",
  signal: "📡",
  alert: "⚠️",
  system: "🔧",
};

function NotificationsContent() {
  const [data, setData] = useState<{ notifications: Notification[]; stats: NotificationStats; provenance?: Provenance } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<string>("all");

  const load = async () => {
    try {
      const res = await fetch("/api/notifications", { cache: "no-store" });
      if (!res.ok) {
        // The proxy returns 503 with {error, detail} when the state file cannot
        // be read (route.ts:37-57). Showing that verbatim beats a bare code.
        const body = await res.json().catch(() => null);
        throw new Error(
          body?.detail
            ? `${body.error ?? "unavailable"} — ${body.detail}`
            : `HTTP ${res.status} from /api/notifications`,
        );
      }
      const json = await res.json();
      setData(json);
      setError(null);
    } catch (e) {
      // F26: drop the last good payload. Keeping stale data next to an error
      // banner reads as "these counts are current", and the cards below would
      // re-assert whatever `?? 0` produces for a response that never arrived.
      setData(null);
      setError(e instanceof Error ? e.message : "Failed to read /api/notifications");
    } finally {
      setLoading(false);
    }
  };

  // WS + polling fallback: keep polling but back off to 15s; WS pushes via useRealtimeData will also trigger reload when connected.
  useEffect(() => {
    load();
    const iv = setInterval(load, 15000);
    return () => clearInterval(iv);
  }, []);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-8 w-8 rounded-lg bg-blue-500/20 flex items-center justify-center">
            <Bell className="h-4 w-4 text-blue-400" />
          </div>
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Notifications</h2>
            <p className="text-sm text-muted-foreground">Trade signals and system alerts</p>
          </div>
        </div>
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-32 rounded-xl bg-muted/30 animate-pulse" />
        ))}
      </div>
    );
  }

  // F26: with `data` nulled on failure, an unmeasured count must not print 0.
  // `?? 0` is what turned "the proxy is down" into "Total 0 / Trades 0".
  const unread = data != null;
  const notifications = data?.notifications ?? [];
  const stats = data?.stats;
  const filtered = filterType === "all" ? notifications : notifications.filter((n) => n.type === filterType);
  // Rendered only under `{unread && ...}`, where `data` is non-null; a missing
  // field is still an em dash rather than a fabricated 0.
  const count = (v: number | undefined) => (v == null ? "—" : v);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-lg bg-blue-500/20 flex items-center justify-center">
            <Bell className="h-4 w-4 text-blue-400" />
          </div>
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Notifications</h2>
            <p className="text-sm text-muted-foreground">Trade signals, alerts, and system notifications</p>
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={load}>
          <RefreshCw className="h-4 w-4" />
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 flex items-start gap-2">
          <AlertTriangle className="h-4 w-4 text-red-400 mt-0.5 shrink-0" />
          <div>
            <p className="text-sm text-red-400">Could not read notifications — nothing below is measured.</p>
            <p className="text-xs text-red-400/70 mt-1 font-mono break-words">{error}</p>
          </div>
        </div>
      )}

      {/* Freshness — the counts below are measured, but from a file on disk.
          Without this line a daemon that stopped hours ago still renders a
          page that looks live. The counts stay; their age is stated. */}
      {unread && data?.provenance && (
        <ProvenanceBadge provenance={data.provenance} />
      )}

      {/* Stats — suppressed entirely while the read failed. Five cards reading
          0 beside a red banner is an outage dressed as an empty inbox. */}
      {!unread && (
        <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-4 py-6 text-center text-sm text-muted-foreground">
          Notification counts are not available while the state file cannot be read.
        </div>
      )}
      {unread && (
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">

        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Bell className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Total</span>
            </div>
            <div className="text-2xl font-bold">{count(stats?.total)}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-sm">💰</span>
              <span className="text-xs text-muted-foreground">Trades</span>
            </div>
            <div className="text-2xl font-bold text-emerald-400">{count(stats?.trades)}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Zap className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Signals</span>
            </div>
            <div className="text-2xl font-bold text-blue-400">{count(stats?.signals)}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <AlertTriangle className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Alerts</span>
            </div>
            <div className="text-2xl font-bold text-amber-400">{count(stats?.alerts)}</div>
          </CardContent>
        </Card>
        <Card className="border-border/50 bg-card/50">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Clock className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs text-muted-foreground">Last Hour</span>
            </div>
            <div className="text-2xl font-bold">{count(stats?.last_hour)}</div>
          </CardContent>
        </Card>
      </div>
      )}

      {/* Filter — inert over an empty list, so hidden while the read failed. */}
      {unread && (
      <div className="flex items-center gap-2">
        <Filter className="h-4 w-4 text-muted-foreground" />
        {["all", "trade", "signal", "alert", "system"].map((type) => (
          <Button
            key={type}
            variant={filterType === type ? "default" : "outline"}
            size="sm"
            onClick={() => setFilterType(type)}
            className="text-xs"
          >
            {type.charAt(0).toUpperCase() + type.slice(1)}
          </Button>
        ))}
      </div>
      )}

      {/* Notifications List */}
      <Card className="border-border/50 bg-card/50">
        <CardContent>
          {!unread ? (
            /* F26: this branch used to read "No notifications yet" on a failed
               read, telling the operator to start a daemon that is already the
               reason the file is unreadable. */
            <div className="text-center py-12 text-muted-foreground">
              <AlertTriangle className="h-8 w-8 mx-auto mb-3 text-red-400/40" />
              <p className="text-sm">Notifications could not be read</p>
              <p className="text-xs mt-1">This is an unreadable state file, not an empty inbox — no counts were measured.</p>
            </div>
          ) : filtered.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground">
              <Bell className="h-8 w-8 mx-auto mb-3 opacity-30" />
              <p className="text-sm">No notifications yet</p>
              <p className="text-xs mt-1">Start the daemon to begin receiving notifications</p>
            </div>
          ) : (
            <div className="space-y-2 max-h-[600px] overflow-y-auto">
              {filtered.slice().reverse().map((n) => (
                <div
                  key={n.id}
                  className="flex items-start gap-3 rounded-lg border border-border/30 p-3 hover:bg-muted/30 transition-colors"
                >
                  <span className="text-lg mt-0.5">{TYPE_ICONS[n.type]}</span>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <Badge variant="info" className={cn("text-xs", TYPE_COLORS[n.type])}>
                        {n.type.toUpperCase()}
                      </Badge>
                      {n.symbol && (
                        <span className="font-mono text-sm font-medium">{n.symbol}</span>
                      )}
                      {n.timeframe && (
                        <Badge variant="info" className="text-xs">{n.timeframe}</Badge>
                      )}
                      {n.signal && (
                        <Badge className={cn("text-xs", n.signal === "buy" ? "bg-emerald-600" : n.signal === "sell" ? "bg-red-600" : "bg-slate-600")}>
                          {n.signal.toUpperCase()}
                        </Badge>
                      )}
                      {n.confidence !== undefined && (
                        <span className="text-xs text-muted-foreground">
                          {(n.confidence * 100).toFixed(0)}%
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-muted-foreground whitespace-pre-wrap">{n.message}</p>
                  </div>
                  <span className="text-xs text-muted-foreground whitespace-nowrap">
                    {new Date(n.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function NotificationsPage() {
  return (
    <ErrorBoundary>
      <NotificationsContent />
    </ErrorBoundary>
  );
}
