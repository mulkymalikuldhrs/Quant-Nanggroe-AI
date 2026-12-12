"""Shared Services — Singleton instances for stateful engine components
=====================================================================
Provides thread-safe lazy singletons for engine components that must
maintain state across requests (PnL tracking, kill switch, regime history).

Usage in route handlers::

    from quant_nanggroe.services import get_kill_switch, get_risk_manager

    ks = get_kill_switch(request.app)
    rm = get_risk_manager(request.app)
"""

from __future__ import annotations

import logging
import os
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI

from quant_nanggroe.config import get_settings

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════
# Helper
# ══════════════════════════════════════════════════════════════════════

def _ensure_state(app: FastAPI) -> None:
    """Ensure app.state has the _services dict initialized."""
    if not hasattr(app.state, "_services"):
        app.state._services = {}


# ══════════════════════════════════════════════════════════════════════
# KillSwitch
# ══════════════════════════════════════════════════════════════════════

def get_kill_switch(app: FastAPI):
    """
    Return the shared KillSwitch singleton from app.state.

    Creates and stores the instance on first access so that activation
    state persists across requests.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch, configure_kill_switch_file

    # C5: point this process (and every KillSwitch() it spawns) at ONE shared
    # file so the API worker, daemon, and bridge converge on one kill-switch truth.
    configure_kill_switch_file()

    _ensure_state(app)
    if "kill_switch" not in app.state._services:
        logger.info("services_initializing", extra={"component": "KillSwitch"})
        app.state._services["kill_switch"] = KillSwitch()
    return app.state._services["kill_switch"]


# ══════════════════════════════════════════════════════════════════════
# RiskManager
# ══════════════════════════════════════════════════════════════════════

def get_risk_manager(app: FastAPI):
    """
    Return the shared RiskManager singleton from app.state.

    The shared instance accumulates PnL and trade-count state so that
    daily/weekly limits are enforced correctly across all requests.
    """
    _ensure_state(app)
    if "risk_manager" not in app.state._services:
        logger.info("services_initializing", extra={"component": "RiskManager"})
        # Never construct a second RiskManager here: the ExecutionManager's
        # instance is the one connected to fills, account identity and the
        # kill switch. A separate default book would enforce limits against
        # state nothing updates (P1-08).
        execution_manager = get_execution_manager(app)
        risk_manager = execution_manager.get_risk_manager()
        if risk_manager is None:
            raise RuntimeError(
                "RISK_AUTHORITY_MISSING: ExecutionManager has no RiskManager"
            )
        app.state._services["risk_manager"] = risk_manager
    return app.state._services["risk_manager"]


# ══════════════════════════════════════════════════════════════════════
# MarketStateEngine
# ══════════════════════════════════════════════════════════════════════

def get_market_engine(app: FastAPI):
    """
    Return the shared MarketStateEngine singleton from app.state.

    The engine maintains regime history across requests, allowing the
    API to serve the most recently detected regime without recomputation.
    """
    from quant_nanggroe.engine.market_state import MarketStateEngine

    _ensure_state(app)
    if "market_engine" not in app.state._services:
        logger.info("services_initializing", extra={"component": "MarketStateEngine"})
        app.state._services["market_engine"] = MarketStateEngine()
    return app.state._services["market_engine"]


# ══════════════════════════════════════════════════════════════════════
# DecisionSynthesisEngine
# ══════════════════════════════════════════════════════════════════════

def get_decision_engine(app: FastAPI):
    """
    Return the shared DecisionSynthesisEngine singleton from app.state.

    The engine caches the last decision for quick status queries.
    """
    from quant_nanggroe.engine.decision import DecisionSynthesisEngine

    _ensure_state(app)
    if "decision_engine" not in app.state._services:
        logger.info("services_initializing", extra={"component": "DecisionSynthesisEngine"})
        app.state._services["decision_engine"] = DecisionSynthesisEngine()
    return app.state._services["decision_engine"]


# ══════════════════════════════════════════════════════════════════════
# StrategyLifecycleManager
# ══════════════════════════════════════════════════════════════════════

def get_strategy_lifecycle(app: FastAPI):
    """
    Return the shared StrategyLifecycleManager singleton from app.state.

    Maintains the Darwinian strategy lifecycle across all requests.
    """
    from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager

    _ensure_state(app)
    if "strategy_lifecycle" not in app.state._services:
        logger.info("services_initializing", extra={"component": "StrategyLifecycleManager"})
        app.state._services["strategy_lifecycle"] = StrategyLifecycleManager()
    return app.state._services["strategy_lifecycle"]


# ══════════════════════════════════════════════════════════════════════
# AutoSwitchEngine
# ══════════════════════════════════════════════════════════════════════

def get_autoswitch_engine(app: FastAPI):
    """
    Return the shared AutoSwitchEngine singleton from app.state.

    Tracks provider health for failover routing.
    """
    from quant_nanggroe.engine.autoswitch import AutoSwitchEngine

    _ensure_state(app)
    if "autoswitch_engine" not in app.state._services:
        logger.info("services_initializing", extra={"component": "AutoSwitchEngine"})
        app.state._services["autoswitch_engine"] = AutoSwitchEngine()
    return app.state._services["autoswitch_engine"]


# ══════════════════════════════════════════════════════════════════════
# AuditLogger
# ══════════════════════════════════════════════════════════════════════

def get_audit_logger(app: FastAPI):
    """
    Return the shared AuditLogger singleton from app.state.

    Maintains the audit trail across all requests.
    """
    from quant_nanggroe.engine.audit import AuditLogger

    _ensure_state(app)
    if "audit_logger" not in app.state._services:
        logger.info("services_initializing", extra={"component": "AuditLogger"})
        # Without log_dir the logger keeps everything in memory and has no
        # SQLite sink, so /api/monitor/audit and /api/security/* could never
        # see an entry that outlived the process. Point it at the same state
        # directory the monitor reads.
        from quant_nanggroe.engine.state_writer import DEFAULT_STATE_DIR
        state_dir = os.environ.get("QNAI_STATE_DIR") or str(DEFAULT_STATE_DIR)
        app.state._services["audit_logger"] = AuditLogger(log_dir=state_dir)
    return app.state._services["audit_logger"]


# ══════════════════════════════════════════════════════════════════════
# ExchangeManager (multi-broker: MT5 multi-account + crypto + paper)
# ══════════════════════════════════════════════════════════════════════

def get_exchange_manager(app: FastAPI):
    """Build (once) the multi-broker ExchangeManager and register exchanges
    from environment config: MT5 accounts (multi), Binance (if keyed), paper.

    MT5 needs the ``MetaTrader5`` package + a live terminal; if absent the
    broker is registered but ``connect_all`` marks it unhealthy — never crashes.
    """
    import json
    import os

    from quant_nanggroe.exchange.factory import ExchangeFactory
    from quant_nanggroe.exchange.manager import ExchangeManager

    _ensure_state(app)
    if "exchange_manager" in app.state._services:
        return app.state._services["exchange_manager"]

    settings = get_settings()
    em = ExchangeManager()
    factory = ExchangeFactory()

    # MT5 multi-account
    raw = os.environ.get("QNAI_MT5_ACCOUNTS") or (settings.mt5_accounts or "")
    if raw:
        try:
            for i, acc in enumerate(json.loads(raw)):
                broker = factory.create(
                    "mt5",
                    api_key=str(acc["login"]),
                    api_secret=acc["password"],
                    passphrase=acc.get("server", ""),
                )
                em.register(f"mt5_{i}", broker, role="primary" if i == 0 else "failover")
            logger.info("exchange_manager: registered %d MT5 account(s)", len(json.loads(raw)))
        except Exception as exc:
            logger.warning("exchange_manager: MT5 config parse failed: %s", exc)

    # Binance (if keys present)
    if settings.binance_api_key and settings.binance_api_secret:
        try:
            em.register(
                "binance",
                factory.create(
                    "binance",
                    api_key=settings.binance_api_key,
                    api_secret=settings.binance_api_secret,
                ),
                role="failover",
            )
        except Exception as exc:
            logger.warning("exchange_manager: Binance register failed: %s", exc)

    # Paper fallback (always available, no network)
    try:
        em.register("paper", factory.create("paper"), role="failover")
    except Exception as exc:
        logger.warning("exchange_manager: paper register failed: %s", exc)

    # Persisted direct-API connections (data_only until explicitly activated).
    # MT5 profiles stay out of ExchangeManager: they are discovered from the
    # logged-in terminal, never credential-logged-in in-process.
    try:
        from quant_nanggroe.accounts.connections import register_persisted_connections

        registered = register_persisted_connections(em)
        if registered:
            logger.info("exchange_manager: registered persisted connections %s", registered)
    except Exception as exc:  # noqa: BLE001 - boot must not depend on this
        logger.warning("exchange_manager: persisted connection registration failed: %s", exc)

    app.state._services["exchange_manager"] = em
    app.state.exchange_manager = em  # alias for shutdown handler
    return em


# ══════════════════════════════════════════════════════════════════════
# ExecutionManager
# ══════════════════════════════════════════════════════════════════════

def get_execution_manager(app: FastAPI):
    """
    Return the shared ExecutionManager singleton from app.state.

    The ExecutionManager is wired with the constitutional RiskManager and
    KillSwitch so every order is enforced. Callers that need the
    ExchangeManager bridge should add the broker adapter after obtaining
    the singleton.

    A REAL-ONLY refusal is deterministic while no account is connected, so it
    is negatively cached briefly. Without this, every portfolio probe rebuilt
    the manager, reloaded 264 orders and 866 fills, and logged the same
    initialisation twice per request.
    """
    _ensure_state(app)
    cache = app.state._services
    if "execution_manager" not in cache:
        cached = cache.get("execution_manager_refusal")
        if cached is not None:
            error, expires_at = cached
            if time.monotonic() < expires_at:
                raise error
            cache.pop("execution_manager_refusal", None)
        logger.info("services_initializing", extra={"component": "ExecutionManager"})
        from quant_nanggroe.engine.execution.builder import build_execution_manager
        try:
            manager = build_execution_manager()
        except RuntimeError as exc:
            if "REAL-ONLY mode" in str(exc):
                cache["execution_manager_refusal"] = (exc, time.monotonic() + 30.0)
                logger.warning(
                    "services_execution_manager_refused_cached",
                    extra={"reason": str(exc), "ttl_seconds": 30},
                )
            raise
        cache["execution_manager"] = manager
    return cache["execution_manager"]


# ══════════════════════════════════════════════════════════════════════
# Convenience: initialise all singletons at once (called from lifespan)
# ══════════════════════════════════════════════════════════════════════

def init_all_services(app: FastAPI) -> None:
    """
    Eagerly initialise all shared singletons and attach them to app.state.

    Called during application startup so that any import errors surface
    immediately rather than on the first request.
    """
    # The schema is created here, not in a setup script. `_check_database`
    # (engine/api/health.py) reports DEGRADED when data/agentic.db is absent,
    # and it used to be absent on every fresh clone: `initialize_database()` was
    # exported but never called by any startup path, so the only way to get a
    # non-degraded database was for an operator to know about the script.
    # Failure is logged, never raised: a persistence problem must degrade the
    # health component, not stop the API from serving.
    try:
        from quant_nanggroe.database import initialize_database
        if initialize_database():
            logger.info("services_database_initialized")
        else:
            logger.warning("services_database_init_failed")
    except Exception as exc:
        logger.warning(
            "services_database_init_failed",
            extra={"error": str(exc), "hint": "Persistence unavailable"},
        )

    get_kill_switch(app)
    get_market_engine(app)
    get_decision_engine(app)
    get_strategy_lifecycle(app)
    get_autoswitch_engine(app)
    get_audit_logger(app)
    get_exchange_manager(app)

    # Resolving the hedge-fund registry is what makes the bridge component
    # report HEALTHY instead of DEGRADED. `resolved_provider_count()` returns
    # None until something resolves it, and the health probe reports that
    # "not measured" as DEGRADED — correctly, since in an API process nothing
    # else would ever resolve it (the bridge is only constructed inside the
    # trading cycle), so /health would read permanently degraded while the
    # subsystem was in fact fully wired.
    #
    # Placed BEFORE get_execution_manager on purpose: that call raises in
    # REAL-ONLY mode with no MT5 account, and init_all_services has no
    # per-service guard, so anything after it would never run. A vote source
    # that cannot reach a broker should still be resolvable and reportable.
    try:
        from quant_nanggroe.agents.hedge_fund_bridge import resolve_providers
        n = len(resolve_providers())
        logger.info("services_hf_registry_resolved", extra={"providers": n})
    except Exception as exc:
        logger.warning(
            "services_hf_registry_unavailable",
            extra={"error": str(exc), "hint": "Hedge fund vote signals disabled"},
        )
    # `build_execution_manager()` raises in REAL-ONLY mode whenever no MT5
    # account is connected, and it is the LAST call here, so unguarded it
    # aborted the whole init — the log then read "startup_services_unavailable"
    # even though every service above it had already initialised, and nothing
    # downstream could tell "no broker yet" from "the process is broken".
    #
    # The fail-closed behaviour itself is unchanged and deliberate: the raise
    # still happens inside build_execution_manager, so no code path can obtain
    # an execution manager that would trade on simulation. What changes is only
    # that one unavailable broker no longer masquerades as a failed startup.
    try:
        get_execution_manager(app)
        get_risk_manager(app)
    except Exception as exc:
        logger.warning(
            "services_execution_manager_unavailable",
            extra={"error": str(exc), "hint": "No execution backend — trading disabled"},
        )
    logger.info("services_all_initialized")
