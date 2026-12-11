"""
Tests for D7: Provider ABCs + wrapper registry.
"""

import pytest

from quant_nanggroe.data.provider_registry import (
    DataProviderABC,
    ProviderError,
    ProviderNotRegisteredError,
    ProviderRegistry,
    WrapperProvider,
    get_provider,
    market_data_registry,
    register_provider,
)


class ConcreteProvider(DataProviderABC):
    """Test implementation of DataProviderABC."""

    def __init__(self, name: str = "test", config: dict = None):
        self._name = name
        self.config = config or {}
        self._healthy = True

    @property
    def name(self) -> str:
        return self._name

    async def fetch(self, **params):
        return {"data": "test", "params": params}

    async def health_check(self) -> bool:
        return self._healthy


class TestProviderRegistry:
    """Test ProviderRegistry invariants."""

    def test_register_and_get(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        provider = registry.get("test")
        assert isinstance(provider, ConcreteProvider)

    def test_case_insensitive_lookup(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("TestProvider", ConcreteProvider)
        assert registry.get("testprovider") is not None
        assert registry.get("TESTPROVIDER") is not None
        assert registry.get("TestProvider") is not None

    def test_unregistered_raises_named_error(self):
        """Invariant: unregistered provider name raises named error listing registered names."""
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("alpha", ConcreteProvider)
        registry.register("beta", ConcreteProvider)

        with pytest.raises(ProviderNotRegisteredError) as exc_info:
            registry.get("gamma")

        assert exc_info.value.name == "gamma"
        assert "alpha" in str(exc_info.value)
        assert "beta" in str(exc_info.value)
        assert "gamma" in str(exc_info.value)

    def test_override_registration(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)

        class AnotherProvider(DataProviderABC):
            @property
            def name(self): return "another"
            async def fetch(self, **params): return {}
            async def health_check(self): return True

        registry.register("test", AnotherProvider, override=True)
        provider = registry.get("test")
        assert isinstance(provider, AnotherProvider)

    def test_override_fails_without_flag(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        with pytest.raises(ProviderError):
            registry.register("test", ConcreteProvider)

    def test_list_registered(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("alpha", ConcreteProvider)
        registry.register("beta", ConcreteProvider)
        registered = registry.list_registered()
        assert registered == ["alpha", "beta"]

    def test_is_registered(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        assert registry.is_registered("test")
        assert registry.is_registered("TEST")
        assert not registry.is_registered("other")

    def test_create_new_instance(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        p1 = registry.get("test")
        p2 = registry.create("test")
        assert p1 is not p2  # Different instances

    def test_clear_cache(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        p1 = registry.get("test")
        registry.clear_cache()
        p2 = registry.get("test")
        assert p1 is not p2

    def test_unregister(self):
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("test", ConcreteProvider)
        assert registry.unregister("test")
        assert not registry.is_registered("test")
        with pytest.raises(ProviderNotRegisteredError):
            registry.get("test")


class TestGlobalRegistries:
    """Test global registry functions."""

    def test_register_and_get_via_globals(self):
        class MyProvider(DataProviderABC):
            @property
            def name(self): return "my"
            async def fetch(self, **params): return {}
            async def health_check(self): return True

        register_provider("market", "myprovider", MyProvider)
        provider = get_provider("market", "myprovider")
        assert isinstance(provider, MyProvider)

    def test_unknown_provider_type_raises(self):
        with pytest.raises(ProviderError):
            get_provider("unknown", "test")


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_error_lists_registered_names(self):
        """If the error doesn't list registered names, this test fails."""
        registry = ProviderRegistry[DataProviderABC]()
        registry.register("alpha", ConcreteProvider)
        registry.register("beta", ConcreteProvider)

        try:
            registry.get("gamma")
            pytest.fail("Should have raised ProviderNotRegisteredError")
        except ProviderNotRegisteredError as e:
            # Verify the error message contains registered names
            assert "alpha" in str(e)
            assert "beta" in str(e)
            assert "gamma" in str(e)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])