"use client";

import Link from "next/link";
import { useAppStore } from "@/lib/store";
import { useRealtimeData } from "@/lib/websocket";
import { cn } from "@/lib/utils";

/**
 * Bottom command bar.
 *
 * The RTS convention is a permanent strip that carries measured state and
 * reachable destinations, not decorative trivia. There are no invented
 * keyboard shortcuts here: a hint for a handler that does not exist is a
 * dead control. The cells are either live facts or links that resolve.
 */
export function CommandBar() {
  const { killSwitch, systemHealth } = useAppStore();
  const { isConnected } = useRealtimeData();

  const capital = systemHealth?.trading_permitted;
  return (
    <div className="cmd-bar" role="contentinfo" aria-label="Console status bar">
      <span className="cmd-bar-cell">
        <span className={cn("w-1.5 h-1.5 rounded-full", isConnected ? "bg-emerald-500" : "bg-amber-500")} aria-hidden="true" />
        {isConnected ? "FEED LIVE" : "FEED DOWN"}
      </span>
      <span className="cmd-bar-cell">
        CAPITAL{" "}
        <strong className={capital === true ? "text-emerald-400" : capital === false ? "text-[#FFA500]" : "text-white/40"}>
          {capital === true ? "GO" : capital === false ? "NO-GO" : "UNRATED"}
        </strong>
      </span>
      <span className="cmd-bar-cell">
        HALT{" "}
        <strong className={killSwitch === null ? "text-white/40" : killSwitch ? "text-red-400" : "text-emerald-400"}>
          {killSwitch === null ? "UNKNOWN" : killSwitch ? "ACTIVE" : "CLEAR"}
        </strong>
      </span>
      <Link href="/qna-status" className="cmd-bar-cell hover:text-white/80">QNA STATUS</Link>
      <Link href="/monitor" className="cmd-bar-cell hover:text-white/80">MONITOR</Link>
      <Link href="/events" className="cmd-bar-cell hover:text-white/80">EVENTS</Link>
      <Link href="/config" className="cmd-bar-cell hover:text-white/80">SETTINGS</Link>
      <span className="cmd-bar-cell ml-auto hidden md:inline-flex text-white/25">
        QNA v8 · local operator
      </span>
    </div>
  );
}
