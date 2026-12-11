"""Credentials API — read/write all configurable credentials via UI."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/credentials", tags=["Credentials"])


# ponytail: env mapping for the most common credential types.
# Add when a new provider appears.
_PROVIDER_ENV_MAP = {
    "openai": "QNAI_OPENAI_API_KEY",
    "anthropic": "QNAI_ANTHROPIC_API_KEY",
    "google": "QNAI_GOOGLE_API_KEY",
    "groq": "QNAI_GROQ_API_KEY",
    "nvidia": "QNAI_NVIDIA_API_KEY",
    "cohere": "QNAI_COHERE_API_KEY",
    "mistral": "QNAI_MISTRAL_API_KEY",
}


def bootstrap_env(creds: dict[str, Any] | None = None) -> int:
    """Load credentials from *creds* (or credentials.json) into os.environ.

    Returns number of env vars set. Idempotent — existing env vars are
    NOT overwritten unless they are empty.
    """
    if creds is None:
        try:
            creds = _load()
        except Exception:
            return 0
    count = 0
    # `apiKeys` are third-party provider credentials, not QNA identity tokens.
    # Never promote one into QNAI_API_KEY: that would make a vendor secret an
    # inbound auth credential for this API (P1-15).
    # LLM keys → QNAI_{PROVIDER}_API_KEY, AND the bare name the provider
    # clients actually read. `engine/nim_provider.py` calls
    # `os.getenv("OPENAI_API_KEY")`, so a key saved through the credentials UI
    # used to land only under the QNAI_-prefixed name and was then read by
    # nothing: the UI reported a stored credential while every live provider
    # client saw no key at all. Both names are set so the two conventions
    # actually meet; the bare one never overwrites an explicit .env value.
    _BARE_PROVIDER_ENV = {
        "QNAI_OPENAI_API_KEY": "OPENAI_API_KEY",
        "QNAI_ANTHROPIC_API_KEY": "ANTHROPIC_API_KEY",
        "QNAI_GOOGLE_API_KEY": "GOOGLE_API_KEY",
        "QNAI_GROQ_API_KEY": "GROQ_API_KEY",
        "QNAI_NVIDIA_API_KEY": "NVIDIA_API_KEY",
        "QNAI_COHERE_API_KEY": "COHERE_API_KEY",
        "QNAI_MISTRAL_API_KEY": "MISTRAL_API_KEY",
    }
    for k in creds.get("llmKeys", []):
        prov = (k.get("provider") or "").lower().strip()
        env = _PROVIDER_ENV_MAP.get(prov)
        if env and k.get("key"):
            if not os.environ.get(env):
                os.environ[env] = k["key"]
                count += 1
            bare = _BARE_PROVIDER_ENV.get(env)
            if bare and not os.environ.get(bare):
                os.environ[bare] = k["key"]
                count += 1
    # Brokers → MT5_LOGIN_*/PASS_*/SERVER_*
    for b in creds.get("brokers", []):
        name = (b.get("name") or "").upper().replace(" ", "_")
        if not name:
            continue
        for field, prefix in [("login", "MT5_LOGIN_"), ("password", "MT5_PASS_"), ("server", "MT5_SERVER_")]:
            val = b.get(field)
            env = prefix + name
            if val and not os.environ.get(env):
                os.environ[env] = str(val)
                count += 1
    return count


# ── I/O ──────────────────────────────────────────────────────────────────────


def _cred_path() -> Path:
    """Path to credentials.json — next to the config dir."""
    base = Path(os.environ.get("QNAI_STATE_DIR", Path(__file__).resolve().parent.parent.parent.parent))
    return base / "config" / "credentials.json"


def _load() -> dict[str, Any]:
    p = _cred_path()
    if not p.exists():
        return _defaults()
    try:
        return json.loads(p.read_text())
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("credentials_load_fallback: %s", e)
        return _defaults()


# Public store surface for other modules (account connections, CLI). Kept
# thin so there is exactly one ACL/atomic-write implementation.
def load_store(*, strict: bool = False) -> dict[str, Any]:
    """Read credentials.json. ``strict`` refuses to substitute defaults.

    A caller that will WRITE (account add/edit) must use ``strict=True``: a
    corrupt file must not be replaced by an empty default store, which would
    silently erase every unrelated credential.
    """
    if not strict:
        return _load()
    p = _cred_path()
    if not p.exists():
        return _defaults()
    return json.loads(p.read_text())


def save_store(data: dict[str, Any]) -> None:
    _save(data)


def mask_store(data: dict[str, Any]) -> dict[str, Any]:
    return _mask_credentials(data)


def preserve_omitted_secrets(current: dict[str, Any], incoming: dict[str, Any]) -> None:
    _preserve_omitted_secrets(current, incoming)


def _is_secret_field(name: str) -> bool:
    """True for fields whose value is a credential, not display metadata."""
    normalized = name.lower().replace("-", "_")
    if normalized in {
        "key", "apikey", "api_key", "secret", "password", "passwd",
        "token", "accesstoken", "access_token", "clientsecret",
        "client_secret", "privatekey", "private_key", "passphrase",
    }:
        return True
    return normalized.endswith(
        ("_key", "_secret", "_password", "_passwd", "_token", "_passphrase")
    )


def _mask_credentials(data: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with every secret value replaced by presence metadata.

    GET must never hand a stored API key, broker password, or channel bot
    token to the browser. The walk is recursive over the whole store: a
    nested ``channels.telegram.bot_token`` is exactly as sensitive as a
    top-level LLM key, and a collection allowlist silently missed it.
    """
    masked = json.loads(json.dumps(data, default=str))

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for field in list(node):
                if _is_secret_field(field) and not field.startswith("has_"):
                    value = node.pop(field)
                    node[f"has_{field}"] = bool(value)
                    if value:
                        node[f"{field}_last4"] = str(value)[-4:]
                else:
                    walk(node[field])
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(masked)
    return masked


