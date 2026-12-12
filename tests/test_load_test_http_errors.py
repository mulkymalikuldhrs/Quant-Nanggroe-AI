"""Regression: load-test error accounting must include HTTP 4xx.

The Q8 soak reported "0 errors" while the server returned 429 for every
request, because only responses >= 500 counted as errors. A rate-limited
response is a failed request for capacity purposes.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("load_test_under_test", ROOT / "scripts" / "load_test.py")
assert SPEC and SPEC.loader
load_test = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = load_test
SPEC.loader.exec_module(load_test)


class _Response:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.content = b"{}"


def _result_for(monkeypatch, status_code: int):
    monkeypatch.setattr(
        load_test.requests,
        "get",
        lambda *args, **kwargs: _Response(status_code),
    )
    tester = load_test.LoadTester(
        base_url="http://127.0.0.1:9",
        concurrent=1,
        duration=1,
        endpoints=["/metrics"],
    )
    return tester._send_request("/metrics")


def test_http_4xx_and_5xx_count_as_errors(monkeypatch):
    assert _result_for(monkeypatch, 200).error is None
    assert _result_for(monkeypatch, 429).error == "HTTP 429"
    assert _result_for(monkeypatch, 500).error == "HTTP 500"
