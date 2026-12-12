import { NextRequest, NextResponse } from "next/server";
import { readFileSync, existsSync, statSync } from "fs";
import { join } from "path";

import { readProvenance, withProvenance } from "@/lib/provenance";
export const dynamic = "force-dynamic";

interface Notification {
  id: string;
  type: "trade" | "signal" | "alert" | "system";
  symbol?: string;
  timeframe?: string;
  message: string;
  signal?: string;
  confidence?: number;
  traded?: boolean;
  timestamp: string;
}

interface Stats {
  total: number;
  trades: number;
  signals: number;
  alerts: number;
  system: number;
  last_hour: number;
  last_24h: number;
}

export async function GET(_request: NextRequest) {
  const file = join(process.cwd(), "..", "data", "notifications.json");

  // F26: the unreadable case used to return 200 with a zeroed payload, so a
  // missing/corrupt state file — the most common broken state — rendered on the
  // page as "Total 0 / Trades 0 / Signals 0 / Alerts 0" and "No notifications
  // yet". That is an outage wearing the exact costume of a quiet inbox. A
  // failed read is a 503; only a genuinely readable-and-empty file reports zero.
  if (!existsSync(file)) {
    return NextResponse.json(
      {
        error: "notifications state file is missing",
        detail: `Expected a readable notifications file at ${file}. No counts were measured.`,
      },
      { status: 503 },
    );
  }

  let raw: { notifications: Notification[] };
  try {
    raw = JSON.parse(readFileSync(file, "utf-8"));
  } catch (e) {
    return NextResponse.json(
      {
        error: "notifications state file is unreadable",
        detail: `${file} exists but could not be parsed: ${e instanceof Error ? e.message : "unknown parse error"}. No counts were measured.`,
      },
      { status: 503 },
    );
  }


  const provenance = readProvenance(file);
  const notifications = raw.notifications || [];
  const now = Date.now();
  const hour = 60 * 60 * 1000;
  const day = 24 * hour;
  const stats: Stats = {
    total: notifications.length,
    trades: notifications.filter((n) => n.type === "trade").length,
    signals: notifications.filter((n) => n.type === "signal").length,
    alerts: notifications.filter((n) => n.type === "alert").length,
    system: notifications.filter((n) => n.type === "system").length,
    last_hour: notifications.filter((n) => now - new Date(n.timestamp).getTime() <= hour).length,
    last_24h: notifications.filter((n) => now - new Date(n.timestamp).getTime() <= day).length,
  };

  // The counts above are measured; `provenance` states how old the reading is.
  // Without it a stopped daemon still renders a plausible, current-looking feed.
  return NextResponse.json(withProvenance({ notifications, stats }, provenance));
}
