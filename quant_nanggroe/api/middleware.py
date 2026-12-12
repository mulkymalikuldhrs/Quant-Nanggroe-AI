"""API Middleware — Auth, security headers, rate limiting
======================================================="""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import time
import uuid
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from quant_nanggroe.security.auth import APIKeyAuth, JWTAuth, UserRole

logger = logging.getLogger(__name__)


# ── Auth Middleware ─────────────────────────────────────────────────────────


class AuthMiddleware(BaseHTTPMiddleware):
    """JWT + API key authentication middleware.

    Validates the ``Authorization`` header on every request to protected
    route prefixes.  Public endpoints (``/health``, ``/metrics``,
    ``/docs``, ``/openapi.json``) are bypassed.

    Accepts:
    - ``Authorization: Bearer <jwt_token>``  (JWT)
    - ``Authorization: ApiKey <api_key>``    (API key)

    On success, adds ``request.state.user_id`` and ``request.state.user_role``.
    On failure, returns **401 Unauthorized**.
    """

    def __init__(self, app: Any, auth: Optional[JWTAuth] = None,
                 api_key_auth: Optional[APIKeyAuth] = None,
                 exclude_paths: Optional[set[str]] = None,
                 local_mode: bool = False) -> None:
        super().__init__(app)
        # ponytail: single source of truth = injected auth (built from settings
        # in app.py, which fail-closes on the unset sentinel). Never re-read env
        # here — that created a second secret path divergent from app.py.
        if auth is None:
            secret = os.environ.get("QNAI_JWT_SECRET", "")
            if not secret:
                raise RuntimeError(
                    "AuthMiddleware constructed without auth and QNAI_JWT_SECRET unset. "
                    "Refusing to run with an ephemeral key (fail-closed)."
                )
            auth = JWTAuth(secret_key=secret)
        self._jwt = auth
        self._apikey = api_key_auth or APIKeyAuth()
        self._exclude_paths = exclude_paths or {"/health", "/metrics", "/docs",
                                                "/openapi.json", "/favicon.ico"}
        # QNA_AUTH_MODE=local is an explicit, loopback-only convenience for the
        # single-user desktop deployment. It is off unless app.py passes it in;
        # every non-loopback client still needs a key or JWT.
        self._local_mode = bool(local_mode)
        self._local_warned = False
        if not os.environ.get("QNAI_API_KEY", "") and not self._local_mode:
            logger.warning("No QNAI_API_KEY set; auth ENFORCED (all /api/* require token).")

    @staticmethod
    def _is_loopback(request: Request) -> bool:
        client = request.client
        host = getattr(client, "host", "") if client else ""
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    _LOCAL_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1"})

    @classmethod
    def _is_local_same_origin(cls, request: Request) -> bool:
        """True only for a request addressed to a loopback host by name.

        The TCP peer being loopback is not enough: any web page can issue a
        preflight-less simple request to ``127.0.0.1`` (the response is
        unreadable, but the mutation executes), and a DNS-rebinding page makes
        the response readable. Requiring the Host header to be a loopback name
        rejects rebinding, and requiring any Origin to match it rejects
        cross-site browser requests. Non-browser clients send no Origin.
        """
        def _hostname(value: str) -> str:
            try:
                return (urlsplit("//" + value).hostname or "").lower()
            except ValueError:
                return ""

        host = _hostname(request.headers.get("host", ""))
        if host not in cls._LOCAL_HOSTNAMES:
            return False
        origin = request.headers.get("origin")
        if origin:
            if _hostname(origin.partition("://")[2]) != host:
                return False
        if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
            return False
        return True

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        path = request.url.path

        # Bypass auth for public endpoints
        if path in self._exclude_paths or path.startswith(("/docs", "/redoc", "/openapi.json")):
            return await call_next(request)

        # Bypass auth for static files (dashboard UI) only.
        # ponytail: all /api/* authed, no exclusions (legacy otto proxy removed).
        if not path.startswith("/api/"):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header:
            if self._local_mode and self._is_loopback(request):
                if not self._is_local_same_origin(request):
                    return Response(
                        content='{"detail":"Local auth requires a loopback Host and same-origin request"}',
                        status_code=403, media_type="application/json",
                    )
                request.state.user_id = "local"
                request.state.user_role = UserRole.ADMIN
                if not self._local_warned:
                    logger.warning(
                        "QNA_AUTH_MODE=local: loopback /api/* accepted as local ADMIN "
                        "without credentials. Bind the API to 127.0.0.1 only."
                    )
                    self._local_warned = True
                return await call_next(request)
            return Response(
                content='{"detail":"Missing Authorization header"}',
                status_code=401, media_type="application/json",
            )

        try:
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                payload = self._jwt.validate_token(token)
                request.state.user_id = payload.user_id
                request.state.user_role = payload.role
            elif auth_header.startswith("ApiKey "):
                api_key = auth_header[7:]
                result = self._apikey.authenticate(api_key)
                if not result.success:
                    raise ValueError(result.error or "Invalid API key")
                request.state.user_id = result.user_id
                request.state.user_role = result.role or UserRole.VIEWER
            else:
                return Response(
                    content='{"detail":"Unsupported auth scheme (use Bearer or ApiKey)"}',
                    status_code=401, media_type="application/json",
                )
        except ValueError as e:
            return Response(
                content=json.dumps({"detail": str(e)}),
                status_code=401, media_type="application/json",
            )

        response = await call_next(request)
        return response


