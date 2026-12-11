"use client";

import { useEffect, useState, useCallback } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { tradingApi, type TradeDetail, type TradeHistoryResponse } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { formatCurrency, formatPercent, pnlColor } from "@/lib/utils";
import { RefreshCw, Clock } from "lucide-react";

export function TradeFeedbackPanel() {
  const [trades, setTrades] = useState<TradeDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHistory = useCallback(async () => {
    setLoading(true);
    try {
      const res = await tradingApi.getHistory({ limit: 20 });
      if (Array.isArray(res.trades) && res.trades.length > 0) {
        setTrades(res.trades);
      } else {
        setTrades([]);
      }
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load trade history");
      setTrades([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHistory();
    const iv = setInterval(fetchHistory, 30000);
    return () => clearInterval(iv);
  }, [fetchHistory]);

  if (loading) {
    return (
      <ChartCard title="Trade Feedback" subtitle="recent closed trades" action={
        <Button variant="outline" size="sm" onClick={fetchHistory} disabled={loading}>
          <RefreshCw className="w-3 h-3 mr-1" /> Refresh
        </Button>
      }>
        <p className="text-xs text-white/30 py-4 text-center">Loading trade history…</p>
      </ChartCard>
    );
  }

  return (
    <ChartCard title="Trade Feedback" subtitle="recent closed trades" action={
      <Button variant="outline" size="sm" onClick={fetchHistory} disabled={loading}>
        <RefreshCw className="w-3 h-3 mr-1" /> Refresh
      </Button>
    }>
      {error && (
        <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded p-3 mb-3">
          {error}
        </div>
      )}
      {trades.length === 0 ? (
        <p className="text-white/40 text-center py-6">No closed trades in recent history.</p>
      ) : (
        <div className="space-y-2 max-h-96 overflow-y-auto">
          {trades.map((t, idx) => (
            <div
              key={idx}
              className="p-3 rounded border border-white/5 hover:bg-white/5 transition-colors"
            >
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-white/80">{t.symbol}</span>
                  <Badge
                    variant={t.side === "buy" ? "success" : "danger"}
                    size="sm"
                    className="text-[9px]"
                  >
                    {t.side.toUpperCase()}
                  </Badge>
                  <span className="text-[10px] text-white/30">
                    {t.volume} @ {typeof t.entry_price === "number" ? t.entry_price.toFixed(5) : "—"}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-right">
                  <span
                    className={`font-mono text-sm ${
                      typeof t.pnl === "number" ? pnlColor(t.pnl) : "text-white/40"
                    }`}
                  >
                    {typeof t.pnl === "number"
                      ? `${t.pnl >= 0 ? "+" : ""}${formatCurrency(t.pnl)}`
                      : "—"}
                  </span>
                  <span className="text-[10px] text-white/30">
                    {typeof t.pnl_pct === "number"
                      ? `${t.pnl_pct >= 0 ? "+" : ""}${formatPercent(t.pnl_pct)}`
                      : "—"}
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-4 text-[10px] text-white/40">
                <span className="flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  {t.exit_time ? new Date(t.exit_time).toLocaleString() : "—"}
                </span>
                {t.strategy && <span>Strategy: {t.strategy}</span>}
                {t.broker && <span>Broker: {t.broker}</span>}
                {t.comment && <span className="truncate max-w-[200px]">{t.comment}</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </ChartCard>
  );
}

export default TradeFeedbackPanel;