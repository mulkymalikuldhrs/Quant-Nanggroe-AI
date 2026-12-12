"""Parity and negative controls for the Rust drawdown kernel.

The Rust shared library is optional infrastructure; without it these tests skip
rather than silently validating a different implementation. Build with
``python scripts/build_rust_risk.py`` before running.
"""

from __future__ import annotations

import math
import os

import pytest

from quant_nanggroe.engine.risk import rust_drawdown
from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor
from quant_nanggroe.engine.risk.rust_drawdown import RustDrawdownMonitor, RustRiskUnavailable

try:
    rust_drawdown.load_library()
except RustRiskUnavailable as exc:  # pragma: no cover - environment dependent
    pytest.skip(str(exc), allow_module_level=True)


CASES = [
    ([1_000_000.0, 950_000.0, 900_000.0, 1_010_000.0, 1_010_000.0, 899_000.0, 1_000_000.0], 0.10),
    ([10_000.0, 11_000.0, 9_000.0, 12_000.0, 8_000.0], 0.10),
    ([100.0, 100.0, 89.0, 90.0, 110.0], 0.10),
    ([1_000_000.0, 500_000.0, 400_000.0], 0.50),  # clamps to constitutional 10%
]


def _as_tuple(info) -> tuple:
    return (
        info.current_drawdown,
        info.max_drawdown,
        info.drawdown_duration,
        info.recovery_factor,
        info.is_breached,
    )


def _snapshot_tuple(snap: dict) -> tuple:
    return (
        snap["peak_equity"],
        snap["current_equity"],
        snap["max_drawdown_observed"],
        snap["bars_since_peak"],
        snap["needs_rebaseline"],
        snap["invalid_equity"],
        snap["invalid_state"],
    )


def test_abi_version_matches_bridge_contract():
    lib = rust_drawdown.load_library()
    assert lib.qna_risk_abi_version() == rust_drawdown.REQUIRED_ABI_VERSION


def test_abi_mismatch_is_rejected_without_fallback(monkeypatch, tmp_path):
    fake_lib = tmp_path / "qna_risk_core.dll"
    fake_lib.write_bytes(b"not a real library")

    class AbiProbe:
        argtypes = None
        restype = None

        def __call__(self) -> int:
            return rust_drawdown.REQUIRED_ABI_VERSION + 1

    class WrongAbiLibrary:
        def __init__(self, _path: str) -> None:
            self.qna_risk_abi_version = AbiProbe()

    monkeypatch.setenv("QNA_RUST_RISK_LIB", str(fake_lib))
    monkeypatch.setattr(rust_drawdown.ctypes, "CDLL", WrongAbiLibrary)
    with pytest.raises(RustRiskUnavailable, match="ABI version"):
        rust_drawdown.load_library()


def test_c_abi_null_handles_fail_closed():
    lib = rust_drawdown.load_library()
    assert math.isinf(lib.qna_dd_current_drawdown(None))
    assert math.isinf(lib.qna_dd_max_drawdown_observed(None))
    assert lib.qna_dd_is_breached(None) == 1

    result = rust_drawdown._DrawdownResult()
    assert lib.qna_dd_update(None, 1.0, rust_drawdown.ctypes.byref(result)) == 0
    snapshot = rust_drawdown._DrawdownSnapshot()
    assert lib.qna_dd_snapshot(None, rust_drawdown.ctypes.byref(snapshot)) == 0
    assert lib.qna_dd_restore(None, rust_drawdown.ctypes.byref(snapshot)) == 0
    lib.qna_dd_free(None)


@pytest.mark.parametrize(("equities", "max_drawdown"), CASES)
def test_rust_matches_python_on_updates(equities, max_drawdown):
    py = DrawdownMonitor(max_drawdown=max_drawdown)
    rs = RustDrawdownMonitor(max_drawdown=max_drawdown)
    for equity in equities:
        py_info = py.update(equity)
        rs_info = rs.update(equity)
        assert _as_tuple(rs_info) == pytest.approx(_as_tuple(py_info), rel=0, abs=1e-15)
        assert rs.snapshot() == pytest.approx(py.snapshot(), rel=0, abs=1e-15)
        assert rs.get_status() == py.get_status()