# ── Security Headers Middleware ──────────────────────────────────────────────


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security HTTP headers to every response.

    Headers applied:
    - ``Strict-Transport-Security`` (HSTS, 1 year)
    - ``X-Content-Type-Options: nosniff``
    - ``X-Frame-Options: DENY``
    - ``X-XSS-Protection: 1; mode=block``
    - ``Referrer-Policy: strict-origin-when-cross-origin``
    - ``Permissions-Policy`` (restrict geolocation, camera, microphone)
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(), usb=()"
        )
        return response


# ── Rate Limiting ───────────────────────────────────────────────────────────


def rate_limit_env_int(name: str, default: int) -> int:
    """Read a positive integer rate limit; malformed config refuses to start."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < 1:
        raise ValueError(f"{name} must be >= 1, got {value}")
    return value


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple rate limiting middleware.

    Tracks requests per client IP address and enforces a maximum
    number of requests per minute. Uses an in-memory sliding window.

    ``loopback_requests_per_minute`` exists because the dashboard proxies
    every browser call through one loopback socket, so a single operator
    browsing the whole app shares one bucket. A 43-page crawl measured ~195
    calls inside one window, tripping the 180/min cap and returning 429 for
    real page loads. Loopback traffic is not remotely reachable while the API
    binds 127.0.0.1, so it gets the larger cap; non-loopback clients keep the
    strict one.
    """

    def __init__(self, app: Any, requests_per_minute: int = 60,
                 loopback_requests_per_minute: Optional[int] = None) -> None:
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        if loopback_requests_per_minute is None:
            loopback_requests_per_minute = requests_per_minute
        # A loopback cap below the general cap would pin local traffic to the
        # stricter bucket, which is never the intent.
        self.loopback_requests_per_minute = max(
            loopback_requests_per_minute, requests_per_minute)
        self.requests: dict[str, list[float]] = {}
        self._request_count: int = 0

    @staticmethod
    def _is_loopback(host: Optional[str]) -> bool:
        if not host:
            return False
        if host == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        # ponytail: this runs BEFORE AuthMiddleware, so request.state.user_id
        # is always None here — key by Authorization fingerprint instead,
        # else all localhost clients share one global bucket (false 429s).
        auth = request.headers.get("Authorization", "")
        if auth:
            client_id = "key:" + hashlib.sha256(auth.encode()).hexdigest()[:32]
        else:
            client_id = request.client.host if request.client else "unknown"
        host = request.client.host if request.client else None
        limit = (self.loopback_requests_per_minute if self._is_loopback(host)
                 else self.requests_per_minute)
        now = time.time()

        self._request_count += 1
        # Prune stale entries every 100 requests to prevent memory leak
        if self._request_count % 100 == 0:
            self.requests = {
                ip: [t for t in timestamps if now - t < 60]
                for ip, timestamps in self.requests.items()
                if timestamps and any(now - t < 60 for t in timestamps)
            }

        if client_id not in self.requests:
            self.requests[client_id] = []

        self.requests[client_id] = [t for t in self.requests[client_id] if now - t < 60]

        if len(self.requests[client_id]) >= limit:
            return Response(content='{"detail":"Rate limit exceeded"}',
                            status_code=429, media_type="application/json")

        self.requests[client_id].append(now)
        response = await call_next(request)
        return response


# ── Request ID Middleware ────────────────────────────────────────────────────


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique request ID to every request/response.

    If the client supplies ``X-Request-ID``, it is reused; otherwise a
    12-character UUID is generated.  The ID is set on ``request.state``
    and echoed in the response header.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:12]
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
