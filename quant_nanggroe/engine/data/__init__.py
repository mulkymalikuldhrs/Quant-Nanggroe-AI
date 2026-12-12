# Package init

__all__ = [
    "authenticity",
    "fallback_chain",
    "provider_interface",
    "provider_registry",
    "FinancePyFetcherError",
]

from . import authenticity, fallback_chain, provider_interface, provider_registry


class FinancePyFetcherError(Exception):
    """Raised when the FinancePy fetcher adapter cannot proceed."""
