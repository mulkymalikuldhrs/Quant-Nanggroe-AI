"""QNA Assistant API — natural-language trading copilot.

Accepts user messages, routes to appropriate handler based on intent,
returns structured response with data and/or action results.

NO LLM dependency — pure rule-based intent matching for speed and
determinism. Every command maps directly to a real API call.

Endpoints (mounted under /api/assistant):
    POST /chat        { "message": "..." } → { "reply": "...", "data": {...}, "actions": [...] }
    POST /chat_llm    { "message": "...", "history": [...] } → one complete JSON reply
    POST /chat_stream { "message": "...", "history": [...] } → text/event-stream of real
                      provider deltas. Fails closed: an unreachable provider emits an
                      `error` frame, never a silent empty 200 stream.
"""
from __future__ import annotations

import inspect
import json
import logging
import re
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant", tags=["Assistant"])


class ChatMessage(BaseModel):
    message: str


class ChatLLMMessage(BaseModel):
    message: str
    history: List[Dict[str, str]] = []


class ChatResponse(BaseModel):
    reply: str
    data: Optional[Any] = None
    actions: List[Dict[str, Any]] = []
    intent: str = "unknown"


# ── Intent handlers ────────────────────────────────────────────────

def _handle_status() -> Dict[str, Any]:
    """System status: PnL, trades, kill switch."""
    from quant_nanggroe.engine.journal_sync import get_journal_stats
    stats = get_journal_stats()
    pnl = stats.get("net_pnl", 0)
    total = stats.get("total_trades", 0)
    wr = stats.get("win_rate", 0)

    emoji = "🟢" if pnl >= 0 else "🔴"
    reply = (
        f"{emoji} QNA Status\n"
        f"━━━━━━━━━━━━━━━\n"
        f"Total Trades: {total}\n"
        f"Net P&L: ${pnl:+,.2f}\n"
        f"Win Rate: {wr:.1%}\n"
        f"Kill Switch: {'ACTIVE ⛔' if stats.get('kill_switch_active') else 'Inactive ✅'}"
    )
    return {"reply": reply, "data": stats, "intent": "status"}


def _handle_positions() -> Dict[str, Any]:
    """List open positions."""
    try:
        import MetaTrader5 as mt5
        if not mt5.initialize():
            return {"reply": "⚠️ MT5 terminal not connected", "intent": "positions"}
        positions = mt5.positions_get() or []
        if not positions:
            return {"reply": "📭 No open positions", "intent": "positions"}

        lines = ["📊 Open Positions:\n"]
        total_pnl = 0.0
        for p in positions:
            side = "BUY" if p.type == 0 else "SELL"
            lines.append(
                f"  {side} {p.volume} {p.symbol} @ {p.price_open:.2f} "
                f"→ P&L: {p.profit:+.2f}"
            )
            total_pnl += p.profit
        lines.append(f"\n  Total Floating P&L: {total_pnl:+.2f}")
        mt5.shutdown()
        return {"reply": "\n".join(lines), "data": {"count": len(positions)},
                "intent": "positions"}
    except Exception as e:
        return {"reply": f"❌ MT5 error: {e}", "intent": "positions"}


def _pf_or_unmeasured(card: dict) -> str:
    """Render a profit factor, or say it is undefined.

    `None` means no losses were observed, so the ratio has no value. Printing
    a number there states a measured ratio that was never computed.
    """
    pf = card.get("profit_factor")
    return "undefined" if pf is None else f"{pf}"


