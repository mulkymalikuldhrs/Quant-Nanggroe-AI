"use client";

import React, { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";
import {
  LayoutDashboard, Bot, FlaskConical, Briefcase, ArrowLeftRight, Shield,
  BarChart3, Sigma, Radio, Settings, ChevronLeft, ChevronRight,
  MemoryStick as Memory, Cog, Building2, Activity, GitBranch,
  MessageSquare, Layers, SlidersHorizontal,
  SquareTerminal, Flame, Bell, History, Vote, Database, Box, Globe, Zap,
  TrendingUp, MonitorCog, CalendarClock, Waves, LineChart, Radar, Telescope,
  Cpu, Workflow, Boxes, Target, Compass, Split, Repeat, Anchor, Download,
  FileCode, ShieldAlert, ChartColumn, ListFilter, ScrollText, Braces, HeartPulse,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/lib/store";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  category: "main" | "oversight" | "trading" | "analysis" | "system";
  badge?: string;
}

// Exported so __tests__/nav-routes.test.ts can assert that every entry here
// resolves to a page that actually exists. A nav entry that renders but points
// at a missing route is the same failure class as a panel that renders but
// calls a missing endpoint: it looks finished and cannot be used.
//
// The `badge` field is intentionally unused. It previously carried literals
// ("NEW" on sixteen entries, "15", "9") that were hardcoded in this array —
// numbers and claims that age silently and contradict the dashboard they sit
// next to. A count that matters must come from the store; a "new" label that
// never clears is a stale alarm, which is worse than no alarm.
export const navItems: NavItem[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard, category: "main" },
  { href: "/assistant", label: "Assistant", icon: MessageSquare, category: "main" },

  { href: "/trading", label: "Trading", icon: ArrowLeftRight, category: "trading" },
  { href: "/trading/history", label: "Trade History", icon: History, category: "trading" },
  { href: "/portfolio", label: "Portfolio", icon: Briefcase, category: "trading" },
  { href: "/risk", label: "Risk", icon: Shield, category: "trading" },
  { href: "/orderflow", label: "Order Flow", icon: Radar, category: "trading" },
  { href: "/market", label: "Market", icon: BarChart3, category: "trading" },
  { href: "/signals", label: "Signals", icon: Zap, category: "trading" },
  { href: "/screener", label: "Screener", icon: ListFilter, category: "trading" },
  { href: "/candle-monitor", label: "Candle Monitor", icon: Flame, category: "trading" },
  { href: "/brokers", label: "Brokers", icon: Building2, category: "trading" },
  { href: "/accounts", label: "Accounts", icon: Anchor, category: "trading" },

  { href: "/pipeline", label: "Pipeline", icon: Workflow, category: "analysis" },
  { href: "/agents", label: "Agents", icon: Bot, category: "analysis" },
  { href: "/strategies", label: "Strategies", icon: Sigma, category: "analysis" },
  { href: "/backtest", label: "Backtest", icon: FlaskConical, category: "analysis" },
  { href: "/walkforward", label: "Walk-Forward", icon: Repeat, category: "analysis" },
  { href: "/factors", label: "Factors", icon: Target, category: "analysis" },
  { href: "/evolution", label: "Evolution", icon: TrendingUp, category: "analysis" },
  { href: "/macro", label: "Macro / FedWatch", icon: Globe, category: "analysis" },
  { href: "/committee", label: "Committee", icon: Vote, category: "analysis" },
  { href: "/evaluator", label: "Evaluator", icon: ChartColumn, category: "analysis" },
  { href: "/vector", label: "Vector", icon: Box, category: "analysis" },
  { href: "/memory", label: "Memory", icon: Memory, category: "analysis" },
  { href: "/data-pipeline", label: "Data Pipeline", icon: Database, category: "analysis" },
  { href: "/architecture", label: "Architecture", icon: GitBranch, category: "system" },
  { href: "/autonomous", label: "Autonomous", icon: Cpu, category: "analysis" },

  { href: "/terminal", label: "Terminal", icon: SquareTerminal, category: "trading" },
  { href: "/monitor", label: "Monitor", icon: MonitorCog, category: "oversight" },
  { href: "/qna-status", label: "QNA Status", icon: Activity, category: "oversight" },
  { href: "/runtime", label: "Runtime", icon: HeartPulse, category: "oversight" },
  { href: "/scheduler", label: "Scheduler", icon: CalendarClock, category: "oversight" },
  { href: "/events", label: "Events", icon: Waves, category: "oversight" },
  { href: "/logs", label: "Logs & Activity", icon: ScrollText, category: "oversight" },
  { href: "/projection", label: "Projection", icon: Compass, category: "oversight" },
  { href: "/security", label: "Security", icon: ShieldAlert, category: "system" },
  { href: "/notifications", label: "Notifications", icon: Bell, category: "oversight" },
  { href: "/channels", label: "Channels", icon: Radio, category: "system" },
  { href: "/tools", label: "Tools", icon: Cog, category: "system" },
  { href: "/api-explorer", label: "API Explorer", icon: Braces, category: "system" },
  { href: "/config", label: "Configuration", icon: Settings, category: "system" },
  { href: "/config/files", label: "Config Files", icon: FileCode, category: "system" },
  { href: "/control", label: "Control Panel", icon: SlidersHorizontal, category: "system" },
  { href: "/export", label: "Export", icon: Download, category: "system" },
];

