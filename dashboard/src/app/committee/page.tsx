"use client";
export const dynamic = "force-dynamic";

import React, { useState, useEffect } from "react";
import { StatusCard } from "@/components/shared/status-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { committeeApi, debateApi } from "@/lib/api-client";
import type { CommitteeDecision, CommitteeStats, AgentVote, CommitteeMember, DebateMode, DebateRunResponse } from "@/lib/api-client";
import { cn, formatPercent, formatDateTime } from "@/lib/utils";
import {
  Brain, Shield, TrendingUp, TrendingDown, RefreshCw, Play,
  AlertTriangle, Vote, BarChart3,
} from "lucide-react";

const QUORUM_THRESHOLD = 3;

function quorumMet(votes: AgentVote[]): boolean {
  return votes.length >= QUORUM_THRESHOLD;
}

const ROLE_BADGE: Record<CommitteeMember["role"], { label: string; variant: "default" | "success" | "warning" | "danger" | "info" }> = {
  Bull: { label: "Bull", variant: "success" },
  Bear: { label: "Bear", variant: "warning" },
  Macro: { label: "Macro", variant: "default" },
  Risk: { label: "Risk Officer", variant: "danger" },
  Exec: { label: "Exec", variant: "info" },
};

function MemberRoster({ members, error, loading }: { members: CommitteeMember[]; error: string | null; loading: boolean }) {
  if (error) {
    return (
      <div className="p-4 rounded-lg bg-red-500/5 border border-red-500/20">
        <p className="text-red-300 text-sm">{error}</p>
        <p className="text-white/40 text-xs mt-1">Committee member roster unavailable — fail-closed.</p>
      </div>
    );
  }
  if (loading) {
    return (
      <div className="flex items-center gap-2 text-white/30 text-sm">
        <RefreshCw className="w-4 h-4 animate-spin" />
        Loading committee roster...
      </div>
    );
  }
  if (members.length === 0) {
    return <p className="text-center py-8 text-white/30 text-sm">No committee members reported.</p>;
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      {members.map((m) => {
        const meta = ROLE_BADGE[m.role as keyof typeof ROLE_BADGE] ?? { label: m.role, variant: "default" as const };
        return (
          <div
            key={m.name}
            className="flex items-center gap-2 px-3 py-2 rounded-lg border bg-white/[0.02] border-white/[0.06]"
          >
            <span className="text-sm font-medium text-white">{m.display_name || m.name}</span>
            <Badge variant={meta.variant} className="text-xs">
              {meta.label}
            </Badge>
            {m.veto && m.role === "Risk" && (
              <span title="Sole veto power">
                <Shield className="w-3 h-3 text-red-400" />
              </span>
            )}
            <span className="text-xs text-white/30">
              {m.liveness && m.liveness !== "not_reported" ? m.liveness : "—"}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function VoteHistoryTable({ items, error, loading }: { items: CommitteeDecision[]; error: string | null; loading: boolean }) {
  if (error) {
    return (
      <div className="p-4 rounded-lg bg-red-500/5 border border-red-500/20">
        <p className="text-red-300 text-sm">{error}</p>
        <p className="text-white/40 text-xs mt-1">Vote-history unavailable — fail-closed.</p>
      </div>
    );
  }
  if (loading) {
    return (
      <div className="flex items-center gap-2 text-white/30 text-sm">
        <RefreshCw className="w-4 h-4 animate-spin" />
        Loading vote history...
      </div>
    );
  }
  if (items.length === 0) {
    return <p className="text-center py-8 text-white/30 text-sm">No vote-history records yet.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-white/[0.06]">
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Symbol</th>
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Decision</th>
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Confidence</th>
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Vote</th>
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Veto</th>
            <th className="pb-2 text-xs font-medium text-white/40 uppercase tracking-wider">Time</th>
          </tr>
        </thead>
        <tbody>
          {items.map((d) => {
            const isVetoed = d.risk_veto;
            const voteText = d.votes.map((v) => v.vote).join("/");
            return (
              <tr key={d.id} className="border-b border-white/[0.03]">
                <td className="py-2 font-mono text-xs text-white/60">{d.symbol}</td>
                <td className="py-2">
                  <Badge variant={d.decision === "BUY" ? "success" : d.decision === "SELL" ? "warning" : "default"}>
                    {d.decision}
                  </Badge>
                </td>
                <td className="py-2 text-white/70">{formatPercent(d.confidence)}</td>
                <td className="py-2 text-white/60">{voteText || "—"}</td>
                <td className="py-2">
                  {isVetoed ? (
                    <Badge variant="danger"><Shield className="w-3 h-3 mr-1" /> RISK</Badge>
                  ) : (
                    <span className="text-white/40">—</span>
                  )}
                </td>
                <td className="py-2 text-xs text-white/40 font-mono">
                  {d.timestamp ? formatDateTime(d.timestamp) : "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function VoteBar({ votes }: { votes: AgentVote[] }) {
  const bull = votes.filter(v => v.vote === "bull").length;
  const bear = votes.filter(v => v.vote === "bear").length;
  const neutral = votes.filter(v => v.vote === "neutral").length;
  const total = votes.length || 1;

  return (
    <div className="flex items-center gap-1 h-2 rounded-full overflow-hidden bg-white/5">
      <div className="h-full bg-emerald-500/80 transition-[width] duration-500" style={{ width: `${(bull / total) * 100}%` }} />
      <div className="h-full bg-red-500/80 transition-[width] duration-500" style={{ width: `${(bear / total) * 100}%` }} />
      <div className="h-full bg-white/20 transition-[width] duration-500" style={{ width: `${(neutral / total) * 100}%` }} />
    </div>
  );
}

function DecisionCard({ d }: { d: CommitteeDecision }) {
  const [expanded, setExpanded] = useState(false);
  const isBuy = d.decision === "BUY";
  const isSell = d.decision === "SELL";
  const isVetoed = d.risk_veto;

  return (
    <div
      role="button"
      tabIndex={0}
      aria-expanded={expanded}
      className={cn(
        "group relative rounded-2xl border transition-[color,background-color,border-color,opacity] duration-300 cursor-pointer overflow-hidden focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-500",
        isVetoed
          ? "bg-red-500/5 border-red-500/20 hover:border-red-500/30"
          : isBuy
            ? "bg-emerald-500/5 border-emerald-500/20 hover:border-emerald-500/30"
            : isSell
              ? "bg-amber-500/5 border-amber-500/20 hover:border-amber-500/30"
              : "bg-white/[0.02] border-white/[0.06] hover:border-white/10",
      )}
      onClick={() => setExpanded(!expanded)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          setExpanded(!expanded);
        }
      }}
    >
      <div className="p-4">
        <div className="flex items-start justify-between mb-3">
          <div className="flex items-center gap-2">
            <Badge variant={isBuy ? "success" : isSell ? "warning" : "default"}>
              {d.decision}
            </Badge>
            <span className="text-xs font-mono text-white/40">{d.symbol}</span>
          </div>
          <div className="flex items-center gap-2">
            {isVetoed && (
              <Badge variant="danger">
                <Shield className="w-3 h-3 mr-1" />
                RISK VETO
              </Badge>
            )}
            <Badge variant={quorumMet(d.votes) ? "success" : "warning"}>
              {quorumMet(d.votes) ? "QUORUM" : "NO QUORUM"}
            </Badge>
            <span className="text-xs text-white/30 font-mono">
              {new Date(d.timestamp).toLocaleTimeString()}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3 mb-3">
          <div className="flex-1">
            <VoteBar votes={d.votes} />
          </div>
          <span className={cn(
            "text-sm font-mono font-medium",
            d.confidence >= 70 ? "text-emerald-400" : d.confidence >= 50 ? "text-amber-400" : "text-white/40",
          )}>
            {formatPercent(d.confidence)}
          </span>
        </div>

        {expanded && (
          <div className="mt-3 pt-3 border-t border-white/[0.06] space-y-2">
            {d.votes.map((v, i) => (
              <div key={i} className="flex items-start gap-2 text-xs">
                <span className={cn(
                  "font-medium min-w-[80px]",
                  v.vote === "bull" ? "text-emerald-400" : v.vote === "bear" ? "text-red-400" : "text-white/40",
                )}>
                  {v.agent}
                </span>
                <span className="text-white/50 flex-1">{v.reasoning}</span>
              </div>
            ))}
            {isVetoed && d.risk_reason && (
              <div className="mt-2 p-2 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300">
                <Shield className="w-3 h-3 inline mr-1" />
                Risk Officer: {d.risk_reason}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function CommitteeContent() {
  const [decisions, setDecisions] = useState<CommitteeDecision[]>([]);
  const [stats, setStats] = useState<CommitteeStats | null>(null);
  const [members, setMembers] = useState<CommitteeMember[]>([]);
  const [voteHistory, setVoteHistory] = useState<CommitteeDecision[]>([]);
  const [loading, setLoading] = useState(true);
  // Per-endpoint failure, kept separate: allSettled never rejects, so a rejected
  // promise used to be invisible and the stat row rendered `?? 0` — a failed read
  // shaped exactly like a council that has decided nothing.
  const [decisionsError, setDecisionsError] = useState<string | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [membersError, setMembersError] = useState<string | null>(null);
  const [voteHistoryError, setVoteHistoryError] = useState<string | null>(null);
  const error = decisionsError || statsError || membersError || voteHistoryError;
  const [debateSymbol, setDebateSymbol] = useState("EURUSD");
  const [debating, setDebating] = useState(false);
  const [debateRun, setDebateRun] = useState<DebateRunResponse | null>(null);
  const [debateError, setDebateError] = useState<string | null>(null);
  const [debateModes, setDebateModes] = useState<DebateMode[]>([]);
  const [debateModesError, setDebateModesError] = useState<string | null>(null);
  const [querySymbol, setQuerySymbol] = useState("");
  const [queryDirection, setQueryDirection] = useState("");
  const [queryMinConfidence, setQueryMinConfidence] = useState(0);
  const [queryResults, setQueryResults] = useState<CommitteeDecision[] | null>(null);
  const [queryLoading, setQueryLoading] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setDecisionsError(null);
    setStatsError(null);
    setMembersError(null);
    setVoteHistoryError(null);
    const [d, s, m, v] = await Promise.allSettled([
      committeeApi.listDecisions(50),
      committeeApi.getStats(),
      committeeApi.getMembers(),
      committeeApi.getVoteHistory(50),
    ]);
    if (d.status === "fulfilled") setDecisions(d.value);
    else {
      setDecisions([]);
      setDecisionsError(
        `/api/council/list — ${d.reason instanceof Error ? d.reason.message : String(d.reason)}`,
      );
    }
    if (s.status === "fulfilled") setStats(s.value);
    else {
      setStats(null);
      setStatsError(
        `/api/council/stats — ${s.reason instanceof Error ? s.reason.message : String(s.reason)}`,
      );
    }
    if (m.status === "fulfilled") setMembers(m.value.members);
    else {
      setMembers([]);
      setMembersError(
        `/api/council/members — ${m.reason instanceof Error ? m.reason.message : String(m.reason)}`,
      );
    }
    if (v.status === "fulfilled") setVoteHistory(v.value);
    else {
      setVoteHistory([]);
      setVoteHistoryError(
        `/api/council/vote-history — ${v.reason instanceof Error ? v.reason.message : String(v.reason)}`,
      );
    }
    setLoading(false);
  };

  useEffect(() => { loadData(); }, []);

  const loadDebateModes = async () => {
    setDebateModesError(null);
    try {
      setDebateModes(await debateApi.listModes());
    } catch (e) {
      setDebateModes([]);
      setDebateModesError(`/api/debate/list — ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  useEffect(() => { loadDebateModes(); }, []);

  const runQuery = async () => {
    setQueryLoading(true);
    setQueryError(null);
    try {
      const rows = await committeeApi.queryDecisions({
        symbol: querySymbol.trim() || undefined,
        direction: queryDirection || undefined,
        minConfidence: queryMinConfidence > 0 ? queryMinConfidence : undefined,
        limit: 50,
      });
      setQueryResults(rows);
    } catch (e) {
      setQueryResults(null);
      setQueryError(`/api/council/query — ${e instanceof Error ? e.message : String(e)}`);
    }
    setQueryLoading(false);
  };

  const runDebate = async () => {
    setDebating(true);
    setDebateError(null);
    setDebateRun(null);
    try {
      const result = await committeeApi.runDebate({ symbol: debateSymbol });
      setDebateRun(result);
    } catch (e) {
      setDebateError(e instanceof Error ? e.message : "Debate failed");
    }
    setDebating(false);
  };

  if (loading) return <LoadingSkeleton variant="page" />;
  if (error) return (
    <div className="space-y-6">
      <div className="flex flex-col items-center justify-center py-12 text-center" role="alert">
        <AlertTriangle className="w-10 h-10 text-amber-400 mb-3" />
        <p className="text-sm text-white/50">Backend unavailable — {error}</p>
        <Button onClick={loadData} variant="ghost" size="sm" className="mt-3">
          <RefreshCw className="w-4 h-4 mr-2" />
          Retry
        </Button>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-white">Committee</h2>
          <p className="text-sm text-white/40 mt-1">Per-pair agent voting &amp; risk veto</p>
        </div>
        <Button onClick={loadData} variant="ghost" size="sm">
          <RefreshCw className="w-4 h-4 mr-2" />
          Refresh
        </Button>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
        <StatusCard title="Decisions" value={stats?.total_decisions ?? "—"} icon={<BarChart3 className="w-4 h-4" />} format="text" />
        <StatusCard title="BUY" value={stats?.buy_count ?? "—"} icon={<TrendingUp className="w-4 h-4" />} variant={stats ? "success" : "default"} format="text" />
        <StatusCard title="SELL" value={stats?.sell_count ?? "—"} icon={<TrendingDown className="w-4 h-4" />} variant={stats ? "warning" : "default"} format="text" />
        <StatusCard title="Avg Confidence" value={typeof stats?.avg_confidence === "number" ? `${Math.round(stats.avg_confidence * 100)}%` : "—"} icon={<Brain className="w-4 h-4" />} format="text" />
        <StatusCard title="Risk Vetoes" value={stats?.risk_veto_count ?? "—"} icon={<Shield className="w-4 h-4" />} variant={stats ? "danger" : "default"} format="text" />
        <StatusCard title="Quorum Met" value={decisions.length > 0 ? `${decisions.filter((d) => quorumMet(d.votes)).length}/${decisions.length}` : "—"} icon={<Vote className="w-4 h-4" />} variant={decisions.length > 0 ? "success" : "default"} format="text" />
      </div>

      {/* Run Debate */}
      <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Play className="w-4 h-4 text-emerald-400" />
            <span className="text-sm font-medium text-white">Run Committee Debate</span>
          </div>
          <input
            type="text"
            aria-label="Debate symbol"
            value={debateSymbol}
            onChange={(e) => setDebateSymbol(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white font-mono focus:outline-none focus:border-emerald-500/50 w-32"
            placeholder="Symbol"
          />
          <Button onClick={runDebate} disabled={debating} size="sm">
            {debating ? "Debating..." : "Run"}
          </Button>
        </div>
        {debateError && (
          <div role="alert" className="mt-3 p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-300">
            {debateError}
          </div>
        )}
        {debateRun && (
          <div className="mt-3 p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            {debateRun.result ? (
              <>
                <div className="flex flex-wrap items-center gap-2 mb-2">
                  <Badge variant={/BULL/i.test(debateRun.result.investment_verdict) ? "success" : /BEAR/i.test(debateRun.result.investment_verdict) ? "warning" : "default"}>
                    {debateRun.result.investment_verdict || "—"}
                  </Badge>
                  <span className="text-xs text-white/40 font-mono">{debateRun.result.symbol}</span>
                  <span className="text-xs text-white/50">risk: {debateRun.result.risk_level || "—"}</span>
                  <span className="text-xs text-white/50">size: {typeof debateRun.result.approved_size_pct === "number" ? debateRun.result.approved_size_pct.toFixed(2) : "—"}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs text-white/50">
                  <span>Bull score: {typeof debateRun.result.bull_score === "number" ? debateRun.result.bull_score.toFixed(2) : "—"}</span>
                  <span>Bear score: {typeof debateRun.result.bear_score === "number" ? debateRun.result.bear_score.toFixed(2) : "—"}</span>
                </div>
                {debateRun.result.key_factors?.length ? (
                  <ul className="mt-2 space-y-1 text-xs text-white/50 list-disc list-inside">
                    {debateRun.result.key_factors.map((f, i) => <li key={i}>{f}</li>)}
                  </ul>
                ) : null}
                {debateRun.result.conditions?.length ? (
                  <p className="mt-2 text-xs text-white/40">Conditions: {debateRun.result.conditions.join("; ")}</p>
                ) : null}
              </>
            ) : (
              <div className="text-xs text-white/50">
                Debate status: <span className="font-mono text-white/70">{debateRun.status}</span>
                {debateRun.hint ? <> — {debateRun.hint}</> : null}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Debate Modes */}
      <div>
        <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Debate Modes</h2>
        {debateModesError ? (
          <div role="alert" className="p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-300">{debateModesError}</div>
        ) : debateModes.length === 0 ? (
          <p className="text-xs text-white/30">No debate modes reported by /api/debate/list — availability is UNKNOWN, not absent.</p>
        ) : (
          <div className="grid gap-2 md:grid-cols-3">
            {debateModes.map((m) => (
              <div key={m.id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm text-white">{m.name || m.id}</span>
                  <Badge variant={m.status === "available" ? "success" : "default"}>{m.status}</Badge>
                </div>
                <p className="text-xs text-white/40 mt-1">{m.description || "No description reported."}</p>
                <p className="text-[10px] text-white/30 font-mono mt-1">{m.type || m.id}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Council Query */}
      <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-white">Query Council Decisions</span>
          <input
            type="text"
            value={querySymbol}
            onChange={(e) => setQuerySymbol(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white font-mono focus:outline-none focus:border-emerald-500/50 w-28"
            placeholder="Symbol"
          />
          <select
            value={queryDirection}
            onChange={(e) => setQueryDirection(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white focus:outline-none focus:border-emerald-500/50"
          >
            <option value="">Any direction</option>
            <option value="BUY">BUY</option>
            <option value="SELL">SELL</option>
            <option value="HOLD">HOLD</option>
            <option value="NO_TRADE">NO_TRADE</option>
          </select>
          <label className="flex items-center gap-2 text-xs text-white/50">
            Min confidence
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={queryMinConfidence}
              onChange={(e) => setQueryMinConfidence(Number(e.target.value))}
              className="px-2 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm text-white w-20"
            />
          </label>
          <Button onClick={runQuery} disabled={queryLoading} size="sm" variant="ghost">
            {queryLoading ? "Querying..." : "Query"}
          </Button>
        </div>
        {queryError ? (
          <div role="alert" className="mt-3 p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-300">{queryError}</div>
        ) : queryResults === null ? (
          <p className="mt-3 text-xs text-white/30">No query run yet.</p>
        ) : queryResults.length === 0 ? (
          <p className="mt-3 text-xs text-white/30">No council decisions matched this query.</p>
        ) : (
          <div className="mt-3 space-y-2">
            <p className="text-xs text-white/40">{queryResults.length} matching decision(s)</p>
            {queryResults.map((d) => <DecisionCard key={`query-${d.id}`} d={d} />)}
          </div>
        )}
      </div>

      {/* Committee Roster */}
      <div>
        <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Committee Roster</h2>
        <MemberRoster members={members} error={membersError} loading={loading} />
      </div>

      {/* Vote History */}
      <div>
        <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Vote History</h2>
        <VoteHistoryTable items={voteHistory} error={voteHistoryError} loading={loading} />
      </div>

      {/* Decisions */}
      <div>
        <h2 className="text-sm font-medium text-white/40 uppercase tracking-wider mb-3">Recent Decisions</h2>
        <div className="grid gap-3">
          {decisions.length === 0 ? (
            <div className="text-center py-12 text-white/30 text-sm">
              No committee decisions yet. Start the daemon to generate decisions.
            </div>
          ) : (
            decisions.map((d) => <DecisionCard key={d.id} d={d} />)
          )}
        </div>
      </div>
    </div>
  );
}

export default function CommitteePage() {
  return (
    <ErrorBoundary>
      <CommitteeContent />
    </ErrorBoundary>
  );
}