def _handle_scorecard() -> Dict[str, Any]:
    """Strategy scorecard."""
    from quant_nanggroe.engine.analytics.strategy_scorecard import (
        compute_all_strategies,
    )
    result = compute_all_strategies()
    strategies = result.get("strategies", {})
    portfolio = result.get("portfolio", {})
    attribution = result.get("attribution", {})

    # The attribution banner comes FIRST, before any number. A per-strategy
    # table whose rows are 95% unattributable looks entirely ordinary, and the
    # reader has no way to tell from the figures alone -- so the caveat has to
    # be the first thing on screen, not a footnote.
    lines = []
    share = attribution.get("share_default_magic")
    if attribution.get("attributable") is False:
        pct = f"{share:.1%}" if isinstance(share, (int, float)) else "some"
        lines.append(
            f"⚠️  ATTRIBUTION: {pct} of measured rows carry the historical "
            f"default magic 888888. These rows were written by an unknown "
            f"strategy, so the per-strategy split below does NOT describe the "
            f"strategies it names. The strategy name was never stored and "
            f"cannot be recovered.\n"
        )
    elif attribution.get("attributable") is None and attribution.get("measured_rows"):
        lines.append(
            "⚠️  ATTRIBUTION: NOT RECORDED — this journal carries no magic "
            "column, so the origin of each row cannot be established. The "
            "per-strategy split below is unattributed.\n"
        )

    # Say which count this is. The measured set excludes every row with no
    # observed exit -- 365 of 723 on the canonical journal -- so "N trades"
    # without the qualifier overstates the book.
    measured_n = portfolio.get("measured_closed_trades")
    journal_n = result.get("attribution", {}).get("journal_total_trades")
    scope = (
        f"{measured_n} of {journal_n} journal rows" if journal_n is not None
        else f"{measured_n} measured rows"
    )
    lines.append(f"📈 Strategy Scorecards ({scope}):\n")
    for name, card in sorted(strategies.items(),
                             key=lambda x: x[1].get("expectancy", 0),
                             reverse=True):
        verdict_emoji = {
            "PROVEN_GOOD": "✅", "MARGINAL_POSITIVE": "🟡",
            "NEGATIVE_EDGE": "🔴", "NEUTRAL": "⚪",
            "INSUFFICIENT_DATA": "⚪",
        }.get(card["verdict"], "⚪")
        # An unattributable row must not wear a confident verdict emoji. The
        # figure is marked, not hidden -- the numbers are still the numbers.
        mark = "" if card.get("attributable", False) else " ⚠️unattributed"
        lines.append(
            f"  {verdict_emoji} {name}{mark}: {card['n_trades']} trades, "
            f"PnL={card['total_pnl']:+.2f}, PF={_pf_or_unmeasured(card)}, "
            f"WR={card['win_rate']:.0%}"
        )
    return {"reply": "\n".join(lines), "data": result, "intent": "scorecard"}


def _handle_allocation() -> Dict[str, Any]:
    """Per-symbol CPCV allocation."""
    from quant_nanggroe.engine.strategy_allocation import allocation_map
    alloc = allocation_map()
    lines = ["🎯 Per-Symbol Specialists:\n"]
    for asset_class, strategies in sorted(alloc.items()):
        lines.append(f"  {asset_class}: {', '.join(strategies)}")
    return {"reply": "\n".join(lines), "data": alloc, "intent": "allocation"}


def _handle_export(symbol: Optional[str] = None) -> Dict[str, Any]:
    """Export info."""
    msg = "📤 Export available at /api/export/trades?format=xlsx"
    if symbol:
        msg += f"\nFiltering by symbol: {symbol}"
    msg += "\nFormats: csv, xlsx, md, json (pdf needs reportlab)"
    return {"reply": msg, "actions": [{"type": "export", "format": "xlsx"}],
            "intent": "export"}


