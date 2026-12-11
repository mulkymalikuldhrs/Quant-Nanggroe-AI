"use client";
export const dynamic = "force-dynamic";

import React, { useCallback, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { StatusCard } from "@/components/shared/status-card";
import { LoadingSkeleton } from "@/components/shared/loading-skeleton";
import { assistantApi, ApiError, streamAssistantChat } from "@/lib/api-client";
import type { AssistantHistoryTurn } from "@/lib/api-client";
import {
  AlertCircle,
  Bot,
  Check,
  CircleSlash,
  Cpu,
  Download,
  RefreshCw,
  Send,
  Radio,
  Terminal,
  TriangleAlert,
} from "lucide-react";

/**
 * `/assistant` — three `api/assistant` endpoints, rendered as what they are.
 *
 * WHAT THIS IS NOW: a real token-streaming surface. `/chat_stream` is a
 * `text/event-stream` endpoint (assistant.py:325) and this page reads it with
 * a `ReadableStream` reader, appending each `delta` frame to the transcript
 * as it arrives. Text appears on screen only after the SERVER has sent it.
 *
 * WHY THIS IS STILL NOT FAKE: the honesty rule that shaped the previous
 * version is unchanged, only its subject. That version refused to animate a
 * reply because the backend had no SSE — a caret ticking out a string the
 * server had already returned whole would have simulated a capability that
 * did not exist. The rule was never "no streaming", it was "no text the
 * server did not send". Now the server really does send it in pieces, so the
 * page shows it in pieces, and a client-side timer would now be the lie: it
 * would pace deltas that arrived milliseconds apart into a stagger the
 * provider never produced, implying reasoning time that never occurred.
 * There is no timer on this page. The pacing you see is the provider's.
 *
 * THE THREE ENDPOINTS ARE NOT THE SAME THING, and the page keeps them apart:
 *
 *   /api/assistant/chat         — a REGEX INTENT ROUTER. `_INTENT_PATTERNS`
 *     (assistant.py:202) matches the text and calls a fixed handler. It is not
 *     a model, it holds no context, and it cannot reason. `intent` in the
 *     response is a genuine measurement: which handler fired.
 *
 *   /api/assistant/chat_llm     — the buffered model path. One request, one
 *     complete JSON reply. Kept because a stream that dies mid-flight should
 *     not cost you the turn, and because it is what the "Model" toggle falls
 *     back to.
 *
 *   /api/assistant/chat_stream  — the streaming model path. REAL-ONLY: with no
 *     backend it emits an `error` frame (assistant.py:385-391). It is grounded
 *     in the same live snapshot as `chat_llm` (`_gather_context`).
 *
 * A provider that cannot be reached is a MEASUREMENT — "this deployment has no
 * model backend" — not an error and not an empty state. It is shown as such,
 * with the rule-based router offered as a separate, clearly-labelled action
 * rather than silently substituted for the model. Presenting the router's
 * regex answer as though the model had produced it is the same lie in a
 * different costume.
 */

/** Which endpoint produced a given turn. Carried on the turn itself so a
 *  transcript can never imply a model answered a message it never saw. */
type TurnSource = "llm" | "rules" | "stream";

interface Turn {
  id: number;
  role: "user" | "assistant";
  text: string;
  /** Only set on assistant turns. */
  source?: TurnSource;
  /** Reported `intent` string. Absent when the backend sent none. */
  intent?: string;
  /** Backend string for a failed turn. */
  error?: string;
  /** Wall-clock ms between send and terminal frame, measured by the page. */
  elapsedMs?: number;
  /** Set when a turn failed; enables the per-turn retry. */
  failedPrompt?: string;
  /** True while deltas are still arriving for this turn. */
  streaming?: boolean;
  /** Count of delta frames received — a real measurement of the wire, shown
 *  as evidence the text was delivered incrementally and not fabricated. */
  deltaCount?: number;
  /** The `status` frame's `detail`, verbatim from the server. */
  statusDetail?: string;
}

/** How a turn failed, kept distinct so the UI can say which of the three
 *  real states it is in rather than collapsing them into "error". */
type FailureKind = "no-backend" | "stream-failed" | "request-failed";

const DASH = "—";


/** The backend reads only `body.history[-8:]` (assistant.py:283). Match its
 *  window exactly so the client cannot claim more recall than the model has. */
const HISTORY_WINDOW = 8;

/** An empty/whitespace string means the backend sent no value. `0` and `false`
 *  are real measurements and are returned as-is — never collapsed to the dash. */
function text(value: unknown): string {
  return typeof value === "string" && value.trim() !== "" ? value : DASH;
}

function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

function isNoModelBackend(e: unknown): boolean {
  return isApiError(e) && e.status === 501;
}

/** Classifies a failure so the page renders WHICH of the three real states it
 *  is in. Collapsing them into one "error" would be how a dead backend ends
 *  up looking like a model that had nothing to say. */
function classify(e: unknown): FailureKind {
  return isNoModelBackend(e) ? "no-backend" : "request-failed";
}

/** Plain-language framing per failure. These are the only sentences the page
 *  will ever put on screen in place of a model reply — each says what is
 *  missing, and none of them implies a model was consulted. */
const FAILURE_HEADLINE: Record<FailureKind, string> = {
  "no-backend": "No model backend is configured on this deployment.",
  "stream-failed": "The model stream failed.",
  "request-failed": "The request failed.",
};

function errorDetail(e: unknown): string {
  if (isApiError(e)) {
    // `detail` is the backend's own sentence; prefer it over our own wording.
    const body = e.body as { detail?: unknown } | null;
    if (typeof body?.detail === "string" && body.detail.trim() !== "") return body.detail;
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

/** How each literal intent maps to a badge. Keys are exactly the handlers
 *  `_INTENT_PATTERNS` can dispatch to, plus "llm" for the model path. An
 *  intent NOT in this table came back from a path we do not model, and the
 *  turn says so rather than being coerced into one of these. */
const INTENT_VARIANT: Record<string, "default" | "info" | "warning"> = {
  llm: "info",
  status: "default",
  positions: "default",
  scorecard: "default",
  allocation: "default",
  export: "default",
  close: "default",
  help: "default",
};

function TurnRow({ turn }: { turn: Turn }) {
  const isUser = turn.role === "user";
  return (
    <div className={isUser ? "flex justify-end" : "flex justify-start"}>
      <div
        className={
          isUser
            ? "max-w-[85%] rounded-xl rounded-br-sm border border-white/[0.08] bg-white/[0.05] px-3 py-2"
            : "max-w-[92%] rounded-xl rounded-bl-sm border border-white/[0.06] bg-black/30 px-3 py-2"
        }
      >
        <div className="mb-1 flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] uppercase tracking-[0.1em] text-white/30">
            {isUser ? "you" : "QNA"}
          </span>
          {turn.source === "llm" && (
            <Badge variant="info" size="sm"><Cpu className="w-2.5 h-2.5" />model</Badge>
          )}
          {turn.source === "stream" && (
            <Badge variant="info" size="sm">
              <Radio className="w-2.5 h-2.5" />
              {turn.streaming ? "streaming" : "model (streamed)"}
            </Badge>
          )}
          {turn.source === "rules" && (
            <Badge variant="default" size="sm">intent router</Badge>
          )}
          {/* A backend that never answered is not the same event as a request
              that failed. Both are shown; neither is dressed up as a reply. */}
          {turn.error && (
            <Badge variant="danger" size="sm">
              <TriangleAlert className="w-2.5 h-2.5" />
              {turn.error === "no-backend"
                ? "no model backend"
                : turn.error === "stream-failed"
                  ? "stream failed"
                  : "failed"}
            </Badge>
          )}
          {/* The reported intent is a real measurement of which handler fired.
              An intent with no entry in the table is flagged, not relabelled. */}
          {turn.intent && !isUser && (
            <Badge variant={INTENT_VARIANT[turn.intent] ?? "warning"} size="sm">
              {INTENT_VARIANT[turn.intent] ? turn.intent : `unmodelled intent: ${turn.intent}`}
            </Badge>
          )}
        </div>
        {/* The caret marks "the server has more to send". It is driven purely
            by whether a terminal frame has landed — never by a timer, and it
            never reveals a character the server has not sent. */}
        <pre className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-white/80">
          {turn.text}
          {turn.streaming && <span className="ml-0.5 text-cyan-400/80">▋</span>}
        </pre>
        {turn.statusDetail && (
          <p className="mt-1 font-mono text-[10px] text-amber-400/70">{turn.statusDetail}</p>
        )}
        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[10px] text-white/25">
          <span className="font-mono">intent: {text(turn.intent)}</span>
          <span className="font-mono">
            {typeof turn.elapsedMs === "number" ? `${turn.elapsedMs} ms` : DASH}
          </span>
          {/* A count of frames actually received off the wire. This is the
              evidence that the reply was delivered incrementally; a page
              animating a buffered string would have no such count. */}
          {typeof turn.deltaCount === "number" && turn.deltaCount > 0 && (
            <span className="font-mono">{turn.deltaCount} deltas received</span>
          )}
        </div>
      </div>
    </div>
  );
}

export default function AssistantPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<TurnSource | null>(null);
  const [llmState, setLlmState] = useState<
    { kind: "unknown" } | { kind: "no-backend" } | { kind: "answered"; source: string }
  >({ kind: "unknown" });
  const nextId = useRef(1);
  const busy = pending !== null;
  const [viewMode, setViewMode] = useState<"chat" | "log">("chat");
  const exportTranscript = (format: "md" | "json") => {
    if (turns.length === 0) return;
    let content = "";
    let mime = "text/plain";
    let ext = "txt";
    if (format === "json") {
      content = JSON.stringify(turns, null, 2);
      mime = "application/json";
      ext = "json";
    } else {
      content = turns
        .map((t) => `## ${t.role.toUpperCase()}${t.source ? ` (${t.source})` : ""}\n\n${t.text}`)
        .join("\n\n---\n\n");
      mime = "text/markdown";
      ext = "md";
    }
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `assistant-session-${new Date().toISOString().slice(0, 19).replace(/:/g, "-")}.${ext}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const push = useCallback((t: Omit<Turn, "id">) => {
    const id = nextId.current++;
    setTurns((prev) => [...prev, { ...t, id }]);
    return id;
  }, []);

  /** Applies a patch to one existing turn. The stream path writes through
   *  this on every frame; it never appends a new turn per delta. */
  const patch = useCallback((id: number, p: Partial<Turn>) => {
    setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, ...p } : t)));
  }, []);

  /** Sends one message. The streaming path commits nothing until the SERVER
   *  sends a delta, and then commits only what it sent; the buffered paths
   *  commit one complete payload. Nothing here can put text on screen that the
   *  backend did not return. */
  const ask = useCallback(
    async (message: string, via: TurnSource) => {
      const trimmed = message.trim();
      if (!trimmed || busy) return;

      setDraft("");
      setPending(via);
      push({ role: "user", text: trimmed });

      // The backend keeps no session; the transcript IS the context. It reads
      // only `body.history[-8:]` (assistant.py:283), so sending more is wasted
      // payload AND would let the UI imply more recall than the model gets.
      // Slice here so what we send is exactly what the backend will read.
      // Failed turns are dropped: their text is a client-side error string, not
      // something the model should reason over as conversation.
      const history: AssistantHistoryTurn[] = turns
        .filter((t) => !t.error)
        .map((t) => ({ role: t.role === "user" ? "user" : "assistant", content: t.text }))
        .slice(-HISTORY_WINDOW);

      const started = performance.now();

      // ── Real SSE path ────────────────────────────────────────────
      if (via === "stream") {
        // The turn row is created EMPTY and marked streaming. It stays empty
        // until the server's first delta — the blank bubble is the honest
        // rendering of "asked, nothing received yet".
        const id = push({
          role: "assistant",
          text: "",
          source: "stream",
          streaming: true,
          deltaCount: 0,
          failedPrompt: trimmed,
        });
        let acc = "";
        let deltaCount = 0;
        try {
          await streamAssistantChat(trimmed, history, (frame) => {
            if (frame.type === "delta") {
              acc += frame.text;
              deltaCount += 1;
              // Append exactly what arrived. The accumulator is never
              // re-derived from a timer or a local word list.
              patch(id, { text: acc, deltaCount });
            } else if (frame.type === "status") {
              patch(id, { statusDetail: frame.detail });
            } else if (frame.type === "error") {
              patch(id, {
                streaming: false,
                deltaCount,
                error: "stream-failed",
                // The server's own words. If it sent deltas before failing,
                // they are kept and shown, with the reason appended — the
                // partial text was really received and is not retracted, but
                // it is never presented as a finished reply.
                text: acc
                  ? `${acc}\n\n— stream stopped: ${frame.error}`
                  : FAILURE_HEADLINE["stream-failed"] + " " + frame.error,
                elapsedMs: Math.round(performance.now() - started),
              });
              setLlmState({ kind: "no-backend" });
            } else {
              patch(id, {
                streaming: false,
                deltaCount,
                elapsedMs: Math.round(performance.now() - started),
              });
              setLlmState({ kind: "answered", source: "sse" });
            }
          });
        } catch (e) {
          // The request never produced a stream at all (no route, proxy
          // down) — distinct from a stream that started and then failed.
          const kind = classify(e);
          patch(id, {
            streaming: false,
            deltaCount,
            error: kind,
            text: FAILURE_HEADLINE[kind] + " " + errorDetail(e),
            elapsedMs: Math.round(performance.now() - started),
          });
          if (kind === "no-backend") setLlmState({ kind: "no-backend" });
        }
        setPending(null);
        return;
      }

      try {
        // Split rather than ternaried: the two buffered endpoints return
        // DIFFERENT envelopes, and only chat_llm carries `source`. A single
        // ternary produced a union whose `source` is not on both members.
        if (via === "llm") {
          const res = await assistantApi.chatLlm(trimmed, history);
          push({
            role: "assistant",
            text: text(res.reply),
            source: "llm",
            elapsedMs: Math.round(performance.now() - started),
          });
          setLlmState({ kind: "answered", source: text(res.source) });
        } else {
          const res = await assistantApi.chat(trimmed);
          push({
            role: "assistant",
            text: text(res.reply),
            source: "rules",
            elapsedMs: Math.round(performance.now() - started),
          });
        }
      } catch (e) {
        const elapsedMs = Math.round(performance.now() - started);
        const kind = classify(e);
        if (kind === "no-backend") {
          setLlmState({ kind: "no-backend" });
          // 501 is the backend's own verdict, quoted verbatim. The rule router
          // is NOT auto-substituted here: answering the same question with a
          // regex and labelling it "QNA" would dress a router as a model.
          push({
            role: "assistant",
            text: errorDetail(e),
            source: "llm",
            error: kind,
            failedPrompt: trimmed,
          });
        } else {
          push({
            role: "assistant",
            text: `Request failed — ${errorDetail(e)}`,
            source: via,
            error: kind,
            failedPrompt: trimmed,
          });
        }
        setPending(null);
        return;
      }
      setPending(null);
    },
    [busy, patch, push, turns],
  );

  const retry = useCallback(
    (turn: Turn) => {
      if (!turn.failedPrompt || busy) return;
      // Drop the failed assistant turn, then re-ask the same prompt on the
      // same endpoint. The user turn stays so the transcript reads honestly.
      setTurns((prev) => prev.filter((t) => t.id !== turn.id));
      // A retry must re-use the endpoint that failed, not silently switch the
      // user onto the buffered model path and report the result as a stream.
      void ask(turn.failedPrompt, turn.source === "rules" ? "rules" : turn.source === "stream" ? "stream" : "llm");
    },
    [ask, busy],
  );
  // Measured, never asserted: the sum of delta frames this session actually
  // received. It stays 0 until the server sends something, which is exactly
  // what makes it evidence rather than decoration.
  const deltasReceived = useMemo(
    () => turns.reduce((n, t) => n + (t.deltaCount ?? 0), 0),
    [turns],
  );

  const started = useMemo(() => turns.some((t) => t.role === "user"), [turns]);

  return (
    <div className="space-y-4 animate-slide-up">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Bot className="h-5 w-5 text-cyan-400" /> Assistant
          </h2>
          <p className="mt-1 max-w-3xl text-xs text-white/40">
            Three endpoints, deliberately not conflated.{" "}
            <span className="font-mono text-white/60">/chat</span> is a regex intent
            router; <span className="font-mono text-white/60">/chat_llm</span> and{" "}
            <span className="font-mono text-white/60">/chat_stream</span> are the only
            paths that reach a real model. The stream path delivers real server-sent
            events; the other two return one complete response.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {llmState.kind === "answered" && (
            <Badge variant="info" live>
              <Check className="w-2.5 h-2.5" />model served: {llmState.source}
            </Badge>
          )}
          {llmState.kind === "no-backend" && (
            <Badge variant="warning" live>
              <CircleSlash className="w-2.5 h-2.5" />no model backend
            </Badge>
          )}
          {llmState.kind === "unknown" && (
            <Badge variant="default">model path untested</Badge>
          )}
        </div>
      </div>

      {/* ── What the model path actually is ── */}
      <Card className="border-white/[0.06] p-4">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-white/40" />
          <h2 className="text-[11px] font-medium uppercase tracking-[0.1em] text-white/30">
            Model path: real token streaming over SSE
          </h2>
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <div>
            <p className="text-[10px] uppercase tracking-[0.08em] text-white/25">Delivered</p>
            <p className="mt-1 font-mono text-[11px] text-white/60">
              <span className="text-emerald-400/80">text/event-stream</span> delta frames,
              in arrival order
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-[0.08em] text-white/25">Provider reach</p>
            <p className="mt-1 font-mono text-[11px] text-white/60">
              NIM &rarr; Ollama &rarr; <span className="text-red-400/80">error frame</span>
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-[0.08em] text-white/25">Token stream</p>
            <p className="mt-1 font-mono text-[11px] text-emerald-400/80">live SSE</p>
          </div>
        </div>
        <p className="mt-3 border-t border-white/[0.06] pt-3 text-[11px] leading-relaxed text-white/40">
          <AlertCircle className="mr-1 inline h-3 w-3 align-[-1px] text-cyan-400/70" />
          Text appears here only after the server sends it.{" "}
          <span className="font-mono text-white/55">/chat_stream</span> is a{" "}
          <span className="font-mono text-white/55">text/event-stream</span> endpoint and
          this page reads it with a <span className="font-mono text-white/55">ReadableStream</span>{" "}
          reader; each delta is appended as it arrives, and there is no client-side
          timer anywhere on this page. A stream that cannot reach a backend ends in an{" "}
          <span className="font-mono text-white/55">error</span> frame and is reported
          as a failure — it is never rendered as an agent that simply had nothing to
          say.
        </p>
      </Card>

      {/* ── Conversation ── */}
      <Card className="border-white/[0.06] p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-[11px] font-medium uppercase tracking-[0.1em] text-white/30">
            Exchange
          </h2>
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1 rounded-md border border-white/[0.06] p-0.5">
              <Button
                size="sm"
                variant={viewMode === "chat" ? "default" : "ghost"}
                className="h-6 text-[10px] px-2"
                onClick={() => setViewMode("chat")}
              >
                Chat
              </Button>
              <Button
                size="sm"
                variant={viewMode === "log" ? "default" : "ghost"}
                className="h-6 text-[10px] px-2"
                onClick={() => setViewMode("log")}
              >
                Log
              </Button>
            </div>
            <span className="font-mono text-[10px] text-white/25">
              {turns.length} turn{turns.length === 1 ? "" : "s"}
            </span>
            {turns.length > 0 && (
              <div className="flex items-center gap-1">
                <Button size="sm" variant="ghost" className="h-6 text-[10px]" onClick={() => exportTranscript("md")}>
                  <Download className="w-3 h-3 mr-1" /> MD
                </Button>
                <Button size="sm" variant="ghost" className="h-6 text-[10px]" onClick={() => exportTranscript("json")}>
                  <Download className="w-3 h-3 mr-1" /> JSON
                </Button>
              </div>
            )}
          </div>
        </div>

        {!started && (
          <div className="py-8 text-center">
            <Terminal className="mx-auto mb-2 h-5 w-5 text-white/15" />
            <p className="text-xs text-white/30">No exchange yet.</p>
            <p className="mx-auto mt-1 max-w-md text-[11px] text-white/20">
              Nothing is pre-filled. The backend keeps no conversation, so there is
              no transcript to show before the first request.
            </p>
          </div>
        )}

        {viewMode === "chat" && (
          <div className="mt-3 max-h-[28rem] space-y-2 overflow-y-auto">
          {turns.map((t) => (
            <div key={t.id}>
              <TurnRow turn={t} />
              {t.error && t.failedPrompt && (
                <div className="mt-1 flex justify-start">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => retry(t)}
                    disabled={busy}
                    icon={<RefreshCw className="h-3 w-3" />}
                    iconPosition="left"
                  >
                    Retry on {t.source === "rules" ? "router" : "model"}
                  </Button>
                </div>
              )}
            </div>
          ))}
          {pending && pending !== "stream" && (
            <div className="flex items-center gap-2 px-1 py-2 text-[11px] text-white/30">
              <RefreshCw className="h-3 w-3 animate-spin" />
              awaiting complete response from{" "}
              <span className="font-mono text-white/50">
                {pending === "llm" ? "/api/assistant/chat_llm" : "/api/assistant/chat"}
              </span>
              <span className="text-white/20">(one round trip &mdash; no partial delivery)</span>
            </div>
          )}
        </div>
        )}
        {viewMode === "log" && (
          <div className="mt-3 max-h-[28rem] overflow-y-auto rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[10px] uppercase tracking-[0.18em] text-white/30">
                Prompt / response log (session-scoped)
              </span>
              <span className="text-[10px] text-white/20">{turns.length} turns</span>
            </div>
            {turns.length === 0 && (
              <div className="text-[11px] text-white/30">No turns yet.</div>
            )}
            {turns.map((t) => (
              <div key={t.id} className="mb-3 border-b border-white/[0.04] pb-3 last:border-0 last:pb-0">
                <div className="text-[10px] text-white/40">
                  #{t.id} &middot; {t.role} &middot; {t.source ?? "—"}
                  {t.elapsedMs != null ? ` &middot; ${t.elapsedMs}ms` : ""}
                  {t.deltaCount != null ? ` &middot; ${t.deltaCount} deltas` : ""}
                </div>
                <div className="mt-1 whitespace-pre-wrap text-[11px] text-white/70">
                  <span className="text-white/30">{t.role === "user" ? "Q: " : "A: "}</span>{t.text || "(empty)"}
                </div>
                {t.intent && (
                  <div className="mt-1 text-[10px] text-white/30">intent: {t.intent}</div>
                )}
                {t.statusDetail && (
                  <div className="mt-1 text-[10px] text-white/30">status: {t.statusDetail}</div>
                )}
                {t.error && (
                  <div className="mt-1 text-[11px] text-rose-300">ERR: {t.error}</div>
                )}
                {t.failedPrompt && (
                  <div className="mt-1 text-[10px] text-white/30">failed prompt: {t.failedPrompt}</div>
                )}
              </div>
            ))}
          </div>
        )}

        <div className="mt-3 flex flex-col gap-2 border-t border-white/[0.06] pt-3 sm:flex-row sm:items-end">
          <Input
            className="flex-1"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void ask(draft, "stream");
            }}
            placeholder="Ask the model (Enter streams)"
            aria-label="Message"
            disabled={busy}
          />
          <div className="flex gap-2">
            <Button
              size="sm"
              onClick={() => void ask(draft, "stream")}
              disabled={busy || !draft.trim()}
              icon={<Radio className="h-3 w-3" />}
              iconPosition="left"
            >
              Stream
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void ask(draft, "llm")}
              disabled={busy || !draft.trim()}
            >
              Model
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void ask(draft, "rules")}
              disabled={busy || !draft.trim()}
            >
              Router
            </Button>
          </div>
        </div>
        <p className="mt-2 text-[10px] leading-relaxed text-white/25">
          <strong className="text-white/35">Stream</strong> calls{" "}
          <span className="font-mono">/chat_stream</span> and appends each server delta as
          it arrives. <strong className="text-white/35">Model</strong> calls{" "}
          <span className="font-mono">/chat_llm</span> and waits for one complete reply.{" "}
          <strong className="text-white/35">Router</strong> calls{" "}
          <span className="font-mono">/chat</span> — regex pattern match, no model, no
          context. Each turn is labelled with the endpoint that produced it, so a
          router answer is never mistaken for a model answer.
        </p>
      </Card>

      {/* ── Measured state only ── */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatusCard
          title="Model path"
          value={llmState.kind === "answered" ? "available" : llmState.kind === "no-backend" ? "no backend" : "—"}
          subtitle={
            llmState.kind === "answered"
              ? `served by ${llmState.source}`
              : llmState.kind === "no-backend"
                ? "backend returned 501"
                : "not yet exercised"
          }
          format="text"
          variant={llmState.kind === "answered" ? "info" : llmState.kind === "no-backend" ? "warning" : "default"}
          icon={<Cpu className="h-4 w-4" />}
        />
        <StatusCard
          title="Token streaming"
          value={deltasReceived > 0 ? `${deltasReceived} deltas` : llmState.kind === "no-backend" ? "unavailable" : "—"}
          subtitle={
            deltasReceived > 0
              ? "received live over text/event-stream"
              : llmState.kind === "no-backend"
                ? "no backend to stream from"
                : "not yet exercised"
          }
          format="text"
          variant={deltasReceived > 0 ? "info" : llmState.kind === "no-backend" ? "warning" : "default"}
          icon={deltasReceived > 0 ? <Radio className="h-4 w-4" /> : <CircleSlash className="h-4 w-4" />}
        />
        <StatusCard
          title="Turns exchanged"
          value={started ? turns.length : "—"}
          subtitle={started ? "this page session" : "no request sent"}
          format="number"
          icon={<Send className="h-4 w-4" />}
        />
        <StatusCard
          title="Model telemetry"
          value={DASH}
          subtitle="model / tokens / latency computed by provider, not sent"
          format="text"
          icon={<AlertCircle className="h-4 w-4" />}
        />
      </div>

      {!started && (
        <p className="text-[11px] leading-relaxed text-white/30">
          Every figure above is either a value the backend actually sent or an explicit
          &ldquo;not measured&rdquo; marker. The page never shows{" "}
          <span className="font-mono">0</span> for something the backend did not
          measure, and never shows a placeholder reply.
        </p>
      )}

      {busy && <LoadingSkeleton className="h-2 w-full" />}
    </div>
  );
}
