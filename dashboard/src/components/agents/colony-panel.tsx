"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Network, Play, Plus, RefreshCw } from "lucide-react";
import { colonyApi } from "@/lib/api-client";
import type { Colony, ColonySystemStatus } from "@/lib/api-client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/**
 * Colony orchestration, folded into /agents.
 *
 * It used to be a standalone route that duplicated the agent roster and
 * reported an "Idle/Live" badge from a truthy list. This panel reports only
 * what the colony API returned: an unreachable endpoint is an unverified
 * state, not an empty colony list.
 */
export function ColonyPanel() {
  const [colonies, setColonies] = useState<Colony[] | null>(null);
  const [system, setSystem] = useState<ColonySystemStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [targetId, setTargetId] = useState("");
  const [task, setTask] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [list, status] = await Promise.allSettled([
      colonyApi.list(),
      colonyApi.status(),
    ]);
    if (list.status === "fulfilled") setColonies(list.value);
    else {
      setColonies(null);
      setError(list.reason instanceof Error ? list.reason.message : "colony list unavailable");
    }
    setSystem(status.status === "fulfilled" ? status.value : null);
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async () => {
    const name = newName.trim();
    if (!name) return;
    setBusy(true);
    setNotice(null);
    try {
      await colonyApi.create({ name });
      setNewName("");
      setNotice("Colony created.");
      await load();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Create failed.");
    } finally {
      setBusy(false);
    }
  };

  const dispatch = async () => {
    const id = targetId || colonies?.[0]?.id;
    if (!id || !task.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const res = await colonyApi.runTask(id, task.trim());
      setNotice(res.result || "Task accepted.");
      setTask("");
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Task dispatch failed.");
    } finally {
      setBusy(false);
    }
  };

  const selected = targetId || colonies?.[0]?.id || "";
  const active = colonies?.filter((c) => c.status === "active").length;

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Network className="w-4 h-4 text-[#FFA500]" />
            Agent Colonies
          </h3>
          <p className="text-xs text-white/35 mt-0.5">
            {colonies === null
              ? "Colony state unverified"
              : `${colonies.length} colonies · ${active ?? 0} active`}
            {system ? ` · engine ${system.engine_available ? "available" : "unavailable"}` : " · engine status not reported"}
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => void load()}
          disabled={loading}
          aria-label="Refresh colonies"
        >
          <RefreshCw className={cn("w-3.5 h-3.5", loading && "animate-spin")} />
        </Button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-md border border-[rgba(239,68,68,0.28)] bg-[rgba(239,68,68,0.08)] px-3 py-2">
          <AlertTriangle className="w-4 h-4 shrink-0 text-[#EF4444]" />
          <p className="flex-1 text-xs text-[#EF4444]">Colony API unavailable — {error}</p>
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-3">
        <Card padding="sm" className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.08em] text-white/35">Workers</span>
          <span className="font-mono text-sm text-white/80">{system?.total_workers ?? "—"}</span>
        </Card>
        <Card padding="sm" className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.08em] text-white/35">Tasks dispatched</span>
          <span className="font-mono text-sm text-white/80">{system?.total_tasks_dispatched ?? "—"}</span>
        </Card>
        <Card padding="sm" className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.08em] text-white/35">Agent types</span>
          <span className="font-mono text-sm text-white/80">{system?.available_agent_types.length ?? "—"}</span>
        </Card>
      </div>

      <div className="grid gap-3 lg:grid-cols-5">
        <Card padding="md" className="lg:col-span-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-[10px] uppercase tracking-[0.08em] text-white/35">Colonies</p>
            <Badge variant={error ? "danger" : colonies === null ? "warning" : "default"}>
              {error ? "unverified" : colonies === null ? "loading" : "reported"}
            </Badge>
          </div>
          {colonies === null ? (
            <p className="py-6 text-center text-xs text-white/30">
              {loading ? "Reading colony list…" : "Colony list could not be read."}
            </p>
          ) : colonies.length === 0 ? (
            <p className="py-6 text-center text-xs text-white/30">
              No colonies are registered on this instance.
            </p>
          ) : (
            <ul className="divide-y divide-white/[0.06]">
              {colonies.map((colony) => (
                <li key={colony.id} className="flex items-center gap-3 py-2">
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      colony.status === "active" ? "bg-[#10B981]" : "bg-[#FFA500]",
                    )}
                  />
                  <span className="min-w-0 flex-1 truncate text-xs text-white/75">{colony.name}</span>
                  <span className="font-mono text-[10px] text-white/35">
                    {colony.agents}/{colony.capacity}
                  </span>
                  <span className="w-10 text-right font-mono text-[10px] text-white/50">
                    {colony.health}%
                  </span>
                  <Badge variant={colony.status === "active" ? "success" : "warning"}>{colony.status}</Badge>
                </li>
              ))}
            </ul>
          )}
          <div className="flex gap-2 border-t border-white/[0.06] pt-3">
            <Input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void create();
              }}
              placeholder="New colony name"
              aria-label="New colony name"
            />
            <Button variant="glow" size="sm" onClick={() => void create()} disabled={busy || !newName.trim()}>
              <Plus className="mr-1 h-3.5 w-3.5" /> Create
            </Button>
          </div>
        </Card>

        <Card padding="md" className="lg:col-span-2 space-y-2">
          <p className="text-[10px] uppercase tracking-[0.08em] text-white/35">Dispatch task</p>
          <select
            value={selected}
            onChange={(e) => setTargetId(e.target.value)}
            aria-label="Target colony"
            className="h-9 w-full rounded-sm border border-white/[0.08] bg-white/[0.04] px-2 text-xs text-white/70 focus:border-[#FFA500]/40 focus:outline-none"
          >
            {!colonies?.length && <option value="">No colony available</option>}
            {colonies?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <Input
            value={task}
            onChange={(e) => setTask(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void dispatch();
            }}
            placeholder="Task to dispatch"
            aria-label="Task to dispatch"
          />
          <Button
            variant="secondary"
            size="sm"
            className="w-full"
            onClick={() => void dispatch()}
            disabled={busy || !task.trim() || !selected}
          >
            <Play className="mr-1 h-3 w-3" /> Run task
          </Button>
          {notice && <p className="break-words font-mono text-[10px] text-white/45">{notice}</p>}
        </Card>
      </div>
    </section>
  );
}
