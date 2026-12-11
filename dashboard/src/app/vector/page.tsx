"use client";
export const dynamic = "force-dynamic";
import React, { useCallback, useEffect, useState } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { apiRequest } from "@/lib/api-client";
import { AlertCircle, Box, Grid3x3, RefreshCw } from "lucide-react";

type Mispricing = { d: number; threshold: number; is_trigger: boolean; reason?: string };
type VectorStatus = {
  manifold: Record<string, number[]>;
  mispricing: Record<string, Mispricing>;
  warming_up?: boolean;
  p0_source?: string;
  history_len?: number;
  // vector.py:70 — a crash inside the handler is swallowed and returned as a 200
  // carrying only `error` plus two empty dicts. Treating that as a healthy idle
  // engine is exactly the "failure shaped like good news" bug.
  error?: string;
};

export default function VectorPage() {
  const [data, setData] = useState<VectorStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const next = await apiRequest<VectorStatus>("/api/vector/status");
      // The backend's own 200-with-error path (vector.py:69-70) lands here.
      if (typeof next.error === "string" && next.error) {
        setError(next.error);
        setData(null);
      } else {
        setError(null);
        setData(next);
      }
    } catch (e) {
      // Previously `.catch(() => {})`: data stayed null and the page said
      // "No mispricing — waiting.", which is indistinguishable from a healthy idle
      // engine. Backend-down must not read as waiting.
      setError(e instanceof Error ? e.message : String(e));
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const warmingUp = data?.warming_up === true;
  const historyLen = data?.history_len;
  return (
    <div className="space-y-4 animate-slide-up">
      <h2 className="text-xl font-bold text-white flex items-center gap-2"><Box className="w-5 h-5 text-purple-400" /> Vector Manifold 3D</h2>
      <p className="text-sm text-white/40">P=xî+yĵ+zk • PointYEN/CHF/CAD • d=||P-P0|| • CADJPY/√2 • grid 0.05σ eigenvector hedged</p>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2">
          <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="text-sm text-red-300">/api/vector/status did not return manifold data — {error}</p>
            <p className="text-xs text-red-300/60 mt-1">
              Nothing below is measured. The backend returns 503 when MT5 is offline
              and returns HTTP 200 with an <span className="font-mono">error</span> field
              when it throws, so both failure modes are shown here rather than rendered
              as an idle engine waiting for mispricing.
            </p>
          </div>
          <button
            onClick={() => { setLoading(true); load(); }}
            className="text-[10px] text-red-300/80 hover:text-red-200 flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} /> Retry
          </button>
        </div>
      )}

      {warmingUp && (
        // vector.py:46 flips warming_up at len(_history) < 2 — NOT at 20. 20 is only
        // the deque maxlen (vector.py:19-20), so the old "(n/20)" counter was a
        // threshold the backend never applies.
        <p className="text-sm text-amber-300/90">
          Warming up ({typeof historyLen === "number" ? historyLen : "—"}/2) — the engine
          needs 2 manifold snapshots before p0 can be a rolling mean rather than the
          current snapshot. Backend condition: <span className="font-mono">len(_history) &lt; 2</span> (vector.py:46).
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard title="Manifold Points" subtitle={data?.p0_source ? `3D projection (x USD, y EUR, z EURUSD) • p0=${data.p0_source} • n=${historyLen ?? "—"}` : "3D projection (x USD, y EUR, z EURUSD)"}>
          {data ? (
            Object.keys(data.manifold).length === 0
              ? <p className="text-white/30 text-sm">No manifold points returned.</p>
              : Object.entries(data.manifold).map(([k, v]) => (
                <div key={k} className="flex justify-between py-1 text-xs font-mono"><span className="text-white/50">{k}</span><span className="text-white/70">{v.map(x=>x.toFixed(4)).join(", ")}</span></div>
              ))
          ) : (
            <p className="text-white/30 text-sm">
              {error
                ? "Manifold not measured — /api/vector/status failed (see above)."
                : "Loading /api/vector/status…"}
            </p>
          )}
        </ChartCard>
        <ChartCard title="Euclidean Mispricing" subtitle="d > threshold (box merah)">
          {data ? (
            Object.keys(data.mispricing).length === 0
              ? <p className="text-white/30 text-sm">No mispricing rows returned.</p>
              : Object.entries(data.mispricing).map(([k, v]) => (
                <div key={k} className="flex justify-between py-1 text-xs" title={v.reason ?? (warmingUp ? "warming up" : "ok")}><span className="text-white/50">{k}</span><span className={v.is_trigger?"text-red-400":"text-emerald-400"}>d={v.d.toFixed(4)} thr={v.threshold.toFixed(4)} {v.is_trigger?"TRIGGER":"OK"}{v.reason ? ` • ${v.reason}` : ""}</span></div>
              ))
          ) : (
            <p className="text-white/30 text-sm">
              {error
                ? "Mispricing not measured — /api/vector/status failed (see above)."
                : "Loading /api/vector/status…"}
            </p>
          )}
        </ChartCard>
      </div>
      <ChartCard title="Grid Executor" subtitle="0.05σ limit mesh eigenvector hedged">
        <div className="flex items-center gap-2 text-xs text-white/40"><Grid3x3 className="w-4 h-4" /> Grid 0.05 pip • eigenvector diagonal merah-hijau • hedged</div>
      </ChartCard>
    </div>
  );
}