def test_breach_boundary_is_inclusive_in_both_backends():
    for monitor in (DrawdownMonitor(initial_equity=1_000.0), RustDrawdownMonitor(initial_equity=1_000.0)):
        info = monitor.update(900.0)
        assert info.current_drawdown == pytest.approx(0.10)
        assert info.is_breached is True
        assert monitor.update(900.001).is_breached is False


def test_custom_limit_cannot_exceed_constitutional_limit():
    for monitor in (DrawdownMonitor(max_drawdown=0.50, initial_equity=1_000.0), RustDrawdownMonitor(max_drawdown=0.50, initial_equity=1_000.0)):
        assert monitor.get_status()["constitutional_limit"] == "0.1000"
        assert monitor.update(899.999).is_breached is True


def test_restore_round_trip_and_watermark_ratchet():
    source = DrawdownMonitor()
    for equity in (1_000_000.0, 930_000.0, 970_000.0):
        source.update(equity)
    snap = source.snapshot()

    rust = RustDrawdownMonitor()
    assert rust.restore(snap) is True
    assert rust.snapshot() == pytest.approx(snap, rel=0, abs=1e-15)
    assert rust.max_drawdown_observed == pytest.approx(0.07)

    # A smaller watermark must not reduce an already-observed drawdown.
    lower = dict(snap, max_drawdown_observed=0.01)
    assert rust.restore(lower) is True
    assert rust.max_drawdown_observed == pytest.approx(0.07)

    python = DrawdownMonitor()
    assert python.restore(rust.snapshot()) is True
    assert python.snapshot() == pytest.approx(rust.snapshot(), rel=0, abs=1e-15)


@pytest.mark.parametrize(
    "snap",
    [
        {},
        {"peak_equity": 0},
        {"peak_equity": -1},
        {"peak_equity": math.nan},
        {"peak_equity": math.inf},
    ],
)
def test_malformed_snapshots_latch_risk_blocked(snap):
    for monitor in (DrawdownMonitor(), RustDrawdownMonitor()):
        assert monitor.restore(snap) is False
        assert monitor.is_breached is True
        assert monitor.snapshot()["invalid_state"] is True


def test_absent_snapshot_is_a_noop_for_a_new_account():
    for monitor in (DrawdownMonitor(), RustDrawdownMonitor()):
        before = monitor.snapshot()
        assert monitor.restore(None) is False
        assert monitor.snapshot() == pytest.approx(before, rel=0, abs=1e-15)
        assert monitor.is_breached is False


def test_missing_fields_fall_back_to_peak_and_zero_bars():
    snap = {"peak_equity": 100.0, "max_drawdown_observed": math.nan, "bars_since_peak": -3}
    for monitor in (DrawdownMonitor(), RustDrawdownMonitor()):
        assert monitor.restore(snap) is True
        assert monitor.snapshot() == pytest.approx(
            {
                "peak_equity": 100.0,
                "current_equity": 100.0,
                "max_drawdown_observed": 0.1,
                "bars_since_peak": 0,
                "needs_rebaseline": False,
                "invalid_equity": True,
                "invalid_state": False,
            },
            rel=0,
            abs=1e-15,
        )


def test_zero_or_negative_equity_fails_closed_until_valid_rebaseline():
    for initial in (0.0, -1.0):
        for monitor in (DrawdownMonitor(initial_equity=initial), RustDrawdownMonitor(initial_equity=initial)):
            assert monitor.is_breached is True
            info = monitor.update(initial)
            assert info.is_breached is True
            recovered = monitor.update(1_000.0)
            assert recovered.is_breached is False
            assert recovered.current_drawdown == 0.0
            assert monitor.get_status()["recovery_factor"] == "1.0000"


def test_rebaseline_sentinel_boundary_matches():
    for initial, expected_bars in ((99_999.0, 1), (100_000.0, 1)):
        py = DrawdownMonitor(initial_equity=initial)
        rs = RustDrawdownMonitor(initial_equity=initial)
        py_info = py.update(50_000.0)
        rs_info = rs.update(50_000.0)
        assert _as_tuple(rs_info) == pytest.approx(_as_tuple(py_info), rel=0, abs=1e-15)
        assert py_info.drawdown_duration == expected_bars


def test_env_switch_returns_rust_monitor(monkeypatch):
    monkeypatch.setenv("QNA_RISK_BACKEND", "rust")
    assert isinstance(DrawdownMonitor(), RustDrawdownMonitor)


