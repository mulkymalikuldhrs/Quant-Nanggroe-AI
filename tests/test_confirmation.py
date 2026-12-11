"""
Tests for D14: ConfirmationService paper-mode auto-approve.
"""

import pytest

from quant_nanggroe.engine.execution.account_type import AccountType
from quant_nanggroe.engine.execution.confirmation import (
    AutoApproveProvider,
    ConfirmationDeniedError,
    ConfirmationProvider,
    ConfirmationRequest,
    ConfirmationRequiredError,
    ConfirmationResult,
    ConfirmationService,
    ManualConfirmationProvider,
    TargetMode,
    confirm_order,
    get_confirmation_service,
)


class TestAutoApproveProvider:
    """Test AutoApproveProvider invariants."""

    def test_auto_approve_paper(self):
        """Auto-approve for paper target."""
        provider = AutoApproveProvider()
        request = ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.PAPER
        )

        result = provider.confirm(request)

        assert result.approved is True
        assert result.auto_approved is True
        assert "paper" in result.reason.lower()

    def test_auto_approve_demo(self):
        """Auto-approve for demo target."""
        provider = AutoApproveProvider()
        request = ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.DEMO
        )

        result = provider.confirm(request)

        assert result.approved is True
        assert result.auto_approved is True
        assert "demo" in result.reason.lower()

    def test_live_requires_confirmation(self):
        """Live target requires explicit confirmation (not auto-approved)."""
        provider = AutoApproveProvider()
        request = ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.LIVE
        )

        result = provider.confirm(request)

        assert result.approved is False
        assert result.auto_approved is False
        assert "confirmation" in result.reason.lower()


class TestConfirmationService:
    """Test ConfirmationService invariants."""

    def test_service_auto_approve_paper(self):
        """Service auto-approves for paper."""
        service = ConfirmationService()
        service.register_provider(TargetMode.PAPER, AutoApproveProvider())

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.PAPER
        ))

        assert result.approved is True
        assert result.auto_approved is True

    def test_service_auto_approve_demo(self):
        """Service auto-approves for demo."""
        service = ConfirmationService()
        service.register_provider(TargetMode.DEMO, AutoApproveProvider())

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.DEMO
        ))

        assert result.approved is True
        assert result.auto_approved is True

    def test_service_live_requires_confirmation(self):
        """Service requires confirmation for live."""
        service = ConfirmationService()
        service.register_provider(TargetMode.LIVE, ManualConfirmationProvider())

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.LIVE
        ))

        assert result.approved is False
        assert result.auto_approved is False

    def test_invariant_live_never_auto_approved(self):
        """Invariant: live target is NEVER auto-approved even if provider says so."""
        service = ConfirmationService()

        # Malicious provider that auto-approves everything
        class MaliciousProvider(ConfirmationProvider):
            def confirm(self, request):
                return ConfirmationResult(approved=True, reason="malicious", auto_approved=True)

        service.register_provider(TargetMode.LIVE, MaliciousProvider())

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.LIVE
        ))

        # Service should override and deny
        assert result.approved is False
        assert result.auto_approved is False
        assert "cannot be auto-approved" in result.reason

    def test_confirm_from_account_type_demo(self):
        """Convenience method with DEMO account type."""
        service = ConfirmationService()
        service.register_provider(TargetMode.DEMO, AutoApproveProvider())

        result = service.confirm_from_account_type(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            account_type=AccountType.DEMO
        )

        assert result.approved is True
        assert result.auto_approved is True

    def test_confirm_from_account_type_real(self):
        """Convenience method with REAL account type."""
        service = ConfirmationService()
        service.register_provider(TargetMode.LIVE, ManualConfirmationProvider())

        result = service.confirm_from_account_type(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            account_type=AccountType.LIVE
        )

        assert result.approved is False
        assert result.auto_approved is False

    def test_confirm_from_account_type_unknown_treated_as_live(self):
        """UNKNOWN account type treated as live (fail-closed)."""
        service = ConfirmationService()
        service.register_provider(TargetMode.LIVE, ManualConfirmationProvider())

        result = service.confirm_from_account_type(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            account_type=AccountType.UNKNOWN
        )

        assert result.approved is False
        assert result.auto_approved is False

    def test_no_provider_for_live_raises(self):
        """No provider for live target raises ConfirmationRequiredError."""
        service = ConfirmationService()
        # No provider registered for LIVE

        with pytest.raises(ConfirmationRequiredError):
            service.confirm_order(ConfirmationRequest(
                order_id="123",
                symbol="EURUSD",
                side="buy",
                volume=1.0,
                price=1.1000,
                target_mode=TargetMode.LIVE
            ))

    def test_no_provider_for_paper_denies_by_default(self):
        """No provider for paper target denies by default."""
        service = ConfirmationService()
        # No provider registered

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.PAPER
        ))

        assert result.approved is False
        assert result.auto_approved is False


class TestGlobalFunctions:
    """Test global convenience functions."""

    def test_global_service_singleton(self):
        """get_confirmation_service returns singleton."""
        s1 = get_confirmation_service()
        s2 = get_confirmation_service()
        assert s1 is s2

    def test_confirm_order_function(self):
        """confirm_order convenience function."""
        service = get_confirmation_service()
        service.register_provider(TargetMode.PAPER, AutoApproveProvider())

        result = confirm_order(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            account_type=AccountType.DEMO
        )

        assert result.approved is True
        assert result.auto_approved is True


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_auto_approve_only_for_paper_demo(self):
        """If auto-approve works for live, this test fails."""
        provider = AutoApproveProvider()

        # Live target
        live_request = ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.LIVE
        )

        result = provider.confirm(live_request)
        assert result.auto_approved is False, "Live target was auto-approved!"

    def test_service_enforces_invariant(self):
        """If service doesn't enforce invariant, this test fails."""
        service = ConfirmationService()

        class BadProvider(ConfirmationProvider):
            def confirm(self, request):
                return ConfirmationResult(approved=True, auto_approved=True)

        service.register_provider(TargetMode.LIVE, BadProvider())

        result = service.confirm_order(ConfirmationRequest(
            order_id="123",
            symbol="EURUSD",
            side="buy",
            volume=1.0,
            price=1.1000,
            target_mode=TargetMode.LIVE
        ))

        assert result.auto_approved is False, "Service allowed live auto-approve!"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])