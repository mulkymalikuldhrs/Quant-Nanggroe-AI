"""W19 / T19.5 — Guardian endpoint availability checks.

The 2026-11-27 inspection: ports 8000 (API) and 3000 (dashboard) had no
listener while the Guardian's process-level verdict stayed healthy. The
checks `check_api_health` / `check_ui_canonical` already probe both ports;
T19.5 pins the properties that make them real:
  1. a connection failure is CRITICAL, not a warning swallowed by the loop;
  2. an HTTP 200 from a JSON-only body does NOT pass the API check unless
     the health payload itself declares readiness (a 200 from a proxy with a
     dead upstream is the false positive this guards against);
  3. the UI check accepts redirects (Next.js dev server) but not failures.
"""

from __future__ import annotations

import sys

import pytest

from quant_nanggroe.engine.guardian import checks
from quant_nanggroe.engine.guardian.checks import CheckResult, Severity


class _FakeHTTP:
    def __init__(self, responses):
        # url substring -> (status, body); unmatched URLs get (200, "{}")
        self.responses = responses
        self.calls: list[str] = []

    def __call__(self, url, timeout=5, with_key=False, max_bytes=4_000):
        self.calls.append(url)
        for needle, (st, body) in self.responses.items():
            if needle in url:
                return st, body
        return 200, "{}"


class TestEndpointAvailability:
    def test_dead_api_is_critical(self, monkeypatch):
        monkeypatch.setattr(checks, "_http_get", _FakeHTTP({"/health": (0, "refused")}))
        r = checks.check_api_health()
        assert not r.ok and r.severity == Severity.CRITICAL

    def test_500_from_api_is_failing(self, monkeypatch):
        monkeypatch.setattr(
            checks, "_http_get", _FakeHTTP({"/health": (500, "boom")})
        )
        r = checks.check_api_health()
        assert not r.ok

    def test_200_alone_is_not_enough_when_body_is_not_health_json(
        self, monkeypatch
    ):
        """A proxy can answer 200 for a dead upstream. The API check must
        read the payload: /health must identify itself as a QNA health body
        (it returns component statuses). An HTML error page in a 200 must
        fail the check."""
        monkeypatch.setattr(
            checks, "_http_get",
            _FakeHTTP({"/health": (200, "<html>502 Bad Gateway</html>")}),
        )
        r = checks.check_api_health()
        assert not r.ok, "200 with an HTML error body is a dead upstream"
        assert r.severity == Severity.CRITICAL

    def test_200_with_health_json_passes(self, monkeypatch):
        monkeypatch.setattr(
            checks, "_http_get",
            _FakeHTTP({"/health": (200, '{"status":"ok","components":{}}')}),
        )
        assert checks.check_api_health().ok

    def test_dead_dashboard_is_critical(self, monkeypatch):
        monkeypatch.setattr(checks, "_http_get", _FakeHTTP({":3000": (0, "refused")}))
        r = checks.check_ui_canonical()
        assert not r.ok and r.severity == Severity.CRITICAL

    def test_dashboard_redirect_passes(self, monkeypatch):
        monkeypatch.setattr(checks, "_http_get", _FakeHTTP({":3000": (307, "")}))
        assert checks.check_ui_canonical().ok

    def test_both_endpoints_are_probed_by_the_standard_check_set(
        self, monkeypatch, tmp_path
    ):
        """all_checks must include the API :8000 and dashboard :3000 probes —
        the inspection found the ports unlistened and nothing noticed."""
        http = _FakeHTTP({})
        monkeypatch.setattr(checks, "_http_get", http)
        monkeypatch.setitem(sys.modules, "MetaTrader5", type(sys)("MetaTrader5"))
        checks.all_checks(str(tmp_path))
        assert any("/health" in c for c in http.calls), http.calls
        assert any("3000" in c for c in http.calls), http.calls


class TestNegativeControl:
    def test_dead_endpoint_yields_unhealthy_verdict_despite_other_checks_passing(
        self, monkeypatch, tmp_path
    ):
        """NC: everything else passes, the API is dead — the guardian verdict
        MUST be unhealthy. The receiver answering 200 (it isn't, here, but the
        guardian process itself running) must never mask a dead application
        endpoint."""
        monkeypatch.setattr(checks, "_http_get", _FakeHTTP({"/health": (0, "refused")}))
        monkeypatch.setitem(sys.modules, "MetaTrader5", type(sys)("MetaTrader5"))
        results = checks.all_checks(str(tmp_path))

        from quant_nanggroe.engine.guardian.core import Guardian, GuardianConfig
        g = Guardian(GuardianConfig(
            project_root=str(tmp_path), enable_dispatch=False,
            log_dir=str(tmp_path),
        ))
        g.last_results = results
        s = g.summary()
        assert "api_health" in s["failing"], s
        assert s["healthy"] < s["total"], (
            "a dead API port must degrade the overall verdict"
        )
