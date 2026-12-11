"use client";

import { cn, formatCurrency, formatPercent, formatCompact } from "@/lib/utils";
import { Card } from "@/components/ui/card";
import { ArrowUp, ArrowDown, Minus } from "lucide-react";

interface StatusCardProps {
  title: string;
  /** `undefined` means NOT MEASURED and renders "—". It is not the same as 0:
   *  a measured zero renders "0" / "$0.00". Several backends return a
   *  zero-filled object when their data source fails (portfolio.py:202-215
   *  returns an empty PortfolioSummaryResponse from a bare `except`), so
   *  defaulting an absent measurement to 0 would render a dead feed as an
   *  account worth nothing. */
  value: string | number | undefined;
  /**
   * MEASURED AND GENUINELY NOTHING (zero trades this week, no open positions).
   * A real, reportable fact — and deliberately NOT the same visual as
   * "not reported". "I looked and found nothing" and "I could not look" are
   * different facts, and a panel that cannot say which is which is lying.
   */
  empty?: boolean;
  /** Glyph for the empty state. Defaults to "none". */
  emptyLabel?: string;
  change?: number;
  changeLabel?: string;
  icon?: React.ReactNode;
  className?: string;
  variant?: "default" | "success" | "danger" | "warning" | "info";
  trend?: "up" | "down" | "neutral";
  loading?: boolean;
  subtitle?: string;
  format?: "currency" | "percent" | "number" | "text";
  compact?: boolean;
}

export function StatusCard({
  title,
  value,
  empty = false,
  emptyLabel = "none",
  change,
  changeLabel,
  icon,
  className,
  variant = "default",
  trend,
  loading = false,
  subtitle,
  format = "currency",
  compact = false,
}: StatusCardProps) {
  const variantGlow: Record<string, string> = {
    default: "",
    success: "shadow-[0_0_20px_rgba(16,185,129,0.06)]",
    danger: "shadow-[0_0_20px_rgba(239,68,68,0.06)]",
    warning: "shadow-[0_0_20px_rgba(245,158,11,0.06)]",
    info: "shadow-[0_0_20px_rgba(6,182,212,0.06)]",
  };

  const variantBorder: Record<string, string> = {
    default: "border-white/[0.06]",
    success: "border-emerald-500/15",
    danger: "border-red-500/15",
    warning: "border-amber-500/15",
    info: "border-cyan-500/15",
  };

  const formattedValue = () => {
    if (loading) return "—";
    // `undefined` reaches here only when `loading` is false: the value is
    // genuinely unmeasured, so it must read "—" and never "$0.00".
    if (value === undefined) return "—";
    if (typeof value === "number") {
      if (format === "currency") return formatCurrency(value);
      if (format === "percent") return formatPercent(value, 2, false);
      if (format === "number") return formatCompact(value);
    }
    return value;
  };

  const changeIcon = change !== undefined ? (
    change > 0 ? <ArrowUp className="w-3 h-3" /> :
    change < 0 ? <ArrowDown className="w-3 h-3" /> :
    <Minus className="w-3 h-3" />
  ) : null;

  const changeColor = change !== undefined ? (
    change > 0 ? "text-profit" : change < 0 ? "text-loss" : "text-neutral"
  ) : "";

  return (
    <Card
      className={cn(
        "relative overflow-hidden group transition-[transform,background-color,border-color,color] duration-300",
        variantGlow[variant],
        variantBorder[variant],
        compact ? "p-3" : "p-4",
        className,
      )}
    >
      {/* Hover glow effect */}
      <div className={cn(
        "absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none",
        variant === "success" ? "bg-gradient-to-br from-emerald-500/[0.02] to-transparent" :
        variant === "danger" ? "bg-gradient-to-br from-red-500/[0.02] to-transparent" :
        "bg-gradient-to-br from-white/[0.02] to-transparent",
      )} />

      <div className="relative z-10">
        {/* Loading shimmer */}
        {loading && (
          <div className="absolute inset-0 animate-shimmer rounded-[inherit] pointer-events-none" />
        )}

        {/* Header */}
        <div className="flex items-start justify-between mb-2">
          <p className={cn(
            "text-[11px] font-medium uppercase tracking-[0.1em]",
            loading ? "text-white/10" : "text-white/30",
          )}>
            {title}
          </p>
          {icon && (
            <div className={cn(
              "p-1.5 rounded-lg transition-colors duration-200",
              loading ? "bg-white/[0.02] text-white/10" : "bg-white/[0.04] text-white/30 group-hover:text-white/50",
            )}>
              {icon}
            </div>
          )}
        </div>

        <p
          aria-live="polite"
          aria-busy={loading}
          className={cn(
            "font-mono font-bold tracking-tight transition-colors",
            compact ? "text-lg" : "text-2xl",
          )}
        >
          {/*
            Four states, four visually distinct renderings.

            This previously rendered `loading ? "—" : value`, which drew the
            in-flight skeleton with the EXACT glyph reserved for "the backend
            never reported this". An operator glancing at a loading card and an
            unmeasured card saw the same character — the one state that must
            never be confused with silence is silence itself.

            loading  → skeleton bar, no glyph (a number cannot be invented)
            measured → white, bold
            empty    → "none", muted but legible — a real, reportable answer
            unknown  → "—", amber
          */}
          {loading ? (
            <span
              className={cn("block animate-pulse rounded bg-white/10", compact ? "h-5 w-16" : "h-7 w-24")}
              aria-hidden="true"
            />
          ) : empty ? (
            <span className="font-sans font-normal text-white/40 text-[0.55em] align-middle">
              {emptyLabel}
            </span>
          ) : (
            <span className={value === undefined ? "text-amber-400/80" : "text-white"}>
              {formattedValue()}
            </span>
          )}
        </p>

        {/* Change / Subtitle */}
        {subtitle && !loading && (
          <p className="text-[11px] text-white/50 mt-0.5">{subtitle}</p>
        )}

        {change !== undefined && !loading && (
          <div className="flex items-center gap-1 mt-1">
            {changeIcon}
            <span className={cn("text-xs font-mono font-medium", changeColor)}>
              {formatPercent(Math.abs(change))}
            </span>
            {changeLabel && (
              <span className="text-[11px] text-white/50 ml-1">{changeLabel}</span>
            )}
          </div>
        )}

        {trend !== undefined && !loading && change === undefined && (
          <div className="flex items-center gap-1 mt-1">
            {trend === "up" ? (
              <ArrowUp className="w-3 h-3 text-emerald-400" />
            ) : trend === "down" ? (
              <ArrowDown className="w-3 h-3 text-red-400" />
            ) : (
              <Minus className="w-3 h-3 text-white/30" />
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
