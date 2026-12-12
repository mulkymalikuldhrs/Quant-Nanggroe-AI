"""FastAPI Application — Main API server
=======================================
Lifespan events, router inclusion, CORS, auth middleware, health check endpoint.
Prometheus metrics, rate limiting, and proper CORS configuration.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import signal
import time
from pathlib import Path

# ponytail: load .env into os.environ BEFORE get_settings()/os.environ reads so
# QNAI_JWT_SECRET + QNAI_API_KEY (admin key, not a Settings field) are present.
# Without this, uvicorn-launched apps boot with empty env -> JWT guard refuses
# boot (C1) and API key auth has no registered key -> frontend 401s.
from quant_nanggroe import __version__

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:  # pragma: no cover - dotenv optional
    pass
# ponytail: also load credentials.json into os.environ so UI-configured keys
# are picked up by Settings + credential_manager at startup.
try:
    from quant_nanggroe.api.routes.credentials import bootstrap_env
    bootstrap_env()
except Exception:
    pass
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

from quant_nanggroe.api.middleware import (
    AuthMiddleware,
    RateLimitMiddleware,
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    rate_limit_env_int,
)
from quant_nanggroe.config import get_settings
from quant_nanggroe.observability import get_logger
from quant_nanggroe.security.auth import APIKeyAuth, JWTAuth, UserRole

logger = logging.getLogger(__name__)

# ── Prometheus Metrics ────────────────────────────────────────────────────────
# Idempotent registration: re-importing the module (e.g. under TestClient) must
# not re-register collectors on the default registry. Reuse the existing one.
try:
    REQUEST_COUNT = Counter(
        "qnai_http_requests_total",
        "Total HTTP requests",
        ["method", "endpoint", "status"],
    )
except ValueError:
    from prometheus_client import REGISTRY
    REQUEST_COUNT = REGISTRY._names_to_collectors["qnai_http_requests_total"]
try:
    REQUEST_LATENCY = Histogram(
        "qnai_http_request_duration_seconds",
        "HTTP request latency",
        ["method", "endpoint"],
    )
except ValueError:
    from prometheus_client import REGISTRY
    REQUEST_LATENCY = REGISTRY._names_to_collectors["qnai_http_request_duration_seconds"]

_DYNAMIC_PATH_SEGMENT = re.compile(
    r"^(?:\d+|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$"
)


def _request_log_kind(status: int) -> str:
    """Severity bucket for one HTTP status.

    503 is a fail-closed refusal (degraded /health, no broker, REAL-ONLY) and is
    the steady state while capital is NO-GO; logging it at ERROR every poll
    buried genuine 500s. Anything else 5xx is a defect and stays ERROR.
    """
    if status == 503:
        return "unavailable"
    if status >= 500:
        return "failed"
    if status >= 400:
        return "rejected"
    return "ok"


def _api_log_category(path: str) -> str:
    """Map /api/risk/drawdown/<id> to backend/api/risk/drawdown (no high cardinality)."""
    parts: list[str] = []
    for index, raw in enumerate(path.strip("/").split("/")[:4]):
        if index == 0 and raw.lower() == "api":
            continue
        if not raw or _DYNAMIC_PATH_SEGMENT.match(raw):
            continue
        safe = re.sub(r"[^a-z0-9_-]+", "_", raw.lower()).strip("_-")
        if safe:
            parts.append(safe)
    return "/".join(["backend", "api", *parts])


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup and shutdown events."""
    settings = get_settings()

    if os.environ.get("QNA_LOG_DISABLE") != "1" and "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            from quant_nanggroe.observability import configure_logging
            configure_logging()
        except Exception as exc:  # pragma: no cover - logging must never block boot
            logger.warning("categorized_logging_unavailable: %s", exc)

    # ── Startup ─────────────────────────────────────────────────────
    # Ensure _services dict is ready for lazy getter pattern.
    from quant_nanggroe.services import _ensure_state
    _ensure_state(app)

    # ponytail: get_* functions are already lazy singletons.  Run init +
    # exchange connect in background so /health responds immediately.
    app.state._services["startup_complete"] = False

    async def _background_init() -> None:
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, lambda: _init_services_blocking(app))
        except Exception as exc:
            logger.warning(
                "startup_services_unavailable",
                # `hint`, not `msg`: stdlib logging reserves LogRecord.msg, so
                # passing it in `extra` raises KeyError from inside the logging
                # call — turning every logged startup failure into an
                # unretrieved task exception and destroying the very evidence
                # the operator needed.
                extra={"error": str(exc), "hint": "Services not available — running without persistence"},
            )
        finally:
            app.state._services["startup_complete"] = True

    asyncio.create_task(_background_init())

    # ── Start autonomous trading scheduler if enabled ───────────────
    if os.environ.get("QNA_SCHEDULER_ENABLED", "0") == "1":
        try:
            from quant_nanggroe.utils.scheduler_lock import acquire_scheduler_lock
            if not acquire_scheduler_lock():
                logger.warning("aut_scheduler_start_skipped_lock_held", extra={"reason": "another scheduler is already running"})
            else:
                from quant_nanggroe.engine.scheduler import start_default_scheduler
                interval = int(os.environ.get("QNA_SCHEDULER_INTERVAL", "15"))
                start_default_scheduler(interval_minutes=interval)
                logger.info("aut_scheduler_started", extra={"interval_minutes": interval})
        except Exception as exc:
            logger.warning("aut_scheduler_start_failed", extra={"error": str(exc)})

    logger.info("qnai_starting", extra={"app": settings.app_name, "env": "development"})

    # ── Telegram inbound bridge ────────────────────────────────────
    # Long-polls the operator's chat. Unconfigured is a normal, visible state:
    # the worker returns without polling and /api/channels/telegram/bridge
    # reports why. It is never started in tests.
    if "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            from quant_nanggroe.channels.telegram_bridge import start_bridge
            await start_bridge()
        except Exception as exc:  # a messaging channel must not block the API
            logger.warning("telegram_bridge_start_failed", extra={"error": str(exc)})

    logger.info("LIFESPAN_YIELDING")
    yield

    # ── Shutdown (inside lifespan) ──────────────────────────────────
    logger.info("qnai_shutdown_initiated")

    try:
        from quant_nanggroe.channels.telegram_bridge import stop_bridge
        await stop_bridge()
    except Exception as exc:
        logger.warning("telegram_bridge_stop_failed", extra={"error": str(exc)})

    # 0. Stop autonomous trading scheduler
    try:
        from quant_nanggroe.engine.scheduler import stop_default_scheduler
        stop_default_scheduler(timeout=3.0)
        logger.info("aut_scheduler_stopped")
    except Exception as e:
        logger.warning("scheduler_stop_error: %s", e)

    # 1. Close exchange connections
    try:
        if hasattr(app.state, 'exchange_manager') and app.state.exchange_manager:
            for name, exchange in app.state.exchange_manager.exchanges.items():
                try:
                    await exchange.close()
                except Exception as e:
                    logger.warning("exchange_close_error: name=%s, error=%s", name, e)
            logger.info("exchanges_closed")
    except Exception as e:
        logger.warning("exchange_manager_shutdown_error: %s", e)

    # 2. Close WebSocket connections
    try:
        if hasattr(app.state, 'active_websockets'):
            for ws in list(app.state.active_websockets):
                try:
                    await ws.close()
                except Exception:
                    pass
            logger.info("websockets_closed")
    except Exception as e:
        logger.warning("websocket_close_error: %s", e)

    # 3. Flush audit logs to disk
    try:
        # The shared logger holds this process's events; calling flush_pending
        # makes them readable immediately instead of waiting for the 100-entry
        # batch threshold. A fresh AuditLogger() here would flush nothing.
        from quant_nanggroe.services import get_audit_logger
        audit = get_audit_logger(app)
        written = audit.flush_pending()
        audit.flush()
        logger.info("audit_flushed_on_shutdown: sqlite_rows=%d", written)
    except Exception as e:
        logger.warning("audit_flush_error: %s", e)

    # 4. Drain in-flight tasks
    try:
        tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        if tasks:
            logger.info("draining_tasks: count=%d", len(tasks))
            await asyncio.gather(*tasks, return_exceptions=True)
    except Exception as e:
        logger.warning("task_drain_error: %s", e)

    logger.info("qnai_shutdown_complete")


