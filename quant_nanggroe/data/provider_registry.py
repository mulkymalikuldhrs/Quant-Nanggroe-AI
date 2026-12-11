"""
Independent implementation of Provider ABCs + wrapper registry.

Based on published algorithm descriptions from qlib (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from quant_nanggroe.utils.case_dict import CoercibleDict

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ProviderError(Exception):
    """Base exception for provider-related errors."""

    pass


class ProviderNotRegisteredError(ProviderError):
    """Raised when an unregistered provider name is requested.

    Invariant: lists all registered names in the error message (no silent fallback).
    """

    def __init__(self, name: str, registered: list[str]):
        self.name = name
        self.registered = registered
        super().__init__(
            f"Provider '{name}' is not registered. "
            f"Registered providers: {', '.join(registered) if registered else '(none)'}"
        )


class ProviderRegistry(Generic[T]):
    """Registry for provider implementations.

    Invariant: an unregistered provider name raises ProviderNotRegisteredError
    listing all registered names (no silent fallback).
    """

    def __init__(self):
        self._providers: dict[str, type[T]] = {}
        self._instances: dict[str, T] = {}

    def register(self, name: str, provider_class: type[T], *, override: bool = False) -> None:
        """Register a provider class.

        Args:
            name: Provider name (case-insensitive, stored as lowercase)
            provider_class: The provider class to register
            override: Whether to allow overriding an existing registration
        """
        key = name.lower()
        if key in self._providers and not override:
            raise ProviderError(f"Provider '{name}' already registered. Use override=True to replace.")
        self._providers[key] = provider_class
        # Clear any cached instance
        self._instances.pop(key, None)
        logger.debug("Registered provider: %s", name)

    def unregister(self, name: str) -> bool:
        """Unregister a provider. Returns True if it was registered."""
        key = name.lower()
        if key in self._providers:
            del self._providers[key]
            self._instances.pop(key, None)
            return True
        return False

    def get(self, name: str, **kwargs) -> T:
        """Get a provider instance by name.

        Args:
            name: Provider name (case-insensitive)
            **kwargs: Arguments passed to provider constructor

        Returns:
            Provider instance

        Raises:
            ProviderNotRegisteredError: If provider name is not registered
        """
        key = name.lower()
        if key not in self._providers:
            raise ProviderNotRegisteredError(name, sorted(self._providers.keys()))

        if key not in self._instances:
            self._instances[key] = self._providers[key](**kwargs)
        return self._instances[key]

    def create(self, name: str, **kwargs) -> T:
        """Create a new provider instance (not cached).

        Args:
            name: Provider name (case-insensitive)
            **kwargs: Arguments passed to provider constructor

        Returns:
            New provider instance

        Raises:
            ProviderNotRegisteredError: If provider name is not registered
        """
        key = name.lower()
        if key not in self._providers:
            raise ProviderNotRegisteredError(name, sorted(self._providers.keys()))
        return self._providers[key](**kwargs)

    def list_registered(self) -> list[str]:
        """List all registered provider names."""
        return sorted(self._providers.keys())

    def is_registered(self, name: str) -> bool:
        """Check if a provider name is registered."""
        return name.lower() in self._providers

    def clear_cache(self) -> None:
        """Clear all cached instances."""
        self._instances.clear()


class DataProviderABC(ABC):
    """Abstract base class for data providers.

    All data providers must implement this interface.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name."""
        pass

    @abstractmethod
    async def fetch(self, **params: Any) -> Any:
        """Fetch data from the provider."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the provider is healthy."""
        pass


class WrapperProvider(DataProviderABC):
    """Base wrapper for provider implementations.

    Subclasses should implement the specific provider logic.
    """

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = CoercibleDict(config or {})
        self._initialized = False

    @property
    def name(self) -> str:
        return self.__class__.__name__

    async def initialize(self) -> None:
        """Initialize the provider (called before first use)."""
        if not self._initialized:
            await self._do_initialize()
            self._initialized = True

    @abstractmethod
    async def _do_initialize(self) -> None:
        """Implementation-specific initialization."""
        pass

    @abstractmethod
    async def fetch(self, **params: Any) -> Any:
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        pass


# ──────────────────────────────────────────────────────────────────────
# Global registries for common provider types
# ──────────────────────────────────────────────────────────────────────

market_data_registry = ProviderRegistry[DataProviderABC]()
fundamental_data_registry = ProviderRegistry[DataProviderABC]()
macro_data_registry = ProviderRegistry[DataProviderABC]()
news_data_registry = ProviderRegistry[DataProviderABC]()
alternative_data_registry = ProviderRegistry[DataProviderABC]()


def get_provider_registry(provider_type: str) -> ProviderRegistry[DataProviderABC]:
    """Get the global registry for a provider type."""
    registries = {
        "market": market_data_registry,
        "fundamental": fundamental_data_registry,
        "macro": macro_data_registry,
        "news": news_data_registry,
        "alternative": alternative_data_registry,
    }
    key = provider_type.lower()
    if key not in registries:
        raise ProviderError(f"Unknown provider type: {provider_type}")
    return registries[key]


def register_provider(
    provider_type: str, name: str, provider_class: type[DataProviderABC], *, override: bool = False
) -> None:
    """Convenience function to register a provider in the appropriate global registry."""
    registry = get_provider_registry(provider_type)
    registry.register(name, provider_class, override=override)


def get_provider(provider_type: str, name: str, **kwargs) -> DataProviderABC:
    """Convenience function to get a provider from the appropriate global registry."""
    registry = get_provider_registry(provider_type)
    return registry.get(name, **kwargs)