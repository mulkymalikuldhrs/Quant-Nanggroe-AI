"""LLM provider settings — one editable source for every agent/council call.

The dashboard (`/api/llm-providers`), the CLI (`qna.py llm ...`) and the
in-process agents all read this module. A custom OpenAI-compatible endpoint is
configured with a base URL + API key; no code path needs an environment edit.

Security invariants:

* The API key is written only to ``config/llm_providers.json`` (mode 0600) and
  is **never** returned by :func:`public_view` — callers see ``api_key_set``
  and a last-4 hint at most.
* Environment variables override the file so an operator can inject a secret
  without persisting it. Precedence: ``QNA_LLM_*`` > generic ``OPENAI_*`` >
  file.
* Saving without a new key preserves the stored key; clearing requires the
  explicit ``clear_api_key`` flag. This prevents a masked read from erasing a
  real credential.
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(os.environ.get("QNA_LLM_CONFIG", "config/llm_providers.json"))

ENV_KEYS = ("QNA_LLM_API_KEY", "QNAI_OPENAI_API_KEY", "OPENAI_API_KEY")
ENV_BASE_URLS = ("QNA_LLM_BASE_URL", "OPENAI_BASE_URL")
ENV_MODELS = ("QNA_LLM_MODEL", "QNA_DEEP_MODEL")
ENV_PROVIDERS = ("QNA_LLM_PROVIDER",)

DEFAULTS: dict[str, Any] = {
    "provider": "openai",
    "model": "gpt-4o",
    "base_url": "",
    "api_key": "",
    "timeout_seconds": 60,
    "max_tokens": 4096,
}


def _first_env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def validate_base_url(base_url: str) -> None:
    """Reject non-HTTP endpoints before any request carries a credential."""
    if base_url and not (
        base_url.startswith("http://") or base_url.startswith("https://")
    ):
        raise ValueError("base_url must start with http:// or https://")


def config_path() -> Path:
    """Current settings path (resolved at call time, not import time)."""
    return Path(os.environ.get("QNA_LLM_CONFIG", str(DEFAULT_PATH)))


def load(path: Path | None = None) -> dict[str, Any]:
    """Load file settings merged with environment overrides."""
    target = path or config_path()
    data = dict(DEFAULTS)
    if target.exists():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update({k: v for k, v in raw.items() if v is not None})
        except (OSError, json.JSONDecodeError):
            # A malformed settings file must not silently become defaults:
            # callers get an explicit error key and the effective DEFAULTS.
            data["error"] = f"unreadable settings file: {target}"

    if (env := _first_env(ENV_PROVIDERS)) is not None:
        data["provider"] = env
    if (env := _first_env(ENV_MODELS)) is not None:
        data["model"] = env
    if (env := _first_env(ENV_BASE_URLS)) is not None:
        data["base_url"] = env
    if (env := _first_env(ENV_KEYS)) is not None:
        data["api_key"] = env
        data["api_key_source"] = "env"
    else:
        data["api_key_source"] = "file" if data.get("api_key") else "unset"

    try:
        data["timeout_seconds"] = int(data.get("timeout_seconds") or DEFAULTS["timeout_seconds"])
    except (TypeError, ValueError):
        data["timeout_seconds"] = DEFAULTS["timeout_seconds"]
    try:
        data["max_tokens"] = int(data.get("max_tokens") or DEFAULTS["max_tokens"])
    except (TypeError, ValueError):
        data["max_tokens"] = DEFAULTS["max_tokens"]
    return data


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 4:
        return "****"
    return f"…{key[-4:]}"


def public_view(path: Path | None = None) -> dict[str, Any]:
    """Settings safe for the dashboard: no secret material."""
    data = load(path)
    key = str(data.pop("api_key", "") or "")
    data["api_key_set"] = bool(key)
    data["api_key_hint"] = _mask_key(key)
    data["config_path"] = str(path or config_path())
    return data


def save(
    updates: dict[str, Any],
    path: Path | None = None,
    *,
    clear_api_key: bool = False,
) -> dict[str, Any]:
    """Persist a partial update atomically, preserving an omitted key.

    Raises ``ValueError`` for invalid field types rather than writing a file
    the router cannot use. Returns the public view.
    """
    target = path or config_path()
    current = dict(DEFAULTS)
    if target.exists():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                current.update({k: v for k, v in raw.items() if v is not None})
        except (OSError, json.JSONDecodeError):
            current = dict(DEFAULTS)

    previous_base = str(current.get("base_url") or "").strip()
    previous_key = str(current.get("api_key") or "").strip()

    allowed = {"provider", "model", "base_url", "api_key", "timeout_seconds", "max_tokens"}
    unknown = set(updates) - allowed
    if unknown:
        raise ValueError(f"unknown settings fields: {sorted(unknown)}")

    for name in ("provider", "model", "base_url", "api_key"):
        if name in updates:
            value = updates[name]
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{name} must be a string")
            # An omitted or blank key preserves the stored credential; only
            # clear_api_key may erase it. This keeps a masked form write from
            # silently destroying the secret.
            if name == "api_key" and not (value or "").strip() and not clear_api_key:
                continue
            current[name] = (value or "").strip()

    for name in ("timeout_seconds", "max_tokens"):
        if name in updates and updates[name] is not None:
            try:
                value = int(updates[name])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} must be an integer") from exc
            if value <= 0:
                raise ValueError(f"{name} must be positive")
            current[name] = value

    if clear_api_key:
        current["api_key"] = ""

    # Validate base URL shape when set; empty means provider default.
    base_url = str(current.get("base_url") or "")
    validate_base_url(base_url)

    # A changed endpoint must not silently inherit a stored or environment key:
    # that turns an admin URL edit into credential redirection. "clear_api_key"
    # only clears the file copy; an environment key survives it. An environment
    # key always wins in resolve(), so an explicit file key cannot make a new
    # endpoint safe while that environment key is active.
    env_key = (_first_env(ENV_KEYS) or "").strip()
    env_base = (_first_env(ENV_BASE_URLS) or "").strip()
    explicit_key = str(updates.get("api_key") or "").strip()
    if "base_url" in updates and base_url.strip() != previous_base:
        # An environment key wins over any file key, so an explicit key in this
        # payload cannot stop it being sent to the new host.
        if env_key and not env_base:
            raise ValueError(
                "changing base_url requires unsetting the environment API key "
                "or setting an environment base URL"
            )
        if previous_key and not clear_api_key and not explicit_key:
            raise ValueError(
                "changing base_url requires an explicit api_key or clear_api_key"
            )

    payload = {key: current.get(key, DEFAULTS[key]) for key in DEFAULTS}
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        try:
            os.chmod(tmp_name, 0o600)
        except OSError:
            pass  # Windows may not honour POSIX bits; ACLs still apply.
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return public_view(target)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so a 302 cannot forward the Authorization header."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


def open_no_redirect(request: urllib.request.Request, timeout: float) -> Any:
    """Open an authenticated request without following redirects."""
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def probe(base_url: str, api_key: str, timeout: float = 10.0) -> dict[str, Any]:
    """One authenticated ``GET {base_url}/models`` probe.

    A 401/404 still proves the host answered, so the status code is returned
    rather than collapsed into a boolean. The API key is never echoed.
    Redirects are not followed.
    """
    validate_base_url(base_url)
    url = base_url.rstrip("/") + "/models"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {api_key}"})
    try:
        with open_no_redirect(request, timeout=timeout) as response:
            body = response.read(200_000).decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
                count = len(payload.get("data", [])) if isinstance(payload, dict) else 0
            except json.JSONDecodeError:
                count = 0
            return {"reachable": True, "status_code": response.status, "models_count": count}
    except urllib.error.HTTPError as exc:
        return {"reachable": False, "status_code": exc.code, "error": f"HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"reachable": False, "status_code": None, "error": str(exc)[:200]}


def resolve(path: Path | None = None) -> dict[str, Any]:
    """Keyword arguments for an OpenAI-compatible client.

    Returns ``model``, ``base_url`` (None when default), ``api_key`` and
    ``timeout_seconds``. Raises ``ValueError`` when no key is configured so
    callers fail closed instead of issuing an unauthenticated request.
    """
    data = load(path)
    key = str(data.get("api_key") or "")
    if not key:
        raise ValueError("no LLM API key configured (set it in Dashboard → LLM Providers or qna.py llm set)")
    base_url = str(data.get("base_url") or "")
    validate_base_url(base_url)
    return {
        "provider": str(data.get("provider") or DEFAULTS["provider"]),
        "model": str(data.get("model") or DEFAULTS["model"]),
        "base_url": base_url or None,
        "api_key": key,
        "timeout_seconds": int(data["timeout_seconds"]),
    }