// Four workspaces, one rail. The grouping is the operator's mental map:
// oversight first (what is the system doing), then execution, research,
// and the system itself. `main` stays unlabelled so Dashboard/Assistant read
// as the root of the console rather than another workspace.
const categories = [
  { id: "main" as const, label: "" },
  { id: "oversight" as const, label: "OVERSIGHT" },
  { id: "trading" as const, label: "EXECUTION" },
  { id: "analysis" as const, label: "RESEARCH" },
  { id: "system" as const, label: "SYSTEM" },
];

/**
 * Dense left rail, not a floating pill.
 *
 * The previous shell hid all 42 destinations behind a hamburger that opened a
 * four-column tile grid. That is a landing-page navigation pattern: it makes
 * the product's entire architecture invisible until you guess the menu is
 * there. An operator console needs the opposite — the full map, permanently
 * legible, with density instead of discovery as the way to cope with 43
 * screens.
 *
 * Layout borrows from components/terminal/*, which was already the most
 * coherent thing in the dashboard: black, amber, monospace, hairline rows,
 * no elevation. The rail is the same idea applied to navigation.
 */
export function Sidebar() {
  const pathname = usePathname();
  const { sidebarOpen, toggleSidebar, killSwitch } = useAppStore();
  const railRef = useRef<HTMLElement>(null);
  const [searchQuery, setSearchQuery] = useState("");

  // Escape closes the mobile drawer. Desktop rail ignores sidebarOpen entirely.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape" && sidebarOpen && window.innerWidth < 1024) toggleSidebar();
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [sidebarOpen, toggleSidebar]);

  // Navigating away should always dismiss the mobile drawer, or the destination
  // renders behind it and the operator cannot tell the page changed.
  const prevPath = useRef(pathname);
  useEffect(() => {
    if (pathname !== prevPath.current) {
      if (window.innerWidth < 1024 && sidebarOpen) toggleSidebar();
      prevPath.current = pathname;
    }
  }, [pathname, sidebarOpen, toggleSidebar]);

  const isActive = (href: string) => pathname === href || (href !== "/" && pathname.startsWith(href));

  return (
    <>
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 lg:hidden"
          onClick={toggleSidebar}
          aria-hidden="true"
        />
      )}

      <nav
        ref={railRef}
        aria-label="Main"
        className={cn(
          "nav-rail",
          // Below lg the rail is a drawer that slides over content; at lg and up
          // it is permanent and the content column is offset by its width.
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        {/* ── Brand ─────────────────────────────────────────────── */}
        <div className="nav-rail-brand">
          <Link href="/" className="flex items-center gap-2 min-w-0" aria-label="Quant Nanggroe Algorithmic home">
            <span className="nav-rail-mark" aria-hidden="true">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/icon-192.png" alt="" className="w-full h-full object-cover" />
            </span>
            <span className="min-w-0">
              <span className="block font-mono text-[11px] font-bold tracking-tight text-[#FFA500] truncate">
                QNA
              </span>
              <span className="block font-mono text-[8px] text-white/30 truncate uppercase tracking-[0.14em]">
                command console
              </span>
            </span>
          </Link>
          <button
            onClick={toggleSidebar}
            className="nav-rail-toggle"
            aria-label="Collapse navigation"
          >
            <ChevronLeft className="w-4 h-4 hidden lg:block" />
            <span className="lg:hidden font-mono text-[10px] px-1">ESC</span>
            <ChevronRight className="w-4 h-4 hidden" />
          </button>
        </div>

        {/* ── Search ────────────────────────────────────────────── */}
        <div className="px-2 py-1.5 border-b border-white/[0.06]">
          <div className="relative">
            <Search className="absolute left-2 top-1/2 -translate-y-1/2 w-3 h-3 text-white/25" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search..."
              className="w-full bg-white/[0.02] border border-white/[0.08] rounded-sm pl-6 pr-2 py-1 text-[10px] font-mono text-white/70 placeholder:text-white/25 focus:outline-none focus:border-[#FFA500]/40"
            />
          </div>
        </div>

        {/* ── Sections ──────────────────────────────────────────── */}
        <div className="nav-rail-scroll">
          {categories.map((cat) => {
            const items = navItems.filter((i) => i.category === cat.id && 
              (searchQuery === "" || i.label.toLowerCase().includes(searchQuery.toLowerCase()))
            );
            if (items.length === 0) return null;
            return (
              <div key={cat.id} className="nav-rail-group">
                {cat.label && !searchQuery && <h2 className="nav-rail-group-label">{cat.label}</h2>}
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = isActive(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn("nav-rail-item", active && "active")}
                    >
                      <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      <span className="truncate">{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            );
          })}
        </div>

        {/* ── Halt state ───────────────────────────────────────────
            Red here is not decoration: it is the only state in the app
            that means "trading is stopped". Pinned to the bottom so it
            cannot scroll out of view. */}
        <div className="nav-rail-foot">
          {killSwitch === null ? (
            <div className="flex items-center gap-2 px-2 py-1.5 font-mono text-[10px] text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-sm">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0" aria-hidden="true" />
              <span className="font-bold">HALT UNKNOWN</span>
            </div>
          ) : killSwitch ? (
            <div className="flex items-center gap-2 px-2 py-1.5 font-mono text-[10px] text-red-400 bg-red-500/10 border border-red-500/20 rounded-sm">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500 shrink-0" aria-hidden="true" />
              <span className="font-bold">KILL SWITCH ACTIVE</span>
            </div>
          ) : (
            <div className="flex items-center gap-2 px-2 py-1.5 font-mono text-[10px] text-white/25">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" aria-hidden="true" />
              <span>NO HALT</span>
            </div>
          )}
        </div>
      </nav>
    </>
  );
}