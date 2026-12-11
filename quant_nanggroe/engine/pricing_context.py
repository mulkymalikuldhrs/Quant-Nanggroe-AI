"""PricingContext: context manager for pricing parameters.

Carries pricing parameters (rate, day count, valuation date) with
explicit save/restore of the previous context.

Invariant: Nested contexts restore the outer one exactly, including on exception.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, Optional


@dataclass
class PricingParameters:
    """Pricing parameters carried by the context."""
    risk_free_rate: float = 0.0
    day_count: str = "ACT/365"  # e.g., ACT/365, 30/360, ACT/360
    valuation_date: Optional[date] = None
    # Extensible: additional parameters
    extras: Dict[str, Any] = field(default_factory=dict)
    
    def copy(self) -> 'PricingParameters':
        """Create a copy."""
        return PricingParameters(
            risk_free_rate=self.risk_free_rate,
            day_count=self.day_count,
            valuation_date=self.valuation_date,
            extras=self.extras.copy(),
        )
    
    def with_updates(self, **kwargs) -> 'PricingParameters':
        """Create new instance with updated parameters."""
        new = self.copy()
        for k, v in kwargs.items():
            if hasattr(new, k):
                setattr(new, k, v)
            else:
                new.extras[k] = v
        return new


# Thread-local storage for context stack and default
_context_stack: threading.local = threading.local()
_default_context: threading.local = threading.local()


def _get_stack() -> list:
    """Get or initialize the context stack for current thread."""
    if not hasattr(_context_stack, "stack"):
        _context_stack.stack = []
    return _context_stack.stack


def _get_default() -> PricingParameters:
    """Get or initialize the default context for current thread."""
    if not hasattr(_default_context, "default"):
        _default_context.default = PricingParameters()
    return _default_context.default


def get_pricing_context() -> PricingParameters:
    """Get the current pricing context (top of stack or default)."""
    stack = _get_stack()
    if stack:
        return stack[-1]
    return _get_default()


@contextmanager
def PricingContext(
    risk_free_rate: Optional[float] = None,
    day_count: Optional[str] = None,
    valuation_date: Optional[date] = None,
    **extras,
):
    """Context manager for pricing parameters.
    
    Saves the current context on entry, restores it on exit (even on exception).
    Nested contexts properly restore outer contexts.
    
    Args:
        risk_free_rate: Risk-free rate (decimal, e.g., 0.05 for 5%)
        day_count: Day count convention string
        valuation_date: Valuation date
        **extras: Additional parameters stored in extras dict
        
    Yields:
        PricingParameters: The active pricing parameters for this context
        
    Example:
        with PricingContext(risk_free_rate=0.05, day_count="ACT/360") as ctx:
            # ctx has risk_free_rate=0.05
            with PricingContext(risk_free_rate=0.03) as inner:
                # inner has risk_free_rate=0.03, day_count="ACT/360" (inherited)
                pass
            # Back to risk_free_rate=0.05
        # Back to previous context (or default)
    """
    # Get current context (or default)
    current = get_pricing_context()
    
    # Create new context with updates
    updates = {}
    if risk_free_rate is not None:
        updates['risk_free_rate'] = risk_free_rate
    if day_count is not None:
        updates['day_count'] = day_count
    if valuation_date is not None:
        updates['valuation_date'] = valuation_date
    if extras:
        updates['extras'] = {**current.extras, **extras}
    
    new_context = current.with_updates(**updates)
    
    # Push to stack
    stack = _get_stack()
    stack.append(new_context)
    
    try:
        yield new_context
    finally:
        # Pop and restore (always, even on exception)
        popped = stack.pop()
        assert popped is new_context, "Context stack corrupted"


def set_default_pricing_context(params: PricingParameters) -> None:
    """Set the default (bottom-of-stack) pricing context.
    
    This replaces the default context used when the stack is empty.
    """
    _default_context.default = params.copy()


def reset_pricing_context() -> None:
    """Reset the pricing context stack to empty (default context)."""
    _context_stack.stack = []
    # Reset default to built-in
    if hasattr(_default_context, "default"):
        del _default_context.default

__all__ = [
    "PricingParameters",
    "PricingContext",
    "get_pricing_context",
    "set_default_pricing_context",
    "reset_pricing_context",
]