def _strip_masking_metadata(node: Any) -> None:
    """Remove ``has_*``/``*_last4`` markers before anything is persisted.

    Recursive for the same reason masking is: channel credentials are nested,
    and a top-level-only strip would write ``has_bot_token`` to disk.
    """
    if isinstance(node, dict):
        for field in [k for k in node if k.startswith("has_") or k.endswith("_last4")]:
            node.pop(field, None)
        for value in node.values():
            _strip_masking_metadata(value)
    elif isinstance(node, list):
        for item in node:
            _strip_masking_metadata(item)


def _preserve_omitted_secrets(
    current: dict[str, Any], incoming: dict[str, Any]
) -> None:
    """Keep a stored secret when the dashboard saves an entry without it.

    The UI holds masked metadata, not the secret, so its save payload omits
    the key/password/token. Treating omission as deletion silently erased every
    credential on the next settings save; only an explicit value replaces it.
    Recursive over nested dicts (``channels.telegram``) and over lists of
    records matched by ``id``.
    """
    _strip_masking_metadata(incoming)

    def walk(old: Any, new: Any) -> None:
        if isinstance(old, dict) and isinstance(new, dict):
            for field, value in old.items():
                if _is_secret_field(field) and field not in new:
                    new[field] = value
                elif field in new:
                    walk(value, new[field])
        elif isinstance(old, list) and isinstance(new, list):
            old_by_id = {
                item.get("id"): item
                for item in old
                if isinstance(item, dict) and item.get("id")
            }
            for item in new:
                if isinstance(item, dict) and item.get("id") in old_by_id:
                    walk(old_by_id[item["id"]], item)

    walk(current, incoming)


