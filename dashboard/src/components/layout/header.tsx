"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { useAppStore } from "@/lib/store";
import { useRealtimeData } from "@/lib/websocket";
import { useTheme } from "@/components/providers/theme-provider";
import { navItems } from "./sidebar";
import LatencyBadge from "@/components/intel/LatencyBadge";
import { Bell, Sun, Moon, Menu, RefreshCw, Shield } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Two-row operator header.
 *
 * Row 1 is identity and controls; row 2 is the HUD — the facts that must be
 * readable from every route without opening a page: capital authority, halt
 * state, engine verdict, feed, latency, clock.
 *
 * Every cell is three-state where the backend is three-state. An unreadable
 * halt is `UNKNOWN`, never `NO HALT`; a missing capital verdict is `—`,
 * never `GO`. The previous header only rendered the halt badge when it was
 * true, so a failure to read the switch looked exactly like a clear one.
 */
export function Header() {
  const {
    killSwitch, notifications, refreshAll, toggleSidebar, systemHealth,
    fetchHealth, fetchKillSwitchStatus,
  } = useAppStore();
  const { isConnected, connectionError } = useRealtimeData();
  const { resolved, toggle } = useTheme();
  const pathname = usePathname();
  const [clock, setClock] = useState<string | null>(null);

  useEffect(() => {
    // The header is mounted once for the session, so it owns the low-frequency
    // authority reading. 30 s is the same cadence as the store refresh; the
    // kill switch is a safety fact, not a tick.
    void fetchHealth();
    void fetchKillSwitchStatus();
    const id = setInterval(() => {
      void fetchHealth();
      void fetchKillSwitchStatus();
    }, 30_000);
    return () => clearInterval(id);
  }, [fetchHealth, fetchKillSwitchStatus]);

  useEffect(() => {
    const tick = () => {
      // UTC on purpose: a trading console must not change meaning with the
      // operator's timezone. Local time belongs on the page, not the HUD.
      setClock(new Date().toISOString().slice(11, 19));
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);

  const unreadCount = notifications.length;
  const current = navItems.find((i) =>
    i.href === pathname || (i.href !== "/" && pathname.startsWith(i.href)),
  );

  const capital = systemHealth?.trading_permitted;
  const capitalLabel = capital === true ? "GO" : capital === false ? "NO-GO" : "UNRATED";
  const capitalReason = systemHealth?.trading_permission_reason;

  return (
    <header className="sticky top-0 z-30 bg-[#050505]/97 backdrop-blur-sm border-b border-white/[0.08]">
      <div className="flex items-center h-9 px-3 gap-2">
        <button
          onClick={toggleSidebar}
          className="lg:hidden flex items-center justify-center w-8 h-8 -ml-1 rounded-sm text-white/60 hover:text-white hover:bg-white/[0.05]"
          aria-label="Open navigation"
        >
          <Menu className="w-4 h-4" />
        </button>

        {/* Not an <h1>: each page owns its one heading, and a second one here
            made every route report "Dashboard" as its title to a screen
            reader and to the route sweep. */}
        <span className="font-mono text-[11px] font-medium text-white/80 truncate shrink-0 max-w-[40vw]">
          {current?.label ?? "Quant Nanggroe Algorithmic"}
        </span>
        <span className="hidden sm:inline font-mono text-[9px] text-white/25 uppercase tracking-[0.12em]">
          command console
        </span>

        <div className="flex-1" />

        <LatencyBadge />

        <div
          className="flex items-center gap-1.5 font-mono text-[10px]"
          title={connectionError ?? undefined}
        >
          <span
            className={cn(
              "w-1.5 h-1.5 rounded-full shrink-0",
              isConnected ? "bg-emerald-500" : "bg-amber-500",
            )}
            aria-hidden="true"
          />
          <span className={isConnected ? "text-emerald-400" : "text-amber-400"}>
            {isConnected ? "LIVE" : connectionError ? "RECONNECT" : "OFFLINE"}
          </span>
        </div>

        <span className="w-px h-4 bg-white/[0.08]" aria-hidden="true" />

        <div className="flex items-center gap-0.5">
          <Button variant="ghost" size="icon" onClick={() => refreshAll()} title="Refresh data" aria-label="Refresh data">
            <RefreshCw className="w-3.5 h-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={toggle}
            title={`Switch to ${resolved === "dark" ? "light" : "dark"} mode`}
            aria-label={`Switch to ${resolved === "dark" ? "light" : "dark"} mode`}
          >
            {resolved === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
          </Button>
          <Link
            href="/notifications"
            aria-label={unreadCount > 0 ? `Notifications, ${unreadCount} unread` : "Notifications"}
            title="Notifications"
            className={cn(
              "relative inline-flex items-center justify-center h-8 w-8 rounded-sm",
              "text-white/40 hover:text-white/70 hover:bg-white/[0.05] active:bg-white/[0.02]",
              "border border-transparent",
            )}
          >
            <Bell className="w-3.5 h-3.5" />
            {unreadCount > 0 && (
              <span className="absolute -top-0.5 -right-0.5 min-w-[14px] h-3.5 px-1 bg-red-500 rounded-full text-[8px] font-bold flex items-center justify-center text-white">
                {unreadCount > 9 ? "9+" : unreadCount}
              </span>
            )}
          </Link>
        </div>
      </div>

      <div className="hud-strip" aria-label="System status">
        <div className="hud-cell">
          <span className="hud-label">Capital</span>
          <span
            className={cn(
              "hud-value flex items-center gap-1",
              capital === true ? "tone-good" : capital === false ? "tone-accent" : "tone-muted",
            )}
            title={capitalReason ?? undefined}
          >
            <Shield className="w-2.5 h-2.5" aria-hidden="true" />
            {capitalLabel}
          </span>
        </div>
        <div className="hud-cell">
          <span className="hud-label">Halt</span>
          <span
            className={cn(
              "hud-value",
              killSwitch === null ? "tone-muted" : killSwitch ? "tone-bad" : "tone-good",
            )}
          >
            {killSwitch === null ? "UNKNOWN" : killSwitch ? "HALTED" : "NO HALT"}
          </span>
        </div>
        <div className="hud-cell">
          <span className="hud-label">Engine</span>
          <span className="hud-value">
            {systemHealth?.status ?? "—"}
            {systemHealth?.execution_backend ? (
              <span className="text-white/30 font-normal"> · {systemHealth.execution_backend}</span>
            ) : null}
          </span>
        </div>
        <div className="hud-cell">
          <span className="hud-label">Feed</span>
          <span className={cn("hud-value", isConnected ? "tone-good" : "tone-accent")}>
            {isConnected ? "WS LIVE" : connectionError ? "RECONNECT" : "OFFLINE"}
          </span>
        </div>
        <div className="hud-cell">
          <span className="hud-label">Startup</span>
          <span className="hud-value">
            {systemHealth?.startup_complete ?? "—"}
          </span>
        </div>
        <div className="hud-cell">
          <span className="hud-label">UTC</span>
          <span className="hud-value">{clock ?? "—"}</span>
        </div>
        <div className="hud-cell ml-auto lg:border-l">
          <span className="hud-label">Session</span>
          <span className="hud-value tone-muted">local operator</span>
        </div>
      </div>
    </header>
  );
}
