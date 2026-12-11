"""Tests for E8-E9 normalization module."""

import pytest

from quant_nanggroe.exchange.normalization import (
    clamp_stop_level,
    normalize_lot,
    pips_to_price,
    price_to_pips,
)


class TestNormalizeLot:
    """Tests for E8: Lot/volume normalization."""

    def test_basic_normalization(self):
        """Test basic clamp and round to step."""
        # volume=0.15, min=0.01, max=1.0, step=0.01 -> 0.15
        result = normalize_lot(0.15, 0.01, 1.0, 0.01)
        assert result == 0.15

    def test_clamp_below_min(self):
        """Test clamping below minimum."""
        result = normalize_lot(0.005, 0.01, 1.0, 0.01)
        assert result == 0.01

    def test_clamp_above_max(self):
        """Test clamping above maximum."""
        result = normalize_lot(5.0, 0.01, 1.0, 0.01)
        assert result == 1.0

    def test_round_to_step(self):
        """Test rounding to step increment."""
        # 0.156 rounded to 0.01 step -> 0.16
        result = normalize_lot(0.156, 0.01, 1.0, 0.01)
        assert result == 0.16

    def test_round_down_to_step(self):
        """Test rounding down to step increment."""
        # 0.154 rounded to 0.01 step -> 0.15
        result = normalize_lot(0.154, 0.01, 1.0, 0.01)
        assert result == 0.15

    def test_normalize_lot_idempotence(self):
        """Invariant: normalize(normalize(x)) == normalize(x)."""
        test_values = [0.005, 0.01, 0.156, 0.154, 0.5, 0.999, 5.0, 10.0]
        for val in test_values:
            once = normalize_lot(val, 0.01, 1.0, 0.01)
            twice = normalize_lot(once, 0.01, 1.0, 0.01)
            assert once == twice, f"Idempotence failed for {val}: {once} != {twice}"

    def test_step_0_1(self):
        """Test with step=0.1 (1 decimal place)."""
        result = normalize_lot(0.15, 0.1, 10.0, 0.1)
        assert result == 0.2  # rounds to nearest 0.1

    def test_integer_lots(self):
        """Test with integer lot sizes (step=1.0)."""
        result = normalize_lot(5.7, 1.0, 100.0, 1.0)
        assert result == 6.0

    def test_exact_bounds(self):
        """Test exact min and max bounds."""
        assert normalize_lot(0.01, 0.01, 1.0, 0.01) == 0.01
        assert normalize_lot(1.0, 0.01, 1.0, 0.01) == 1.0


class TestPipsToPrice:
    """Tests for E9: Pips to price conversion."""

    def test_buy_sl_pips_to_price(self):
        """Buy SL: entry - pips * pip_value."""
        entry = 1.1000
        pips = 20
        pip_value = 0.0001
        result = pips_to_price(entry, pips, is_buy=True, pip_value=pip_value)
        assert result == 1.0980  # 1.1000 - 20 * 0.0001

    def test_buy_tp_pips_to_price(self):
        """Buy TP: entry + pips * pip_value (same formula, positive pips)."""
        entry = 1.1000
        pips = 30
        pip_value = 0.0001
        result = pips_to_price(entry, pips, is_buy=True, pip_value=pip_value, is_sl=False)
        assert result == 1.1030  # 1.1000 + 30 * 0.0001

    def test_sell_sl_pips_to_price(self):
        """Sell SL: entry + pips * pip_value."""
        entry = 1.1000
        pips = 20
        pip_value = 0.0001
        result = pips_to_price(entry, pips, is_buy=False, pip_value=pip_value, is_sl=True)
        assert result == 1.1020  # 1.1000 + 20 * 0.0001

    def test_sell_tp_pips_to_price(self):
        """Sell TP: entry - pips * pip_value."""
        entry = 1.1000
        pips = 30
        pip_value = 0.0001
        result = pips_to_price(entry, pips, is_buy=False, pip_value=pip_value, is_sl=False)
        assert result == 1.0970  # 1.1000 - 30 * 0.0001

    def test_zero_pips(self):
        """Zero pips returns entry price."""
        result = pips_to_price(1.1000, 0, True, 0.0001)
        assert result == 1.1000

    def test_jpy_pair_pip_value(self):
        """Test with JPY pairs (pip_value=0.01)."""
        entry = 150.00
        pips = 50
        pip_value = 0.01
        result = pips_to_price(entry, pips, True, pip_value)
        assert result == 149.50  # 150.00 - 50 * 0.01


