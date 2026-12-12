"use client";

import { useTheme } from "@/components/providers/theme-provider";
import { cn } from "@/lib/utils";
import { Sidebar } from "./sidebar";
import { Header } from "./header";
import { RouteHeader } from "./route-header";
import { CommandBar } from "./command-bar";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { AssistantWidget } from "@/components/assistant/assistant-widget";

export function AppLayout({ children }: { children: React.ReactNode }) {
  // The outer wrapper is deliberately NOT overflow-hidden. It used to clip any
  // child wider than the viewport: a row with a fixed min-width (candle-monitor
  // event rows, macro metric grid) was cut off with no way to reach the content
  // rather than scrolling to it. Page-level horizontal overflow stays suppressed
  // (globals.css sets body { overflow-x: hidden }); the content column below is
  // the scroll container, so an over-wide child scrolls instead of vanishing.
  const { resolved } = useTheme();
  return (
    <div className={cn("min-h-screen bbg overflow-x-clip", resolved === "dark" ? "bg-black text-white" : "bg-white text-zinc-900")}>
      {/* Nav rail — fixed, permanent at lg+, drawer below */}
      <Sidebar />

      {/* Header — offset by the rail so it sits in the content column only */}
      <div className="lg:pl-[208px]">
        <Header />
      </div>

      {/* Main Content */}
      <main
        id="main-content"
        tabIndex={-1}
        className="relative z-10 lg:pl-[208px] min-w-0 focus:outline-none"
      >
        {/* pt-[68px] used to clear the old floating nav pill. The header is
            now sticky in normal flow, so the offset is gone; the small top
            padding is page rhythm, not clearance. `pb-10` clears the fixed
            26px command bar so the last row of a page is never covered. */}
        <div className="p-3 lg:p-4 pb-10 lg:pb-10 max-w-[1600px] mx-auto min-w-0 overflow-x-auto">
          <RouteHeader />
          <ErrorBoundary>
            {children}
          </ErrorBoundary>
        </div>
      </main>

      <CommandBar />

      {/* QNA Assistant — draggable/resizable floating copilot */}
      <AssistantWidget />
    </div>
  );
}
