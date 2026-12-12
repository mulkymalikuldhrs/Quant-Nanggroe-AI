"""RISK-CEIL-001: Tier-1 limits may be tightened, never widened."""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.risk import constants


def test_env_above_ceiling_is_clamped(monkeypatch) -> None:
    ceiling = constants._CONSTITUTIONAL_CEILINGS["maxRiskPerTrade"]
    monkeypatch.setenv("QNA_TEST_RISK_CEILING", str(ceiling * 10))

    value = constants._get_env_float_tier1(
        "QNA_TEST_RISK_CEILING", "risk_max_per_trade", 0.0
    )

    assert value == ceiling


def test_env_below_ceiling_is_honoured(monkeypatch) -> None:
    ceiling = constants._CONSTITUTIONAL_CEILINGS["maxRiskPerTrade"]
    tightened = ceiling / 2
    monkeypatch.setenv("QNA_TEST_RISK_CEILING", str(tightened))

    value = constants._get_env_float_tier1(
        "QNA_TEST_RISK_CEILING", "risk_max_per_trade", 0.0
    )

    assert value == tightened


def test_file_limit_above_ceiling_raises() -> None:
    ceiling = constants._CONSTITUTIONAL_CEILINGS["maxRiskPerTrade"]

    with pytest.raises(ValueError, match="exceeds its fixed policy ceiling"):
        constants._parse_limit(ceiling + 0.01, "maxRiskPerTrade")


def test_ui_override_above_ceiling_raises() -> None:
    from quant_nanggroe.api.routes.risk_config import _coerce_override_value

    ceiling = constants._CONSTITUTIONAL_CEILINGS["maxRiskPerTrade"]

    # The UI schema upper bound currently equals the constitutional ceiling,
    # so the earlier schema check rejects first. Either refusal is a refusal;
    # the value never reaches the gate widened.
    with pytest.raises(ValueError, match="must be 0.001..0.02"):
        _coerce_override_value("maxRiskPerTrade", ceiling + 0.01)


def test_ui_override_at_ceiling_is_accepted() -> None:
    from quant_nanggroe.api.routes.risk_config import _coerce_override_value

    ceiling = constants._CONSTITUTIONAL_CEILINGS["maxRiskPerTrade"]

    assert _coerce_override_value("maxRiskPerTrade", ceiling) == ceiling
