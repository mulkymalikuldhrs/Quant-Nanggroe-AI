"""Tests for Wave E1: env-driven risk constants with min/max clamps and warnings.

This file tests the constitutional ceiling behavior:
- TIER-1 limits (MAX_PER_TRADE, MAX_DAILY_LOSS, MAX_WEEKLY_LOSS, MAX_DRAWDOWN)
  have ceilings from Settings `le` bounds. Env vars may only TIGHTEN them.
- TIER-2 limits (MAX_POSITION_SIZE_PCT, MAX_LEVERAGE, MAX_DAILY_TRADES)
  use their own [min, max] ranges.
"""

import logging
import os
from unittest.mock import patch

import pytest


class TestConstantsDefaults:
    """Test default values when no env vars are set."""

    def test_defaults_loaded(self):
        # Ensure clean env
        with patch.dict(os.environ, {}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            # TIER-1 defaults from Settings (in %, converted to fraction)
            # risk_max_per_trade default=0.5% -> 0.005
            # risk_max_daily_loss default=2.0% -> 0.02
            # risk_max_weekly_loss default=3.0% -> 0.03
            # risk_max_drawdown default=10.0% -> 0.1
            assert constants.MAX_PER_TRADE == 0.005
            assert constants.MAX_DAILY_LOSS == 0.02
            assert constants.MAX_WEEKLY_LOSS == 0.03
            assert constants.MAX_DRAWDOWN == 0.10

            # TIER-2 defaults from _get_env_float/_get_env_int
            assert constants.MAX_POSITION_SIZE_PCT == 0.10
            assert constants.MAX_LEVERAGE == 3.0
            assert constants.MAX_DAILY_TRADES == 5

    def test_defaults_in_valid_ranges(self):
        with patch.dict(os.environ, {}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            # TIER-1: min bounds
            assert constants.MAX_PER_TRADE >= 0.001
            assert constants.MAX_DAILY_LOSS >= 0.005
            assert constants.MAX_WEEKLY_LOSS >= 0.01
            assert constants.MAX_DRAWDOWN >= 0.05

            # TIER-1: max bounds are the constitutional ceilings
            # Ceilings from Settings.le (in %): 2.0, 5.0, 10.0, 20.0
            assert constants.MAX_PER_TRADE <= 0.02   # ceiling is 2%
            assert constants.MAX_DAILY_LOSS <= 0.05  # ceiling is 5%
            assert constants.MAX_WEEKLY_LOSS <= 0.10  # ceiling is 10%
            assert constants.MAX_DRAWDOWN <= 0.20    # ceiling is 20%

            # TIER-2: their own [min, max]
            assert 0.01 <= constants.MAX_POSITION_SIZE_PCT <= 1.0
            assert 1 <= constants.MAX_LEVERAGE <= 20
            assert 1 <= constants.MAX_DAILY_TRADES <= 1000


class TestTier1ConstitutionalCeiling:
    """Test TIER-1: env var may only TIGHTEN, never widen past Settings ceiling."""

    def test_env_at_ceiling_allowed(self):
        """QNA_RISK_MAX_PER_TRADE=0.02 (2%) equals ceiling -> allowed."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_PER_TRADE": "0.02"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_PER_TRADE == 0.02

    def test_env_above_ceiling_clamped_to_ceiling(self, caplog):
        """QNA_RISK_MAX_PER_TRADE=0.05 (5%) exceeds ceiling (2%) -> clamped to ceiling."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_PER_TRADE": "0.05"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_PER_TRADE == 0.02  # ceiling
            assert any("constitutional ceiling" in record.message for record in caplog.records)

    def test_env_tightens_to_lower_value(self):
        """QNA_RISK_MAX_PER_TRADE=0.002 (0.2%) is below ceiling -> allowed."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_PER_TRADE": "0.002"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_PER_TRADE == 0.002

    def test_env_above_ceiling_daily_loss(self, caplog):
        """QNA_RISK_MAX_DAILY_LOSS=0.08 (8%) exceeds ceiling (5%) -> clamped."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_LOSS": "0.08"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DAILY_LOSS == 0.05  # ceiling
            assert any("constitutional ceiling" in record.message for record in caplog.records)

    def test_env_above_ceiling_weekly_loss(self, caplog):
        """QNA_RISK_MAX_WEEKLY_LOSS=0.15 (15%) exceeds ceiling (10%) -> clamped."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_WEEKLY_LOSS": "0.15"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_WEEKLY_LOSS == 0.10  # ceiling
            assert any("constitutional ceiling" in record.message for record in caplog.records)

    def test_env_above_ceiling_drawdown(self, caplog):
        """QNA_RISK_MAX_DRAWDOWN=0.25 (25%) exceeds ceiling (20%) -> clamped."""
        with patch.dict(os.environ, {"QNA_RISK_MAX_DRAWDOWN": "0.25"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DRAWDOWN == 0.20  # ceiling
            assert any("constitutional ceiling" in record.message for record in caplog.records)


class TestTier2EnvVarOverrides:
    """Test TIER-2: env var overrides work within their own [min, max]."""

    def test_max_position_size_pct_env_override(self):
        with patch.dict(os.environ, {"QNA_RISK_MAX_POSITION_SIZE_PCT": "0.5"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)
            assert constants.MAX_POSITION_SIZE_PCT == 0.5

    def test_max_leverage_env_override(self):
        with patch.dict(os.environ, {"QNA_RISK_MAX_LEVERAGE": "10"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)
            assert constants.MAX_LEVERAGE == 10

    def test_max_daily_trades_env_override(self):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_TRADES": "200"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)
            assert constants.MAX_DAILY_TRADES == 200


class TestMinMaxClamping:
    """Test that out-of-range values are clamped with warnings."""

    # TIER-1: min clamping
    def test_max_per_trade_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_PER_TRADE": "0.0001"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_PER_TRADE == 0.001
            assert any("below minimum" in record.message or "clamped to 0.001" in record.message for record in caplog.records)

    def test_max_daily_loss_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_LOSS": "0.0001"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DAILY_LOSS == 0.005
            assert any("below minimum" in record.message or "clamped to 0.005" in record.message for record in caplog.records)

    def test_max_weekly_loss_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_WEEKLY_LOSS": "0.001"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_WEEKLY_LOSS == 0.01
            assert any("below minimum" in record.message or "clamped to 0.01" in record.message for record in caplog.records)

    def test_max_drawdown_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DRAWDOWN": "0.01"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DRAWDOWN == 0.05
            assert any("below minimum" in record.message or "clamped to 0.05" in record.message for record in caplog.records)

    # TIER-2: min clamping
    def test_max_position_size_pct_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_POSITION_SIZE_PCT": "0.001"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_POSITION_SIZE_PCT == 0.01
            assert any("clamped to 0.01" in record.message for record in caplog.records)

    def test_max_leverage_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_LEVERAGE": "0"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_LEVERAGE == 1
            assert any("clamped to 1" in record.message for record in caplog.records)

    def test_max_daily_trades_clamped_to_min(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_TRADES": "0"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DAILY_TRADES == 1
            assert any("clamped to 1" in record.message for record in caplog.records)

    # TIER-2: max clamping
    def test_max_position_size_pct_clamped_to_max(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_POSITION_SIZE_PCT": "2.0"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_POSITION_SIZE_PCT == 1.0
            assert any("clamped to 1.0" in record.message for record in caplog.records)

    def test_max_leverage_clamped_to_max(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_LEVERAGE": "50"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_LEVERAGE == 20
            assert any("clamped to 20" in record.message for record in caplog.records)

    def test_max_daily_trades_clamped_to_max(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_TRADES": "5000"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DAILY_TRADES == 1000
            assert any("clamped to 1000" in record.message for record in caplog.records)


class TestInvalidEnvValues:
    """Test handling of invalid environment values."""

    def test_invalid_float_uses_default(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_PER_TRADE": "not_a_number"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            # Should fall back to default (0.005 from Settings)
            assert constants.MAX_PER_TRADE == 0.005
            assert any("not a valid float" in record.message for record in caplog.records)

    def test_invalid_int_uses_default(self, caplog):
        with patch.dict(os.environ, {"QNA_RISK_MAX_DAILY_TRADES": "not_an_int"}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.MAX_DAILY_TRADES == 5  # TIER-2 default
            assert any("not a valid int" in record.message for record in caplog.records)


class TestBackwardCompatibilityAliases:
    """Test that backward compatibility aliases work."""

    def test_aliases_exist(self):
        with patch.dict(os.environ, {}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            assert constants.RISK_PER_TRADE == constants.MAX_PER_TRADE
            assert constants.MAX_DAILY_LOSS_PCT == constants.MAX_DAILY_LOSS
            assert constants.MAX_WEEKLY_LOSS_PCT == constants.MAX_WEEKLY_LOSS
            assert constants.MAX_DRAWDOWN_PCT == constants.MAX_DRAWDOWN
            assert constants.MAX_POSITION_SIZE == constants.MAX_POSITION_SIZE_PCT
            assert constants.MAX_LEVERAGE_ALLOWED == constants.MAX_LEVERAGE
            assert constants.DAILY_TRADE_LIMIT == constants.MAX_DAILY_TRADES
            assert constants.MAX_RISK_PER_TRADE == constants.MAX_PER_TRADE


class TestValidateConstants:
    """Test the validate_constants function."""

    def test_validate_returns_empty_when_valid(self):
        with patch.dict(os.environ, {}, clear=True):
            import importlib

            from quant_nanggroe.engine.risk import constants
            importlib.reload(constants)

            warnings = constants.validate_constants()
            assert warnings == []


class TestRiskConfigReload:
    """Test runtime reload from risk_config.json."""

    def test_reload_risk_constants_function_exists(self):
        from quant_nanggroe.engine.risk import constants
        assert hasattr(constants, 'reload_risk_constants')
        assert callable(constants.reload_risk_constants)
