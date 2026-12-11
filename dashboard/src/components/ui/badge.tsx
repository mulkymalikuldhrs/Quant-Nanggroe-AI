"use client";

import { cn } from "@/lib/utils";

interface BadgeProps {
  children: React.ReactNode;
  className?: string;
  variant?: "default" | "success" | "danger" | "warning" | "info";
  size?: "sm" | "md" | "lg";
  pulse?: boolean;
  // Opt-in, not the default: most badges are static chrome and announcing every
  // one would be noise. Set `live` on a badge whose text CHANGES at runtime
  // (WS LIVE, RUNNING, a status that flips) so a screen reader is told when it
  // changes instead of only when the user happens to look at it.
  live?: boolean;
}

const variantStyles = {
  // A status chip is a reading, not a decoration: matte fill, hairline,
  // 2px radius, mono caps. Green/red stay reserved for measured states.
  default: "bg-white/[0.04] text-white/55 border-white/[0.10]",
  success: "bg-[rgba(16,185,129,0.08)] text-[#10B981] border-[rgba(16,185,129,0.28)]",
  danger: "bg-[rgba(239,68,68,0.08)] text-[#EF4444] border-[rgba(239,68,68,0.28)]",
  warning: "bg-[rgba(255,165,0,0.08)] text-[#FFA500] border-[rgba(255,165,0,0.28)]",
  info: "bg-white/[0.04] text-white/70 border-white/[0.14]",
};

const sizeStyles = {
  sm: "text-[9px] leading-[14px] px-1.5 py-[1px]",
  md: "text-[10px] leading-4 px-2 py-[2px]",
  lg: "text-[11px] leading-5 px-2.5 py-0.5",
};

export function Badge({
  children,
  className,
  variant = "default",
  size = "sm",
  pulse = false,
  live = false,
}: BadgeProps) {
  return (
    <span
      // role="status" already implies aria-live="polite"; adding an explicit
      // aria-live on top would risk an assertive/doubled announcement.
      role={live ? "status" : undefined}
      className={cn(
        "inline-flex items-center gap-1 rounded-[2px] border font-mono font-medium uppercase tracking-[0.08em] transition-[color,background-color,border-color,opacity] duration-200",
        variantStyles[variant],
        sizeStyles[size],
        pulse && "animate-pulse",
        className,
      )}
    >
      {children}
    </span>
  );
}
