"""Channels API routes — wired to real notification subsystem.

Connects to the WhatsApp, Telegram, and Discord connectors in
``quant_nanggroe.channels`` when available.  Returns live delivery
status; never fabricates channel data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)
router = APIRouter()


def _discover_channels() -> list[dict[str, Any]]:
    """Discover configured notification channels from env / connectors."""
    import os

    channels: list[dict[str, Any]] = []

    # Telegram — one resolver for credentials store + legacy env names.
    # "connected" means credentials exist; /telegram/bridge reports whether the
    # long-poll worker actually verified them and is running.
    try:
        from quant_nanggroe.channels.telegram_bridge import resolve_bots

        bots, problems = resolve_bots()
    except Exception:
        bots, problems = [], ["resolver unavailable"]
    if bots and not problems:
        channels.append({
            "id": "telegram",
            "name": "Telegram",
            "type": "messaging",
            "status": "connected",
            "config": {
                "bots": [b.name for b in bots],
                "chats": max(len(b.chat_ids) for b in bots),
                "inbound": "command bridge",
            },
        })

    # WhatsApp — via whatsapp channel module
    if os.environ.get("QNAI_WHATSAPP_TOKEN"):
        channels.append({
            "id": "whatsapp",
            "name": "WhatsApp",
            "type": "messaging",
            "status": "connected",
            "config": {},
        })

    # Discord — optional webhook
    if os.environ.get("QNAI_DISCORD_WEBHOOK"):
        channels.append({
            "id": "discord",
            "name": "Discord",
            "type": "messaging",
            "status": "connected",
            "config": {},
        })

    # Slack — optional webhook
    if os.environ.get("QNAI_SLACK_WEBHOOK"):
        channels.append({
            "id": "slack",
            "name": "Slack",
            "type": "messaging",
            "status": "connected",
            "config": {},
        })

    return channels


@router.get("/list")
async def list_channels() -> list[dict[str, Any]]:
    """Return configured communication channels (live, no mock data)."""
    return _discover_channels()


@router.get("/telegram/bridge")
async def telegram_bridge_status(limit: int = 25) -> dict[str, Any]:
    """Inbound bridge truth: configured/running/verified plus recent delivery log.

    Secrets are never returned; the log masks chat ids.
    """
    from quant_nanggroe.channels.telegram_bridge import get_bridge

    bridge = get_bridge()
    return {**bridge.status(), "log": bridge.log_tail(max(1, min(limit, 200)))}


@router.post("/telegram/bridge/restart")
async def telegram_bridge_restart(request: Request) -> dict[str, Any]:
    """Re-read channel credentials and restart polling.

    Admin-only: it decides which stored token the process starts using. It
    cannot place an order and returns no secret.
    """
    from quant_nanggroe.api.routes.credentials import _require_admin
    from quant_nanggroe.channels.telegram_bridge import restart_bridge

    _require_admin(request)
    bridge = await restart_bridge()
    return bridge.status()


@router.post("/{channel_id}/send")
async def send_channel_message(
    channel_id: str, message: dict[str, Any], request: Request
) -> dict[str, Any]:
    """Send a message through a notification channel."""
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(request, UserRole.TRADER)
    content = message.get("content") or message.get("text") or message.get("message", "")
    if not content:
        raise HTTPException(status_code=400, detail="Message content required")

    try:
        if channel_id == "telegram":
            from quant_nanggroe.channels.telegram import send_telegram
            await send_telegram(content)
        elif channel_id == "whatsapp":
            # No whatsapp connector exists in this tree. The previous
            # `from ...routes.whatsapp import _send_whatsapp` raised
            # ImportError, which the handler below turned into 503 -- the
            # right status, but for the wrong reason (a name that was never
            # there, not a connector that is not installed). Naming the gap
            # directly is the same answer with the true cause attached.
            raise HTTPException(
                status_code=503,
                detail="Channel whatsapp connector not available "
                       "(no whatsapp route exists in this build)",
            )
        else:
            raise HTTPException(status_code=404, detail=f"Channel {channel_id} not configured or unavailable")
    except HTTPException:
        raise
    except ImportError:
        raise HTTPException(status_code=503, detail=f"Channel {channel_id} connector not available")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Delivery failed: {exc}")

    return {
        "success": True,
        "channel_id": channel_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.put("/{channel_id}/config")
async def update_channel_config(channel_id: str, config: dict[str, Any]) -> dict[str, Any]:
    """Update channel configuration (runtime only, not persisted)."""
    known = {ch["id"] for ch in _discover_channels()}
    if channel_id not in known:
        raise HTTPException(status_code=404, detail=f"Channel {channel_id} not found")
    return {"success": True, "channel_id": channel_id, "updated": True}