async def _handle_close(symbol: str, request: Request) -> Dict[str, Any]:
    """Close positions by symbol via ExchangeManager. TRADER+ only.

    Fail-closed: no registered exchange -> refuse. Never touches raw mt5
    directly (assistant.py:#136 had a raw mt5.order_send bypassing guards).
    """
    from quant_nanggroe.api.routes.brokers import _get_em
    from quant_nanggroe.security.auth import UserRole

    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required to close positions")

    em = _get_em(request)
    target = symbol.upper()
    closed = 0
    errors: List[str] = []
    for name in list(em._registrations):
        exchange = em._registrations[name].exchange
        get_positions = getattr(exchange, "get_positions", None)
        close_position = getattr(exchange, "close_position", None)
        if get_positions is None or close_position is None:
            continue
        try:
            positions = await get_positions()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: positions {e}")
            continue
        for pos in positions:
            pos_sym = str(getattr(pos, "symbol", ""))
            ticket = getattr(pos, "ticket", None)
            if pos_sym.upper() != target or ticket is None:
                continue
            try:
                r = await close_position(int(ticket))
                if r.get("success", False):
                    closed += 1
                else:
                    errors.append(r.get("error", "close failed"))
            except Exception as e:  # noqa: BLE001
                errors.append(str(e))
    if not em._registrations:
        return {"reply": "⚠️ No registered broker/exchange (fail-closed)", "intent": "close"}
    if errors:
        return {"reply": f"⚠️ Closed {closed}, errors: {'; '.join(errors[:5])}", "intent": "close"}
    return {"reply": f"✅ Closed {closed} position(s) for {symbol}", "intent": "close"}


def _handle_help() -> Dict[str, Any]:
    return {
        "reply": (
            "🤖 QNA Assistant Commands:\n\n"
            "  status / pnl       → System status + P&L\n"
            "  positions / open   → Open positions\n"
            "  scorecard          → Strategy performance\n"
            "  allocation         → CPCV specialists per symbol\n"
            "  close EURUSD       → Close EURUSD position\n"
            "  export             → Export trade data\n"
            "  help               → This message"
        ),
        "intent": "help",
    }


def _handle_self() -> Dict[str, Any]:
    """QNA's own account of itself — the companion's answer to "how are you?".

    Without this, the assistant could report positions and P&L but was unable
    to describe its own condition: not why it is blocked, what it has learned
    about itself, or that it is unable to trade at all. Every other handler
    answers "what is the book doing"; this one answers "what is the system
    doing", which is the question an operator actually asks the companion.
    """
    from quant_nanggroe.api.routes.autonomous import get_live_pipeline

    lines: List[str] = ["🤖 My current self-assessment:"]
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        lines.append(f"  • I cannot reach my own trading loop right now: {reason}")
        lines.append("")
        lines.append("I am reporting this rather than guessing. Ask the doctor")
        lines.append("endpoint for the full blocker list.")
        return {"reply": "\n".join(lines), "intent": "self"}

    reflection = pipeline.reflect_self()
    lines.append(f"  • Verdict: {reflection.verdict}")
    for statement in list(reflection.statements)[:4]:
        lines.append(f"  • {statement}")
    if reflection.anomalies:
        lines.append("")
        lines.append("  Anomalies I detected in myself:")
        for anomaly in list(reflection.anomalies)[:5]:
            lines.append(f"  ⚠ {anomaly}")
    return {"reply": "\n".join(lines), "intent": "self"}


def _as_cards(scorecards: Any) -> Dict[str, Dict[str, Any]]:
    """Normalise the scorecard's shapes into {strategy: card}.

    ``compute_all_strategies()`` answers with an envelope; the single-strategy
    entry point answers with one card. Reading both through one shape keeps the
    companion from having to know which was called.
    """
    if isinstance(scorecards, dict) and isinstance(scorecards.get("strategies"), dict):
        # The bulk entry point returns an envelope; the cards live one level
        # down. Reading the top level as the mapping would report
        # "attribution: 1 strategy, portfolio: 1 strategy".
        scorecards = scorecards["strategies"]
    if isinstance(scorecards, dict):
        if "strategy" in scorecards:
            return {str(scorecards["strategy"]): scorecards}
        return {str(k): v for k, v in scorecards.items() if isinstance(v, dict)}
    if isinstance(scorecards, list):
        return {
            str(c.get("strategy")): c for c in scorecards
            if isinstance(c, dict) and c.get("strategy")
        }
    return {}