def _init_services_blocking(app: FastAPI) -> None:
    """Blocking init — runs in thread executor so uvicorn can serve immediately."""
    try:
        from quant_nanggroe.services import init_all_services
        init_all_services(app)
        logger.info("startup_services_initialized")

        # ponytail: MT5 connected lazily via API / first trade, NOT at boot.
        # mt5.initialize() blocks the thread executor on Windows, which corrupts
        # the proactor accept loop. Users open MT5 terminal first, then hit
        # POST /api/brokers/connect to wire the account.
    except Exception as exc:
        logger.warning(
            "startup_services_unavailable",
            extra={"error": str(exc), "hint": "Services not available"},
        )


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        Configured FastAPI instance
    """
    settings = get_settings()

    # ── Boot security guard (fail-closed, #20) ──────────────────────
    # Refuse to start with the unset sentinel secret or any known-weak default.
    # In tests, conftest.py sets QNAI_JWT_SECRET, so this passes there.
    import os as _os
    _jwt = _os.environ.get("QNAI_JWT_SECRET", "") or settings.jwt_secret
    # The shipped .env value is public in the repository, so it is a weak
    # default even though it is not the unset sentinel.
    _WEAK = {
        "__UNSET_QNAI_JWT_SECRET__",
        "change-me-in-production",
        "qna-local-jwt-secret-change-me",
        "",
    }
    if _jwt in _WEAK:
        raise RuntimeError(
            "REFUSING TO BOOT: QNAI_JWT_SECRET is unset or a known-default. "
            "Set a strong secret via env before starting in any non-test mode."
        )
    del _os, _jwt, _WEAK

    # ── C5: single source of truth for kill-switch across all procs ──
    # Without this, every uvicorn worker / daemon / bridge boots its OWN
    # in-memory KillSwitch() and they never agree (split-brain). Point every
    # instance in THIS process at one shared state file so activation in any
    # process halts trading in all. Fail-closed: if the file is later corrupt,
    # KillSwitch() assumes ACTIVE. Idempotent + default-isolated for tests.
    try:
        from quant_nanggroe.engine.risk.kill_switch import configure_kill_switch_file
        configure_kill_switch_file()  # no-op if QNA_KILL_SWITCH_STATE_FILE already set
    except Exception as _ks_err:  # pragma: no cover - boot must not fail on this
        logger.warning("kill_switch_shared_state_init_failed: %s", _ks_err)

    app = FastAPI(
        title=settings.app_name,
        description="Agentic Trading Intelligence OS",
        version=__version__,  # ponytail: single source of truth = package __version__
        lifespan=lifespan,
    )

    # ponytail: ensure app.state._services exists even if lifespan is
    # skipped (e.g. tests disable it, or a request arrives before startup
    # completes). The /health handler reads this dict; without it the
    # endpoint 500s with AttributeError.
    if not hasattr(app.state, "_services"):
        app.state._services = {}

    # ── Prometheus Tracking Middleware ───────────────────────────────
    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next):
        """Track request count and latency for every HTTP request."""
        method = request.method
        path = request.url.path

        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start

        status = response.status_code
        REQUEST_COUNT.labels(method=method, endpoint=path, status=status).inc()
        REQUEST_LATENCY.labels(method=method, endpoint=path).observe(duration)

        return response

    # ── CORS Middleware ──────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=settings.cors_methods,
        allow_headers=settings.cors_headers,
    )

    # ── Security Headers Middleware ──────────────────────────────────
    app.add_middleware(SecurityHeadersMiddleware)

    # ── Request ID Middleware ────────────────────────────────────────
    app.add_middleware(RequestIDMiddleware)

    # ── Auth Middleware ──────────────────────────────────────────────
    jwt_auth = JWTAuth(
        secret_key=settings.jwt_secret,
        default_ttl=3600,
    )
    api_key_auth = APIKeyAuth()

    # Register a default API key from the explicit QNAI_API_KEY env var only.
    # `config/credentials.json` `apiKeys` are third-party provider credentials
    # (the settings UI labels them that way); they are outbound secrets, not
    # QNA identity tokens. Registering them here let a vendor key authenticate
    # as an ADMIN caller (P1-15), so that fallback is gone.
    default_key = os.environ.get("QNAI_API_KEY", "")
    if default_key and api_key_auth.key_count == 0:
        api_key_auth.add_key(default_key, "admin", UserRole.ADMIN)

    app.state.auth = jwt_auth
    app.state.api_key_auth = api_key_auth

    # Rate limit AFTER auth so we can key by user_id (not IP).
    # Starlette executes middleware in reverse add order:
    #   add(Auth) → add(RateLimit) ⇒ execution: RateLimit → Auth → route
    # We need Auth first, so add RateLimit FIRST, then Auth.
    # ponytail: 60/min tripped on normal dashboard bursts (14 pages ~50 reqs);
    # 180 keeps abuse protection on localhost single-user without false 429s.
    # A 43-page crawl still measured ~195 calls, so loopback gets its own cap:
    # the dashboard proxies every browser call through one loopback socket.
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=rate_limit_env_int("QNA_RATE_LIMIT_RPM", 180),
        loopback_requests_per_minute=rate_limit_env_int(
            "QNA_RATE_LIMIT_LOOPBACK_RPM", 600),
    )

    # ponytail: zero public paths — every /api/* route requires auth
    # (legacy /api/otto was removed 2026-09-16; it had been an open proxy).
    # Local desktop mode: explicit opt-in, loopback-only, no key required.
    # Off unless QNA_AUTH_MODE=local; non-loopback clients still need credentials.
    local_auth = os.environ.get("QNA_AUTH_MODE", "").strip().lower() == "local"
    if local_auth:
        logger.warning(
            "QNA_AUTH_MODE=local: /api/* accepts unauthenticated loopback requests "
            "as local ADMIN. Do not expose this API beyond 127.0.0.1."
        )

    app.add_middleware(
        AuthMiddleware,
        auth=jwt_auth,
        api_key_auth=api_key_auth,
        exclude_paths=set(),
        local_mode=local_auth,
    )

    # ── Categorized request logging (outermost) ─────────────────────
    # Registered after every other middleware so auth rejections and rate-limit
    # responses are logged too, not only requests that reach a route.
    @app.middleware("http")
    async def categorized_logging_middleware(request: Request, call_next):
        path = request.url.path
        log = get_logger(_api_log_category(path))
        fields = {"method": request.method, "path": path}
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except asyncio.TimeoutError as exc:
            log.timeout(
                "api_timeout",
                round(time.perf_counter() - start, 3),
                error=str(exc),
                **fields,
            )
            raise
        except Exception as exc:
            log.error(
                "api_exception",
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
                error=f"{type(exc).__name__}: {exc}",
                **fields,
            )
            raise
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        status = response.status_code
        kind = _request_log_kind(status)
        if kind == "failed":
            log.error("api_request_failed", status=status, duration_ms=duration_ms, **fields)
        elif kind == "unavailable":
            # Fail-closed refusals (degraded /health, no broker, REAL-ONLY) are
            # the normal NO-GO state and are polled continuously; at ERROR they
            # buried genuine 500s in the health log.
            log.warn("api_request_unavailable", status=status, duration_ms=duration_ms, **fields)
        elif kind == "rejected":
            log.warn("api_request_rejected", status=status, duration_ms=duration_ms, **fields)
        else:
            log.ok("api_request_ok", status=status, duration_ms=duration_ms, **fields)
        return response

    # ── Include Routers ─────────────────────────────────────────────
    from quant_nanggroe.api.routes import (
        accounts,
        agents,
        auth,
        autonomous,
        backtest,
        channels,
        colony,
        config,
        council,
        credentials,
        debate,
        evolution,
        llm_providers,
        logs,
        macro,
        market,
        memory,
        monitor,
        options,
        orderbook,
        # pipeline_status,  # REMOVED 2026-09-16: stub, all "—" placeholders
        portfolio,
        qna_status,
        readiness,
        scheduler,
        security,
        self_eval,
        signal_generator,
        strategies,
        strategy,
        tools,
        trade_history,
        trading,
        ws,
    )
    from quant_nanggroe.api.routes.brokers import router as brokers_router
    from quant_nanggroe.api.routes.journal import router as journal_router
    from quant_nanggroe.api.routes.orders import router as orders_router
    from quant_nanggroe.api.routes.risk import router as risk_router

    app.include_router(market.router, prefix="/api/market", tags=["Market"])
    # macro.router defines full path /api/macro/fedwatch itself
    app.include_router(macro.router, tags=["Macro"])
    app.include_router(trading.router, prefix="/api/trading", tags=["Trading"])
    app.include_router(auth.router, prefix="/api", tags=["Auth"])
    # GATE-6 compat: legacy dashboard path for the live multi-account endpoint
    app.add_api_route("/api/accounts", trading.list_accounts, methods=["GET"],
                      tags=["Trading"], include_in_schema=False)
    app.include_router(accounts.router, prefix="/api", tags=["Accounts"])
    app.include_router(trade_history.router, prefix="/api/trading", tags=["Trading"])
    app.include_router(orderbook.router, prefix="/api/market", tags=["Market"])
    app.include_router(agents.router, prefix="/api/agents", tags=["Agents"])
    app.include_router(backtest.router, prefix="/api/backtest", tags=["Backtest"])
    app.include_router(portfolio.router, prefix="/api/portfolio", tags=["Portfolio"])
    app.include_router(ws.router, prefix="/api/ws", tags=["WebSocket"])
    app.include_router(memory.router, prefix="/api/memory", tags=["Memory"])
    # REMOVED 2026-09-14: ecosystem router — zero callers (dashboard+engine+tests).
    # Module kept (code imports); HTTP surface unmounted to shrink attack surface.
    app.include_router(colony.router, prefix="/api", tags=["Colony"])
    app.include_router(channels.router, prefix="/api/channels", tags=["Channels"])
    app.include_router(brokers_router, prefix="/api/brokers", tags=["Brokers"])
    app.include_router(credentials.router)
    app.include_router(llm_providers.router)
    app.include_router(council.router)
    app.include_router(debate.router)
    # REMOVED 2026-09-14: fred, personas, sec_edgar — zero callers. Modules kept.
    # signal_generator is MOUNTED but has zero in-repo callers. The old comment
    # claimed it was kept because "adapters.py:335 calls /api/signals/feed" —
    # that call targets AI_TRADER_BASE_URL (an external service on :8080), not
    # this app, and no /feed route exists here anyway. Kept because the signal
    # endpoints are the only working strategy-signal surface and are the
    # intended input to a signals UI; four tests exercise the underlying
    # generator. Delete only together with that UI work.
    app.include_router(signal_generator.router)
    app.include_router(strategy.router, prefix="/api/strategy", tags=["Strategy"])
    app.include_router(strategies.router, prefix="/api/strategies", tags=["Strategies"])
    app.include_router(orders_router, prefix="/api/orders", tags=["Orders"])
    app.include_router(journal_router, prefix="/api/journal", tags=["Journal"])
    app.include_router(risk_router, prefix="/api/risk", tags=["Risk"])
    app.include_router(monitor.router, prefix="/api/monitor", tags=["Monitor"])
    app.include_router(logs.router, tags=["Logs"])
    # options: mounted with zero callers and zero tests. The comment claiming
    # tests/test_stub_routes_fix.py pin them was wrong; that file does not
    # exist. Left mounted pending a decision, not because a test needs them.
    app.include_router(options.router)
    # rl: UNMOUNTED 2026-12-10. `/inference` acted on RLState.from_random()
    # and returned status="success"; `/train` scored a random walk. A route
    # that fabricates a signal must not be reachable from the API. The module
    # is kept for engine-level research, not as an operating surface.
    # REMOVED 2026-09-14: analytics, agentic — zero callers. Modules kept.
    app.include_router(autonomous.router)
    app.include_router(scheduler.router)
    # REMOVED 2026-09-14: whatsapp HTTP surface — zero callers; channels.py:91
    # still imports _send_whatsapp from the module (code import, not HTTP).
    app.include_router(security.router, prefix="/api", tags=["Security"])
    app.include_router(tools.router, prefix="/api", tags=["Tools"])

    app.include_router(evolution.router)

    # REMOVED 2026-09-14: ensemble — zero callers. Module kept.
    # REMOVED 2026-09-16: _data — pure mock (random.seed(42), hardcoded data). No real backend.
    # app.include_router(_data.router)
    app.include_router(qna_status.router, prefix="/api", tags=["QNA Status"])
    # Self-evaluation record — read-only observability over the measured book.
    # Same rule as qna_status: 200 with an explicit "unknown", never a 5xx.
    app.include_router(self_eval.router, prefix="/api", tags=["Self Evaluation"])
    # Readiness — capital readiness score, read-only. Same 200/insufficient_data contract.
    app.include_router(readiness.router, prefix="/api", tags=["Readiness"])
    # Loaded by file path to avoid the pre-existing circular import in
    # quant_nanggroe.api.routes.__init__.
    try:
        import importlib.util

        _e_feature_path = Path(__file__).resolve().parent / "routes" / "e_feature_surface.py"
        _e_feature_spec = importlib.util.spec_from_file_location(
            "e_feature_surface", _e_feature_path
        )
        _e_feature_mod = importlib.util.module_from_spec(_e_feature_spec)
        _e_feature_spec.loader.exec_module(_e_feature_mod)
        app.include_router(
            _e_feature_mod.router, prefix="/api", tags=["E-Feature-Surface"]
        )
    except Exception as e:
        logger.warning("e_feature_surface_router_load_failed: %s", e)
    # REMOVED 2026-09-16: pipeline_status — stub (all "—" placeholders). No live data.
    # app.include_router(pipeline_status.router)
    app.include_router(config.router)  # router already has /config prefix
    # Config Files — file-backed manager for dashboard Config Center
    try:
        from quant_nanggroe.api.routes.config_files import router as config_files_router
        app.include_router(config_files_router, prefix="/api", tags=["Config Files"])
    except Exception as e:
        logger.warning("config_files_router_load_failed: %s", e)
    # Export Center — trades/summary to csv/xlsx/md/json/pdf.
    # NOT swallowed: a missing export surface must fail startup. The old
    # `except: warning` left the dashboard's Export page hitting 404 on a
    # build that looked healthy.
    from quant_nanggroe.api.routes.export import router as export_router
    app.include_router(export_router, prefix="/api", tags=["Export"])
    # Lessons — read/resolve the self-correction store. Advisory only.
    from quant_nanggroe.api.routes.lessons import router as lessons_router
    app.include_router(lessons_router)
    # Assistant — natural-language trading copilot
    try:
        from quant_nanggroe.api.routes.assistant import router as assistant_router
        app.include_router(assistant_router, prefix="/api", tags=["Assistant"])
    except Exception as e:
        logger.warning("assistant_router_load_failed: %s", e)
    # Vector — currency manifold 3D
    try:
        from quant_nanggroe.api.routes.vector import router as vector_router
        app.include_router(vector_router, prefix="/api", tags=["Vector"])
    except Exception as e:
        logger.warning("vector_router_load_failed: %s", e)
    # Risk Config — editable risk limits via UI (per-trade, daily, weekly, drawdown)
    try:
        from quant_nanggroe.api.routes.risk_config import router as risk_config_router
        app.include_router(risk_config_router, prefix="/api", tags=["Risk Config"])
    except Exception as e:
        logger.warning("risk_config_router_load_failed: %s", e)

    # ── System Health (engine/api/health.py) ───────────────────────
    # This router was written to report the bridge/provider/degradation
    # state that the inline /health below cannot see, but it had ZERO
    # references repo-wide: a guardrail that is never mounted is the same
    # defect as one that does not fire (G-09).
    #
    # The prefix is load-bearing, NOT cosmetic. This router exposes /health
    # and /metrics, and the inline handler at :448 plus the Prometheus
    # endpoint at :547 already own those bare paths. Mounting without a
    # prefix shadows both by registration order and would silently break
    # whatever scrapes /metrics.
    try:
        from quant_nanggroe.engine.api.health import router as system_health_router
        app.include_router(system_health_router, prefix="/api/system", tags=["System Health"])
    except Exception as e:
        logger.warning("system_health_router_load_failed: %s", e)

    # ── Causal Engine (v6.1.0) ────────────────────────────────────
    try:
        from quant_nanggroe.api.routes.causal_engine import router as causal_router
        app.include_router(causal_router)  # router already has /api/causal prefix
    except Exception as e:
        logger.warning("causal_engine_load_failed: %s", e)

    # ── Health Check ────────────────────────────────────────────────
    @app.head("/health")
    async def health_head():
        """Cheap reachability probe for the dashboard latency badge.

        The full GET /health reads the journal and permission evidence; a HEAD
        probe only needs to know the API is answering. Without this route
        Starlette returned 405 and the badge could not measure latency.
        """
        ready = bool(app.state._services.get("startup_complete", False))
        return Response(status_code=200 if ready else 503)

    @app.get("/health")
    async def health_check():
        ready = app.state._services.get("startup_complete", False)
        # Honesty fix (2026-07-28): never report "healthy" while the kill
        # switch silently vetoes trading (the AUTO_DAILY_LIMIT footgun).
        # Read the cross-process kill-switch state file directly (cheap).
        kill_active = False
        kill_reason = ""
        ks: dict = {}
        ks_file = os.environ.get("QNA_KILL_SWITCH_STATE_FILE")
        if ks_file and os.path.exists(ks_file):
            try:
                ks = json.loads(Path(ks_file).read_text(encoding="utf-8"))
                if not isinstance(ks, dict):
                    ks = {}
                if ks.get("status") == "active" or ks.get("_fail_closed"):
                    kill_active = True
                    kill_reason = ks.get("reason", ks.get("activation_reason", "fail_closed"))
            except Exception:
                # Fail closed on an unreadable state file: we cannot verify the
                # switch, and unverifiable is not the same as safe.
                kill_active = True
                kill_reason = "STATE_FILE_UNREADABLE"
        # NOTE (2026-09-28): the auto-expire block that used to live here was
        # REMOVED. It mutated only this local variable, so /health could report
        # an expired switch while KillSwitch.is_active() still returned True --
        # the reporter disagreed with the enforcement path. Expiry is
        # KillSwitch.reconcile()'s job. It also read `ks` outside the branch
        # that binds it, and the bare `except Exception: pass` hid the resulting
        # NameError whenever QNA_KILL_SWITCH_STATE_FILE was unset.
        #
        # "healthy" must mean more than "no loss breach". An armed system with
        # no validated edge is not healthy, so permission is reported alongside.
        # CORRECTION 2026-10-28: /health asks "does the evidence file admit
        # anything", not "does the empty-string strategy pass". Calling
        # `trading_permission(None)` hit the `NO_STRATEGY_NAMED` branch and so
        # reported trading_permitted=False even while `momentum` was admitted
        # with OOS_VALIDATED -- a health endpoint that can only ever say no.
        # Load the file and, when it admits something, report the verdict of
        # the first admitted strategy so `trading_permission_reason` carries
        # a real per-strategy class rather than the file-level `EVIDENCE_LOADED`.
        from quant_nanggroe.engine.risk.trading_permission import (
            evaluate_permission,
            load_permission,
        )

        file_perm = load_permission()
        if file_perm.allowed:
            _admitted = next(iter(file_perm.evidence.get("strategies", {})), None)
            perm = (
                evaluate_permission(file_perm, _admitted)
                if _admitted
                else file_perm
            )
        else:
            perm = file_perm
        if kill_active:
            status = "degraded"
        elif not perm.allowed:
            status = "halted_no_validated_edge"
        else:
            status = "healthy"
        # FAZE 0 (replan): include journal stats so dashboard + tray show
        # real P&L at a glance without hitting a separate endpoint.
        journal = {}
        try:
            from quant_nanggroe.engine.journal_sync import get_journal_stats
            journal = get_journal_stats()
        except Exception:
            pass
        # `get_execution_backend_status()` was added for exactly this purpose
        # (builder.py:32-35) and never called, so /health could report
        # "healthy" while no broker was reachable and no order could ever be
        # placed. A missing execution backend is now its own reported fact.
        try:
            from quant_nanggroe.engine.execution.builder import (
                get_execution_backend_status,
            )
            backend = get_execution_backend_status()
        except Exception:
            backend = "unknown"
        if backend == "unavailable":
            status = "degraded"
        # Prop-firm evaluation rules, as their own reported fact.
        #
        # The weekend block, minimum-hold floor, hedge prohibition, scalp cap
        # and per-symbol daily cap were all absent from the order path before
        # `engine/risk/prop_rules.py`. A gate an operator cannot see is a gate
        # they cannot verify, so /health states whether they are configured and
        # which rule governs which lifecycle stage.
        #
        # `configured: false` is NOT a claim that the rules pass — it means they
        # are inert, and `prop_rules.envelope_status` says so in its own words.
        try:
            from quant_nanggroe.engine.risk.prop_rules import envelope_status

            prop_rules = envelope_status()
        except Exception as exc:
            prop_rules = {
                "configured": False,
                "enforced_rules": [],
                "reason": f"prop rule state is UNREADABLE: {exc}",
            }
        payload = {
            "status": status,
            "startup_complete": str(ready),
            "service": "quant-nanggroe-ai",
            "kill_switch_active": kill_active,
            "kill_switch_reason": kill_reason,
            "trading_permitted": perm.allowed,
            "trading_permission_reason": perm.reason,
            "execution_backend": backend,
            "journal": journal,
            "prop_rules": prop_rules,
        }
        # Fail-closed at the HTTP layer: a halted fund must not answer 200 OK.
        # Every other control in QNA refuses at the code level; this one was
        # fail-closed only in the JSON body, so a supervisor watching
        # `response.status_code == 200` kept a dead fund alive forever.
        if status != "healthy":
            return JSONResponse(content=payload, status_code=503)
        return payload

    @app.get("/config")
    async def config_redirect():
        from fastapi.responses import RedirectResponse

        return RedirectResponse(
            url=os.environ.get("QNA_UI_URL", "http://127.0.0.1:3000") + "/config",
            status_code=302,
        )

    @app.get("/api/version")
    async def version() -> dict[str, str]:
        # ponytail: single source of truth = package __version__
        from quant_nanggroe import __version__
        return {"version": __version__}

    # ponytail: diagnostic endpoint to exercise the global exception handler.
    # Gated behind an EXPLICIT dev flag (default OFF) so it is NEVER reachable
    # in production and NEVER silently disabled by an unrelated API key env var.
    if os.environ.get("QNAI_DEV_DIAGNOSTICS") == "1":
        @app.get("/trigger-error")
        async def trigger_error() -> None:
            raise RuntimeError("Intentional error for testing the global handler")

    # ── Prometheus Metrics ──────────────────────────────────────────
    @app.get("/metrics")
    async def metrics():
        """Expose Prometheus metrics."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    # ── Global Exception Handler ────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_exception",
            extra={
                "method": request.method,
                "path": str(request.url),
                "error_type": type(exc).__name__,
                "error": str(exc),
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "type": type(exc).__name__},
        )

    # ── Signal Handlers ─────────────────────────────────────────────
    # ── Canonical UI consolidation (2026-07-28) ──────────────────
    # The single canonical UI lives at http://localhost:3000 (Next.js
    # dashboard/). FastAPI is now pure API only; the duplicate static
    # dashboards (api/static/index.html, dashboard.html) were removed.
    # Root "/" redirects to the canonical UI so there is no dead/duplicate
    # surface. Override QNA_UI_URL to point elsewhere if needed.
    from fastapi.responses import RedirectResponse

    @app.get("/", include_in_schema=False)
    async def _root_redirect() -> RedirectResponse:
        return RedirectResponse(
            url=os.environ.get("QNA_UI_URL", "http://127.0.0.1:3000"), status_code=302
        )

    # ── Paper State (REMOVED): was a public StaticFiles mount leaking live
    # trade state (positions.json, trades.json, kill_switch_state.json,
    # revoked_tokens.json) with zero auth. State is served via /api/* routes
    # only. Grep-verified: no consumer ever fetched /paper_state/*.

    _setup_signal_handlers(app)

    return app


def _setup_signal_handlers(app: FastAPI) -> None:
    """Register SIGTERM/SIGINT handlers for graceful shutdown."""
    import asyncio

    def _handle_shutdown_signal(signum: int, frame: 'Any') -> None:
        sig_name = signal.Signals(signum).name
        logger.info("received_signal: signal=%s", sig_name)
        try:
            # Schedule the shutdown in the running event loop
            loop = asyncio.get_running_loop()
            loop.call_soon_threadsafe(loop.stop)
        except RuntimeError:
            # No running loop — force exit as last resort
            logger.warning("no_running_loop_for_shutdown: forcing_exit")
            os._exit(0)

    try:
        signal.signal(signal.SIGTERM, _handle_shutdown_signal)
        signal.signal(signal.SIGINT, _handle_shutdown_signal)
        logger.debug("signal_handlers_registered")
    except (OSError, ValueError):
        # Signals can only be registered in the main thread
        logger.debug("signal_handlers_skipped: not_in_main_thread")


app = create_app()
