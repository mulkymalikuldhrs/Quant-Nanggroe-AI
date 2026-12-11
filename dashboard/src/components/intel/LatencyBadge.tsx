"use client";

import { useEffect, useState } from "react";

// ponytail: HEAD /health every 15s, one state var. A 503 still measures real
// RTT (connection known); only a thrown fetch is "conn unknown" — never 0,
// per the failure-must-not-render-as-good-news rule.
export default function LatencyBadge() {
  const [ms, setMs] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let dead = false;
    const probe = async () => {
      const t0 = performance.now();
      try {
        await fetch("/health", { method: "HEAD", cache: "no-store" });
        if (!dead) {
          setMs(Math.round(performance.now() - t0));
          setFailed(false);
        }
      } catch {
        if (!dead) {
          setMs(null);
          setFailed(true);
        }
      }
    };
    probe();
    const id = setInterval(probe, 15000);
    return () => {
      dead = true;
      clearInterval(id);
    };
  }, []);

  const tone =
    ms == null
      ? "text-white/30 border-white/10"
      : ms <= 150
        ? "text-emerald-400 border-emerald-500/30"
        : ms <= 500
          ? "text-amber-400 border-amber-500/30"
          : "text-red-400 border-red-500/30";

  return (
    <span
      aria-live="polite"
      className={`inline-flex items-center font-mono text-[10px] border rounded-sm px-1.5 py-0.5 ${tone}`}
    >
      {ms == null ? (failed ? "— conn unknown" : "—") : `${ms}ms`}
    </span>
  );
}
