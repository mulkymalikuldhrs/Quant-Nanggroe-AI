"use client";

import { useEffect, useState, useCallback } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { brokersApi, type BrokerAccount } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { formatCurrency } from "@/lib/utils";
import { Send, AlertTriangle, RefreshCw } from "lucide-react";

interface LiveTradeTicketProps {
  activeAccount?: BrokerAccount | null;
  orderSymbol?: string;
  orderSide?: "buy" | "sell";
  orderType?: string;
  orderQty?: string;
  orderPrice?: string;
  orderSL?: string;
  orderTP?: string;
}

export function LiveTradeTicket({
  activeAccount,
  orderSymbol,
  orderSide,
  orderType,
  orderQty,
  orderPrice,
  orderSL,
  orderTP,
}: LiveTradeTicketProps) {
  const [ticket, setTicket] = useState<{
    id: string;
    symbol: string;
    side: string;
    type: string;
    quantity: number;
    price: number | null;
    stopPrice: number | null;
    status: string;
    time: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string>("");

  const fetchPending = useCallback(async () => {
    if (!activeAccount) {
      setTicket(null);
      setError("No active account selected");
      setLoading(false);
      return;
    }
    setLoading(true);
    // Pending orders have no backend/proxy route yet; do not call a 404 and
    // pretend the ticket lookup failed.
    setMsg("Ticket lookup unavailable: pending-order API is not implemented");
    setTicket(null);
    setLoading(false);
  }, [activeAccount, orderSymbol, orderSide, orderType, orderQty, orderPrice]);

  useEffect(() => {
    fetchPending();
    const iv = setInterval(fetchPending, 10000);
    return () => clearInterval(iv);
  }, [fetchPending]);

  const handleSubmit = async () => {
    if (!activeAccount) return;
    if (!orderSymbol || parseFloat(orderQty ?? "0") <= 0) {
      setMsg("✗ Symbol and positive quantity required");
      setTimeout(() => setMsg(""), 4000);
      return;
    }
    setMsg("Placing order...");
    try {
      const body: Record<string, unknown> = {
        symbol: orderSymbol,
        side: orderSide,
        type: orderType,
        quantity: parseFloat(orderQty ?? "0"),
      };
      if (orderType === "limit" || orderType === "stop_limit") body.price = parseFloat(orderPrice ?? "0");
      if (orderType === "stop" || orderType === "stop_limit") body.stop_price = parseFloat(orderPrice ?? "0");
      await brokersApi.placeOrder(activeAccount.name, body);
      setMsg("✓ Order placed — unprotected; set SL/TP via Modify once the ticket appears.");
      fetchPending();
    } catch (e) {
      setMsg(`✗ ${e instanceof Error ? e.message : "Order failed"}`);
    }
    setTimeout(() => setMsg(""), 8000);
  };

  if (loading) {
    return (
      <ChartCard title="Live Trade Ticket" subtitle="pending order status">
        <p className="text-xs text-white/30 py-4 text-center">Loading pending order…</p>
      </ChartCard>
    );
  }

  return (
    <ChartCard title="Live Trade Ticket" subtitle={activeAccount ? `account: ${activeAccount.name}` : "no active account"} action={
      <Button variant="outline" size="sm" onClick={fetchPending} disabled={loading}>
        <RefreshCw className="w-3 h-3 mr-1" /> Refresh
      </Button>
    }>
      {error && (
        <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded p-3 mb-3">
          <AlertTriangle className="w-3 h-3 inline mr-1" /> {error}
        </div>
      )}
      {msg && (
        <div className={`text-xs mb-3 p-3 rounded ${
          msg.startsWith("✓") ? "text-emerald-400 bg-emerald-500/10 border border-emerald-500/20" :
          "text-red-400 bg-red-500/10 border border-red-500/20"
        }`}>
          {msg}
        </div>
      )}
      {ticket ? (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <Badge variant={ticket.side === "buy" ? "success" : "danger"} size="sm">
              {ticket.side.toUpperCase()}
            </Badge>
            <span className="font-mono text-white/80">{ticket.symbol}</span>
            <Badge variant="default" size="sm">{ticket.type}</Badge>
          </div>
          <div className="grid grid-cols-2 gap-2 text-sm">
            <div><span className="text-white/30">Quantity:</span> <span className="font-mono text-white ml-2">{ticket.quantity}</span></div>
            <div><span className="text-white/30">Price:</span> <span className="font-mono text-white ml-2">{ticket.price != null ? ticket.price.toFixed(5) : "—"}</span></div>
            <div><span className="text-white/30">Stop Price:</span> <span className="font-mono text-white ml-2">{ticket.stopPrice != null ? ticket.stopPrice.toFixed(5) : "—"}</span></div>
            <div><span className="text-white/30">Status:</span> <span className="font-mono text-white ml-2">{ticket.status}</span></div>
            <div><span className="text-white/30">Ticket:</span> <span className="font-mono text-white ml-2">{ticket.id}</span></div>
            <div><span className="text-white/30">Time:</span> <span className="font-mono text-white ml-2">{new Date(ticket.time).toLocaleTimeString()}</span></div>
          </div>
          <p className="text-[10px] text-amber-400/70">
            This ticket is a pending order. SL/TP must be applied via Modify after fill.
          </p>
        </div>
      ) : (
        <div className="text-center py-6">
          <p className="text-white/40 mb-2">No pending order on this account.</p>
          <Button onClick={handleSubmit} disabled={!activeAccount} className="w-full">
            <Send className="w-3 h-3 mr-1" /> Submit New Order
          </Button>
          {!activeAccount && (
            <p className="text-[10px] text-white/30 mt-2">Select an account to enable order placement.</p>
          )}
        </div>
      )}
    </ChartCard>
  );
}

export default LiveTradeTicket;