def _handle_evolution() -> Dict[str, Any]:
    """Answer "what are you doing about the strategies that are losing?"

    This is the companion's answer about its own improvement loop: which
    strategies are being kept, tuned, disabled, or retired, and when the next
    review is due. Without it the companion could describe its P&L but not its
    learning — which is the question that separates a trading system from a
    self-improving one.
    """
    from quant_nanggroe.api.routes.autonomous import get_live_pipeline

    lines: List[str] = ["🔄 My self-improvement gate:"]
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        lines.append(f"  • I cannot reach my own trading loop right now: {reason}")
        return {"reply": "\n".join(lines), "intent": "evolution"}

    try:
        from quant_nanggroe.engine.analytics.strategy_scorecard import (
            compute_all_strategies,
        )
        from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager

        manager = StrategyLifecycleManager()
        report = manager.get_strategy_report()
        lines.append(
            f"  • Population: {report['active']} active, "
            f"{report['hibernating']} hibernating, {report['killed']} disabled"
        )
        archived = manager.get_archived()
        if archived:
            lines.append(f"  • {len(archived)} retired permanently: {', '.join(archived[:5])}")

        cards = compute_all_strategies()
        buckets: Dict[str, List[str]] = {}
        for name, card in _as_cards(cards).items():
            buckets.setdefault(str(card.get("verdict", "UNKNOWN")), []).append(
                str(card.get("strategy") or name)
            )
        icon = {"PROVEN_GOOD": "✅", "MARGINAL_POSITIVE": "🟡",
                "NEGATIVE_EDGE": "🔴", "INSUFFICIENT_DATA": "⚪"}
        for verdict, names in sorted(buckets.items()):
            lines.append(f"  {icon.get(verdict, '•')} {verdict}: {len(names)}")
    except Exception as exc:
        lines.append(f"  • I could not read my own lifecycle state: {exc}")
        return {"reply": "\n".join(lines), "intent": "evolution"}

    lines.append("")
    lines.append("Good → keep. Drifting → re-fit and re-validate out of sample.")
    lines.append("Still negative after tuning → disable, then retire with a record.")
    return {"reply": "\n".join(lines), "intent": "evolution"}


# ── Intent Router ──────────────────────────────────────────────────

_INTENT_PATTERNS = [
    # Names, not function references. The router resolves each name at call
    # time, so the handler a pattern invokes is whatever the module currently
    # exposes. Binding the reference at import time froze these to the
    # definitions present when the list was built.
    #
    # `evolution` is FIRST. It is the narrower question ("what are you doing
    # about the strategies that lose") and it is asked in the same breath as
    # "how are you". Broadest-last would let `self` swallow every question
    # about learning — the companion would report its vitals instead of what
    # it is doing about its own performance.
    #
    # `self` follows, still ahead of `status` and `help`: "how are you" also
    # matches both, and it is the most natural thing an owner asks. If it came
    # after them, the companion would answer "I didn't understand".
    (r"(evolv|self.*improv|improving|learning|retrain|tuning|retire|"
     r"archiv|\bkill\b|killing|disable.*strateg|losing|lose|bad.*strateg|"
     r"doing about.*strateg)", "_handle_evolution"),
    (r"(how.*(are you|you doing)|\bself\b|aware|reflect|your.*(state|condition)|"
     r"why.*(can't|cannot|not).*trade|what.*wrong)", "_handle_self"),
    (r"(status|pnl|profit|loss)", "_handle_status"),
    (r"(position|open|floating|holding)", "_handle_positions"),
    (r"(scorecard|strategy.*perform|which.*strateg)", "_handle_scorecard"),
    (r"(allocation|specialist|who.*trade|cpcv)", "_handle_allocation"),
    (r"close\s+(\w+)", None),  # handled specially below
    (r"export|download|xlsx|excel", "_handle_export"),
    (r"help|command|what.*can|how", "_handle_help"),
]


