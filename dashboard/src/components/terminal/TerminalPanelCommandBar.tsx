"use client";

import { useCallback, useEffect, useRef, useState, KeyboardEvent } from "react";

export interface TerminalPanelCommandBarProps {
  onCommand: (command: string) => void;
  message?: string | null;
  isError?: boolean;
  placeholder?: string;
  autoFocus?: boolean;
}

export function TerminalPanelCommandBar({
  onCommand,
  message,
  isError = false,
  placeholder = "command",
  autoFocus = false,
}: TerminalPanelCommandBarProps) {
  const [value, setValue] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [activeIdx, setActiveIdx] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);

  const focusInput = useCallback(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!autoFocus) return;
    focusInput();
    const refocus = () => {
      const selection = window.getSelection();
      if (selection && selection.toString()) return;
      const target = document.activeElement as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable ||
          target.closest("label,option,[contenteditable]"))
      ) {
        return;
      }
      focusInput();
    };
    document.addEventListener("click", refocus);
    return () => document.removeEventListener("click", refocus);
  }, [autoFocus, focusInput]);

  useEffect(() => {
    if (!message) return;
    setSuggestions([]);
    setActiveIdx(-1);
  }, [message]);

  const submit = useCallback(
    (cmd: string) => {
      if (!cmd.trim()) return;
      setValue("");
      setSuggestions([]);
      setActiveIdx(-1);
      onCommand(cmd.trim());
    },
    [onCommand]
  );

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "ArrowDown" && suggestions.length > 0) {
        e.preventDefault();
        setActiveIdx((i) => (i + 1) % suggestions.length);
        return;
      }
      if (e.key === "ArrowUp" && suggestions.length > 0) {
        e.preventDefault();
        setActiveIdx((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
        return;
      }
      if (e.key === "Escape") {
        setSuggestions([]);
        setActiveIdx(-1);
        setValue("");
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        if (activeIdx >= 0 && suggestions[activeIdx]) {
          submit(suggestions[activeIdx]);
          return;
        }
        submit(value);
      }
    },
    [activeIdx, suggestions, submit, value]
  );

  return (
    <div className="relative border-b border-[#FFA500]/20">
      <div className="flex items-center gap-2 px-3 py-2">
        <span className="text-[#FFA500] select-none">›</span>
        <input
          ref={inputRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          spellCheck={false}
          autoComplete="off"
          className="flex-1 bg-black text-[11px] text-[#FFA500] outline-none focus:border-[#FFA500] border border-transparent"
        />
      </div>
      {message ? (
        <div
          className={[
            "px-3 pb-2 text-[10px]",
            isError ? "text-red-400" : "text-white/60",
          ].join(" ")}
        >
          {message}
        </div>
      ) : null}
    </div>
  );
}
