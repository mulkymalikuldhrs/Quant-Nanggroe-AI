"""LLM provider settings API — dashboard + CLI share one file.

`GET` returns a masked view (never the key). `PUT` writes atomically with mode
0600. `POST /test` performs one authenticated `GET /models` probe against the
configured base URL so an operator can verify a custom endpoint before any
agent uses it.

Writes demand the ADMIN role because the saved key is later used by every
agent call; reads remain behind the normal API auth middleware.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from quant_nanggroe.llm import provider_settings
from quant_nanggroe.security.auth import UserRole, require_role

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/llm-providers", tags=["LLM Providers"])


class ProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    timeout_seconds: Optional[int] = None
    max_tokens: Optional[int] = None
    clear_api_key: bool = False


@router.get("")
async def get_provider_settings() -> dict[str, Any]:
    """Effective settings with the API key masked."""
    return provider_settings.public_view()


@router.put("")
async def update_provider_settings(body: ProviderUpdate, request: Request) -> dict[str, Any]:
    """Persist a partial update. An omitted key is preserved."""
    require_role(request, UserRole.ADMIN)
    updates = body.model_dump(exclude_unset=True)
    clear = bool(updates.pop("clear_api_key", False))
    if not updates and not clear:
        raise HTTPException(400, "No provider fields provided")
    try:
        return provider_settings.save(updates, clear_api_key=clear)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/test")
async def test_provider_settings(request: Request) -> dict[str, Any]:
    """Probe the stored endpoint with the stored key.

    A request may not supply a URL or a key. Accepting either made this
    endpoint a credential-exfiltration primitive: an authenticated caller
    could pair the stored key with an arbitrary host, or send a key of their
    own to bypass the host allow-list while the response looked like a normal
    probe. A configuration change is `PUT` behind the same ADMIN gate; a probe
    only verifies what is already saved.
    """
    require_role(request, UserRole.ADMIN)
    current = provider_settings.load()
    base_url = (current.get("base_url") or "").strip() or "https://api.openai.com/v1"
    api_key = (current.get("api_key") or "").strip()
    if not api_key:
        raise HTTPException(400, "No API key configured")
    try:
        provider_settings.validate_base_url(base_url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result = await asyncio.to_thread(
        provider_settings.probe,
        base_url,
        api_key,
        float(current.get("timeout_seconds", 60)),
    )
    result["base_url"] = base_url
    return result
