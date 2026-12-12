"use client";

import { ReactNode } from "react";

export interface WorkspacePanelProps {
  layout?: "1x1" | "2x1" | "1x2" | "2x2";
  children: ReactNode;
}

const LAYOUT_CLASS: Record<string, string> = {
  "1x1": "grid-cols-1 grid-rows-1",
  "2x1": "grid-cols-2 grid-rows-1",
  "1x2": "grid-cols-1 grid-rows-2",
  "2x2": "grid-cols-2 grid-rows-2",
};

export function WorkspacePanel({ layout = "2x2", children }: WorkspacePanelProps) {
  return (
    <div
      className={[
        "grid",
        LAYOUT_CLASS[layout] ?? LAYOUT_CLASS["2x2"],
        "gap-1 h-full p-1 bg-black text-[#FFA500]",
      ].join(" ")}
    >
      {children}
    </div>
  );
}