class TestPriceToPips:
    """Tests for E9: Price to pips conversion."""

    def test_buy_sl_price_to_pips(self):
        """Buy SL below entry."""
        entry = 1.1000
        sl = 1.0980
        pip_value = 0.0001
        result = price_to_pips(entry, sl, True, pip_value)
        assert result == 20.0

    def test_buy_tp_price_to_pips(self):
        """Buy TP above entry."""
        entry = 1.1000
        tp = 1.1030
        pip_value = 0.0001
        result = price_to_pips(entry, tp, True, pip_value)
        assert result == 30.0

    def test_sell_sl_price_to_pips(self):
        """Sell SL above entry."""
        entry = 1.1000
        sl = 1.1020
        pip_value = 0.0001
        result = price_to_pips(entry, sl, False, pip_value)
        assert result == 20.0

    def test_sell_tp_price_to_pips(self):
        """Sell TP below entry."""
        entry = 1.1000
        tp = 1.0970
        pip_value = 0.0001
        result = price_to_pips(entry, tp, False, pip_value)
        assert result == 30.0

    def test_round_trip(self):
        """Round trip: pips -> price -> pips should preserve value."""
        entry = 1.1000
        pip_value = 0.0001
        for pips in [1, 5, 10, 20, 50, 100, 200]:
            price = pips_to_price(entry, pips, True, pip_value)
            back = price_to_pips(entry, price, True, pip_value)
            assert abs(back - pips) < 0.001, f"Round trip failed for {pips} pips"

    def test_price_at_entry(self):
        """Price at entry gives 0 pips."""
        result = price_to_pips(1.1000, 1.1000, True, 0.0001)
        assert result == 0.0

    def test_price_wrong_side_buy(self):
        """Buy position with price above entry (TP side) - still returns positive pips."""
        result = price_to_pips(1.1000, 1.1050, True, 0.0001)
        assert result == 50.0


