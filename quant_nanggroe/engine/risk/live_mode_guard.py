"""
LiveModeGuard — FAIL-CLOSED constitutional guard for REAL-ONLY mandate.
Blocks ALL live trading unless explicit conditions met.
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

from quant_nanggroe.engine.risk.kill_switch import KillSwitch

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LiveModeStatus:
    """Result of live mode verification."""
    allowed: bool
    reason: str
    mt5_connected: bool = False
    mt5_authenticated: bool = False
    account_verified: bool = False
    account_id: Optional[int] = None


class LiveModeGuard:
    """
    Constitutional FAIL-CLOSED guard.
    
    REAL-ONLY mandate: No paper/sim/mock on live path.
    This guard must be checked BEFORE any order submission in live mode.
    """

    # Operator-configurable identity of the account this guard will accept.
    # Read from env vars so the operator can point the guard at whichever MT5
    # account is currently connected, without editing source. The previous
    # hardcoded defaults remain as fail-closed fallbacks: if an env var is
    # unset the guard still verifies against the original account/server.
    EXPECTED_ACCOUNT = int(os.environ.get("QNA_EXPECTED_ACCOUNT", "372044706"))
    EXPECTED_SERVER = os.environ.get("QNA_EXPECTED_SERVER", "ValetaxIntl-Live2")

    def __init__(self, kill_switch: Optional[KillSwitch] = None):
        self.kill_switch = kill_switch
        self._cached_status: Optional[LiveModeStatus] = None
    
    def verify(self, force_refresh: bool = False) -> LiveModeStatus:
        """
        Verify live trading conditions. FAIL-CLOSED: any failure = block.

        1. Kill switch NOT engaged
        2. MT5 terminal running and connected
        3. MT5 authenticated (logged in)
        4. Account matches EXPECTED_ACCOUNT and server matches EXPECTED_SERVER
        """
        if self._cached_status and not force_refresh:
            return self._cached_status
        
        # 1. Kill switch check
        if self.kill_switch and self.kill_switch.is_active:
            status = LiveModeStatus(
                allowed=False,
                reason="Kill switch ENGAGED - live trading blocked",
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # 2-4. MT5 checks - require MT5 terminal
        try:
            import MetaTrader5 as mt5
        except ImportError:
            status = LiveModeStatus(
                allowed=False,
                reason="MetaTrader5 module not available",
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # Initialize/ensure connection
        if not mt5.initialize():
            status = LiveModeStatus(
                allowed=False,
                reason=f"MT5 initialize failed: {mt5.last_error()}",
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # Check connection
        terminal_info = mt5.terminal_info()
        if not terminal_info or not terminal_info.connected:
            status = LiveModeStatus(
                allowed=False,
                reason="MT5 terminal not connected to trade server",
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # Check authentication
        account_info = mt5.account_info()
        if not account_info:
            status = LiveModeStatus(
                allowed=False,
                reason="MT5 not authenticated (no account info)",
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # Verify account
        if account_info.login != self.EXPECTED_ACCOUNT:
            status = LiveModeStatus(
                allowed=False,
                reason=f"Account mismatch: expected {self.EXPECTED_ACCOUNT}, got {account_info.login}",
                mt5_connected=True,
                mt5_authenticated=True,
                account_verified=False,
                account_id=account_info.login,
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # Verify server
        if account_info.server != self.EXPECTED_SERVER:
            status = LiveModeStatus(
                allowed=False,
                reason=f"Server mismatch: expected {self.EXPECTED_SERVER}, got {account_info.server}",
                mt5_connected=True,
                mt5_authenticated=True,
                account_verified=False,
                account_id=account_info.login,
            )
            log.error("LIVE MODE BLOCKED: %s", status.reason)
            self._cached_status = status
            return status
        
        # All checks passed
        status = LiveModeStatus(
            allowed=True,
            reason=f"Live mode verified: MT5 connected, authenticated, account {self.EXPECTED_ACCOUNT} on {self.EXPECTED_SERVER} confirmed",
            mt5_connected=True,
            mt5_authenticated=True,
            account_verified=True,
            account_id=account_info.login,
        )
        log.info("LIVE MODE ALLOWED: %s", status.reason)
        self._cached_status = status
        return status
    
    def assert_live_mode(self, force_refresh: bool = False) -> LiveModeStatus:
        """
        Assert live mode is allowed. Raises RuntimeError if blocked.
        Use this in qna.py daemon before ANY order submission.
        """
        status = self.verify(force_refresh=force_refresh)
        if not status.allowed:
            raise RuntimeError(f"LIVE MODE BLOCKED: {status.reason}")
        return status
    
    def invalidate_cache(self) -> None:
        """Force re-verification on next call."""
        self._cached_status = None


# Singleton instance for import convenience
_live_mode_guard: Optional[LiveModeGuard] = None


def get_live_mode_guard(kill_switch: Optional[KillSwitch] = None) -> LiveModeGuard:
    """Get or create the singleton LiveModeGuard."""
    global _live_mode_guard
    if _live_mode_guard is None:
        _live_mode_guard = LiveModeGuard(kill_switch=kill_switch)
    elif kill_switch is not None:
        _live_mode_guard.kill_switch = kill_switch
    return _live_mode_guard