def test_env_switch_fails_closed_when_library_missing(monkeypatch):
    monkeypatch.setenv("QNA_RISK_BACKEND", "rust")
    monkeypatch.setenv("QNA_RUST_RISK_LIB", str(rust_drawdown._REPO_ROOT / "does-not-exist"))
    with pytest.raises(RustRiskUnavailable):
        DrawdownMonitor()
    monkeypatch.delenv("QNA_RUST_RISK_LIB")


def test_default_backend_is_python(monkeypatch):
    monkeypatch.delenv("QNA_RISK_BACKEND", raising=False)
    assert type(DrawdownMonitor()) is DrawdownMonitor
    assert not os.environ.get("QNA_RISK_BACKEND")


def test_rust_replays_recorded_r0_baseline():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "plan" / "reports" / "r0_baseline.json"
    recorded = json.loads(path.read_text())["engine_risk"]["drawdown"]
    for name, case in recorded["cases"].items():
        rust = RustDrawdownMonitor(
            max_drawdown=case["requested_limit"],
            initial_equity=case["initial_equity"],
        )
        assert rust.get_status()["constitutional_limit"] == f"{case['effective_limit']:.4f}"
        for step in case["steps"]:
            info = rust.update(step["equity"])
            assert round(info.current_drawdown, 12) == step["current_drawdown"], name
            assert round(info.max_drawdown, 12) == step["max_drawdown"], name
            assert info.drawdown_duration == step["drawdown_duration"], name
            assert round(info.recovery_factor, 12) == step["recovery_factor"], name
            assert info.is_breached is step["is_breached"], name
        assert rust.snapshot() == pytest.approx(case["final_snapshot"], rel=0, abs=1e-12)
        assert rust.get_status() == case["final_status"]

    restore = recorded["restore"]
    rust = RustDrawdownMonitor()
    assert rust.restore(
        {
            "peak_equity": 100.0,
            "current_equity": 90.0,
            "max_drawdown_observed": 0.12,
            "bars_since_peak": 4,
            "needs_rebaseline": True,
        }
    ) is restore["applied"]
    assert rust.snapshot() == pytest.approx(restore["snapshot"], rel=0, abs=1e-12)
    assert round(rust.current_drawdown, 12) == restore["current_drawdown"]
    assert rust.is_breached is restore["is_breached"]
    assert rust.restore({"peak_equity": 0}) is restore["rejected_zero_peak"]


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_equity_is_a_breach_in_both_backends(bad):
    for monitor in (
        DrawdownMonitor(initial_equity=1_000.0),
        RustDrawdownMonitor(initial_equity=1_000.0),
    ):
        info = monitor.update(bad)
        assert info.is_breached is True
        assert info.current_drawdown == pytest.approx(0.10)
        assert monitor.is_breached is True
        # The bad value is not adopted; a valid update clears the state.
        recovered = monitor.update(1_000.0)
        assert recovered.is_breached is False
        assert monitor.current_drawdown == pytest.approx(0.0)


def test_invalid_equity_latch_survives_snapshot_restore_in_both_backends():
    for backend in (DrawdownMonitor, RustDrawdownMonitor):
        source = backend(initial_equity=1_000.0)
        source.update(math.nan)
        snap = source.snapshot()
        assert snap["invalid_equity"] is True

        restored = backend(initial_equity=1_000.0)
        assert restored.restore(snap) is True
        assert restored.is_breached is True
        assert restored.current_drawdown == pytest.approx(0.10)
        assert restored.update(1_000.0).is_breached is False


def test_invalid_peak_restore_latches_until_explicit_reconstruction():
    for monitor in (DrawdownMonitor(), RustDrawdownMonitor()):
        assert monitor.restore({"peak_equity": math.nan, "current_equity": 1_000.0}) is False
        assert monitor.is_breached is True
        assert monitor.update(1_100.0).is_breached is True


def test_non_finite_initial_equity_is_a_breach_in_both_backends():
    for monitor in (
        DrawdownMonitor(initial_equity=math.nan),
        RustDrawdownMonitor(initial_equity=math.nan),
    ):
        assert monitor.is_breached is True
        assert monitor.current_drawdown == pytest.approx(0.10)
