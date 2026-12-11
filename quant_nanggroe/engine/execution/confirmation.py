"""
Independent implementation of ConfirmationService with paper-mode auto-approve.

Based on published algorithm descriptions from Financial-Orchestrator (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from quant_nanggroe.engine.execution.account_type import AccountType

logger = logging.getLogger(__name__)


class ConfirmationError(Exception):
    """Base exception for confirmation errors."""
    pass


class ConfirmationDeniedError(ConfirmationError):
    """Raised when confirmation is explicitly denied."""

    def __init__(self, reason: str):
        super().__init__(f"Confirmation denied: {reason}")


class ConfirmationRequiredError(ConfirmationError):
    """Raised when confirmation is required but not provided."""

    def __init__(self, target_type: str):
        super().__init__(
            f"Confirmation required for {target_type} target. "
            "Live trading requires explicit confirmation."
        )
        self.target_type = target_type


class TargetMode(Enum):
    """Execution target mode."""
    PAPER = "paper"
    DEMO = "demo"
    LIVE = "live"


@dataclass
class ConfirmationRequest:
    """Request for order confirmation."""
    order_id: str
    symbol: str
    side: str
    volume: float
    price: float | None
    target_mode: TargetMode
    account_id: str | None = None
    metadata: dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class ConfirmationResult:
    """Result of confirmation check."""
    approved: bool
    reason: str = ""
    auto_approved: bool = False


class ConfirmationProvider(ABC):
    """Abstract provider for confirmations."""

    @abstractmethod
    def confirm(self, request: ConfirmationRequest) -> ConfirmationResult:
        """Request confirmation for an order.

        Args:
            request: The confirmation request

        Returns:
            ConfirmationResult with approved status
        """
        pass


class AutoApproveProvider(ConfirmationProvider):
    """Provider that auto-approves for paper/demo targets.

    Invariant: auto-approve is reachable ONLY when the target is explicitly
    paper/demo; a live target always requires confirmation.
    """

    def confirm(self, request: ConfirmationRequest) -> ConfirmationResult:
        if request.target_mode in (TargetMode.PAPER, TargetMode.DEMO):
            logger.info(
                "Auto-approving order %s for %s target",
                request.order_id,
                request.target_mode.value
            )
            return ConfirmationResult(
                approved=True,
                reason=f"Auto-approved for {request.target_mode.value}",
                auto_approved=True
            )

        # Live target requires explicit confirmation
        logger.warning(
            "Confirmation required for order %s on LIVE target",
            request.order_id
        )
        return ConfirmationResult(
            approved=False,
            reason="Live target requires explicit confirmation",
            auto_approved=False
        )


class ManualConfirmationProvider(ConfirmationProvider):
    """Provider that requires manual confirmation (for live trading)."""

    def __init__(self):
        self._pending: dict[str, ConfirmationRequest] = {}
        self._responses: dict[str, bool] = {}

    def confirm(self, request: ConfirmationRequest) -> ConfirmationResult:
        if request.target_mode != TargetMode.LIVE:
            # Should not be used for non-live
            return ConfirmationResult(
                approved=False,
                reason="Manual provider only for live targets"
            )

        self._pending[request.order_id] = request
        # In real implementation, this would wait for user input
        # For now, deny by default (fail-closed)
        return ConfirmationResult(
            approved=False,
            reason="Manual confirmation required (not implemented)",
            auto_approved=False
        )

    def respond(self, order_id: str, approved: bool) -> bool:
        """Respond to a pending confirmation."""
        if order_id in self._pending:
            self._responses[order_id] = approved
            del self._pending[order_id]
            return True
        return False


class ConfirmationService:
    """Service for managing order confirmations.

    Invariant: auto-approve is reachable ONLY when the target is explicitly
    paper/demo; a live target always requires confirmation.
    """

    def __init__(self):
        self._providers: dict[TargetMode, ConfirmationProvider] = {}
        self._default_provider: ConfirmationProvider | None = None

    def register_provider(self, target_mode: TargetMode, provider: ConfirmationProvider) -> None:
        """Register a confirmation provider for a target mode."""
        self._providers[target_mode] = provider
        logger.debug("Registered confirmation provider for %s: %s",
                     target_mode.value, provider.__class__.__name__)

    def set_default_provider(self, provider: ConfirmationProvider) -> None:
        """Set the default provider for unregistered target modes."""
        self._default_provider = provider

    def confirm_order(self, request: ConfirmationRequest) -> ConfirmationResult:
        """Confirm an order based on its target mode.

        Invariant: auto-approve ONLY for paper/demo; live ALWAYS requires confirmation.
        """
        provider = self._providers.get(request.target_mode, self._default_provider)

        if provider is None:
            # Fail-closed: no provider means no confirmation
            if request.target_mode == TargetMode.LIVE:
                raise ConfirmationRequiredError("live")
            else:
                # Paper/demo without provider - deny by default
                return ConfirmationResult(
                    approved=False,
                    reason=f"No provider for {request.target_mode.value}",
                    auto_approved=False
                )

        result = provider.confirm(request)

        # Additional invariant check: live target must not be auto-approved
        if request.target_mode == TargetMode.LIVE and result.auto_approved:
            logger.error(
                "INVARIANT VIOLATION: Live target %s was auto-approved!",
                request.order_id
            )
            return ConfirmationResult(
                approved=False,
                reason="Live target cannot be auto-approved",
                auto_approved=False
            )

        return result

    def confirm_from_account_type(
        self,
        order_id: str,
        symbol: str,
        side: str,
        volume: float,
        price: float | None,
        account_type: AccountType,
        account_id: str | None = None,
        metadata: dict[str, Any] | None = None
    ) -> ConfirmationResult:
        """Convenience method to confirm from MT5 AccountType."""
        # Map AccountType to TargetMode
        if account_type == AccountType.DEMO:
            target_mode = TargetMode.DEMO
        elif account_type == AccountType.LIVE:
            target_mode = TargetMode.LIVE
        else:
            # UNKNOWN or CONTEST treated as live (fail-closed)
            target_mode = TargetMode.LIVE

        request = ConfirmationRequest(
            order_id=order_id,
            symbol=symbol,
            side=side,
            volume=volume,
            price=price,
            target_mode=target_mode,
            account_id=account_id,
            metadata=metadata or {}
        )

        return self.confirm_order(request)


# ──────────────────────────────────────────────────────────────────────
# Global instance
# ──────────────────────────────────────────────────────────────────────

_confirmation_service = ConfirmationService()


def get_confirmation_service() -> ConfirmationService:
    """Get the global confirmation service."""
    return _confirmation_service


def confirm_order(
    order_id: str,
    symbol: str,
    side: str,
    volume: float,
    price: float | None,
    account_type: AccountType,
    account_id: str | None = None,
    metadata: dict[str, Any] | None = None
) -> ConfirmationResult:
    """Convenience function to confirm an order."""
    # Map AccountType to TargetMode for the global convenience function.
    # Paper trading and demo accounts both use PAPER target mode for auto-approval.
    if account_type == AccountType.DEMO:
        target_mode = TargetMode.PAPER
    elif account_type == AccountType.LIVE:
        target_mode = TargetMode.LIVE
    else:
        # UNKNOWN or CONTEST treated as live (fail-closed)
        target_mode = TargetMode.LIVE

    request = ConfirmationRequest(
        order_id=order_id,
        symbol=symbol,
        side=side,
        volume=volume,
        price=price,
        target_mode=target_mode,
        account_id=account_id,
        metadata=metadata or {}
    )

    return _confirmation_service.confirm_order(request)