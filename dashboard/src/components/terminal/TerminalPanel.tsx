"use client";

import type { ReactNode } from "react";

export interface TerminalPanelProps {
  title: ReactNode;
  badge?: string;
  meta?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  onFocus?: () => void;
  focused?: boolean;
}

export function TerminalPanel({
  title,
  badge,
  meta,
  action,
  children,
  className,
  onFocus,
  focused,
}: TerminalPanelProps) {
  return (
    <div
      className={[
        "flex flex-col h-full",
        "bg-black border border-[#FFA500]/20 rounded",
        focused ? "ring-1 ring-[#FFA500]/60" : "",
        "transition-shadow duration-150",
        className ?? "",
      ].join(" ")}
      onClick={onFocus}
    >
      <div className="flex items-center justify-between px-3 py-2 border-b border-[#FFA500]/20 bg-black/60">
        <div className="flex items-center gap-2 min-w-0">
          {badge && (
            <span className="text-[10px] font-bold w-5 h-5 flex items-center justify-center rounded bg-[#FFA500]/10 text-[#FFA500]">
              {badge}
            </span>
          )}
          <span className="text-[#FFA500] text-xs font-semibold truncate">
            {title}
          </span>
          {meta && (
            <span className="text-white/40 text-[10px] truncate">{meta}</span>
          )}
        </div>
        <div className="flex items-center gap-1">{action}</div>
      </div>
      <div className="flex-1 overflow-auto">{children}</div>
    </div>
  );
}