def _deep_merge(current: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Merge maps recursively; lists and scalars replace whole.

    Channel credentials are nested (``channels.telegram``). A plain top-level
    ``update`` would drop any sibling channel when the UI saves one of them.
    """
    merged = dict(current)
    for key, value in incoming.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _restrict_windows_acl(path: Path) -> None:
    """Remove inherited ACLs and grant only the owner, SYSTEM, Administrators.

    ``os.open(..., 0o600)`` is a POSIX mode; Windows ignores it, so a file in
    ``config/`` inherits ``Authenticated Users:(M)``. A credentials file must
    fail closed: if ``icacls`` cannot apply the restriction, raise instead of
    leaving secrets readable by every local user.
    """
    user = os.environ.get("USERNAME") or ""
    if not user:
        raise OSError("cannot restrict credentials ACL: USERNAME is unset")
    # *S-1-5-18 = SYSTEM, *S-1-5-32-544 = BUILTIN\Administrators. SIDs avoid
    # localized group names.
    args = [
        "icacls",
        str(path),
        "/inheritance:r",
        "/grant:r",
        f"{user}:(F)",
        "*S-1-5-18:(F)",
        "*S-1-5-32-544:(F)",
    ]
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise OSError(f"cannot restrict credentials ACL: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise OSError(
            f"cannot restrict credentials ACL (icacls exit {result.returncode}): {detail}"
        )


def _save(data: dict[str, Any]) -> None:
    p = _cred_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{p.name}.", suffix=".tmp", dir=p.parent
    )
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        if os.name == "nt":
            # Restrict the directory and the empty temp file BEFORE any
            # secret is written: a crash must not leave a readable temp.
            _restrict_windows_acl(p.parent)
            _restrict_windows_acl(tmp)
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _defaults() -> dict[str, Any]:
    return {
        "apiKeys": [],
        "brokers": [],
        "exchanges": [],
        "riskLimits": {
            "maxPositionSize": 10,
            "maxSectorExposure": 40,
            "maxVaR": 10000,
            "maxDrawdown": 5,
            "maxLeverage": 2.0,
            "defaultStopLoss": 2,
            "defaultTakeProfit": 5,
        },
        "llmKeys": [],
        "channels": {
            "telegram": {
                "bot_token": "",
                "chat_id": "",
                "allowed_chat_ids": [],
            }
        },
    }


def _require_admin(request: Request | None) -> None:
    """Fail-closed ADMIN gate: absent role (getattr-None) -> 403.

    The previous form, `hasattr(request.state, "user_role") and ...`, passes
    when the attribute is MISSING -- a check that cannot fire reads as a check
    that passed. AuthMiddleware currently always sets user_role on /api/*, so
    the hole is latent, but an absent attribute means the caller is
    unauthenticated, and an unauthenticated caller must never reach a handler
    that writes os.environ. Mirrors risk_config.py:33-39.
    """
    from quant_nanggroe.security.auth import UserRole

    role = getattr(getattr(request, "state", None), "user_role", None)
    if role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")


@router.get("")
def get_credentials(request: Request) -> dict[str, Any]:
    # FIX S3: Require ADMIN role for credential access
    _require_admin(request)
    return _mask_credentials(_load())


@router.put("")
def update_credentials(body: dict[str, Any], request: Request) -> dict[str, Any]:
    # FIX S3: Require ADMIN role for credential modification
    _require_admin(request)
    # Connection records carry role/enabled/login/server and are governed by
    # /api/accounts/connections (set_role, /activate, confirm). Accepting a
    # "brokers" body here would rewrite those fields and bypass that surface.
    if "brokers" in body:
        raise HTTPException(
            status_code=400,
            detail="brokers are managed via /api/accounts/connections, not /api/credentials",
        )
    current = _load()
    # merge: keep keys not present in body, override present ones
    _preserve_omitted_secrets(current, body)
    current = _deep_merge(current, body)
    _save(current)
    logger.info("credentials_updated: %d top-level keys", len(body))
    return {"status": "saved", "keys": list(body.keys())}


@router.post("/test/{kind}/{cred_id}")
def test_connection(kind: str, cred_id: str) -> dict[str, Any]:
    """Lightweight connectivity test: pings a well-known endpoint."""
    import socket

    creds = _load()
    items = creds.get(kind, []) if kind in ("apiKeys", "brokers", "exchanges", "llmKeys") else []
    item = next((c for c in items if c.get("id") == cred_id), None)
    if not item:
        raise HTTPException(404, f"{kind}/{cred_id} not found")

    # ponytail: socket-based ping, full exchange handshake when MT5 bridge is wired
    host = item.get("server", item.get("host", ""))
    host = host.split(":")[0] if host else "api." + item.get("name", "example.com").lower().replace(" ", "")
    try:
        socket.setdefaulttimeout(5)
        socket.gethostbyname(host)
        return {"status": "ok", "message": f"DNS resolved: {host}", "cred_id": cred_id}
    except Exception as e:
        return {"status": "error", "message": str(e), "cred_id": cred_id}


@router.post("/apply")
def apply_credentials(request: Request) -> dict[str, Any]:
    """Apply current credentials.json to os.environ.

    Call this after editing via UI so the system picks up new keys without
    a full restart. Idempotent — existing env vars are not overwritten.

    ADMIN only. bootstrap_env() writes straight into os.environ, so this is a
    process-wide state mutation, not a read: any VIEWER-scoped caller could
    inject stored API keys into the running process. The handler previously
    had no role check at all, unlike its siblings.
    """
    _require_admin(request)
    count = bootstrap_env()
    return {"status": "applied", "env_vars_set": count}
