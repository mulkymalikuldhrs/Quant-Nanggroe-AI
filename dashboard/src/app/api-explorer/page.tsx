"use client";
export const dynamic = "force-dynamic";

/**
 * API Explorer — the completeness guarantee for the operator surface.
 *
 * Every route FastAPI exposes appears here because this page reads
 * `/openapi.json` rather than a hand-maintained list. Dedicated pages remain
 * the primary UI; this is the reachable fallback for routes that do not yet
 * have one, so "the backend can do it but the UI cannot reach it" stops being
 * true. Mutating methods are labelled; the backend still enforces auth, role,
 * and every execution gate.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, Play, RefreshCw, Search } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { clientApiKey } from "@/lib/api-client";

interface Operation {
  method: string;
  path: string;
  summary: string;
  tags: string[];
  parameters: Array<{
    name: string;
    in: string;
    required: boolean;
    schema?: { type?: string };
  }>;
  hasBody: boolean;
}

interface OpenApiDoc {
  paths?: Record<string, Record<string, unknown>>;
}

const MUTATING: Record<string, true> = { POST: true, PUT: true, PATCH: true, DELETE: true };
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"] as const;

function operationsFrom(doc: OpenApiDoc): Operation[] {
  const out: Operation[] = [];
  for (const [path, value] of Object.entries(doc.paths ?? {})) {
    for (const method of METHODS) {
      const raw = (value as Record<string, unknown>)[method.toLowerCase()];
      if (!raw || typeof raw !== "object") continue;
      const op = raw as Record<string, unknown>;
      const params = Array.isArray(op.parameters)
        ? (op.parameters as Array<Record<string, unknown>>).map((p) => ({
            name: String(p.name ?? ""),
            in: String(p.in ?? ""),
            required: p.required === true,
            schema: (p.schema ?? {}) as { type?: string },
          }))
        : [];
      out.push({
        method,
        path,
        summary: String(op.summary ?? ""),
        tags: Array.isArray(op.tags) ? op.tags.map(String) : [],
        parameters: params,
        hasBody: !!op.requestBody,
      });
    }
  }
  return out.sort((a, b) => a.path.localeCompare(b.path) || a.method.localeCompare(b.method));
}

export default function ApiExplorerPage() {
  const [doc, setDoc] = useState<OpenApiDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Operation | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [body, setBody] = useState("{}");
  const [result, setResult] = useState<{ status: number; ms: number; body: string } | null>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    try {
      const key = clientApiKey();
      const response = await fetch("/openapi.json", {
        headers: key ? { Authorization: `ApiKey ${key}` } : {},
        cache: "no-store",
      });
      if (!response.ok) throw new Error(`schema ${response.status}`);
      setDoc((await response.json()) as OpenApiDoc);
      setError(null);
    } catch (e) {
      setDoc(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const key = clientApiKey();
        const response = await fetch("/openapi.json", {
          headers: key ? { Authorization: `ApiKey ${key}` } : {},
          cache: "no-store",
        });
        if (!response.ok) throw new Error(`schema ${response.status}`);
        const next = (await response.json()) as OpenApiDoc;
        if (cancelled) return;
        setDoc(next);
        setError(null);
      } catch (e) {
        if (cancelled) return;
        setDoc(null);
        setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const operations = useMemo(() => (doc ? operationsFrom(doc) : []), [doc]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return operations;
    return operations.filter((op) =>
      `${op.method} ${op.path} ${op.summary} ${op.tags.join(" ")}`.toLowerCase().includes(q),
    );
  }, [operations, query]);

  const select = (op: Operation) => {
    setSelected(op);
    setValues({});
    setBody("{}");
    setResult(null);
  };

  const execute = async () => {
    if (!selected) return;
    setRunning(true);
    setResult(null);
    try {
      let path = selected.path;
      for (const p of selected.parameters.filter((x) => x.in === "path")) {
        path = path.replace(`{${p.name}}`, encodeURIComponent(values[p.name] ?? ""));
      }
      const qs = new URLSearchParams();
      for (const p of selected.parameters.filter((x) => x.in === "query")) {
        const v = values[p.name];
        if (v !== undefined && v !== "") qs.set(p.name, v);
      }
      const key = clientApiKey();
      const headers: Record<string, string> = {};
      if (key) headers.Authorization = `ApiKey ${key}`;
      let payload: string | undefined;
      if (selected.hasBody) {
        headers["Content-Type"] = "application/json";
        payload = body;
      }
      const started = performance.now();
      const response = await fetch(`${path}${qs.toString() ? `?${qs.toString()}` : ""}`, {
        method: selected.method,
        headers,
        body: payload,
        cache: "no-store",
      });
      const text = await response.text();
      setResult({ status: response.status, ms: Math.round(performance.now() - started), body: text });
    } catch (e) {
      setResult({
        status: 0,
        ms: 0,
        body: e instanceof Error ? e.message : String(e),
      });
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4 animate-slide-up">
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="text-xl font-bold text-white">API Explorer</h2>
        <Badge variant="warning" live>{operations.length} backend route(s)</Badge>
        <span className="text-[11px] text-white/40">
          Every route the backend exposes, read from /openapi.json. Dedicated pages remain the primary surface.
        </span>
        <Button variant="outline" size="sm" className="ml-auto" onClick={() => void load()}>
          <RefreshCw className="w-3.5 h-3.5 mr-1" /> Reload schema
        </Button>
      </header>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>Schema unavailable: {error}</span>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <Card className="max-h-[70vh] overflow-hidden">
          <CardHeader>
            <CardTitle>Routes</CardTitle>
          </CardHeader>
          <CardContent className="flex max-h-[64vh] flex-col gap-2 overflow-hidden">
            <label className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-2">
              <Search className="w-3.5 h-3.5 text-white/40" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="filter path, tag, summary"
                className="h-8 w-full bg-transparent text-xs text-white outline-none placeholder:text-white/30"
              />
            </label>
            <div className="min-h-0 flex-1 overflow-auto rounded-lg border border-white/5">
              {filtered.length === 0 ? (
                <p className="p-4 text-center text-xs text-white/40">No matching route.</p>
              ) : (
                filtered.map((op) => (
                  <button
                    key={`${op.method} ${op.path}`}
                    type="button"
                    onClick={() => select(op)}
                    className={`flex w-full items-start gap-2 border-b border-white/5 px-2 py-1.5 text-left last:border-0 hover:bg-white/5 ${
                      selected?.method === op.method && selected.path === op.path ? "bg-white/[0.06]" : ""
                    }`}
                  >
                    <span
                      className={`mt-0.5 w-12 shrink-0 font-mono text-[9px] font-bold ${
                        MUTATING[op.method] ? "text-amber-300" : "text-emerald-300"
                      }`}
                    >
                      {op.method}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate font-mono text-[10px] text-white/70">{op.path}</span>
                      {op.summary && (
                        <span className="block truncate text-[10px] text-white/35">{op.summary}</span>
                      )}
                    </span>
                  </button>
                ))
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              {selected ? (
                <span className="font-mono text-sm">
                  <span className={MUTATING[selected.method] ? "text-amber-300" : "text-emerald-300"}>
                    {selected.method}
                  </span>{" "}
                  {selected.path}
                </span>
              ) : (
                "Select a route"
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {!selected ? (
              <p className="py-10 text-center text-xs text-white/40">
                Pick a route to inspect its parameters and send a request.
              </p>
            ) : (
              <div className="space-y-3">
                {selected.summary && <p className="text-xs text-white/60">{selected.summary}</p>}
                {selected.tags.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {selected.tags.map((tag) => (
                      <Badge key={tag} variant="default">{tag}</Badge>
                    ))}
                  </div>
                )}
                {MUTATING[selected.method] && (
                  <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                    This request can change backend state. The backend still enforces auth, role, and every
                    execution gate — this page does not bypass any of them.
                  </p>
                )}

                {selected.parameters.length > 0 && (
                  <div className="space-y-2">
                    {selected.parameters.map((p) => (
                      <label key={`${p.in}:${p.name}`} className="block">
                        <span className="mb-1 block font-mono text-[10px] text-white/50">
                          {p.in} · {p.name}
                          {p.required ? " *" : ""}
                        </span>
                        <input
                          value={values[p.name] ?? ""}
                          onChange={(e) => setValues((prev) => ({ ...prev, [p.name]: e.target.value }))}
                          placeholder={p.schema?.type ?? "value"}
                          className="h-8 w-full rounded-lg border border-white/10 bg-black/30 px-2 font-mono text-xs text-white outline-none focus:border-purple-400/50"
                        />
                      </label>
                    ))}
                  </div>
                )}

                {selected.hasBody && (
                  <label className="block">
                    <span className="mb-1 block font-mono text-[10px] text-white/50">JSON body</span>
                    <textarea
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                      rows={8}
                      spellCheck={false}
                      className="w-full rounded-lg border border-white/10 bg-black/30 p-2 font-mono text-[11px] text-white outline-none focus:border-purple-400/50"
                    />
                  </label>
                )}

                <Button size="sm" onClick={() => void execute()} disabled={running}>
                  <Play className="w-3.5 h-3.5 mr-1" />
                  {running ? "Sending…" : "Send request"}
                </Button>

                {result && (
                  <div>
                    <div className="mb-1 flex items-center gap-2 text-[11px]">
                      <Badge variant={result.status >= 200 && result.status < 300 ? "success" : "danger"}>
                        {result.status || "network error"}
                      </Badge>
                      <span className="text-white/40">{result.ms} ms</span>
                    </div>
                    <pre className="max-h-80 overflow-auto rounded-lg border border-white/10 bg-black/50 p-2 font-mono text-[10px] leading-relaxed text-white/70">
                      {result.body}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
