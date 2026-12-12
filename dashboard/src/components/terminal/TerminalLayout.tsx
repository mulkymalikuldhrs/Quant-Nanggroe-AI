"use client";

import { ReactNode } from "react";

export interface TerminalLayoutProps {
  header: ReactNode;
  primary: ReactNode;
  secondary: ReactNode;
  tertiary: ReactNode;
  assistant: ReactNode;
  orderbook: ReactNode;
}

export function TerminalLayout({
  header,
  primary,
  secondary,
  tertiary,
  assistant,
  orderbook,
}: TerminalLayoutProps) {
  return (
    <div className="min-h-screen bg-black text-[#FFA500] font-mono text-xs p-2 space-y-1">
      {header}
      <div className="grid grid-cols-12 gap-1">
        <div className="col-span-3 space-y-1">{primary}</div>
        <div className="col-span-6 space-y-1">{secondary}</div>
        <div className="col-span-3 space-y-1">{tertiary}</div>
      </div>
      <div className="space-y-1">{assistant}</div>
      <div className="space-y-1">{orderbook}</div>
    </div>
  );
}
