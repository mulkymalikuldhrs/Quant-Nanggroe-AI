"""Inbound Telegram command bridge.

The outbound path already existed: ``notifier.send_telegram`` pushes alerts to
one configured chat. This module is the missing inbound half — a long-poll
worker that reads commands from the operator's Telegram chat and answers them
through the *backend HTTP API*, so every reply exercises the same auth,
permission and risk guards as the dashboard.

Design rules
------------
* **Read-only.** The bridge exposes status commands and conversational chat.
  It never calls a broker, and it refuses trade verbs instead of forwarding
  them to the assistant (whose ``close SYMBOL`` intent reaches an exchange
  directly). Orders stay on the dashboard's sanctioned execution path.
* **Fail closed.** No token, no chat id, an unverified token, or an
  unauthorized chat all mean *do not answer*. There is no open-bot mode.
* **One credential scheme.** Secrets resolve from ``credentials.json`` under
  ``channels.telegram`` first, then the environment names the notifier has
  always used (``QNA_TELEGRAM_BOT_TOKEN_AUTOBOT``/``_TRADERBOT``,
  ``QNA_TELEGRAM_CHAT_ID``). Tokens are never logged or returned by status.
* **Honest status.** ``status()`` reports configured/running/verified from the
  live worker; it does not infer "connected" from the presence of a string.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Sequence

log = logging.getLogger("QNA.TelegramBridge")

API_ROOT = "https://api.telegram.org"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = PROJECT_ROOT / "data" / "telegram_bridge_state.json"
LOG_PATH = PROJECT_ROOT / "data" / "telegram_bridge_log.jsonl"
MAX_REPLY_CHARS = 3800
LOG_LIMIT = 200

# Verbs that would reach position-changing code through the assistant. The
# bridge is a command surface, not a second execution gateway.
_TRADE_VERBS = re.compile(
    r"\b(close|buy|sell|order|trade|hedge|liquidate|flatten)\b", re.IGNORECASE
)

HELP_TEXT = (
    "QNA command bridge — read-only\n"
    "──────────────────────────────\n"
    "/status      backend health and journal\n"
    "/readiness   admission gates\n"
    "/positions   open positions\n"
    "/orders      order state\n"
    "/strategies  strategy registry\n"
    "/risk        risk policy snapshot\n"
    "/logs        recent backend log lines\n"
    "/activity    system activity summary\n"
    "/config      running configuration\n"
    "/health      component health\n"
    "/portfolio   portfolio summary\n"
    "/signals     active strategy signals\n"
    "/accounts    account ledger and policy verdicts\n"
    "/brokers     broker connections\n"
    "/monitor     monitor/risk summary\n"
    "/audit       recent audit entries\n"
    "/colony      colony status\n"
    "/help        this message\n\n"
    "Anything else is answered by the QNA assistant in read-only mode.\n"
    "Orders and position changes are refused here; use the dashboard."
)


@dataclass(frozen=True)
class TelegramBot:
    """One resolved bot credential. ``name`` is safe to display."""

    name: str
    token: str
    chat_ids: tuple[str, ...]


@dataclass
class BridgeStatus:
    configured: bool = False
    running: bool = False
    verified: bool = False
    bots: list[str] = field(default_factory=list)
    chats: int = 0
    last_error: str | None = None
    last_update_ts: float | None = None
    handled: int = 0
    rejected: int = 0


def _split_ids(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, (list, tuple)):
        values: Iterable[Any] = raw
    else:
        values = str(raw).replace(";", ",").split(",")
    return tuple(str(v).strip() for v in values if str(v).strip())


def _credential_telegram() -> dict[str, Any]:
    """Read ``channels.telegram`` from the credential store, best effort.

    The store is admin-written and may be absent in tests or a fresh checkout.
    A read failure must not fabricate credentials, so it resolves to ``{}``.
    """
    try:
        from quant_nanggroe.api.routes.credentials import _load

        data = _load()
    except Exception:
        return {}
    channels = data.get("channels") if isinstance(data, dict) else None
    telegram = channels.get("telegram") if isinstance(channels, dict) else None
    return telegram if isinstance(telegram, dict) else {}


def resolve_bots() -> tuple[list[TelegramBot], list[str]]:
    """Resolve bot credentials. Returns (bots, problems).

    Problems are human-readable reasons the bridge cannot start; they contain
    no secret values.
    """
    problems: list[str] = []
    stored = _credential_telegram()

    token_pairs = [
        ("autobot", os.environ.get("QNA_TELEGRAM_BOT_TOKEN_AUTOBOT", "")),
        ("traderbot", os.environ.get("QNA_TELEGRAM_BOT_TOKEN_TRADERBOT", "")),
        ("default", os.environ.get("QNAI_TELEGRAM_BOT_TOKEN", "")),
    ]
    if stored.get("bot_token"):
        token_pairs.append(("stored", str(stored["bot_token"])))
    for env_name in ("QNAI_TELEGRAM_BOT_TOKEN_AUTOBOT",):
        if os.environ.get(env_name):
            token_pairs.append(("autobot", os.environ[env_name]))

    chat_ids = _split_ids(
        stored.get("chat_id")
        or os.environ.get("QNA_TELEGRAM_CHAT_ID")
        or os.environ.get("QNAI_TELEGRAM_CHAT_ID")
    )
    extra_chats = _split_ids(
        stored.get("allowed_chat_ids") or os.environ.get("QNA_TELEGRAM_ALLOWED_CHAT_IDS")
    )
    if extra_chats:
        chat_ids = tuple(dict.fromkeys((*chat_ids, *extra_chats)))

    seen: set[str] = set()
    bots: list[TelegramBot] = []
    for name, token in token_pairs:
        token = token.strip()
        if not token or token in seen:
            continue
        seen.add(token)
        bots.append(TelegramBot(name=name, token=token, chat_ids=chat_ids))

    if not bots:
        problems.append(
            "no bot token (set channels.telegram.bot_token in Config → "
            "Credentials, or QNA_TELEGRAM_BOT_TOKEN_AUTOBOT)"
        )
    if not chat_ids:
        problems.append(
            "no authorized chat id (channels.telegram.chat_id or "
            "QNA_TELEGRAM_CHAT_ID); refusing to run an open bot"
        )
    return bots, problems


def is_authorized(chat_id: Any, allowed: Sequence[str]) -> bool:
    """Exact-match allowlist. An empty allowlist authorizes nobody."""
    if not allowed:
        return False
    return str(chat_id).strip() in set(allowed)


def parse_command(text: str) -> tuple[str, str]:
    """Split ``/cmd@bot arg`` into ``(cmd, arg)``. Plain text → ``("chat", text)``."""
    raw = (text or "").strip()
    if not raw:
        return "empty", ""
    if not raw.startswith("/"):
        return "chat", raw
    head, _, arg = raw.partition(" ")
    cmd = head.split("@", 1)[0].lstrip("/").lower()
    return cmd or "help", arg.strip()


def _http_json(
    url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None
) -> tuple[int, Any]:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=40) as response:
            return response.status, json.loads(response.read().decode() or "null")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = {"description": body[:300]}
        return exc.code, parsed


def _telegram_send(token: str, chat_id: str, text: str) -> bool:
    payload = json.dumps(
        {"chat_id": chat_id, "text": text[:MAX_REPLY_CHARS], "disable_web_page_preview": True}
    ).encode()
    status, body = _http_json(
        f"{API_ROOT}/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    ok = status == 200 and isinstance(body, dict) and body.get("ok") is True
    if not ok:
        log.warning("telegram_bridge_send_failed status=%s", status)
    return ok


def _telegram_get_updates(token: str, offset: int | None, timeout: int = 25) -> tuple[int, Any]:
    query = {"timeout": timeout, "allowed_updates": json.dumps(["message"])}
    if offset is not None:
        query["offset"] = offset
    url = f"{API_ROOT}/bot{token}/getUpdates?{urllib.parse.urlencode(query)}"
    return _http_json(url)


class TelegramBridge:
    """Long-poll worker. Injectable I/O keeps it testable without network."""

    def __init__(
        self,
        *,
        bots: Sequence[TelegramBot] | None = None,
        problems: Sequence[str] | None = None,
        fetch_updates: Callable[[str, int | None], Awaitable[tuple[int, Any]]] | None = None,
        send: Callable[[str, str, str], Awaitable[bool]] | None = None,
        backend_get: Callable[[str], Awaitable[tuple[int, Any]]] | None = None,
        backend_post: Callable[[str, dict[str, Any]], Awaitable[tuple[int, Any]]] | None = None,
        state_path: Path | None = None,
        log_path: Path | None = None,
        poll_timeout: int = 25,
    ) -> None:
        if bots is None:
            bots, resolved_problems = resolve_bots()
            problems = (*problems, *resolved_problems) if problems else resolved_problems
        self.bots = list(bots or [])
        self.problems = list(problems or [])
        self._fetch_updates = fetch_updates or self._default_fetch
        self._send = send or self._default_send
        self._backend_get = backend_get or self._default_backend_get
        self._backend_post = backend_post or self._default_backend_post
        self._state_path = state_path or STATE_PATH
        self._log_path = log_path or LOG_PATH
        self._poll_timeout = poll_timeout
        self._tasks: list[asyncio.Task[None]] = []
        self._stop = asyncio.Event()
        self._offsets: dict[str, int] = {}
        self._events: deque[dict[str, Any]] = deque(maxlen=LOG_LIMIT)
        self._status = BridgeStatus(
            configured=bool(self.bots) and not self.problems,
            bots=[b.name for b in self.bots],
            chats=max((len(b.chat_ids) for b in self.bots), default=0),
            last_error="; ".join(self.problems) or None,
        )
        self._load_state()

    # ── default I/O ────────────────────────────────────────────────
    @staticmethod
    async def _default_fetch(token: str, offset: int | None) -> tuple[int, Any]:
        return await asyncio.to_thread(_telegram_get_updates, token, offset)

    @staticmethod
    async def _default_send(token: str, chat_id: str, text: str) -> bool:
        return await asyncio.to_thread(_telegram_send, token, chat_id, text)

    @staticmethod
    def backend_base() -> str:
        return (
            os.environ.get("QNA_API_URL")
            or os.environ.get("NEXT_PUBLIC_API_URL")
            or "http://127.0.0.1:8000"
        ).rstrip("/")

    def _backend_headers(self) -> dict[str, str]:
        key = os.environ.get("QNAI_API_KEY", "")
        return {"Authorization": f"ApiKey {key}", "Accept": "application/json"} if key else {"Accept": "application/json"}

    async def _default_backend_get(self, path: str) -> tuple[int, Any]:
        def call() -> tuple[int, Any]:
            return _http_json(f"{self.backend_base()}{path}", headers=self._backend_headers())

        return await asyncio.to_thread(call)

    async def _default_backend_post(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        headers = {"Content-Type": "application/json", **self._backend_headers()}

        def call() -> tuple[int, Any]:
            return _http_json(
                f"{self.backend_base()}{path}", data=json.dumps(body).encode(), headers=headers
            )

        return await asyncio.to_thread(call)

    # ── state and log ──────────────────────────────────────────────
    def _load_state(self) -> None:
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        offsets = raw.get("offsets") if isinstance(raw, dict) else None
        if isinstance(offsets, dict):
            self._offsets = {str(k): int(v) for k, v in offsets.items() if isinstance(v, int)}

    def _save_state(self) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"offsets": self._offsets}, indent=2), encoding="utf-8")
            tmp.replace(self._state_path)
        except OSError as exc:
            # Offset persistence is an optimization; replay protection is
            # idempotent per command, so a write failure must not kill polling.
            log.warning("telegram_bridge_state_write_failed: %s", type(exc).__name__)

    def _record(self, event: dict[str, Any]) -> None:
        event = {"ts": time.time(), **event}
        self._events.append(event)
        try:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, separators=(",", ":")) + "\n")
        except OSError:
            pass

    def log_tail(self, limit: int = 25) -> list[dict[str, Any]]:
        events = list(self._events)[-limit:]
        if events:
            return events
        try:
            lines = self._log_path.read_text(encoding="utf-8").splitlines()[-limit:]
        except OSError:
            return []
        out: list[dict[str, Any]] = []
        for line in lines:
            try:
                parsed = json.loads(line)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                out.append(parsed)
        return out

    # ── command execution ──────────────────────────────────────────
    async def handle_text(self, text: str) -> str:
        cmd, arg = parse_command(text)
        if cmd in ("start", "help", "empty"):
            return HELP_TEXT
        if cmd == "chat":
            return await self._chat(arg)
        routes: dict[str, str] = {
            "status": "/api/qna-status",
            "readiness": "/api/readiness",
            "positions": "/api/trading/positions",
            "orders": "/api/trading/orders",
            "strategies": "/api/strategies/list",
            "risk": "/api/risk",
            "logs": "/api/logs?limit=15",
            "activity": "/api/system/metrics",
            "config": "/api/config",
            "health": "/api/system/health",
            "portfolio": "/api/portfolio/summary",
            "signals": "/api/signals/active",
            "accounts": "/api/accounts",
            "brokers": "/api/brokers",
            "monitor": "/api/monitor/summary",
            "audit": "/api/monitor/audit?limit=20",
            "colony": "/api/colony/status",
        }
        path = routes.get(cmd)
        if path is None:
            return f"Unknown command /{cmd}.\n\n{HELP_TEXT}"
        status, body = await self._backend_get(path)
        return _render_backend(cmd, status, body)

    async def _chat(self, text: str) -> str:
        if _TRADE_VERBS.search(text):
            return (
                "Refused: this bridge is read-only. Orders and position changes "
                "must go through the dashboard execution path."
            )
        status, body = await self._backend_post("/api/assistant/chat_llm", {"message": text, "history": []})
        if status in (200, 201) and isinstance(body, dict):
            reply = str(body.get("reply") or body.get("response") or "").strip()
            if reply:
                return reply[:MAX_REPLY_CHARS]
        if status in (404, 501):
            status, body = await self._backend_post("/api/assistant/chat", {"message": text})
            if status in (200, 201) and isinstance(body, dict):
                reply = str(body.get("reply") or "").strip()
                if reply:
                    return reply[:MAX_REPLY_CHARS]
        return f"Assistant unavailable (HTTP {status}). Use /help for status commands."

    async def handle_update(self, update: dict[str, Any], *, bot: TelegramBot | None = None) -> bool:
        """Handle one Telegram update. Returns True when a reply was sent."""
        message = update.get("message") if isinstance(update, dict) else None
        if not isinstance(message, dict):
            return False
        chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
        chat_id = chat.get("id")
        allowed = bot.chat_ids if bot else tuple({c for b in self.bots for c in b.chat_ids})
        if not is_authorized(chat_id, allowed):
            self._status.rejected += 1
            self._record({"kind": "rejected", "chat": str(chat_id), "reason": "chat_not_allowlisted"})
            return False
        text = str(message.get("text") or "")
        if not text:
            return False
        token = bot.token if bot else self.bots[0].token
        reply = await self.handle_text(text)
        sent = await self._send(token, str(chat_id), reply)
        self._status.handled += 1
        self._status.last_update_ts = time.time()
        self._record(
            {
                "kind": "command",
                "bot": bot.name if bot else "default",
                "chat": _mask_chat(chat_id),
                "command": parse_command(text)[0],
                "ok": sent,
            }
        )
        return sent

    # ── worker lifecycle ───────────────────────────────────────────
    async def run(self) -> None:
        if not self._status.configured:
            self._status.last_error = "; ".join(self.problems) or "not configured"
            log.warning("telegram_bridge_not_started: %s", self._status.last_error)
            return
        self._stop.clear()
        self._status.running = True
        self._tasks = [
            asyncio.create_task(self._poll_bot(bot), name=f"telegram-bridge-{bot.name}")
            for bot in self.bots
        ]
        try:
            await asyncio.gather(*self._tasks)
        finally:
            self._status.running = False

    async def _poll_bot(self, bot: TelegramBot) -> None:
        verified = await asyncio.to_thread(self._verify_bot, bot.token)
        self._status.verified = verified
        if not verified:
            self._status.last_error = f"{bot.name}: getMe rejected the token or network unavailable"
            self._record({"kind": "error", "bot": bot.name, "reason": "getMe_failed"})
            return
        failures = 0
        while not self._stop.is_set():
            offset = self._offsets.get(bot.name)
            try:
                status, body = await self._fetch_updates(bot.token, offset)
            except Exception as exc:  # network down: back off, never spin
                status, body = 0, {"description": type(exc).__name__}
            if status == 200 and isinstance(body, dict) and body.get("ok"):
                failures = 0
                for update in body.get("result") or []:
                    if not isinstance(update, dict):
                        continue
                    update_id = update.get("update_id")
                    try:
                        await self.handle_update(update, bot=bot)
                    finally:
                        if isinstance(update_id, int):
                            self._offsets[bot.name] = update_id + 1
                self._save_state()
                continue
            failures += 1
            description = str(body.get("description") if isinstance(body, dict) else "")[:200]
            self._status.last_error = f"{bot.name}: HTTP {status} {description}".strip()
            self._record({"kind": "error", "bot": bot.name, "status": status, "reason": description})
            if status == 409:  # a webhook owns this token; polling can never win
                log.warning("telegram_bridge_webhook_conflict bot=%s", bot.name)
                return
            await asyncio.sleep(min(60, 2**min(failures, 5)))

    @staticmethod
    def _verify_bot(token: str) -> bool:
        try:
            status, body = _http_json(f"{API_ROOT}/bot{token}/getMe")
        except Exception:
            return False
        return status == 200 and isinstance(body, dict) and body.get("ok") is True

    async def stop(self) -> None:
        self._stop.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        self._status.running = False

    def status(self) -> dict[str, Any]:
        payload = asdict(self._status)
        payload["problems"] = self.problems
        payload["backend"] = self.backend_base()
        return payload


def _mask_chat(chat_id: Any) -> str:
    raw = str(chat_id)
    return raw[:3] + "…" + raw[-2:] if len(raw) > 6 else "…"


def _render_backend(cmd: str, status: int, body: Any) -> str:
    if status >= 400:
        detail = ""
        if isinstance(body, dict):
            detail = str(body.get("detail") or body.get("error") or "")[:300]
        return f"/{cmd}: backend returned HTTP {status}{(' — ' + detail) if detail else ''}"
    if isinstance(body, (dict, list)):
        text = json.dumps(body, indent=2, ensure_ascii=False, default=str)
    else:
        text = str(body)
    if len(text) > 1200:
        text = text[:1200] + "\n… truncated"
    return f"/{cmd} (HTTP {status})\n{text}"


_BRIDGE: TelegramBridge | None = None


def get_bridge() -> TelegramBridge:
    global _BRIDGE
    if _BRIDGE is None:
        _BRIDGE = TelegramBridge()
    return _BRIDGE


async def start_bridge() -> TelegramBridge:
    bridge = get_bridge()
    if not bridge.status()["running"]:
        asyncio.create_task(bridge.run(), name="telegram-inbound-bridge")
    return bridge


async def restart_bridge() -> TelegramBridge:
    """Rebuild the bridge from current credentials and start it.

    Credentials edited in the Config UI are read at construction, so a running
    worker would otherwise keep polling the old token until process restart.
    Unconfigured is a valid result: the new status explains what is missing.
    """
    global _BRIDGE
    if _BRIDGE is not None:
        await _BRIDGE.stop()
    _BRIDGE = TelegramBridge()
    if _BRIDGE.status()["configured"]:
        asyncio.create_task(_BRIDGE.run(), name="telegram-inbound-bridge")
    return _BRIDGE


async def stop_bridge() -> None:
    if _BRIDGE is not None:
        await _BRIDGE.stop()
