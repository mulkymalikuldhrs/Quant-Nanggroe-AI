"""Single source of truth for building a wired ExecutionManager.

ponytail: every entrypoint (agents/execution/tools.py, api/routes/trading.py,
engine/autonomous/pipeline.py, agents/trader/tools.py) was building its own
ExecutionManager with a hardcoded PaperBroker. That's why wiring was "broken into
pieces" — no two paths agreed on the broker. Now they all call build_execution_manager().

Fail-closed: allow_live defaults False -> paper only. Live MT5 requires
QNA_LIVE_TRADING=1 AND a running MT5 terminal. Never silent-trading.

Account identity is checked BEFORE any discovered account is wired live.
Discovery answers "which account is logged in?"; it does not answer "may QNA
trade this account?". The funded Elite account (login 214157 on
Fundedelite-Server) is analysis-only and must never receive a QNA order. It
previously had no control at all — one reference in the codebase, its own
ledger row — so logging the terminal into it was enough to make QNA trade it.

v6.5.0: When MT5 is live and connected, PaperBroker is NOT added — all trading
operations go exclusively through MT5. Paper is only used when MT5 is unavailable.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Optional

from quant_nanggroe.engine.execution.account_policy import (
    evaluate_account,
    partition_accounts,
)

logger = logging.getLogger(__name__)

# NOTE: config/mt5_accounts.yaml credential-based config is DEPRECATED.
# MT5 account identity is auto-detected from the logged-in terminal session
# only (user mandate). No yaml/env-var credential fallback. See account_discovery.py.


_em_singleton = None
_em_lock = threading.Lock()
_connection_tasks: list = []  # Track async broker connection tasks for monitoring

# D-audit (2026-08-04): record the LAST build outcome so /health can honestly
# report execution-backend availability instead of lying "healthy" when MT5 is
# unconfigured (the RuntimeError is caught at boot -> system boots green but
# cannot trade). Read via get_execution_backend_status().
_execution_backend_status: str = "unknown"  # unknown|mt5|unavailable


def get_execution_backend_status() -> str:
    """Honest execution-backend status for health endpoints."""
    return _execution_backend_status


def get_execution_manager_if_built() -> Optional["object"]:
    """Return the already-built ExecutionManager singleton, or None.

    This is a pure read: it never constructs the manager, so a caller on the
    order path cannot trigger MT5 wiring, broker creation, or kill-switch file
    configuration as a side effect of asking who owns risk authority.
    """
    return _em_singleton


def build_execution_manager(allow_live: Optional[bool] = None) -> "object":
    global _em_singleton, _execution_backend_status
    if _em_singleton is not None:
        return _em_singleton
    with _em_lock:
        if _em_singleton is not None:
            return _em_singleton
        from quant_nanggroe.engine.execution.manager import ExecutionManager
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch, configure_kill_switch_file
        from quant_nanggroe.engine.risk.manager import RiskManager

        em = ExecutionManager()
        # P0 fix: create risk manager + kill switch BEFORE live wiring so the
        # broker handle can attach to a real RiskManager instance (not None).
        configure_kill_switch_file()
        em.set_kill_switch(KillSwitch())
        em.set_risk_manager(RiskManager())

        live_requested = (
            os.environ.get("QNA_LIVE_TRADING", "0") == "1"
            or os.environ.get("QNA_MT5_LIVE", "0") == "1"
        )
        if allow_live is None:
            allow_live = live_requested
        elif allow_live and not live_requested:
            # `allow_live=True` is a request, not authority. Callers such as the
            # colony execution worker used to pass it directly, which wired a
            # real MT5 broker even with live mode disabled and bypassed every
            # route-level gate. The environment is the single switch: no
            # explicit argument may turn live wiring on by itself.
            raise RuntimeError(
                "Live execution is disabled: QNA_LIVE_TRADING and "
                "QNA_MT5_LIVE are not '1'. allow_live=True cannot override "
                "the process live-mode switch."
            )

        mt5_connected = False
        if allow_live:
            try:
                import re

                import yaml

                from quant_nanggroe.connectors.mt5x_broker import create_mt5_connector
                from quant_nanggroe.engine.execution.account_discovery import discover_accounts
                from quant_nanggroe.engine.execution.broker_profiles import select_account
                from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker

                # ── ACCOUNT AUTO-DETECT FIRST (user mandate 2026-08-04) ──────
                # The terminal may be logged into a DIFFERENT account than the
                # config (root cause of "0 trades = wrong account"). Discover
                # every currently-authenticated MT5 account up front, so we can
                # trade the REAL account even when config/yaml env vars are
                # absent. This is the primary source of truth for "which account
                # is live".
                discovered = discover_accounts()
                if discovered:
                    logger.info("ACCOUNT AUTO-DETECT: %d terminal(s) logged in: %s",
                                len(discovered),
                                [{"login": a.login, "server": a.server,
                                  "broker": a.broker_id} for a in discovered])
                    try:
                        from quant_nanggroe.engine.execution.account_ledger import record_account
                        for _d in discovered:
                            record_account(login=_d.login, server=_d.server, name=_d.name)
                    except Exception as _ledger_err:
                        logger.debug("account_ledger record failed: %s", _ledger_err)
                else:
                    logger.warning("ACCOUNT AUTO-DETECT: no logged-in MT5 terminal found")

                # NOTE: config/mt5_accounts.yaml credential-based config is
                # REMOVED (user mandate 2026-10-31). MT5 account identity is
                # auto-detected from the logged-in terminal session only.
                # No yaml/env-var credential fallback. accounts list is empty.
                accounts: list = []

                # When a live terminal is detected, ONLY its account is wired.
                # Otherwise, no accounts are wired (paper only).
                wired = 0
                _wired_logins = set()

                def _register_account_risk(login_value, handle=None) -> None:
                    """Give each wired login its own RiskManager (per-account state)."""
                    try:
                        login_int = int(login_value or 0)
                        if login_int <= 0:
                            return
                        base = em.get_risk_manager()
                        rm = RiskManager(
                            account=login_int,
                            persistence=getattr(base, "_persistence", None),
                        )
                        # A freshly constructed manager carries the 1M sentinel.
                        # Left there, (1M - live_balance) reads as a ~99%
                        # drawdown and the account trips its own kill switch on
                        # the first order. Seed from this terminal's real book.
                        # Both connectors expose account_snapshot(); no raw
                        # MetaTrader5 import or private handle access here.
                        snapshot = None
                        if handle is not None and hasattr(handle, "account_snapshot"):
                            try:
                                snapshot = handle.account_snapshot()
                            except Exception:
                                snapshot = None
                        if snapshot:
                            bal = float(snapshot.get("balance") or 0)
                            eq = float(snapshot.get("equity") or bal)
                            if bal > 0:
                                rm.state.peak_equity = bal
                                rm.state.current_equity = eq
                        elif handle is not None:
                            try:
                                bal = float(handle.get_balance())
                                eq = float(handle.get_equity())
                            except Exception:
                                bal = eq = 0.0
                            if bal > 0:
                                rm.state.peak_equity = bal
                                rm.state.current_equity = eq
                        if handle is not None:
                            rm.set_broker_handle(handle)
                        em.register_account_risk_manager(login_int, rm)
                        logger.info("Per-account RiskManager registered for login %s", login_int)
                    except Exception as risk_err:
                        # The default manager remains attached; an account with
                        # no scoped manager falls back to it (never wider).
                        logger.warning(
                            "Per-account RiskManager registration failed for login %r: %s",
                            login_value, risk_err,
                        )

                def _wire_account(login: int, password: str, server: str,
                                  name: str, paper: bool, terminal_path: str = "") -> None:
                    nonlocal wired, mt5_connected
                    if terminal_path and not login:
                        mt5 = create_mt5_connector(terminal_path=terminal_path)
                        if mt5.connect():
                            is_live = not paper
                            em.add_broker(MT5ExecutionBroker(mt5), primary=is_live)
                            _register_account_risk(getattr(mt5, "login", 0), mt5)
                            em.set_broker_handle(mt5)
                            mt5_connected = True
                            _wired_logins.add(mt5.login)
                            wired += 1
                            logger.info("LIVE MT5 wired via terminal_path: %s (login=%s server=%s)",
                                        name, mt5.login, mt5.server)
                        else:
                            logger.warning("MT5 connect via terminal_path failed for %s — skipped", name)
                        return
                    if not login or login in _wired_logins:
                        return
                    try:
                        _login_int = int(login)
                    except (TypeError, ValueError):
                        logger.warning("build_execution_manager: skipping account %r — login is not a valid integer", login)
                        return
                    mt5 = create_mt5_connector(
                        login=_login_int,
                        password=str(password or ""),
                        server=str(server or ""),
                        terminal_path=terminal_path,
                    )
                    if mt5.connect():
                        is_live = not paper
                        em.add_broker(MT5ExecutionBroker(mt5), primary=is_live)
                        _register_account_risk(getattr(mt5, "login", 0), mt5)
                        em.set_broker_handle(mt5)
                        mt5_connected = True
                        _wired_logins.add(login)
                        wired += 1
                        logger.info("LIVE MT5 wired: %s (primary=%s) login=%s server=%s",
                                    name, is_live, login, server)
                    else:
                        logger.warning("MT5 connect failed for %s (login=%s) — skipped", name, login)

                # USER MANDATE 2026-08-20: trade whatever account is already
                # logged into the MT5 terminal — the discovered (live) account is
                # the SINGLE SOURCE OF TRUTH. Config yaml accounts are SKIPPED
                # when a real terminal is detected, so QNA never attempts a
                # credential login with a stale/wrong server (root cause of
                # "wrong account" trades — e.g. ValetaxIntl_Live-2 vs the real
                # ValetaxIntl-Live2, or bogus Exness #999).
                #
                # MANDATE AMENDED 2026-10-02: the single source of truth is
                # *which account is logged in*, not *which account may be
                # traded*. Discovery is now filtered through account_policy
                # BEFORE any broker is wired. Without this filter the funded
                # Elite account (214157 / Fundedelite-Server) would be wired as
                # a live primary the moment the terminal was logged into it,
                # and it had no other control anywhere in the codebase.
                if discovered:
                    tradable, refused = partition_accounts(discovered)
                    # P1.1 fix: also respect the operator's explicit tradable flag in the account ledger
                    # An account must pass BOTH policy AND ledger to be wired
                    from quant_nanggroe.engine.execution.account_ledger import account_key, load_ledger
                    ledger = load_ledger()
                    final_tradable = []
                    for d in tradable:
                        key = account_key("mt5", d.login)
                        ledger_row = ledger.get(key)
                        if ledger_row is not None and ledger_row.get("tradable") is True:
                            final_tradable.append(d)
                        else:
                            logger.warning(
                                "ACCOUNT REFUSED — policy permits but ledger tradable flag is not set: login=%s server=%s",
                                d.login, d.server
                            )
                    _policy_tradable = len(tradable)
                    tradable = final_tradable
                    logger.info(
                        "ACCOUNT AUTO-DETECT — %d terminal(s) logged in, "
                        "%d permitted by policy, %d refused by policy, "
                        "%d wired after operator-ledger check",
                        len(discovered), _policy_tradable, len(refused), len(tradable),
                    )
                    for _acct, _verdict in refused:
                        logger.warning(
                            "REFUSING to wire live account %s — %s",
                            f"login={_acct.login}", _verdict.reason,
                        )
                    _login_pref = os.environ.get("QNA_ACCOUNT_LOGIN", "").strip() or None
                    _broker_pref = os.environ.get("QNA_ACCOUNT_BROKER", "").strip() or None
                    if _login_pref or _broker_pref:
                        _selection = select_account(
                            tradable,
                            preferred_login=_login_pref,
                            preferred_broker=_broker_pref,
                        )
                        if _selection.account is None:
                            logger.error(
                                "ACCOUNT SELECTION REFUSED — reason=%s detail=%s; "
                                "no account wired.",
                                _selection.reason,
                                _selection.detail,
                            )
                            tradable = []
                        else:
                            _selected = _selection.account
                            logger.info(
                                "ACCOUNT SELECTED login=%s server=%s broker=%s reason=%s",
                                _selected.login,
                                _selected.server,
                                _selection.broker_id,
                                _selection.reason,
                            )
                            tradable = [_selected]
                    for d in tradable:
                        logger.info(
                            "WIRING ACCOUNT login=%s server=%s broker=%s",
                            d.login, d.server, d.broker_id,
                        )
                        _wire_account(
                            login=d.login,
                            password="",  # terminal already holds credentials
                            server=d.server,
                            name=f"discovered-{d.login}",
                            paper=False,
                            terminal_path=d.terminal_path,
                        )
                    if refused and not tradable:
                        logger.error(
                            "No discovered account is permitted to trade — QNA "
                            "will not open new risk on any live account. Set "
                            "QNA_TRADABLE_ACCOUNTS to the logins QNA may trade."
                        )
                else:
                    # No live terminal detected — no credential fallback.
                    # MT5 account must be auto-detected from logged-in terminal.
                    logger.warning(
                        "No live MT5 terminal detected — no account wired. "
                        "Log into MT5 terminal manually; QNA will auto-detect. "
                        "Paper trading only until a terminal is logged in."
                    )

                # Sync RiskManager peak/current from live MT5 balance (doubt #3 phantom 1M)
                if mt5_connected:
                    try:
                        _bal = _eq = None
                        _conn = em.get_mt5_connector()
                        if _conn is not None:
                            try:
                                _bal = float(_conn.get_balance())
                                _eq = float(_conn.get_equity())
                            except Exception:
                                _bal = _eq = None
                        if _bal is not None:
                            _rm = em.get_risk_manager()
                            if _rm is not None:
                                if _bal > 0:
                                    # Re-baseline peak_equity from live MT5 balance to avoid
                                    # the phantom 1M sentinel causing false 99%+ drawdown.
                                    # max() would keep the sentinel; live balance is the
                                    # authoritative first measurement.
                                    _rm.state.peak_equity = _bal
                                    _rm.state.current_equity = _eq
                                    # Re-baseline drawdown monitor to live equity to avoid
                                    # false 99%+ breach on first run (peak was 1M sentinel)
                                    try:
                                        # Force re-baseline: set peak to live equity
                                        _rm.drawdown_monitor._peak = _eq
                                        _rm.drawdown_monitor._current_equity = _eq
                                        _rm.drawdown_monitor._needs_rebaseline = False
                                        _rm.drawdown_monitor.update(_eq)
                                    except Exception as _dd_err:
                                        logger.debug("DrawdownMonitor re-baseline failed: %s", _dd_err)
                                    logger.info("RiskManager synced to MT5 balance=%.2f equity=%.2f", _bal, _eq)
                    except Exception as _e:
                        logger.debug("RiskManager MT5 sync failed: %s", _e)
                if wired == 0:
                    logger.warning("allow_live=True but no MT5 connected — paper only, no market trades")
            except Exception as exc:
                logger.error("build_execution_manager live wiring failed: %s (falling back to paper)", exc)

        # Optional Vibe-Trading connector: activated by QNA_VIBE_BROKER=1.
        # Paper-only in this build: mutating methods require QNA_ALLOW_PAPER=1.
        # Primary broker remains MT5 when live, otherwise Paper in test mode.
        if os.environ.get("QNA_VIBE_BROKER", "").strip() == "1":
            try:
                vibe_broker_name = os.environ.get("VIBE_BROKER", "vibe").strip() or "vibe"
                from quant_nanggroe.engine.execution.brokers.vibe_broker import (
                    VibeBinanceConnector,
                    VibeBrokerAdapter,
                    VibeMT5Connector,
                )

                connector = None
                if vibe_broker_name.lower() == "mt5":
                    connector = VibeMT5Connector()
                elif vibe_broker_name.lower() == "binance":
                    connector = VibeBinanceConnector()
                else:
                    try:
                        connector = try_import_vibe_connector(vibe_broker_name)
                    except NameError:
                        connector = None

                if connector is not None:
                    adapter = VibeBrokerAdapter(connector, name=getattr(connector, "name", vibe_broker_name))
                    em.add_broker(adapter, primary=False)
                    logger.info("Vibe broker registered: %s", getattr(connector, "name", vibe_broker_name))
                else:
                    logger.warning(
                        "QNA_VIBE_BROKER=1 but Vibe-Trading connector %s is not available; skipped",
                        vibe_broker_name,
                    )
            except Exception as exc:
                logger.warning("Vibe broker wiring failed: %s", exc)

        # REAL-ONLY: no paper broker, no simulation fallback.
        if not mt5_connected:
            # Fail-closed: no market = no trades.
            _execution_backend_status = "unavailable"
            raise RuntimeError(
                "REAL-ONLY mode: no MT5 account connected. "
                "PaperBroker removed — cannot trade on simulation."
            )
        else:
            _execution_backend_status = "mt5"
            logger.info("MT5 live — PaperBroker DISABLED (all trades via MT5)")

        # Connect all brokers — async with tracking
        import asyncio

        for b in em.get_brokers().values():
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    task = asyncio.ensure_future(b.connect())
                    _connection_tasks.append(task)
                    task.add_done_callback(lambda t: logger.info(
                        "Broker %s async connect completed: success=%s",
                        getattr(b, "name", "?"),
                        not t.cancelled() and not t.exception(),
                    ))
                else:
                    loop.run_until_complete(b.connect())
            except Exception as exc:
                logger.warning("broker %s connect failed: %s", getattr(b, "name", "?"), exc)

        if _connection_tasks:
            logger.info("Broker async connection tasks: %d pending", len(_connection_tasks))

        # Register YahooFinanceProvider for market data (FOREX, CRYPTO, EQUITY)
        # Required by LiquidityFilterGuard which uses DataManager.get_ohlcv()
        try:
            from quant_nanggroe.data.data_manager import DataManager, ProviderType
            from quant_nanggroe.data.providers.yahoo import YahooFinanceProvider

            yahoo_provider = YahooFinanceProvider()
            dm = DataManager()
            for ptype in (ProviderType.FOREX, ProviderType.CRYPTO, ProviderType.EQUITY):
                dm.register("yahoo", yahoo_provider, ptype, priority=10)
            logger.info("YahooFinanceProvider registered for FOREX, CRYPTO, EQUITY")
        except Exception as exc:
            logger.warning("Failed to register YahooFinanceProvider: %s", exc)

        _em_singleton = em
        return _em_singleton