def _accepts_message(handler: Any) -> bool:
    """Whether this intent handler takes the user's message.

    Half the handlers predate the message argument. Dispatching on the declared
    signature keeps the informed and uninformed handlers on one table without
    a TypeError-driven retry, which would hide a real error raised inside a
    handler behind a second call.
    """
    try:
        return len(inspect.signature(handler).parameters) >= 1
    except (TypeError, ValueError):
        return False


@router.post("/chat")
async def chat(body: ChatMessage, request: Request) -> Dict[str, Any]:
    """Process a user chat message and route to the appropriate handler."""
    msg = body.message.strip().lower()
    if not msg:
        raise HTTPException(400, "Empty message")

    # Check close command first (has argument)
    close_match = re.match(r"close\s+(\w+)", msg)
    if close_match:
        return await _handle_close(close_match.group(1), request)

    # Route through intent patterns, resolving the handler name at call time.
    for pattern, handler_name in _INTENT_PATTERNS:
        if not re.search(pattern, msg):
            continue
        if handler_name is None:
            continue
        handler = globals()[handler_name]
        # Handlers predate the message argument and some take none. Dispatch on
        # the declared arity rather than catching TypeError: a TypeError raised
        # INSIDE the handler would otherwise trigger a second call and mask the
        # real defect behind a retry.
        if _accepts_message(handler):
            return handler(msg)
        return handler()
    # Default: help
    help_result = _handle_help()
    help_result["reply"] = (
        f"I didn't understand \"{body.message}\".\n\n{help_result['reply']}"
    )
    return help_result


# ── LLM-backed chat (upgrades the rule bot when a model is available) ──
# REAL-ONLY: uses NIMProvider, which raises (no mock) when no backend is
# configured. The frontend falls back to /chat (rule-based) on 501.

_SYSTEM_PROMPT = (
    "You are QNA, the trading copilot for an autonomous quantitative hedge "
    "fund (Quant-Nanggroe-AI) trading FX/commodities on MT5. Answer concisely "
    "and professionally. Use ONLY the live context provided. If the context "
    "lacks an answer, say so — do not invent numbers. Format with short lines."
)


def _gather_context() -> str:
    """Snapshot of real system state to ground the LLM (no fabrication)."""
    parts: List[str] = []
    try:
        parts.append(_handle_status().get("reply", ""))
    except Exception:
        pass
    try:
        parts.append(_handle_positions().get("reply", ""))
    except Exception:
        pass
    try:
        sc = _handle_scorecard().get("reply", "")
        parts.append(sc[:1200])
    except Exception:
        pass
    try:
        # The companion's own condition belongs in its context. Without it,
        # "why did you not trade today?" is answered from a position book that
        # is empty, and the model concludes there was nothing to do — when in
        # fact the system was blocked and could not have traded at all.
        parts.append(_handle_self().get("reply", ""))
        parts.append(_handle_evolution().get("reply", ""))
    except Exception:
        pass
    return "\n\n".join(p for p in parts if p)


def _build_llm_prompt(body: ChatLLMMessage) -> str:
    """Assemble the grounded prompt shared by the buffered and streaming paths.

    /chat_llm and /chat_stream must present the model identical context,
    otherwise the two endpoints would disagree about what the model was told.
    """
    context = _gather_context()
    history_block = ""
    for h in body.history[-8:]:
        role = h.get("role", "user")
        text = h.get("content", "")
        if text:
            history_block += f"{role}: {text}\n"
    return (
        f"LIVE CONTEXT:\n{context}\n\n"
        f"CONVERSATION:\n{history_block}user: {body.message}\n\n"
        "Reply as QNA using the live context above."
    )


@router.post("/chat_llm")
async def chat_llm(body: ChatLLMMessage) -> Dict[str, Any]:
    """LLM-powered assistant. Returns 501 when no model backend is configured.

    Falls back to the rule-based /chat handler on the frontend.
    """
    from quant_nanggroe.engine.nim_provider import NIMProvider

    try:
        provider = NIMProvider()
        user_prompt = _build_llm_prompt(body)
        response = await provider.chat(user_prompt, system=_SYSTEM_PROMPT, task="analysis")
        return {
            "reply": response.content or "(empty response)",
            "intent": "llm",
            "source": response.source,
        }
    except Exception as exc:
        # No model backend (REAL-ONLY) — signal the client to use rule fallback.
        raise HTTPException(
            status_code=501,
            detail=f"LLM backend unavailable: {exc}. Use rule-based /chat.",
        )


