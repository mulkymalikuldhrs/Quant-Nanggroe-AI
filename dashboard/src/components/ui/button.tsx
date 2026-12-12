"use client";

import { cn } from "@/lib/utils";
import React from "react";

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "glass" | "glow" | "default" | "outline";
  size?: "sm" | "md" | "lg" | "icon";
  icon?: React.ReactNode;
  iconPosition?: "left" | "right";
  loading?: boolean;
  children?: React.ReactNode;
}

/**
 * The accent is amber (#FFA500) and appears on `primary` only.
 *
 * These variants used to be an emerald gradient with a green glow and a
 * purple→cyan gradient respectively. Green and red are DATA colors in this
 * product — profit, loss, halted (see dashboard/DESIGN.md, and the invariant
 * pinned by app/__tests__/landing-pnl-colour.test.tsx). A glowing green
 * button therefore rendered "profit" on every click, including on cancel and
 * disable. Neither variant carries a gradient or a glow now.
 *
 * `glow` keeps its name because ~20 call sites use it, but it is no longer a
 * glow: it is the flat secondary-emphasis surface. Rename when convenient.
 */
const variantStyles = {
  primary:
    "bg-[#FFA500] text-[#050505] border-[#FFA500] hover:bg-[#FFB020] hover:border-[#FFB020] active:bg-[#E08E00]",
  secondary:
    "bg-white/[0.06] text-white/70 border-white/[0.08] hover:bg-white/[0.10] hover:text-white active:bg-white/[0.04]",
  ghost:
    "text-white/40 hover:text-white/60 hover:bg-white/[0.04] active:bg-white/[0.02] border-transparent",
  danger:
    "bg-red-500/10 text-red-400 border-red-500/20 hover:bg-red-500/20 hover:text-red-300 active:bg-red-500/5",
  glass:
    "glass text-white/80 hover:text-white border-white/[0.10] hover:border-white/[0.16]",
  glow:
    "bg-white/[0.05] text-white/85 border-white/[0.14] hover:bg-white/[0.09] hover:text-white active:bg-white/[0.03]",
  default:
    "bg-white/[0.08] text-white/80 border-white/[0.10] hover:bg-white/[0.12] hover:text-white active:bg-white/[0.06]",
  outline:
    "bg-transparent text-white/60 border-white/[0.12] hover:text-white/80 hover:border-white/[0.20] active:bg-white/[0.02]",
};

// Radius follows the console scale in globals.css (sm 4px / md 6px), not the
// 12–16px card-deck scale these used to carry. A control in an instrument
// should be visibly smaller than the panel it sits in.
const sizeStyles = {
  sm: "h-8 px-3 text-xs rounded-sm gap-1.5",
  md: "h-9 px-3.5 text-sm rounded-sm gap-2",
  lg: "h-10 px-5 text-base rounded-md gap-2.5",
  // 36px visible box; the ::after hit-area expander below takes it to 40px
  // without changing layout, so adjacent icon buttons cannot overlap.
  icon: "h-9 w-9 p-0 rounded-sm",
};

export function Button({
  variant = "primary",
  size = "md",
  icon,
  iconPosition = "right",
  loading = false,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        "relative inline-flex items-center justify-center font-medium border",
        // Explicit properties, not `transition-all`: an all-property
        // transition also animates layout, so a label change drags the
        // border and background a frame behind the text.
        "transition-[transform,background-color,border-color,color,opacity] duration-150 ease-out",
        "active:scale-[0.96] disabled:pointer-events-none disabled:opacity-40",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FFA500]/70 focus-visible:ring-offset-2 focus-visible:ring-offset-[#050505]",
        variantStyles[variant],
        sizeStyles[size],
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {/* Icon-only buttons carry a 36px visual box; this expands the hit area
          to 40px without reflowing anything around it. */}
      {size === "icon" &&
        !children && <span className="pointer-events-none absolute inset-[-2px]" aria-hidden="true" />}

      {loading && (
        <svg className="animate-spin -ml-1 h-3.5 w-3.5" viewBox="0 0 24 24">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
        </svg>
      )}

      {icon && iconPosition === "left" && (
        <span className="w-4 h-4 flex items-center justify-center opacity-70">{icon}</span>
      )}
      {children}
      {icon && iconPosition === "right" && (
        // Was a filled white circle inside every button, styled with
        // `group-hover` on a component that never carried `group` — so the
        // hover state could never fire. Now just the glyph.
        <span className="flex items-center justify-center opacity-70 shrink-0">{icon}</span>
      )}
    </button>
  );
}