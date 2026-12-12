"""The unmeasured-value warning path must report, not crash.

`quant_nanggroe/hedge_fund/portfolio/main.py:76` and `:95` both call
`logger.warning(...)`, but the module never defined `logger` and does NOT use
`from __future__ import annotations`, so the name was resolved at call time and
raised `NameError`.

That is a fail-closed-looking failure with the wrong shape: both calls sit on the
*unmeasured* path. A caller who sets an env var to a non-number, or declares
`GEOPOLITICAL_SUPPLY_SHOCK` without a delta, got a crash instead of the warning
that says the value was not measured. `ruff` F821 catches the undefined name
statically, but the behaviour that matters is the runtime one, so this test
drives the real functions.

Deleting this test is only correct if these helpers are removed entirely --
re-add it deliberately in that case.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.hedge_fund.portfolio.main import (
    _env_optional_float,
    _geo_risk_delta_for_bias,
)


def test_a_non_numeric_env_var_warns_instead_of_raising(monkeypatch, caplog):
    """main.py:76 -- the unmeasured path emits a warning and returns None."""
    monkeypatch.setenv("QNA_TEST_UNMEASURED", "not-a-number")

    with caplog.at_level("WARNING"):
        value = _env_optional_float("QNA_TEST_UNMEASURED")

    assert value is None, "a non-number must be unmeasured (None), not coerced"
    assert any(
        "not a number" in r.message for r in caplog.records
    ), "the caller must be told the value was not measured"


def test_a_declared_supply_shock_without_a_delta_warns(monkeypatch, caplog):
    """main.py:95 -- the same shape, on the causal-bias path.

    `evaluate_causal_bias()` does arithmetic on this value (master_engine.py:92
    `geopolitical_risk_delta / 100.0`), so it cannot be None. The module's own
    contract is to contribute zero magnitude while saying so -- which requires
    the warning call to actually run.
    """
    monkeypatch.setenv("QNA_MACRO_EVENT", "GEOPOLITICAL_SUPPLY_SHOCK")
    monkeypatch.delenv("QNA_GEOPOLITICAL_RISK_DELTA", raising=False)

    with caplog.at_level("WARNING"):
        delta = _geo_risk_delta_for_bias()

    assert delta == 0.0, "unmeasured shock contributes zero magnitude, by design"
    assert any(
        "QNA_GEOPOLITICAL_RISK_DELTA" in r.message for r in caplog.records
    ), "contributing zero magnitude must be announced, not silent"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1.5", 1.5), ("0", 0.0), ("  2.25  ", 2.25)],
)
def test_a_measured_value_is_unaffected_by_the_fix(monkeypatch, raw, expected):
    """The fix must not change what a genuinely measured value returns."""
    monkeypatch.setenv("QNA_TEST_MEASURED", raw)
    assert _env_optional_float("QNA_TEST_MEASURED") == expected
