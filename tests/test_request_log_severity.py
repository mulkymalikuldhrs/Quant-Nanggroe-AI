"""Request log severity.

503 is the steady fail-closed state (degraded health, no broker, REAL-ONLY).
Logging it as ERROR made the health error log grow 16 KB/day and hid real 500s.
These tests pin both directions: 503 is not an error, and 500 cannot be
downgraded to one.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.api.app import _request_log_kind


@pytest.mark.parametrize("status", [200, 204, 302])
def test_success_and_redirect_are_ok(status):
    assert _request_log_kind(status) == "ok"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_client_errors_are_rejections(status):
    assert _request_log_kind(status) == "rejected"


def test_fail_closed_503_is_not_an_error():
    assert _request_log_kind(503) == "unavailable"


@pytest.mark.parametrize("status", [500, 501, 502, 504])
def test_real_server_errors_stay_errors(status):
    assert _request_log_kind(status) == "failed"
