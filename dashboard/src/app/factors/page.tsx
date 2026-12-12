"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { backtestApi } from "@/lib/api-client";
import type { FactorZoo } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { Sigma, FlaskConical } from "lucide-react";

function FactorsContent() {
  const [factorZoos, setFactorZoos] = useState<FactorZoo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedZoo, setSelectedZoo] = useState<string | null>(null);

  useEffect(() => {
    backtestApi.getFactors()
      .then(d => { setFactorZoos(d); setLoading(false); })
      .catch(err => { setError(err.message); setLoading(false); });
  }, []);

  if (loading) return <div className="space-y-4 animate-slide-up"><p className="text-white/40">Loading factor zoo data...</p></div>;
  if (error) return <div className="space-y-4 animate-slide-up"><p className="text-red-400">Error: {error}</p></div>;

  const totalFactors = factorZoos.reduce((sum, z) => sum + z.count, 0);

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Sigma className="w-5 h-5 text-purple-400" />
          Alpha Factor Explorer
        </h2>
        <p className="text-sm text-white/40 mt-0.5">{factorZoos.length} factor zoos • {totalFactors} alpha factors</p>
      </div>

      {/* Factor Zoo Overview — real counts from /api/backtest/factors only */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        {factorZoos.map((zoo) => (
          <button
            key={zoo.name}
            onClick={() => setSelectedZoo(selectedZoo === zoo.name ? null : zoo.name)}
            className={cn(
              "p-3 rounded-xl border text-center transition-[transform,background-color,border-color,color] hover:scale-[1.03]",
              selectedZoo === zoo.name
                ? "bg-purple-500/15 border-purple-500/30 shadow-[0_0_20px_rgba(168,85,247,0.1)]"
                : "bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.04]",
            )}
          >
            <p className="text-lg font-bold text-white font-mono">{zoo.count}</p>
            <p className="text-xs font-medium text-white/60 mt-0.5">{zoo.name}</p>
            <p className="text-[10px] text-white/30 mt-0.5">{zoo.description}</p>
          </button>
        ))}
      </div>

      {/* Factor detail — honest empty state: backend exposes zoo counts only */}
      <ChartCard
        title={selectedZoo ? `${selectedZoo} Factors` : "All Factors"}
        subtitle="no factor data — pipeline not wired"
      >
        <div className="text-center py-8">
          <FlaskConical className="w-8 h-8 text-white/10 mx-auto mb-2" />
          <p className="text-sm text-white/30">No factor data — pipeline not wired</p>
          <p className="text-xs text-white/20 mt-1">Backend exposes zoo counts only; per-factor IC/returns and pipeline execution not available</p>
        </div>
      </ChartCard>
    </div>
  );
}

export default function FactorsPage() {
  return (
    <ErrorBoundary>
      <FactorsContent />
    </ErrorBoundary>
  );
}
