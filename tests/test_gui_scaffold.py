"""T16.8 — native GUI scaffold: entry point, httpx client, theme.

No backend routes are added; every client method targets an existing FastAPI
path. The tests use ``httpx.MockTransport`` so no socket is opened.
"""
from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui.client import ApiError, BackendUnavailable, QnaApiClient  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_gui_entry_and_theme_exist():
    assert (ROOT / "gui" / "main.py").is_file()
    assert (ROOT / "gui" / "client.py").is_file()
    qss = (ROOT / "gui" / "theme.qss").read_text(encoding="utf-8")
    assert "#e6b450" in qss, "amber Bloomberg accent missing"


def _client(handler) -> QnaApiClient:
    return QnaApiClient(
        "http://api.test",
        token="tok-123",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_client_targets_existing_backend_paths_and_sends_token():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.headers.get("Authorization")))
        return httpx.Response(200, json={"ok": True})

    client = _client(handler)
    assert client.status() == {"ok": True}
    assert client.portfolio_summary() == {"ok": True}
    assert client.kill_switch() == {"ok": True}
    assert seen == [
        ("GET", "/api/qna-status", "Bearer tok-123"),
        ("GET", "/api/portfolio/summary", "Bearer tok-123"),
        ("GET", "/api/agents/kill-switch/status", "Bearer tok-123"),
    ]


def test_503_is_backend_unavailable_not_an_empty_payload():
    client = _client(lambda request: httpx.Response(503, json={"detail": "broker read failed"}))
    with pytest.raises(BackendUnavailable) as err:
        client.portfolio_summary()
    assert err.value.status == 503
    assert "broker read failed" in str(err.value)


def test_401_is_not_retryable_and_preserves_status():
    client = _client(lambda request: httpx.Response(401, json={"detail": "bad token"}))
    with pytest.raises(ApiError) as err:
        client.status()
    assert err.value.status == 401
    assert err.value.retryable is False


def test_transport_failure_is_stop():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    client = _client(handler)
    with pytest.raises(BackendUnavailable):
        client.status()


def test_main_window_builds_six_screens(qtbot):
    from gui.main import MainWindow

    class FakeClient:
        def close(self):
            pass

    window = MainWindow(client=FakeClient())
    qtbot.addWidget(window)
    assert window.nav.count() == 6
    assert window.pages.count() == 6
