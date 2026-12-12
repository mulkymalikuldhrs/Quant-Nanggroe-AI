"""Telegram inbound bridge invariants.

The bridge is the first inbound path into QNA, so the negative controls here
matter more than the happy path: an unauthorized chat, an empty allowlist, an
unconfigured bridge, and a trade verb must all produce *no* action.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from quant_nanggroe.channels import telegram_bridge as tb
from quant_nanggroe.channels.telegram_bridge import (
    HELP_TEXT,
    TelegramBot,
    TelegramBridge,
    is_authorized,
    parse_command,
)


def _bot(chat_id: str = "123456") -> TelegramBot:
    return TelegramBot(name="testbot", token="bot-token", chat_ids=(chat_id,))


def _bridge(tmp_path, **overrides) -> TelegramBridge:
    sent: list[tuple[str, str, str]] = []

    async def send(token, chat_id, text):
        sent.append((token, chat_id, text))
        return True

    async def backend_get(path):
        return 200, {"path": path}

    async def backend_post(path, body):
        return 200, {"reply": f"echo:{body.get('message')}"}

    kwargs = dict(
        bots=[_bot()],
        problems=[],
        send=send,
        backend_get=backend_get,
        backend_post=backend_post,
        state_path=tmp_path / "state.json",
        log_path=tmp_path / "bridge.jsonl",
    )
    kwargs.update(overrides)
    bridge = TelegramBridge(**kwargs)
    bridge.sent = sent  # type: ignore[attr-defined]
    return bridge


def test_parse_command_strips_bot_suffix_and_argument():
    assert parse_command("/status@qna_bot") == ("status", "")
    assert parse_command("/close EURUSD") == ("close", "EURUSD")
    assert parse_command("how is the book?") == ("chat", "how is the book?")
    assert parse_command("  ") == ("empty", "")


def test_authorization_is_exact_and_empty_denies():
    assert is_authorized("123456", ("123456",)) is True
    assert is_authorized(123456, ("123456",)) is True
    assert is_authorized("1234567", ("123456",)) is False
    # An empty allowlist must never mean "everyone".
    assert is_authorized("123456", ()) is False


def test_unconfigured_bridge_never_polls_or_sends(tmp_path):
    calls = []

    async def fetch(token, offset):
        calls.append((token, offset))
        return 200, {"ok": True, "result": []}

    async def send(token, chat_id, text):
        calls.append((token, chat_id, text))
        return True

    bridge = TelegramBridge(
        bots=[],
        problems=["no bot token"],
        fetch_updates=fetch,
        send=send,
        state_path=tmp_path / "state.json",
        log_path=tmp_path / "log.jsonl",
    )
    asyncio.run(bridge.run())
    status = bridge.status()
    assert status["configured"] is False
    assert status["running"] is False
    assert calls == []
    assert "no bot token" in status["last_error"]


def test_update_from_unauthorized_chat_is_dropped(tmp_path):
    bridge = _bridge(tmp_path)
    update = {"update_id": 1, "message": {"chat": {"id": 999}, "text": "/status"}}
    handled = asyncio.run(bridge.handle_update(update, bot=_bot("123456")))
    assert handled is False
    assert bridge.sent == []
    assert bridge.status()["rejected"] == 1


def test_every_advertised_command_has_a_route(tmp_path):
    """/help must not advertise a verb the handler answers with "Unknown".

    The command list is the operator's only map of this surface; a missing
    route makes an advertised capability fail closed as unknown instead of
    reading the backend.
    """
    advertised = [
        line.split()[0].lstrip("/")
        for line in HELP_TEXT.splitlines()
        if line.startswith("/")
    ]
    assert {"status", "risk", "portfolio", "accounts", "monitor", "audit"} <= set(advertised)
    for cmd in advertised:
        if cmd in ("help",):
            continue
        bridge = _bridge(tmp_path)
        reply = asyncio.run(bridge.handle_text(f"/{cmd}"))
        assert "Unknown command" not in reply, f"/{cmd} is advertised but unrouted"


def test_status_command_reads_backend_and_replies(tmp_path):
    bridge = _bridge(tmp_path)
    update = {"update_id": 2, "message": {"chat": {"id": "123456"}, "text": "/status"}}
    assert asyncio.run(bridge.handle_update(update, bot=_bot())) is True
    assert bridge.sent and bridge.sent[0][1] == "123456"
    assert "/api/qna-status" in bridge.sent[0][2]
    events = bridge.log_tail()
    assert events[-1]["command"] == "status" and events[-1]["ok"] is True


def test_trade_verb_is_refused_without_calling_the_assistant(tmp_path):
    posted: list[str] = []

    async def backend_post(path, body):
        posted.append(path)
        return 200, {"reply": "should not happen"}

    bridge = _bridge(tmp_path, backend_post=backend_post)
    reply = asyncio.run(bridge.handle_text("close EURUSD"))
    assert "read-only" in reply.lower()
    assert posted == []


def test_plain_message_goes_to_the_read_only_assistant(tmp_path):
    bridge = _bridge(tmp_path)
    reply = asyncio.run(bridge.handle_text("what is the current drawdown?"))
    assert reply == "echo:what is the current drawdown?"


def test_status_never_exposes_a_token(tmp_path, monkeypatch):
    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    bridge = _bridge(tmp_path)
    payload = bridge.status()
    assert "bot-token" not in json.dumps(payload)


def test_nested_channel_secret_is_masked_and_preserved(tmp_path, monkeypatch):
    from quant_nanggroe.api.routes import credentials as cred

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    cred._save(
        {
            "apiKeys": [],
            "channels": {
                "telegram": {
                    "bot_token": "123456:secret-token",
                    "chat_id": "42",
                }
            },
        }
    )
    masked = cred._mask_credentials(cred._load())
    telegram = masked["channels"]["telegram"]
    assert "bot_token" not in telegram
    assert telegram["has_bot_token"] is True
    assert telegram["bot_token_last4"] == "oken"

    # A UI save that round-trips the masked payload must keep the real token.
    incoming = {"channels": {"telegram": telegram}}
    cred._preserve_omitted_secrets(cred._load(), incoming)
    cred._save({"apiKeys": [], **incoming})
    stored = json.loads((tmp_path / "config" / "credentials.json").read_text())
    assert stored["channels"]["telegram"]["bot_token"] == "123456:secret-token"
    assert "has_bot_token" not in stored["channels"]["telegram"]


def test_resolver_reports_problems_instead_of_open_bot(tmp_path, monkeypatch):
    monkeypatch.delenv("QNA_TELEGRAM_BOT_TOKEN_AUTOBOT", raising=False)
    monkeypatch.delenv("QNA_TELEGRAM_BOT_TOKEN_TRADERBOT", raising=False)
    monkeypatch.delenv("QNAI_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("QNA_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("QNAI_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    bots, problems = tb.resolve_bots()
    assert bots == []
    assert any("bot token" in p for p in problems)
    assert any("chat id" in p for p in problems)


def test_help_text_does_not_promise_order_commands():
    assert HELP_TEXT.startswith("QNA command bridge")
    assert "/status" in HELP_TEXT
    assert "close" not in HELP_TEXT.lower()


def test_api_save_keeps_token_and_restart_reads_new_credentials(tmp_path, monkeypatch):
    """The Config UI path: masked GET -> partial PUT -> restart.

    The token must survive a save that does not carry it, the sibling chat id
    must be replaced, and the restarted bridge must be built from the saved
    file -- without the token appearing in any response.
    """
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.app import create_app
    from quant_nanggroe.api.routes import credentials as cred

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    for name in (
        "QNA_TELEGRAM_BOT_TOKEN_AUTOBOT",
        "QNA_TELEGRAM_BOT_TOKEN_TRADERBOT",
        "QNAI_TELEGRAM_BOT_TOKEN",
        "QNA_TELEGRAM_CHAT_ID",
        "QNAI_TELEGRAM_CHAT_ID",
    ):
        monkeypatch.delenv(name, raising=False)

    secret = "123456:secret-token-value"  # secret-scan-fixture
    cred._save({"channels": {"telegram": {"bot_token": secret, "chat_id": "42"}}})

    async def _no_network(self):  # pragma: no cover - the task exits instantly
        return None

    monkeypatch.setattr(tb.TelegramBridge, "run", _no_network)
    monkeypatch.setattr(tb, "_BRIDGE", None)

    app = create_app()
    token = app.state.auth.create_token(user_id="probe", role="admin")
    client = TestClient(app, headers={"Authorization": f"Bearer {token}"})

    view = client.get("/api/credentials")
    assert view.status_code == 200
    tg = view.json()["channels"]["telegram"]
    assert "bot_token" not in tg
    assert tg["has_bot_token"] is True
    assert secret not in view.text

    saved = client.put(
        "/api/credentials",
        json={"channels": {"telegram": {"chat_id": "99", "allowed_chat_ids": ["99"]}}},
    )
    assert saved.status_code == 200
    stored = json.loads((tmp_path / "config" / "credentials.json").read_text())
    assert stored["channels"]["telegram"]["bot_token"] == secret
    assert stored["channels"]["telegram"]["chat_id"] == "99"

    restarted = client.post("/api/channels/telegram/bridge/restart")
    assert restarted.status_code == 200, restarted.text
    body = restarted.json()
    assert body["configured"] is True
    assert body["chats"] == 1
    assert secret not in restarted.text
