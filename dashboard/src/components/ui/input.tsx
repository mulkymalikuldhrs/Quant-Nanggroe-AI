"use client";

import { cn } from "@/lib/utils";
import React from "react";

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  icon?: React.ReactNode;
  label?: string;
  error?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, icon, label, error, id, ...props }, ref) => {
    // A <label> with no htmlFor labels nothing: the field had no programmatic
    // accessible name, and clicking the label did not focus it. Generate an id
    // only when the caller has not supplied one, so an explicit id keeps winning.
    const generatedId = React.useId();
    const inputId = id ?? generatedId;
    const errorId = `${inputId}-error`;

    return (
      <div className="space-y-1.5">
        {label && (
          <label
            htmlFor={inputId}
            className="block text-[11px] font-medium text-white/40 uppercase tracking-[0.08em]"
          >
            {label}
          </label>
        )}
        <div className="relative">
          {icon && (
            <div className="absolute left-3 top-1/2 -translate-y-1/2 text-white/20 pointer-events-none">
              {icon}
            </div>
          )}
          <input
            ref={ref}
            id={inputId}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            className={cn(
              "w-full h-9 rounded-sm bg-white/[0.04] border border-white/[0.08]",
              "text-xs text-white/80 placeholder:text-white/20",
              "focus:outline-none focus:border-[#FFA500]/40 focus:bg-white/[0.06]",
              "transition-[color,background-color,border-color,opacity] duration-200",
              icon && "pl-9",
              "px-3",
              error && "border-red-500/30",
              className,
            )}
            {...props}
          />
        </div>
        {error && (
          <p id={errorId} className="text-[10px] text-red-400">{error}</p>
        )}
      </div>
    );
  },
);

Input.displayName = "Input";
