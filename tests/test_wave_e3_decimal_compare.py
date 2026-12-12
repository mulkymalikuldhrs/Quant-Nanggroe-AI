"""Tests for decimal comparison helpers with numeric invariants."""

from decimal import Decimal

import pytest

from quant_nanggroe.exchange.decimal_compare import (
    normalize_price,
    price_equal,
    price_greater,
    price_less,
    round_to_tick,
)


class TestPriceEqual:
    """Test price equality with tolerance."""

    def test_equal_within_tolerance(self):
        """Prices within tolerance should be equal."""
        assert price_equal(100.0, 100.00001, 4)  # tolerance = 0.5 * 10^-4 = 0.00005
        assert price_equal(100.0, 100.00004, 4)

    def test_not_equal_outside_tolerance(self):
        """Prices outside tolerance should not be equal."""
        assert not price_equal(100.0, 100.0001, 4)  # diff = 0.0001 > 0.00005

    def test_symmetry(self):
        """price_equal(a, b) == price_equal(b, a)."""
        a, b = 100.12345, 100.12346
        for digits in [2, 3, 4, 5, 6]:
            assert price_equal(a, b, digits) == price_equal(b, a, digits)

    def test_decimal_inputs(self):
        """Works with Decimal inputs."""
        assert price_equal(Decimal('100.00001'), Decimal('100.00002'), 4)
        assert not price_equal(Decimal('100.0001'), Decimal('100.0002'), 4)

    def test_mixed_inputs(self):
        """Works with mixed float/Decimal inputs."""
        assert price_equal(100.0, Decimal('100.00001'), 4)
        assert price_equal(Decimal('100.0'), 100.00001, 4)

    def test_exact_equality(self):
        """Exactly equal prices are always equal."""
        assert price_equal(100.0, 100.0, 2)
        assert price_equal(100.0, 100.0, 8)


class TestPriceLess:
    """Test price_less with tolerance."""

    def test_strictly_less(self):
        """a < b - tolerance should be True."""
        # tolerance = 0.5 * 10^-4 = 0.00005
        assert price_less(100.0, 100.0001, 4)  # diff = 0.0001 > 0.00005

    def test_within_tolerance_not_less(self):
        """a within tolerance of b should not be less."""
        assert not price_less(100.0, 100.00001, 4)  # diff = 0.00001 < 0.00005

    def test_equal_not_less(self):
        """Equal prices: a is not less than b."""
        assert not price_less(100.0, 100.0, 4)

    def test_greater_not_less(self):
        """a > b: not less."""
        assert not price_less(100.0001, 100.0, 4)


class TestPriceGreater:
    """Test price_greater with tolerance."""

    def test_strictly_greater(self):
        """a > b + tolerance should be True."""
        # tolerance = 0.5 * 10^-4 = 0.00005
        assert price_greater(100.0001, 100.0, 4)  # diff = 0.0001 > 0.00005

    def test_within_tolerance_not_greater(self):
        """a within tolerance of b should not be greater."""
        assert not price_greater(100.00001, 100.0, 4)  # diff = 0.00001 < 0.00005

    def test_equal_not_greater(self):
        """Equal prices: a is not greater than b."""
        assert not price_greater(100.0, 100.0, 4)

    def test_less_not_greater(self):
        """a < b: not greater."""
        assert not price_greater(100.0, 100.0001, 4)


class TestRoundToTick:
    """Test round_to_tick function."""

    def test_round_up(self):
        """Round up to nearest tick."""
        assert round_to_tick(100.003, 0.01) == Decimal('100.00')
        assert round_to_tick(100.005, 0.01) == Decimal('100.01')
        assert round_to_tick(100.007, 0.01) == Decimal('100.01')

    def test_round_down(self):
        """Round down to nearest tick."""
        assert round_to_tick(100.002, 0.01) == Decimal('100.00')
        assert round_to_tick(100.004, 0.01) == Decimal('100.00')

    def test_exact_tick(self):
        """Exact tick values unchanged."""
        assert round_to_tick(100.00, 0.01) == Decimal('100.00')
        assert round_to_tick(100.01, 0.01) == Decimal('100.01')

    def test_decimal_tick_size(self):
        """Works with Decimal tick size."""
        assert round_to_tick(100.003, Decimal('0.01')) == Decimal('100.00')
        assert round_to_tick(100.005, Decimal('0.01')) == Decimal('100.01')

    def test_larger_tick(self):
        """Works with larger tick sizes."""
        assert round_to_tick(100.3, 0.5) == Decimal('100.5')
        assert round_to_tick(100.2, 0.5) == Decimal('100.0')
        assert round_to_tick(100.25, 0.5) == Decimal('100.5')  # half rounds up


class TestNormalizePrice:
    """Test normalize_price function."""

    def test_basic_normalize(self):
        """Normalize to specified digits."""
        assert normalize_price(100.12345, 2) == Decimal('100.12')
        assert normalize_price(100.12345, 4) == Decimal('100.1235')
        assert normalize_price(100.12345, 5) == Decimal('100.12345')

    def test_idempotence(self):
        """normalize(normalize(x)) == normalize(x)."""
        for price in [100.12345, 100.0, 100.99999, 0.00001, 1000000.123456]:
            for digits in [0, 1, 2, 3, 4, 5, 6, 8]:
                once = normalize_price(price, digits)
                twice = normalize_price(once, digits)
                assert once == twice, f"Idempotence failed: {price}, digits={digits}"

    def test_zero_digits(self):
        """Zero digits = integer normalization."""
        assert normalize_price(100.7, 0) == Decimal('101')
        assert normalize_price(100.3, 0) == Decimal('100')

    def test_decimal_input(self):
        """Works with Decimal input."""
        assert normalize_price(Decimal('100.12345'), 3) == Decimal('100.123')
        assert normalize_price(Decimal('100.12345'), 4) == Decimal('100.1235')

    def test_negative_price(self):
        """Works with negative prices."""
        assert normalize_price(-100.12345, 2) == Decimal('-100.12')
        assert normalize_price(-100.12645, 2) == Decimal('-100.13')


class TestToleranceCalculation:
    """Test tolerance computation at various digit levels."""

    def test_tolerance_values(self):
        """Verify tolerance = 0.5 * 10^(-digits)."""
        # 0 digits: 0.5
        assert price_equal(100.0, 100.4, 0)  # diff = 0.4 <= 0.5
        assert not price_equal(100.0, 100.6, 0)  # diff = 0.6 > 0.5

        # 2 digits: 0.005
        assert price_equal(100.00, 100.004, 2)
        assert not price_equal(100.00, 100.006, 2)

        # 5 digits: 0.000005
        assert price_equal(100.00000, 100.000004, 5)
        assert not price_equal(100.00000, 100.000006, 5)


class TestConsistency:
    """Test consistency between comparison functions."""

    def test_equal_not_less_not_greater(self):
        """If equal, neither less nor greater."""
        a, b = 100.00001, 100.00002
        if price_equal(a, b, 4):
            assert not price_less(a, b, 4)
            assert not price_greater(a, b, 4)

    def test_less_not_equal_not_greater(self):
        """If less, not equal and not greater."""
        a, b = 100.0, 100.0001
        if price_less(a, b, 4):
            assert not price_equal(a, b, 4)
            assert not price_greater(a, b, 4)

    def test_greater_not_equal_not_less(self):
        """If greater, not equal and not less."""
        a, b = 100.0001, 100.0
        if price_greater(a, b, 4):
            assert not price_equal(a, b, 4)
            assert not price_less(a, b, 4)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])