"""Regression tests for the 16 phantom first-party imports.

Every test here fails if its defect is reintroduced. They assert observable
behaviour of real consumers, not the presence of import lines.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]

PHANTOM_NAMES = [
    "quant_nanggroe.engine.event_engine",
    "quant_nanggroe.engine.pattern_recorder.dtw",
    "quant_nanggroe.engine.pattern_recorder.embedding",
    "quant_nanggroe.engine.pattern_recorder.matrix_profile",
    "quant_nanggroe.engine.risk.strategy_auto_disable",
    "quant_nanggroe.engine.strategy.multi_timeframe",
    "quant_nanggroe.engine.strategy.strategy_selector",
    "quant_nanggroe.engine.visualization.dashboard",
    "quant_nanggroe.warp_provider",
    "quant_nanggroe.engine.data.economic_calendar",
]


def _candles(n=120, seed=7, drift=0.2):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(drift, 1.0, n))
    return pd.DataFrame(
        {
            "open": close,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": np.full(n, 100.0),
        }
    )


# ── No phantom first-party module may exist on disk ────────────────


@pytest.mark.parametrize("name", PHANTOM_NAMES)
def test_phantom_module_really_absent(name):
    """These modules never existed. If one appears, it must be a real file."""
    assert not (REPO / Path(*name.split("."))).exists(), (
        f"{name} now exists - the gate entry for it is resolved by definition"
    )


def test_no_source_file_references_a_phantom_name():
    """No live source file may import any of the phantom names again."""
    offenders = []
    for p in list((REPO / "quant_nanggroe").rglob("*.py")) + list(
        (REPO / "scripts").rglob("*.py")
    ):
        if "__pycache__" in p.parts:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for name in PHANTOM_NAMES:
            if name in text:
                offenders.append(f"{p.relative_to(REPO)}: {name}")
    assert not offenders, "phantom references reintroduced: " + "; ".join(offenders)


# ── adaptive_integration: regime + selection + MTF + signal emission ──


def test_detect_regime_returns_measured_regime_not_unknown():
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=False)
    recs = _candles().to_dict("records")
    regime = p.detect_regime({"BTCUSDT": recs})
    assert regime != "unknown", "regime detection still returns the hardcoded default"
    assert regime in {
        "crisis",
        "bull_trend",
        "bear_trend",
        "ranging",
    }, f"unexpected regime label {regime!r}"


def test_detect_regime_unknown_when_no_data_measurable():
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=False)
    assert p.detect_regime({}) == "unknown"
    # 30 rows is below the detector's 50-bar minimum: unknown, not "ranging".
    short = _candles(n=30).to_dict("records")
    assert p.detect_regime({"BTCUSDT": short}) == "unknown"


def test_pipeline_emits_signals():
    """The pipeline used to drop every signal on an attribute mismatch."""
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=False)
    df = _candles()
    sigs = p.generate_signals({"BTCUSDT": df.to_dict("records")}, {"BTCUSDT": 100.0})
    assert sigs, "pipeline emitted no signals"
    assert {s.side for s in sigs} <= {"buy", "sell"}
    assert all(s.strategy and s.confidence > 0 for s in sigs)


def test_signal_side_handles_uppercase_enum():
    from quant_nanggroe.engine.live.adaptive_integration import _signal_side
    from quant_nanggroe.engine.strategies.base import SignalDirection

    assert _signal_side(type("S", (), {"direction": SignalDirection.BUY})()) == "buy"
    assert _signal_side(type("S", (), {"direction": SignalDirection.SELL})()) == "sell"
    assert _signal_side(type("S", (), {"direction": SignalDirection.HOLD})()) == "hold"
    assert _signal_side(object()) == "hold"


def test_mtf_gate_blocks_when_timeframes_disagree():
    """MTF must actually gate, not just claim to be enabled."""
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=True)
    assert p.get_summary()["mtf_enabled"] is True
    up = _candles().to_dict("records")
    price = {"BTCUSDT": 100.0}

    aligned = p.generate_signals(
        {"BTCUSDT": up}, price, htf_candles={"BTCUSDT": up}, mtf_candles={"BTCUSDT": up}
    )
    assert aligned, "aligned timeframes produced no signals"

    down = _candles(drift=-0.2).to_dict("records")
    disagreeing = p.generate_signals(
        {"BTCUSDT": up}, price, htf_candles={"BTCUSDT": down}, mtf_candles={"BTCUSDT": down}
    )
    assert not disagreeing, "MTF gate let a signal through on disagreeing timeframes"


def test_mtf_metadata_never_claims_alignment_it_did_not_check():
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=True)
    df = _candles()
    sigs = p.generate_signals({"BTCUSDT": df.to_dict("records")}, {"BTCUSDT": 100.0})
    assert sigs
    for s in sigs:
        # No htf/mtf frames were passed, so alignment was not evaluated.
        assert s.metadata["mtf_aligned"] is False
        assert "unavailable" in s.metadata["mtf_reason"]


def test_select_strategies_separates_trending_from_ranging():
    """Regression: selection used to be the first three loaded strategies
    regardless of regime, so trending and ranging markets picked identically."""
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    p = AdaptiveSignalPipeline(enable_mtf=False)
    trending = set(p.select_strategies("bear_trend", top_n=5))
    ranging = set(p.select_strategies("ranging", top_n=5))
    assert trending and ranging
    assert not (trending & ranging), (
        "trending and ranging regimes select the same strategies"
    )


def test_summary_reports_wiring_not_request():
    from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline

    s = AdaptiveSignalPipeline(enable_mtf=True).get_summary()
    assert s["mtf_enabled"] is True and s["mtf_requested"] is True
    assert s["regime_detection_available"] is True
    assert s["regime_selection_available"] is True
    off = AdaptiveSignalPipeline(enable_mtf=False).get_summary()
    assert off["mtf_enabled"] is False
    assert off["mtf_requested"] is False


# ── selector endpoint ───────────────────────────────────────────────


def test_selector_endpoint_returns_real_selection():
    from quant_nanggroe.api.routes import strategies as R

    assert R._HAS_SELECTOR is True
    body = asyncio.run(R.get_selected_strategies(regime="ranging", top_n=3))
    assert body["selected"], "selector endpoint returned an empty selection"
    assert all("name" in s and "score" in s for s in body["selected"])
    assert body["compatible_count"] > 0


def test_selector_endpoint_clamps_top_n_and_explains_empty_regimes():
    from quant_nanggroe.api.routes import strategies as R

    # top_n is clamped into range rather than producing a bogus empty answer.
    body = asyncio.run(R.get_selected_strategies(regime="ranging", top_n=0))
    assert body["selected"], "top_n=0 should clamp to 1, not return nothing"
    # An unknown regime falls back to default compatibility, but the response
    # must never claim the selector module itself is missing.
    odd = asyncio.run(R.get_selected_strategies(regime="nonsense", top_n=3))
    assert "selector module unavailable" not in json.dumps(odd)


def test_selector_route_serves_over_http():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.routes import strategies as R

    app = FastAPI()
    # Production mounts this router under /api/strategies; FastAPI now rejects
    # an unprefixed include when the router also declares a "" root path.
    app.include_router(R.router, prefix="/api/strategies")
    resp = TestClient(app).get("/api/strategies/selector/strategies?regime=bear_trend&top_n=2")
    assert resp.status_code == 200
    assert resp.json()["selected"]


# ── manus agent ────────────────────────────────────────────────────


def test_manus_module_imports():
    import quant_nanggroe.agents.manus as M

    assert hasattr(M, "ManusAgent")


def test_manus_progress_reporting_does_not_need_an_event_bus():
    """BaseAgent has no event_bus; reporting must not touch one."""
    import asyncio as _a

    from quant_nanggroe.agents.manus import ManusAgent

    class _Task:
        task_id = "t1"
        description = "d"

    class _Concrete(ManusAgent):
        async def run(self, task):
            return {"success": True}

    agent = _Concrete.__new__(_Concrete)
    agent._progress_reports = []
    _a.run(ManusAgent._report_progress(agent, _Task(), 1, 3, {"success": True}))
    assert len(agent._progress_reports) == 1
    assert agent._progress_reports[0]["step_success"] is True


# ── pattern recorder dead branch removed ───────────────────────────


def test_pipeline_execute_has_no_pattern_recorder_branch():
    from quant_nanggroe.hedge_fund.portfolio import main as m

    src = m._pipeline_execute.__code__.co_names
    assert "MatrixProfileDetector" not in src
    assert "matrix_profile" not in src


def test_pattern_recorder_still_advertises_itself_as_unimplemented():
    import quant_nanggroe.engine.pattern_recorder as pr

    assert pr.__all__ == []


# ── warp routing ───────────────────────────────────────────────────


def test_routing_status_uses_real_warp_provider_and_caches():
    """warp.status() costs ~4s; the routing payload must not pay it twice."""
    from quant_nanggroe.live_engine import LiveEngine

    eng = LiveEngine.__new__(LiveEngine)
    eng._warp_status_cache = None
    import time

    t0 = time.time()
    first = eng._get_routing_status()
    t1 = time.time()
    second = eng._get_routing_status()
    t2 = time.time()

    assert first["warp"]["source"] == "live"
    assert second["warp"]["source"] == "cache", "second call did not use the cache"
    assert t2 - t1 < 0.5, f"cached call took {t2 - t1:.2f}s"
    # Keys the real provider returns; the fake fallback had only three.
    assert "platform" in first["warp"]
    assert "proxy_url" in first["warp"]


# ── auto_rotate ────────────────────────────────────────────────────


def _load_auto_rotate():
    spec = importlib.util.spec_from_file_location(
        "auto_rotate_under_test", REPO / "scripts" / "auto_rotate.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_auto_rotate_imports():
    mod = _load_auto_rotate()
    assert mod.DEFAULT_THRESHOLD == 0.3
    assert mod.DEFAULT_SHARPE_WINDOW == 30


def test_auto_rotate_never_disables_an_unmeasured_strategy():
    """NaN means no measurement, not a bad score. It must not disable."""
    mod = _load_auto_rotate()
    # A perfectly flat series has zero return variance: no Sharpe is measurable.
    flat = pd.DataFrame(
        {
            "open": [100.0] * 60,
            "high": [100.0] * 60,
            "low": [100.0] * 60,
            "close": [100.0] * 60,
            "volume": [1.0] * 60,
        }
    )
    val = mod._compute_trailing_sharpe("bollinger_squeeze", {}, flat)
    assert math.isnan(val), f"expected NaN for an unmeasurable strategy, got {val}"


def test_auto_rotate_unconstructible_strategy_is_undecidable_not_zero():
    mod = _load_auto_rotate()
    val = mod._compute_trailing_sharpe("no_such_strategy_exists", {}, _candles().rename(
        columns={c: c.title() for c in ["open", "high", "low", "close", "volume"]}
    ))
    assert math.isnan(val), f"expected NaN for an unbuildable strategy, got {val}"

def test_auto_rotate_rotation_leaves_unmeasured_strategies_enabled(tmp_path):
    """A disabled strategy that cannot be measured must stay as-is.

    run_rotation used to compute 0.0 for anything it could not measure and
    disable it. Now it reports undecidable and changes nothing.
    """
    mod = _load_auto_rotate()
    mod.STATE_PATH = str(tmp_path / "auto_disable_state.json")
    victim = "bollinger_squeeze"
    (tmp_path / "auto_disable_state.json").write_text(
        json.dumps({"strategies": {victim: {"disabled": True, "disabled_reason": "seeded"}}})
    )
    mod.run_rotation()
    state = json.loads((tmp_path / "auto_disable_state.json").read_text())
    entry = state["strategies"][victim]
    assert entry["disabled"] is True, (
        f"{victim} has no measurable Sharpe and must not be re-enabled or "
        "re-disabled on fabricated evidence"
    )
    assert entry["disabled_reason"] == "seeded"


def test_auto_rotate_preserves_the_state_schema_consumers_read():
    mod = _load_auto_rotate()
    with tempfile.TemporaryDirectory() as d:
        mod.STATE_PATH = os.path.join(d, "auto_disable_state.json")
        mod.enable_all()
        import json

        state = json.load(open(mod.STATE_PATH))
        assert "strategies" in state
        for entry in state["strategies"].values():
            assert "disabled" in entry, "anomaly_reporter.compute_disabled_ratio needs it"


# ── dead scripts deleted ───────────────────────────────────────────


@pytest.mark.parametrize(
    "name", ["scripts/test_pattern_recorder.py", "scripts/test_visualization.py"]
)
def test_never_built_test_scripts_removed(name):
    assert not (REPO / name).exists()


def test_chart_factory_survives_the_visualization_script_deletion():
    from quant_nanggroe.engine.visualization import ChartFactory

    assert ChartFactory is not None