"use client";

import { ReactNode, useRef } from "react";
import { TerminalPanel } from "./TerminalPanel";
import { TerminalPanelCommandBar } from "./TerminalPanelCommandBar";

export interface TerminalAssistantEntry {
  role: "you" | "qna" | "err";
  text: string;
  intent?: string;
}

export interface TerminalAssistantPanelProps {
  log: TerminalAssistantEntry[];
  busy: boolean;
  error: string | null;
  onCommand: (command: string) => void;
  footer?: ReactNode;
  placeholder?: string;
}

export function TerminalAssistantPanel({
  log,
  busy,
  error,
  onCommand,
  footer,
  placeholder = "status",
}: TerminalAssistantPanelProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  return (
    <TerminalPanel
      title={
        <>
          AI AGENT — INTENT ROUTER{" "}
          <span className="text-white/30 font-normal">
            (regex, not a model — /api/assistant/chat)
          </span>
        </>
      }
    >
      <div className="p-2 space-y-1 text-[11px] max-h-48 overflow-y-auto">
        {log.length === 0 && (
          <div className="text-white/30">
            ask: status · positions · pnl · risk · kill switch — the router
            answers only what it has a handler for.
          </div>
        )}
        {log.map((m, i) => (
          <div key={i} className="border-b border-[#FFA500]/10 py-1">
            <span
              className={
                m.role === "you"
                  ? "text-white/50"
                  : m.role === "err"
                    ? "text-red-400"
                    : "text-[#FFA500]"
              }
            >
              {m.role === "you" ? "> " : m.role === "err" ? "! " : "QNA: "}
            </span>
            <span className="whitespace-pre-wrap">{m.text}</span>
            {m.intent && (
              <span className="ml-1 text-[9px] text-white/30">
                [intent={m.intent}]
              </span>
            )}
          </div>
        ))}
        {busy && <div className="text-white/40">…</div>}
        <div ref={bottomRef} />
      </div>
      <TerminalPanelCommandBar
        onCommand={onCommand}
        message={error}
        isError={Boolean(error)}
        placeholder={placeholder}
      />
      {footer && <div className="px-2 pb-2 text-[10px] text-white/25">{footer}</div>}
    </TerminalPanel>
  );
}
