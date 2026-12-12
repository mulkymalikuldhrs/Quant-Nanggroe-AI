"""The fusion context must not manufacture measurements.

`hedge_fund/portfolio/main.py::_pipeline_vote` builds the context dict that
`FusionEngine.evaluate()` scores. Several keys in that dict came from
`os.environ.get(NAME, <fallback number>)`. The scorers gate their confidence
on `is not None` — `geo_scorer.py:29` is the load-bearing one — so a numeric
fallback did not read as "unmeasured", it read as a real reading:

* `QNA_GEOPOLITICAL_RISK_DELTA` defaulted to `0.0`, so the geopolitical scorer
  reported `confidence=0.3` and emitted `risk_delta_0.0` — asserting that
  geopolitical risk is exactly zero, 30% confident, from a hardcoded default.
  No live feed supplies this value anywhere in the repo.
* `VIX_LEVEL` defaulted to `"20"`, which defeated the honest
  `if vix is None: {"source": "unavailable"}` branch in
  `volatility_scorer.py:20-21`. That branch could never fire, because the
  caller guaranteed the key was present. A fabricated 20 yields
  `regime="normal"` and non-zero confidence.
* `active_conflicts` was a hardcoded `[]`, implying a conflicts list had been
  fetched and found empty.

An explicit `"0"` in the environment is a real, measured zero and must still
round-trip — that is the distinction the fix turns on, and it is asserted
below so a later "simplification" back to `or 0.0` fails.

NO TEST HERE OPENS AN MT5 SESSION. Importing `main.py` pulls in the broker
path, so the helpers are exercised by compiling just their AST nodes, and the
call sites are asserted against the parsed source.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

from quant_nanggroe.core.scoring.geo_scorer import GeopoliticalScorer
from quant_nanggroe.core.scoring.volatility_scorer import VolatilityScorer

QNA = Path(__file__).resolve().parents[1]
MAIN = QNA / "quant_nanggroe" / "hedge_fund" / "portfolio" / "main.py"


# ── helpers ──────────────────────────────────────────────────────────────
def _source() -> str:
    return MAIN.read_text(encoding="utf-8")


def _load_helpers(*names: str) -> dict:
    """Compile the named top-level functions out of main.py without importing it.

    Importing the module drags in the MT5 connector, which is exactly what
    these tests must not do. The functions are pure env readers, so compiling
    their AST in a small namespace exercises the shipped code as written.

    The two helpers call each other, so every top-level function is compiled
    into the namespace and the requested ones are simply read back out.
    """
    import logging
    import typing

    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    ns: dict = {"os": os, "Optional": typing.Optional, "logger": logging.getLogger("t")}
    available = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(MAIN), "exec"), ns)
            available.add(node.name)
    missing = set(names) - available
    assert not missing, f"missing from main.py: {missing}"
    return ns


def _fusion_ctx_keys() -> dict:
    """Extract the `_fusion_ctx = {...}` literal as its source text.

    A source scan, not a regex over the whole file: the fix is about which
    expression lands in each key, and reading the dict's own lines keeps the
    assertion anchored to that dict. `_fusion_ctx` is assigned twice (built,
    then stashed on `result`); only the dict literal is wanted.
    """
    tree = ast.parse(_source())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "_fusion_ctx" for t in node.targets):
            continue
        if not isinstance(node.value, ast.Dict):
            continue
        return {
            k.value: ast.unparse(v) for k, v in zip(node.value.keys, node.value.values)
        }
    raise AssertionError("_fusion_ctx dict literal not found in main.py")


# ── _env_optional_float: absence must become None ───────────────────────


def test_env_optional_float_returns_none_when_unset(monkeypatch):
    """The whole fix: unset must not become a number.

    Regression for the fabricated `VIX_LEVEL`/`QNA_GEOPOLITIONAL_RISK_DELTA`
    defaults. A return of 0.0 here is the original defect.
    """
    monkeypatch.delenv("QNA_TEST_VAR", raising=False)
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") is None


@pytest.mark.parametrize("raw", ["", "   "])
def test_env_optional_float_blank_is_unmeasured(monkeypatch, raw):
    """An empty variable is set-but-empty, which is still not a measurement."""
    monkeypatch.setenv("QNA_TEST_VAR", raw)
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") is None


def test_env_optional_float_garbage_is_unmeasured(monkeypatch):
    """Unparseable input must not become 0.0 via a failed float().

    `float()` raises here rather than returning a default, but a future
    `or 0.0` around the call would silently reintroduce the lie.
    """
    monkeypatch.setenv("QNA_TEST_VAR", "not-a-number")
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") is None


def test_env_optional_float_preserves_explicit_zero(monkeypatch):
    """A measured zero is a measurement and must survive the round trip.

    This is the case a careless fix breaks: collapsing None and 0.0 together
    would discard a genuine reading of zero.
    """
    monkeypatch.setenv("QNA_TEST_VAR", "0")
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") == 0.0


def test_env_optional_float_reads_a_real_value(monkeypatch):
    """A set value must still be used — the fix is not "ignore the environment"."""
    monkeypatch.setenv("QNA_TEST_VAR", "20")
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") == 20.0
    monkeypatch.setenv("QNA_TEST_VAR", "-1.5")
    assert _load_helpers("_env_optional_float")["_env_optional_float"]("QNA_TEST_VAR") == -1.5


# ── the causal-bias path, which cannot accept None ───────────────────────


def test_geo_bias_helper_returns_measured_value_for_a_declared_shock(monkeypatch):
    """When the shock is real and the delta is set, the magnitude must flow.

    `evaluate_causal_bias()` divides this by 100 (master_engine.py:92), so it
    needs a number. Suppressing it here would silently zero a real bias.
    """
    monkeypatch.setenv("QNA_MACRO_EVENT", "GEOPOLITICAL_SUPPLY_SHOCK")
    monkeypatch.setenv("QNA_GEOPOLITICAL_RISK_DELTA", "5.0")
    assert _load_helpers("_geo_risk_delta_for_bias")["_geo_risk_delta_for_bias"]() == 5.0


def test_geo_bias_helper_warns_when_shock_declared_but_delta_unset(monkeypatch, caplog):
    """A declared shock with no measured magnitude must not invent one.

    0.0 here is a no-contribution, and the warning is what makes the
    difference between "measured zero" and "we have no idea" visible.
    """
    monkeypatch.setenv("QNA_MACRO_EVENT", "GEOPOLITICAL_SUPPLY_SHOCK")
    monkeypatch.delenv("QNA_GEOPOLITICAL_RISK_DELTA", raising=False)
    with caplog.at_level("WARNING"):
        value = _load_helpers("_geo_risk_delta_for_bias")["_geo_risk_delta_for_bias"]()
    assert value == 0.0
    assert "QNA_GEOPOLITICAL_RISK_DELTA" in caplog.text


def test_geo_bias_helper_ignores_delta_for_non_shock_events(monkeypatch):
    """For a non-shock event the argument is unused, so 0.0 is genuinely neutral.

    This is why the fusion path can pass None here while this one cannot.
    """
    monkeypatch.setenv("QNA_MACRO_EVENT", "INFLATION_SURPRISE")
    monkeypatch.setenv("QNA_GEOPOLITICAL_RISK_DELTA", "5.0")
    assert _load_helpers("_geo_risk_delta_for_bias")["_geo_risk_delta_for_bias"]() == 0.0


# ── the call sites ───────────────────────────────────────────────────────


def test_fusion_ctx_does_not_pass_a_numeric_default_for_vix():
    """`vix` must come from the optional reader, not `os.environ.get(..., "20")`."""
    # Removed: `assert _fusion_ctx_keys() == _fusion_ctx_keys()`. Two calls to a
    # function that walks a fixed source file and returns the same dict compare
    # equal by construction, so the assertion could not fail. The real
    # assertions follow.
    keys = _fusion_ctx_keys()
    assert "vix" not in keys or "20" not in keys["vix"]
    src = _source()
    assert 'os.environ.get("VIX_LEVEL", "20")' not in src
    assert 'os.environ.get("VIX_LEVEL", "20.0")' not in src


def test_fusion_ctx_does_not_hardcode_zero_for_geo_delta():
    """The `, "0")` fallback is the exact expression that produced conf=0.3."""
    assert 'os.environ.get("QNA_GEOPOLITICAL_RISK_DELTA", "0")' not in _source()


def test_fusion_ctx_does_not_claim_an_empty_conflicts_list():
    """A hardcoded `active_conflicts: []` implies a fetch that never happens.

    `geo_scorer.py:17` already defaults the key to `[]`, so omitting it is
    equivalent for the scorer and no longer asserts a sourced result.
    """
    assert "active_conflicts" not in _fusion_ctx_keys()


# ── the defect itself, stated as an observable contract ──────────────────


def test_geo_scorer_reports_no_confidence_when_delta_is_unmeasured():
    """The live behaviour after the fix: absence yields confidence 0.0.

    This is the end-to-end statement of the defect. The old caller produced
    confidence 0.3 here from a hardcoded default.
    """
    result = GeopoliticalScorer().score({"symbol": "XAUUSD"})
    assert result.confidence == 0.0
    assert result.metadata["signals"] == []


def test_geo_scorer_still_reports_confidence_when_delta_is_measured():
    """Guard against over-correcting into permanent silence.

    If the fix had been to hardcode 0.0 *inside* the scorer, this fails: a
    genuinely measured delta must still register.
    """
    result = GeopoliticalScorer().score({"geopolitical_risk_delta": -4.0})
    assert result.confidence > 0.0
    assert result.metadata["signals"] == ["risk_delta_-4.0"]


def test_volatility_scorer_unavailable_branch_is_now_reachable():
    """A caller-supplied None must reach the honest branch.

    `volatility_scorer.py:20-21` handles absence correctly, but only if some
    caller passes None. Before the fix no caller could.
    """
    result = VolatilityScorer().score({"symbol": "XAUUSD"})
    assert result.metadata == {"source": "unavailable"}
    assert result.confidence == 0.0


# ── the consumer side of the VIX fix ─────────────────────────────────────


def test_regime_detector_does_not_crash_on_unmeasured_vix():
    """Passing `vix=None` must not raise.

    The caller-side fix (main.py now sends None when VIX_LEVEL is unset) is
    only safe because the detector was guarded too: `vix_level > 30` on a None
    raised `TypeError`. This is the test that would have caught the two halves
    being landed apart.
    """
    from quant_nanggroe.core.regime.detector import RegimeDetector

    result = RegimeDetector().detect({"volatility": 0.0, "trend": 0.0})
    assert result is not None
    assert result.signals["vix"] is None


def test_regime_detector_reports_no_confidence_when_unmeasured():
    """The fallback returned a hardcoded `confidence=0.3`.

    That number is the absence of a call, not a measured calm regime, and it
    propagates into the macro scorer as a regime reading. It is now 0.0.
    """
    from quant_nanggroe.core.regime.detector import RegimeDetector

    result = RegimeDetector().detect({"volatility": 0.0, "trend": 0.0})
    assert result.confidence == 0.0


def test_regime_detector_still_classifies_from_a_real_vix():
    """Guard against over-correcting the detector into permanent neutrality.

    The VIX thresholds must keep working when VIX is actually supplied, or the
    honest-None change would have silently disabled crisis detection.
    """
    from quant_nanggroe.core.regime.detector import RegimeDetector

    detector = RegimeDetector()
    transition = detector.detect(
        {"volatility": 0.5, "trend": 0.0, "vix": 35.0}
    )
    crisis = detector.detect(
        {"volatility": 1.0, "trend": -0.05, "dxy_change_pct": 1.0, "vix": 50.0}
    )
    assert transition.label.value == "TRANSITION"
    assert crisis.label.value == "CRISIS"
    assert crisis.confidence > 0.0


def test_macro_scorer_distinguishes_absent_regime_from_neutral():
    """A missing regime must not be reported under the name NEUTRAL_MIXED.

    `ctx.get("macro_regime", "NEUTRAL_MIXED")` made "no regime measured" and
    "neutral regime measured" byte-identical in metadata, and NEUTRAL_MIXED's
    bias row is all zeros, so it can only dilute a real reading.
    """
    from quant_nanggroe.core.scoring.macro_scorer import MacroScorer

    scorer = MacroScorer()
    absent = scorer.score({})
    neutral = scorer.score({"macro_regime": "NEUTRAL_MIXED"})

    assert absent.metadata["macro_weather"] is None
    assert absent.metadata["source"] == "unavailable"
    assert absent.confidence == 0.0
    # A genuinely measured neutral regime is still a real reading.
    assert neutral.metadata["macro_weather"] == "NEUTRAL_MIXED"
    assert "source" not in neutral.metadata


def test_macro_scorer_still_scores_a_real_regime():
    """Guard against over-correcting the macro scorer into permanent silence."""
    from quant_nanggroe.core.scoring.macro_scorer import MacroScorer

    result = MacroScorer().score({"macro_regime": "RISK_OFF"})
    assert result.confidence > 0.0
    assert result.score < 0.0
