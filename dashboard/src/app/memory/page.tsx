"use client";
export const dynamic = "force-dynamic";

import React from "react";
import { ErrorBoundary } from "@/components/shared/error-boundary";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { memoryApi } from '@/lib/api-client';
import type {
  MemoryEntry, MemoryEntryType, MemoryListResponse, MemoryGraphResponse,
  MemoryCategoriesResponse, MemoryVectorResponse,
} from '@/lib/api-client';
import { useEffect, useState } from 'react';

function MemoryContent() {
  const [entries, setEntries] = useState<MemoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [storeKey, setStoreKey] = useState('');
  const [storeType, setStoreType] = useState<MemoryEntryType>('knowledge');
  const [storeContent, setStoreContent] = useState('');
  const [storeMsg, setStoreMsg] = useState<string | null>(null);
  const [listData, setListData] = useState<MemoryListResponse | null>(null);
  const [graph, setGraph] = useState<MemoryGraphResponse | null>(null);
  const [categories, setCategories] = useState<MemoryCategoriesResponse | null>(null);
  const [surfaceError, setSurfaceError] = useState<string | null>(null);
  const [collection, setCollection] = useState("general");
  const [vectorQuery, setVectorQuery] = useState("");
  const [vector, setVector] = useState<MemoryVectorResponse | null>(null);
  const [vectorError, setVectorError] = useState<string | null>(null);
  const [entityName, setEntityName] = useState("");
  const [entityType, setEntityType] = useState("symbol");
  const [relSource, setRelSource] = useState("");
  const [relTarget, setRelTarget] = useState("");
  const [relType, setRelType] = useState("correlated_with");
  const [writeMsg, setWriteMsg] = useState<string | null>(null);

  useEffect(() => {
    memoryApi.search('')
      .then(res => { setEntries(res.entries); setLoading(false); })
      .catch(err => { setError(err.message); setLoading(false); });
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [l, g, c] = await Promise.allSettled([
        memoryApi.list(), memoryApi.graph(), memoryApi.categories(),
      ]);
      if (cancelled) return;
      if (l.status === "fulfilled") setListData(l.value);
      if (g.status === "fulfilled") setGraph(g.value);
      if (c.status === "fulfilled") setCategories(c.value);
      const failures = [l, g, c].filter((r) => r.status === "rejected")
        .map((r) => (r as PromiseRejectedResult).reason instanceof Error
          ? (r as PromiseRejectedResult).reason.message
          : String((r as PromiseRejectedResult).reason));
      setSurfaceError(failures.length ? failures.join(" · ") : null);
    })();
    return () => { cancelled = true; };
  }, []);

  const filtered = entries.filter(m => (filter === 'all' || m.type === filter) && m.content.toLowerCase().includes(searchQuery.toLowerCase()));

  if (loading) return <div className="relative z-10"><p className="text-white/40">Loading memory entries...</p></div>;
  if (error) return <div className="relative z-10"><p className="text-red-400">Error: {error}</p></div>;

  const typeColors: Record<string, string> = {
    knowledge: 'bg-purple-500/20 text-purple-400',
    session: 'bg-cyan-500/20 text-cyan-400',
    vector: 'bg-emerald-500/20 text-emerald-400',
    condenser: 'bg-amber-500/20 text-amber-400',
    paging: 'bg-red-500/20 text-red-400',
  };

  return (
    <div className="relative z-10 space-y-6">
        <div className="flex items-center gap-4">
          <input type="text" aria-label="Search memory" placeholder="Search memory..." value={searchQuery} onChange={e => setSearchQuery(e.target.value)}
            className="bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white text-sm flex-1 max-w-md focus:outline-none focus:border-cyan-500/50" />
          <div className="flex gap-2">
            {['all', 'knowledge', 'session', 'vector', 'condenser'].map(t => (
              <button key={t} onClick={() => setFilter(t)}
                className={`px-3 py-1 rounded-lg text-xs ${filter === t ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30' : 'bg-white/5 text-white/40 border border-white/10'}`}>
                {t}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="col-span-2 space-y-3">
            {filtered.map(entry => (
              <Card key={entry.id}>
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] px-2 py-0.5 rounded-full ${typeColors[entry.type] || 'bg-white/10 text-white/40'}`}>{entry.type}</span>
                      <span className="text-white/60 text-sm font-mono">{entry.key}</span>
                    </div>
                    <span className="text-white/30 text-[10px]">Relevance: {entry.relevance ?? "—"}</span>
                  </div>
                  <p className="text-white/50 text-xs leading-relaxed">{entry.content}</p>
                  <div className="text-white/20 text-[10px]">{entry.timestamp ? new Date(entry.timestamp).toLocaleString() : "—"}</div>
                </div>
              </Card>
            ))}
          </div>

          {/* Store Memory Panel */}
          <Card className="sticky top-20">
            <div className="px-4 pt-4 pb-2">
              <h3 className="text-sm font-medium text-white/70">Store Memory</h3>
            </div>
            <div className="px-4 pb-4 space-y-4">
              <div>
                <label htmlFor="memory-key" className="text-white/40 text-xs block mb-1">Key</label>
                <input id="memory-key" type="text" value={storeKey} onChange={e => setStoreKey(e.target.value)} className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-cyan-500/50" />
              </div>
              <div>
                <label htmlFor="memory-type" className="text-white/40 text-xs block mb-1">Type</label>
                <select id="memory-type" value={storeType}               onChange={e => setStoreType(e.target.value as MemoryEntryType)} className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
                  <option value="knowledge">Knowledge</option>
                  <option value="session">Session</option>
                  <option value="vector">Vector</option>
                  <option value="condenser">Condenser</option>
                </select>
              </div>
              <div>
                <label htmlFor="memory-content" className="text-white/40 text-xs block mb-1">Content</label>
                <textarea id="memory-content" value={storeContent} onChange={e => setStoreContent(e.target.value)} className="w-full h-24 bg-white/5 border border-white/10 rounded-lg p-2 text-white text-xs focus:outline-none focus:border-cyan-500/50" />
              </div>
              <button onClick={async () => {
                  if (!storeKey.trim() || !storeContent.trim()) {
                    setStoreMsg("Key and content are required");
                    return;
                  }
                  setStoreMsg("Storing...");
                  try {
                    await memoryApi.store({ key: storeKey, type: storeType, content: storeContent });
                    setStoreMsg("✓ Stored successfully");
                    setStoreKey(''); setStoreContent('');
                    const res = await memoryApi.search('');
                    setEntries(res.entries);
                  } catch (e) {
                    setStoreMsg(`✗ ${e instanceof Error ? e.message : "Store failed"}`);
                  }
                  setTimeout(() => setStoreMsg(null), 4000);
                }}
                className="w-full py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium transition">
                Store
              </button>
              {storeMsg && <p className="text-[11px] text-center text-white/50">{storeMsg}</p>}
            </div>
          </Card>
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-white/70">Knowledge Surface</h3>
            <span className="text-[10px] text-white/30 font-mono">
              /api/memory/list · /graph · /knowledge/categories · /vector/&lt;collection&gt;/search
            </span>
          </div>
          {surfaceError && (
            <div role="alert" className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-300">
              {surfaceError}
            </div>
          )}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Card><div className="p-3"><p className="text-[10px] uppercase text-white/30">Listed entries</p><p className="text-white/70 font-mono text-sm mt-1">{listData?.total ?? "—"}</p></div></Card>
            <Card><div className="p-3"><p className="text-[10px] uppercase text-white/30">Vector documents</p><p className="text-white/70 font-mono text-sm mt-1">{listData?.stats.vector_store?.total_documents ?? "—"}</p></div></Card>
            <Card><div className="p-3"><p className="text-[10px] uppercase text-white/30">Graph entities</p><p className="text-white/70 font-mono text-sm mt-1">{graph?.stats.entity_count ?? "—"}</p></div></Card>
            <Card><div className="p-3"><p className="text-[10px] uppercase text-white/30">Graph relationships</p><p className="text-white/70 font-mono text-sm mt-1">{graph?.stats.relationship_count ?? "—"}</p></div></Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <Card>
              <div className="p-3">
                <p className="text-xs text-white/50 mb-2">Knowledge categories</p>
                {!categories || categories.categories.length === 0 ? (
                  <p className="text-[11px] text-white/30">No categories — the knowledge base answered empty.</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {categories.categories.map((c) => (
                      <span key={c.name} className="text-[10px] font-mono px-2 py-1 rounded bg-white/5 text-white/60">
                        {c.name} <span className="text-cyan-400/70">{c.count}</span>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </Card>
            <Card>
              <div className="p-3 space-y-2">
                <p className="text-xs text-white/50">Vector search</p>
                <div className="flex gap-2">
                  <input aria-label="Vector collection" value={collection} onChange={(e) => setCollection(e.target.value)}
                    placeholder="collection" className="w-28 bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                  <input aria-label="Vector query" value={vectorQuery} onChange={(e) => setVectorQuery(e.target.value)}
                    placeholder="query" className="flex-1 bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                  <button onClick={async () => {
                      setVectorError(null);
                      try { setVector(await memoryApi.vectorSearch(collection, vectorQuery)); }
                      catch (e) { setVector(null); setVectorError(e instanceof Error ? e.message : "Vector search failed"); }
                    }}
                    className="px-3 py-1 rounded bg-cyan-600/70 hover:bg-cyan-500 text-white text-xs">Search</button>
                </div>
                {vectorError && <p className="text-[11px] text-amber-300">{vectorError}</p>}
                {vector && (
                  <p className="text-[11px] text-white/40">
                    {vector.total} result(s) from <span className="font-mono text-white/60">{vector.collection}</span>
                    {vector.results[0] ? ` · top: ${vector.results[0].content.slice(0, 90)}` : ""}
                  </p>
                )}
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <Card>
              <div className="p-3">
                <p className="text-xs text-white/50 mb-2">Top entities</p>
                {!graph || graph.top_entities.length === 0 ? (
                  <p className="text-[11px] text-white/30">No entities — the graph is empty, not ranked zero.</p>
                ) : (
                  <table className="w-full text-[11px]">
                    <thead><tr className="text-left text-white/30"><th className="pb-1">Name</th><th>Type</th><th>Degree</th></tr></thead>
                    <tbody>
                      {graph.top_entities.map((e) => (
                        <tr key={e.id} className="border-t border-white/[0.04]">
                          <td className="py-1 font-mono text-white/60">{e.name}</td>
                          <td className="text-white/40">{e.type}</td>
                          <td className="font-mono text-white/50">{e.degree ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </Card>
            <Card>
              <div className="p-3">
                <p className="text-xs text-white/50 mb-2">Recent relationships</p>
                {!graph || graph.recent_relationships.length === 0 ? (
                  <p className="text-[11px] text-white/30">No relationships recorded.</p>
                ) : (
                  <ul className="space-y-1 text-[11px] font-mono">
                    {graph.recent_relationships.map((r) => (
                      <li key={r.id} className="text-white/50">
                        {r.source} <span className="text-cyan-400/60">—{r.type}→</span> {r.target}
                        <span className="text-white/25"> w={r.weight ?? "—"}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          </div>

          <Card>
            <div className="p-3 space-y-2">
              <p className="text-xs text-white/50">Graph writes</p>
              <div className="flex flex-wrap gap-2">
                <input aria-label="Entity name" value={entityName} onChange={(e) => setEntityName(e.target.value)}
                  placeholder="entity name" className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                <select aria-label="Entity type" value={entityType} onChange={(e) => setEntityType(e.target.value)}
                  className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white">
                  {["symbol", "strategy", "concept", "pattern", "event"].map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
                <button onClick={async () => {
                    if (!entityName.trim()) { setWriteMsg("Entity name is required"); return; }
                    try {
                      const r = await memoryApi.addEntity(entityName.trim(), entityType);
                      setWriteMsg(`Entity ${r.name} → ${r.id} (${r.status})`);
                      setEntityName("");
                      setGraph(await memoryApi.graph());
                    } catch (e) { setWriteMsg(`Entity failed: ${e instanceof Error ? e.message : String(e)}`); }
                  }}
                  className="px-3 py-1 rounded bg-emerald-600/70 hover:bg-emerald-500 text-white text-xs">Add entity</button>
              </div>
              <div className="flex flex-wrap gap-2">
                <input aria-label="Relation source id" value={relSource} onChange={(e) => setRelSource(e.target.value)}
                  placeholder="source id" className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                <input aria-label="Relation target id" value={relTarget} onChange={(e) => setRelTarget(e.target.value)}
                  placeholder="target id" className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                <input aria-label="Relation type" value={relType} onChange={(e) => setRelType(e.target.value)}
                  placeholder="relation type" className="bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white" />
                <button onClick={async () => {
                    if (!relSource.trim() || !relTarget.trim()) { setWriteMsg("Source and target ids are required"); return; }
                    try {
                      const r = await memoryApi.addRelationship(relSource.trim(), relTarget.trim(), relType);
                      setWriteMsg(`Relationship ${r.id ?? "created"} (${r.status ?? "unknown"})`);
                      setRelSource(""); setRelTarget("");
                      setGraph(await memoryApi.graph());
                    } catch (e) { setWriteMsg(`Relationship failed: ${e instanceof Error ? e.message : String(e)}`); }
                  }}
                  className="px-3 py-1 rounded bg-cyan-600/70 hover:bg-cyan-500 text-white text-xs">Add relationship</button>
              </div>
              {writeMsg && <p className="text-[11px] font-mono text-white/50">{writeMsg}</p>}
              <p className="text-[10px] text-white/25">
                Graph writes touch the local knowledge graph only; they never reach a broker or the execution path.
              </p>
            </div>
          </Card>
        </div>
      </div>

  );
}

export default function MemoryPage() {
  return (
    <ErrorBoundary>
      <MemoryContent />
    </ErrorBoundary>
  );
}
