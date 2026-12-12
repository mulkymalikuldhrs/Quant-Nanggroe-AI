"use client";

import { ReactNode } from "react";

export interface WorkspacePanelSlotProps {
  title: string;
  meta?: string;
  children: ReactNode;
  className?: string;
}

export function WorkspacePanelSlot({
  title,
  meta,
  children,
  className,
}: WorkspacePanelSlotProps) {
  return (
    <div
      className={[
        "flex flex-col h-full min-w-0",
        "bg-black border border-[#FFA500]/20 rounded",
        className ?? "",
      ].join(" ")}
    >
      <div className="flex items-center justify-between px-3 py-2 border-b border-[#FFA500]/20 bg-black/60">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[#FFA500] text-xs font-semibold truncate">
            {title}
          </span>
          {meta && (
            <span className="text-white/40 text-[10px] truncate">{meta}</span>
          )}
        </div>
      </div>
      <div className="flex-1 overflow-auto">{children}</div>
    </div>
  );
}
