import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// ── Number Formatting ─────────────────────────────────────────────

export function formatCurrency(
  value: number | null | undefined,
  decimals = 2,
  prefix = "$",
): string {
  // null/undefined means the backend did not measure this. It is NOT zero.
  // `Number.isFinite(null)` is false, and returning `${prefix}0.00` here put a
  // fabricated $0.00 on the dashboard for every unmeasured amount — an
  // "unmeasured" balance reads exactly like a wiped-out account. `formatPrice`,
  // `formatVolume` and `formatCompact` already render `—`; currency and
  // percent must agree with them.
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return `${prefix}—`;
  }
  // The remaining narrowing is for the numeric comparisons below.
  const v = value as number;
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";

  if (abs >= 1_000_000_000) {
    return `${sign}${prefix}${(abs / 1_000_000_000).toFixed(2)}B`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${prefix}${(abs / 1_000_000).toFixed(2)}M`;
  }
  if (abs >= 1_000) {
    return `${sign}${prefix}${(abs / 1_000).toFixed(1)}K`;
  }

  return `${sign}${prefix}${abs.toFixed(decimals)}`;
}

export function formatPercent(
  value: number | null | undefined,
  decimals = 2,
  includeSign = true,
): string {
  // Same rule as formatCurrency: an unmeasured percentage is unknown, not
  // 0.00%. A realised 0.00% is a real number and still renders as one.
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const v = value as number;
  // Round to display precision BEFORE deciding the sign. `(-0.01).toFixed(1)`
  // is "-0.0" — a minus sign in front of a figure that rounds to zero, which
  // reads as a small measured loss rather than "flat". A threshold on the raw
  // value cannot catch this, because the rounding happens inside toFixed.
  const rounded = Number(v.toFixed(decimals));
  const display = rounded === 0 ? 0 : rounded;
  const prefix = includeSign && display > 0 ? "+" : "";
  return `${prefix}${display.toFixed(decimals)}%`;
}

export function formatChange(
  value: number | null | undefined,
): { text: string; className: string } {
  // Unmeasured is not "no change" — a neutral-coloured 0.00 says the value
  // did not move, when in fact nobody measured it.
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return { text: "—", className: "text-neutral" };
  }
  const v = value as number;
  if (v === 0) {
    return { text: "0.00", className: "text-neutral" };
  }
  const positive = v > 0;
  return {
    text: `${positive ? "+" : ""}${v.toFixed(2)}`,
    className: positive ? "text-profit" : "text-loss",
  };
}


export function formatPrice(
  price: number | null | undefined,
  symbol = "$",
): string {
  if (price === null || price === undefined || !Number.isFinite(price)) {
    return `${symbol}—`;
  }
  const p = price as number;
  if (p >= 1000) return `${symbol}${p.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  if (p >= 1) return `${symbol}${p.toFixed(2)}`;
  return `${symbol}${p.toFixed(4)}`;
}

export function formatVolume(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const v = value as number;
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return v.toFixed(0);
}

export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const v = value as number;
  if (v >= 1_000_000_000) return `${(v / 1_000_000_000).toFixed(2)}B`;
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return v.toFixed(0);
}

// ── Date Formatting ───────────────────────────────────────────────

export function formatTimestamp(ts: number | string): string {
  const date = typeof ts === "string" ? new Date(ts) : new Date(ts);
  if (isNaN(date.getTime())) return "—";

  return date.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatDate(ts: number | string): string {
  const date = typeof ts === "string" ? new Date(ts) : new Date(ts);
  if (isNaN(date.getTime())) return "—";

  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function formatDateTime(ts: number | string): string {
  return `${formatDate(ts)} ${formatTimestamp(ts)}`;
}

export function timeAgo(ts: number | string): string {
  const date = typeof ts === "string" ? new Date(ts) : new Date(ts);
  const now = Date.now();
  const diff = now - date.getTime();

  const seconds = Math.floor(diff / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const days = Math.floor(hours / 24);

  if (seconds < 10) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  if (minutes < 60) return `${minutes}m ago`;
  if (hours < 24) return `${hours}h ago`;
  if (days < 7) return `${days}d ago`;
  return formatDate(ts);
}

// ── Color Helpers ─────────────────────────────────────────────────

export function pnlColor(value: number): string {
  if (value > 0) return "text-profit";
  if (value < 0) return "text-loss";
  return "text-neutral";
}

export function pnlBg(value: number): string {
  if (value > 0) return "bg-profit";
  if (value < 0) return "bg-loss";
  return "bg-white/5";
}

export function pnlBadge(value: number): "success" | "danger" | "default" {
  if (value > 0) return "success";
  if (value < 0) return "danger";
  return "default";
}

// ── Status Helpers ─────────────────────────────────────────────────

export function getStatusColor(status: string): string {
  const colors: Record<string, string> = {
    active: "text-emerald-400",
    online: "text-emerald-400",
    running: "text-emerald-400",
    connected: "text-emerald-400",
    success: "text-emerald-400",
    warning: "text-amber-400",
    idle: "text-amber-400",
    degraded: "text-amber-400",
    error: "text-red-400",
    danger: "text-red-400",
    offline: "text-red-400",
    disconnected: "text-white/30",
    paused: "text-white/30",
    info: "text-cyan-400",
    default: "text-white/40",
  };
  return colors[status] || colors.default;
}

// ── Risk Helpers ──────────────────────────────────────────────────

export function riskColor(score: number): string {
  if (score < 0.3) return "text-profit";
  if (score < 0.6) return "text-warning";
  return "text-loss";
}

export function riskBadge(score: number): "success" | "warning" | "danger" {
  if (score < 0.3) return "success";
  if (score < 0.6) return "warning";
  return "danger";
}

// ── Strategy / Performance ────────────────────────────────────────

export function sharpeRating(sharpe: number): string {
  if (sharpe > 2) return "Excellent";
  if (sharpe > 1.5) return "Good";
  if (sharpe > 1) return "Decent";
  if (sharpe > 0.5) return "Mediocre";
  return "Poor";
}

export function winRateColor(rate: number): string {
  if (rate >= 0.6) return "text-profit";
  if (rate >= 0.4) return "text-warning";
  return "text-loss";
}

// ── Measurement Gate ───────────────────────────────────────────────

/**
 * True only for a value the backend actually sent as a finite number.
 *
 * This is the guard that has to run BEFORE any `.toFixed()`, any `* 100`,
 * and any `>= 0` comparison on a field that may be absent. `null >= 0` is
 * `true` in JavaScript and `null.toFixed(2)` throws, so a JSON null on a
 * WebSocket or REST field reaches both a green badge and a crashed route.
 * `Number.isFinite` alone is not enough: it is `true` for a real `0`, and it
 * is `false` for `null` only because of the coercion — the explicit type
 * check is what makes the intent readable and keeps `null` from sneaking
 * through as `0`.
 */
export function isMeasured(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}