# ── Token streaming (real SSE) ──────────────────────────────────────


def _sse(payload: Dict[str, Any]) -> str:
    """Serialise one SSE frame. Returns the exact bytes put on the wire."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/chat_stream")
async def chat_stream(body: ChatLLMMessage):
    """Stream the model reply as Server-Sent Events. REAL streaming only.

    WIRE FORMAT — every frame is one ``data:`` line holding one JSON object,
    terminated by a blank line (``\\n\\n``). No ``event:`` names are used; the
    frame's ``type`` field is the discriminator. The literal shapes are:

        data: {"type":"status","detail":"..."}     once, before any delta
        data: {"type":"delta","text":"..."}        once per provider delta,
                                                 in provider arrival order
        data: {"type":"done"}                      exactly once, on success
        data: {"type":"error","error":"..."}       on any provider failure

    ``delta.text`` is a *fragment*, not a cumulative message: a client
    concatenating them in arrival order reconstructs the reply exactly, and
    any single frame on its own is meaningless. That is what makes the stream
    falsifiable — a page that animates text it did not receive cannot produce
    these frames.

    FAIL-CLOSED CONTRACT. HTTP status is 200 the moment the stream opens, so
    the status code cannot carry the outcome. The body must therefore always
    terminate in exactly one terminal frame — ``done`` or ``error`` — never
    in silence. A provider that is unreachable raises from
    ``stream_chat``; that becomes an ``error`` frame, NOT an empty 200 body.
    An empty 200 stream renders in the UI as a healthy agent that said nothing,
    which is the precise failure mode this endpoint exists to prevent. The
    one case where no delta has been sent yet and the backend is not merely
    unreachable but not even constructed is signalled with a ``status`` frame
    first, so a client can distinguish "never started" from "failed midway".
    """
    from fastapi.responses import StreamingResponse

    prompt = _build_llm_prompt(body)

    async def _event_source() -> AsyncIterator[str]:
        # ── Construct the provider OUTSIDE the try below ──────────────
        # A failure here is "no backend configured at all", which is a
        # different fact from "a backend was reached and then failed". The
        # status frame exists to keep those two apart for the client.
        try:
            from quant_nanggroe.engine.nim_provider import NIMProvider

            provider = NIMProvider()
        except Exception as exc:  # pragma: no cover - import/ctor guard
            yield _sse({"type": "status", "detail": f"no model backend: {exc}"})
            yield _sse({"type": "error", "error": f"LLM backend unavailable: {exc}"})
            return

        yielded = False
        try:
            async for delta in provider.stream_chat(
                prompt,
                system=_SYSTEM_PROMPT,
                task="analysis",
            ):
                if not delta:
                    continue
                yielded = True
                yield _sse({"type": "delta", "text": delta})
        except Exception as exc:
            # REAL-ONLY: stream_chat raises rather than fabricating text. Report
            # it on the wire so the client can say so, rather than leaving a
            # healthy-looking but silent stream behind.
            logger.warning("assistant_stream_failed: %s", exc)
            yield _sse({"type": "error", "error": f"stream failed: {exc}"})
            return
        if not yielded:
            # Reached the end of the provider without a single delta. That is
            # not a short answer — an empty answer is indistinguishable from a
            # dead backend, so it is reported as the failure it is.
            yield _sse({"type": "error", "error": "provider produced no text deltas"})
            return
        yield _sse({"type": "done"})

    return StreamingResponse(
        _event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Defeats proxy buffering, which would otherwise coalesce the whole
            # stream into one chunk on the way to the browser and make real
            # streaming look like a single response.
            "X-Accel-Buffering": "no",
        },
    )


