"""W19 / T19.5 — Guardian health must depend on heartbeat freshness.

The Guardian reported a healthy verdict while the engine's state snapshot
(`paper_state/state.json`, written every cycle by
`state_writer.write_engine_snapshot`) was ~24 minutes stale: the process was
up, the engine was not. Health must be measured from the heartbeat's age,
never inferred from the guardian process being alive.

Negative control baked in here: a stale heartbeat must yield a failing
verdict even when every HTTP endpoint answers 200.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.guardian import checks
from quant_nanggroe.engine.guardian.checks import CheckResult, Severity

REPO_ROOT = str(
    __import__("pathlib").Path(checks.__file__).resolve().parents[3]
)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _write_state(state_dir, *, age_sec: float, timestamp=None):
    state_dir.mkdir(parents=True, exist_ok=True)
    ts = timestamp or _iso(datetime.now(timezone.utc) - timedelta(seconds=age_sec))
    (state_dir / "state.json").write_text(
        json.dumps({"timestamp": ts, "total_value": 10_000.0, "regime": "ranging"}),
        encoding="utf-8",
    )


@pytest.fixture
def state_env(tmp_path, monkeypatch):
    d = tmp_path / "paper_state"
    monkeypatch.setenv("QNAI_STATE_DIR", str(d))
    return d


class TestHeartbeatFreshness:
    def test_fresh_heartbeat_is_healthy(self, state_env):
        _write_state(state_env, age_sec=10)
        r = checks.check_heartbeat(REPO_ROOT)
        assert r.ok, r.detail

    def test_stale_heartbeat_fails_with_measured_age(self, state_env):
        _write_state(state_env, age_sec=24 * 60)  # the observed 24-min staleness
        r = checks.check_heartbeat(REPO_ROOT)
        assert not r.ok, "a 24-minute-stale heartbeat must not read healthy"
        assert r.severity == Severity.CRITICAL
        assert "24" in r.detail, f"age must be measured, got: {r.detail}"

    def test_missing_state_file_fails_without_fabricating(self, state_env):
        r = checks.check_heartbeat(REPO_ROOT)
        assert not r.ok
        assert r.severity == Severity.CRITICAL
        assert "never" in r.hint.lower(), (
            "a missing heartbeat is an unknown, not a healthy default — the "
            "hint must say a missing heartbeat must never read as healthy"
        )

    def test_unparsable_timestamp_fails(self, state_env):
        _write_state(state_env, age_sec=0, timestamp="not-a-timestamp")
        assert not checks.check_heartbeat(REPO_ROOT).ok

    def test_state_json_without_timestamp_fails(self, state_env):
        state_env.mkdir(parents=True, exist_ok=True)
        (state_env / "state.json").write_text(
            json.dumps({"total_value": 1.0}), encoding="utf-8"
        )
        assert not checks.check_heartbeat(REPO_ROOT).ok

    def test_threshold_is_configurable(self, state_env, monkeypatch):
        monkeypatch.setenv("QNA_HEARTBEAT_MAX_AGE_SEC", "60")
        _write_state(state_env, age_sec=120)
        assert not checks.check_heartbeat(REPO_ROOT).ok
        _write_state(state_env, age_sec=10)
        assert checks.check_heartbeat(REPO_ROOT).ok


class TestNegativeControl:
    def test_stale_heartbeat_yields_unhealthy_verdict_despite_http_200(
        self, state_env, monkeypatch
    ):
        """NC: every endpoint answers 200, the heartbeat is stale — the
        guardian verdict MUST still fail. The 2026-11-27 inspection found
        exactly this: HTTP 200 over a 24-minute-dead engine."""

        class _AllHTTP200:
            def __call__(self, url, timeout=5, with_key=False, max_bytes=4_000):
                return 200, "{}"

        monkeypatch.setattr(checks, "_http_get", _AllHTTP200())
        monkeypatch.setitem(sys.modules, "MetaTrader5", type(sys)("MetaTrader5"))
        _write_state(state_env, age_sec=24 * 60)

        results = checks.all_checks(REPO_ROOT)
        hb = [r for r in results if r.name == "heartbeat"]
        assert hb, "heartbeat check must be part of the standard check set"
        assert not hb[0].ok

        from quant_nanggroe.engine.guardian.core import Guardian, GuardianConfig
        g = Guardian(GuardianConfig(
            project_root=REPO_ROOT, enable_dispatch=False,
            log_dir=str(state_env.parent),
        ))
        g.last_results = results
        assert "heartbeat" in g.summary()["failing"], (
            "an HTTP 200 world with a stale heartbeat must report unhealthy"
        )
