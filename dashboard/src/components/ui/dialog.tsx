"use client";

import { cn } from "@/lib/utils";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useEffect, useRef } from "react";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  className?: string;
}

// Radix supplies the parts that were hand-missing and easy to get wrong:
// role="dialog", the focus trap, initial focus, Escape-to-close,
// outside-click-to-close, the scroll lock, and aria-hidden on the page behind.
// The previous hand-rolled Escape listener and overlay-click handler are
// therefore removed rather than duplicated — both behaviours still work, via
// Radix. What Radix does NOT do in this app is restore focus on close, because
// every caller keeps <Dialog> mounted and only flips `open`, so the focus
// scope never unmounts and its restore path never runs. A keyboard user would
// be dumped on <body> — back at the top of the document — every time. That is
// captured and restored here.
export function Dialog({ open, onClose, title, children, className }: DialogProps) {
  const restoreRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (open) {
      // remember the opener only while the dialog is going up, and only if
      // focus is genuinely outside it (never latch the dialog's own content)
      const active = document.activeElement as HTMLElement | null;
      if (active && active !== document.body) restoreRef.current = active;
      return;
    }
    const target = restoreRef.current;
    if (!target) return;
    restoreRef.current = null;
    // wait for Radix's own cleanup so this is the final focus move
    const id = setTimeout(() => {
      if (target.isConnected) target.focus();
    }, 0);
    return () => clearTimeout(id);
  }, [open]);

  return (
    <DialogPrimitive.Root open={open} onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm animate-fade-in" />
        <DialogPrimitive.Content
          // Radix marks the rest of the page aria-hidden while open, but it does
          // NOT emit aria-modal. Without it a screen reader is not told that the
          // surrounding content is unavailable while the dialog owns the screen.
          aria-modal="true"
          className={cn(
            "fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2",
            "animate-scale-in glass-strong rounded-md p-6 focus:outline-none",
            "max-h-[calc(100vh-2rem)] overflow-y-auto",
            className,
          )}
        >
          <div className="flex items-center justify-between mb-4">
            <DialogPrimitive.Title className="text-sm font-semibold text-white">
              {title}
            </DialogPrimitive.Title>
            <DialogPrimitive.Close
              className="p-1 rounded-lg hover:bg-white/[0.06] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/20"
              // icon-only control: without this the close button has no
              // accessible name at all
              aria-label="Close dialog"
            >
              <X className="w-4 h-4 text-white/40" />
            </DialogPrimitive.Close>
          </div>
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
