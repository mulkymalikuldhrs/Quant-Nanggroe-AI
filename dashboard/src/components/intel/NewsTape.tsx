"use client";

import { useCallback, useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";

interface NewsItem {
  title: string;
  source: string;
  url: string;
  published_at: string;
  impact: string;
}

interface NewsScanResponse {
  items: NewsItem[];
  error?: string;
}

export default function NewsTape() {
  const [items, setItems] = useState<NewsItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchNews = useCallback(async () => {
    try {
      const res = await fetch("/api/news-scan", { cache: "no-store" });
      if (!res.ok) throw new Error(`feed ${res.status}`);
      const json = (await res.json()) as NewsScanResponse;
      if (json.error) throw new Error(json.error);
      if (!Array.isArray(json.items) || json.items.length === 0) {
        throw new Error("no news items");
      }
      setItems(json.items);
      setError(null);
    } catch (e: unknown) {
      setItems(null);
      setError(e instanceof Error ? e.message : "fetch failed");
    }
  }, []);

  useEffect(() => {
    fetchNews();
    const iv = setInterval(fetchNews, 5 * 60 * 1000);
    return () => clearInterval(iv);
  }, [fetchNews]);

  function formatTime(ts: string): string {
    try {
      const d = new Date(ts);
      if (Number.isNaN(d.getTime())) return "—";
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    } catch {
      return "—";
    }
  }

  const impactTone = (impact: string): string => {
    switch (impact.toLowerCase()) {
      case "high":
        return "text-amber-400";
      case "medium":
        return "text-white/60";
      default:
        return "text-white/40";
    }
  };

  return (
    <ChartCard title="News Tape" subtitle="scanner daemon feed" action={error ? (
      <button onClick={fetchNews} className="px-2 py-0.5 text-[10px] bg-white/5 border border-white/10 rounded hover:bg-white/10 text-white/60">Retry</button>
    ) : undefined}>
      {items == null ? (
        <p className="text-sm text-red-300 py-6 text-center">
          News feed unavailable{error ? ` — ${error}` : ""}.
        </p>
      ) : (
        <div className="space-y-2 max-h-96 overflow-y-auto">
          {items.map((item, idx) => (
            <a
              key={idx}
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              className="block p-2 rounded border border-white/5 hover:bg-white/5 transition-colors"
            >
              <div className="flex items-start gap-2">
                <span className={`text-[10px] font-mono ${impactTone(item.impact)}`}>
                  {item.impact.toUpperCase()}
                </span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-white/80 truncate">{item.title}</p>
                  <p className="text-[10px] text-white/30 flex items-center gap-2">
                    <span>{item.source}</span>
                    <span>·</span>
                    <span>{formatTime(item.published_at)}</span>
                  </p>
                </div>
              </div>
            </a>
          ))}
        </div>
      )}
    </ChartCard>
  );
}