"use client";

import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { cn } from "@/lib/utils";

interface TooltipProps {
  content: string;
  children: React.ReactNode;
  className?: string;
}

// The old version opened on mouseenter only, so the hint was invisible to a
// keyboard or screen-reader user. Radix opens on focus as well as hover and
// wires aria-describedby from the trigger to the content for us. The Provider
// lives inside this component so the two existing call sites need no change.
function Tooltip({ content, children, className }: TooltipProps) {
  return (
    <TooltipPrimitive.Provider>
      <TooltipPrimitive.Root>
        <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
        <TooltipPrimitive.Portal>
          <TooltipPrimitive.Content
            side="top"
            sideOffset={6}
            className={cn(
              "px-2 py-1 text-xs rounded-md bg-gray-900 text-white/90 border border-white/10 whitespace-nowrap z-50",
              className,
            )}
          >
            {content}
          </TooltipPrimitive.Content>
        </TooltipPrimitive.Portal>
      </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}

export { Tooltip };
