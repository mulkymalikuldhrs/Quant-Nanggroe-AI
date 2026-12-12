"""MT5 account auto-discovery (user mandate 2026-08-04: "account must auto
detect ... detect all available accounts").

MT5's C-API binds one process to one terminal+account, and there is no native
"list all accounts" call. But a *running* terminal that is already logged in
exposes its live account via ``mt5.account_info()``. So real auto-detection =
enumerate every installed MT5 terminal, initialise each with its own path, and
read the account it is currently authenticated as.

This module:
- scans known MT5 terminal install locations (+ a configurable list),
- for each, initialises MT5, reads the active account,
- returns a list of ``DiscoveredAccount`` (login/server/equity/balance/path),
- is fail-closed: a terminal with no account, or missing lib, yields nothing
  rather than a fake/default account.

It never invents credentials. It only surfaces what the terminal itself
reports. Multi-account (one terminal, many logins) is not possible in MT5's
design; for that, run multiple terminals and this scanner picks each up.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import List, Optional

from quant_nanggroe.engine.execution.account_type import (
    AccountType,
    account_type_from_info,
)
from quant_nanggroe.engine.execution.broker_profiles import (
    detect_broker,
    select_account,
)
from quant_nanggroe.utils import tool_paths

logger = logging.getLogger(__name__)


@dataclass
class DiscoveredAccount:
    login: int
    server: str
    name: str = ""
    equity: float = 0.0
    balance: float = 0.0
    currency: str = ""
    terminal_path: str = ""          # which terminal64.exe this account lives in
    source: str = "mt5_terminal"     # how we found it (terminal-scan | config)
    # Demo or live, as the TERMINAL reports it. Defaults to UNKNOWN, which
    # every policy treats as live-equivalent: an account whose type was not
    # measured is never demo-eligible. See account_type.py for the field.
    account_type: AccountType = AccountType.UNKNOWN
    # Broker identity is derived from the terminal-reported server/company,
    # never from a static config. Unknown stays "unknown" so the symbol
    # catalog does not guess a suffix convention.
    company: str = ""
    broker_id: str = "unknown"

    @property
    def is_demo(self) -> bool:
        """True only when MT5 positively reported a demo account."""
        return self.account_type.is_demo

    def to_dict(self) -> dict:
        return {
            "login": self.login,
            "server": self.server,
            "name": self.name,
            "equity": round(self.equity, 2),
            "balance": round(self.balance, 2),
            "currency": self.currency,
            "terminal_path": self.terminal_path,
            "source": self.source,
            "account_type": self.account_type.value,
            "is_demo": self.is_demo,
            "company": self.company,
            "broker_id": self.broker_id,
        }


def _candidate_terminal_dirs(extra: Optional[List[str]] = None) -> List[str]:
    """Build the list of terminal install directories to scan."""
    dirs = tool_paths.mt5_terminal_dirs()
    if extra:
        dirs.extend(extra)
    # de-dup, keep order
    seen = set()
    out = []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def _read_account_from_terminal(term_path: str) -> Optional[DiscoveredAccount]:
    """Initialise MT5 against one terminal path and read its active account.

    Returns a DiscoveredAccount or None (no account / terminal not running /
    lib missing). Always shuts MT5 down afterwards so we don't leak a binding.
    """
    try:
        import MetaTrader5 as mt5
    except ImportError:
        logger.debug("MetaTrader5 lib missing — cannot discover accounts")
        return None
    exe = os.path.join(term_path, "terminal64.exe")
    if not os.path.isfile(exe):
        return None
    try:
        if not mt5.initialize(path=exe, timeout=8000):
            # terminal not running / cannot start
            mt5.shutdown()
            return None
        info = mt5.account_info()
        if info is None:
            mt5.shutdown()
            return None
        server = str(getattr(info, "server", "") or "")
        company = str(getattr(info, "company", "") or "")
        account_name = str(getattr(info, "name", "") or "")
        identity = detect_broker(server=server, company=company, name=account_name)
        acc = DiscoveredAccount(
            login=int(getattr(info, "login", 0) or 0),
            server=server,
            name=account_name,
            equity=float(getattr(info, "equity", 0.0) or 0.0),
            balance=float(getattr(info, "balance", 0.0) or 0.0),
            currency=str(getattr(info, "currency", "") or ""),
            terminal_path=term_path,
            source="mt5_terminal",
            # Read-only. `trade_mode` is the account-type field; a terminal
            # that does not carry it yields UNKNOWN, which every policy treats
            # as live-equivalent rather than assumed to be a demo account.
            account_type=account_type_from_info(info),
            company=company,
            broker_id=identity.broker_id,
        )
        mt5.shutdown()
        if acc.login:
            return acc
        return None
    except Exception as exc:  # noqa: BLE001
        logger.debug("account discovery failed for %s: %s", term_path, exc)
        try:
            mt5.shutdown()
        except Exception:
            pass
        return None


def _read_account_from_mt5x() -> Optional[DiscoveredAccount]:
    """Read the active account through the selected MT5X gateway.

    This path never imports ``MetaTrader5``. An unhealthy gateway, an empty
    account snapshot, or a zero login yields ``None`` — never a fabricated
    account and never a fallback to the raw terminal scanner.
    """
    broker = None
    try:
        from quant_nanggroe.connectors.mt5x_broker import (
            _ACCOUNT_TYPE,
            create_mt5_connector,
        )

        broker = create_mt5_connector()
        if not broker.connect():
            logger.warning("account_discovery: MT5X gateway is not healthy")
            return None
        snapshot = broker.account_snapshot()
        login = int(snapshot.get("login") or 0)
        if login <= 0:
            logger.warning("account_discovery: MT5X reported no logged-in account")
            return None
        mode = str(snapshot.get("trade_mode") or "").lower()
        server = str(snapshot.get("server") or "")
        company = str(snapshot.get("company") or "")
        account_name = str(snapshot.get("name") or "")
        identity = detect_broker(server=server, company=company, name=account_name)
        return DiscoveredAccount(
            login=login,
            server=server,
            name=account_name,
            equity=float(snapshot.get("equity") or 0.0),
            balance=float(snapshot.get("balance") or 0.0),
            currency=str(snapshot.get("currency") or ""),
            terminal_path="",
            source="mt5x",
            # Unknown trade mode stays UNKNOWN (live-equivalent), never demo.
            account_type=_ACCOUNT_TYPE.get(mode, AccountType.UNKNOWN),
            company=company,
            broker_id=identity.broker_id,
        )
    except Exception as exc:  # noqa: BLE001 - discovery is fail-closed
        logger.warning("account_discovery: MT5X discovery failed: %s", exc)
        return None
    finally:
        if broker is not None:
            try:
                broker.disconnect()
            except Exception:
                pass


def discover_accounts(extra_dirs: Optional[List[str]] = None) -> List[DiscoveredAccount]:
    """Scan installed MT5 terminals and return every currently-logged-in account.

    Fail-closed: returns an empty list if MT5 is unavailable or no terminal is
    authenticated. Never fabricates an account.
    """
    out: List[DiscoveredAccount] = []
    seen_logins: set[int] = set()

    from quant_nanggroe.connectors.mt5x_broker import backend_selected

    if backend_selected():
        acc = _read_account_from_mt5x()
        if acc is not None:
            out.append(acc)
            logger.info(
                "DISCOVERED MT5X account login=%s server=%s equity=%.2f account_type=%s",
                acc.login, acc.server, acc.equity, acc.account_type.value,
            )
        else:
            logger.info("account_discovery: no MT5X account found")
        return out

    for d in _candidate_terminal_dirs(extra_dirs):
        if not os.path.isdir(d):
            continue
        acc = _read_account_from_terminal(d)
        if acc and acc.login not in seen_logins:
            seen_logins.add(acc.login)
            out.append(acc)
            logger.info(
                "DISCOVERED MT5 account login=%s server=%s terminal=%s "
                "equity=%.2f account_type=%s",
                acc.login, acc.server, d, acc.equity, acc.account_type.value,
            )
    if not out:
        logger.info("account_discovery: no logged-in MT5 terminal found")
    return out


def discover_active_account() -> Optional[DiscoveredAccount]:
    """Select the active account deterministically, refusing ambiguity.

    ``QNA_ACCOUNT_LOGIN`` wins over ``QNA_ACCOUNT_BROKER``. With neither set
    and more than one terminal logged in, this returns ``None`` and logs why —
    scan order is not an account policy.
    """
    accounts = discover_accounts()
    if not accounts:
        return None
    login_pref = os.environ.get("QNA_ACCOUNT_LOGIN", "").strip()
    broker_pref = os.environ.get("QNA_ACCOUNT_BROKER", "").strip()
    selection = select_account(
        accounts,
        preferred_login=login_pref or None,
        preferred_broker=broker_pref or None,
    )
    if selection.account is None:
        logger.warning(
            "ACCOUNT SELECTION REFUSED reason=%s detail=%s candidates=%s",
            selection.reason,
            selection.detail,
            [account.login for account in selection.candidates],
        )
        return None
    logger.info(
        "ACCOUNT SELECTED login=%s server=%s broker=%s reason=%s detail=%s",
        selection.account.login,
        selection.account.server,
        selection.broker_id,
        selection.reason,
        selection.detail,
    )
    return selection.account