class TestClampStopLevel:
    """Tests for E9: Stop level clamping."""

    def test_buy_sl_too_close_widened(self):
        """Buy SL too close to entry gets widened to stop level."""
        entry = 1.1000
        sl = 1.09995  # Only 0.5 pips away
        stop_level_pips = 10  # Min 10 pips
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, True, stop_level_pips, pip_value)
        # Should be widened to entry - 10 * 0.0001 = 1.0990
        assert result == 1.0990

    def test_buy_sl_respected_when_far_enough(self):
        """Buy SL far enough from entry is not changed."""
        entry = 1.1000
        sl = 1.0980  # 20 pips away
        stop_level_pips = 10
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, True, stop_level_pips, pip_value)
        assert result == 1.0980  # Unchanged

    def test_sell_sl_too_close_widened(self):
        """Sell SL too close to entry gets widened to stop level."""
        entry = 1.1000
        sl = 1.10005  # Only 0.5 pips away
        stop_level_pips = 10
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, False, stop_level_pips, pip_value)
        # Should be widened to entry + 10 * 0.0001 = 1.1010
        assert result == 1.1010

    def test_sell_sl_respected_when_far_enough(self):
        """Sell SL far enough from entry is not changed."""
        entry = 1.1000
        sl = 1.1020  # 20 pips away
        stop_level_pips = 10
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, False, stop_level_pips, pip_value)
        assert result == 1.1020  # Unchanged

    def test_exact_stop_level(self):
        """SL exactly at stop level is not changed."""
        entry = 1.1000
        sl = 1.0990  # Exactly 10 pips
        stop_level_pips = 10
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, True, stop_level_pips, pip_value)
        assert result == 1.0990

    def test_clamp_stop_level_idempotence(self):
        """Invariant: clamp(clamp(x)) == clamp(x)."""
        entry = 1.1000
        stop_level_pips = 10
        pip_value = 0.0001

        test_sl_values = [
            1.09995,  # Too close (buy)
            1.0990,   # Exactly at stop level (buy)
            1.0980,   # Far enough (buy)
            1.10005,  # Too close (sell)
            1.1010,   # Exactly at stop level (sell)
            1.1020,   # Far enough (sell)
        ]

        for sl in test_sl_values:
            for is_buy in [True, False]:
                once = clamp_stop_level(sl, entry, is_buy, stop_level_pips, pip_value)
                twice = clamp_stop_level(once, entry, is_buy, stop_level_pips, pip_value)
                assert once == twice, f"Idempotence failed for SL={sl}, buy={is_buy}: {once} != {twice}"

    def test_never_narrows_buy(self):
        """Invariant: too-close stop is widened, never narrowed for buy."""
        entry = 1.1000
        stop_level_pips = 10
        pip_value = 0.0001

        # SL that violates stop level (too close)
        sl_too_close = 1.09995
        result = clamp_stop_level(sl_too_close, entry, True, stop_level_pips, pip_value)

        # Result should be further from entry (lower price for buy SL)
        assert result < sl_too_close, "Buy SL should be widened (lowered), not narrowed"

    def test_never_narrows_sell(self):
        """Invariant: too-close stop is widened, never narrowed for sell."""
        entry = 1.1000
        stop_level_pips = 10
        pip_value = 0.0001

        # SL that violates stop level (too close)
        sl_too_close = 1.10005
        result = clamp_stop_level(sl_too_close, entry, False, stop_level_pips, pip_value)

        # Result should be further from entry (higher price for sell SL)
        assert result > sl_too_close, "Sell SL should be widened (raised), not narrowed"

    def test_jpy_pair_stop_level(self):
        """Test with JPY pair pip value."""
        entry = 150.00
        sl = 149.99  # Only 1 pip away
        stop_level_pips = 50  # Min 50 pips
        pip_value = 0.01

        result = clamp_stop_level(sl, entry, True, stop_level_pips, pip_value)
        # Should be widened to 150.00 - 50 * 0.01 = 149.50
        assert result == 149.50

    def test_zero_stop_level(self):
        """Zero stop level means no clamping."""
        entry = 1.1000
        sl = 1.09999  # Very close
        stop_level_pips = 0
        pip_value = 0.0001

        result = clamp_stop_level(sl, entry, True, stop_level_pips, pip_value)
        assert result == sl  # Unchanged


class TestIntegration:
    """Integration tests combining multiple functions."""

    def test_full_sl_workflow_buy(self):
        """Full workflow: pips -> price -> clamp for buy SL."""
        entry = 1.1000
        desired_pips = 5  # Too close
        stop_level_pips = 10
        pip_value = 0.0001

        # Convert pips to price
        sl_price = pips_to_price(entry, desired_pips, True, pip_value)
        assert sl_price == 1.0995

        # Clamp to stop level
        clamped = clamp_stop_level(sl_price, entry, True, stop_level_pips, pip_value)
        assert clamped == 1.0990

        # Verify clamped price corresponds to stop_level_pips
        actual_pips = price_to_pips(entry, clamped, True, pip_value)
        assert actual_pips == stop_level_pips

    def test_full_sl_workflow_sell(self):
        """Full workflow: pips -> price -> clamp for sell SL."""
        entry = 1.1000
        desired_pips = 5  # Too close
        stop_level_pips = 10
        pip_value = 0.0001

        sl_price = pips_to_price(entry, desired_pips, False, pip_value)
        assert sl_price == 1.1005

        clamped = clamp_stop_level(sl_price, entry, False, stop_level_pips, pip_value)
        assert clamped == 1.1010

        actual_pips = price_to_pips(entry, clamped, False, pip_value)
        assert actual_pips == stop_level_pips

    def test_lot_normalization_then_clamp(self):
        """Lot normalization doesn't affect price calculations."""
        volume = normalize_lot(0.156, 0.01, 1.0, 0.01)
        assert volume == 0.16

        # Price calculations independent
        sl = pips_to_price(1.1000, 20, True, 0.0001)
        assert sl == 1.0980


if __name__ == "__main__":
    pytest.main([__file__, "-v"])