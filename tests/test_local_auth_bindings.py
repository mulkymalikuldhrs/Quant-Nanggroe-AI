from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import qna


ROOT = Path(__file__).resolve().parents[1]


def _run_api_with_stub(monkeypatch, *, auth_mode: str, host: str | None):
    captured: dict[str, object] = {}
    fake_uvicorn = SimpleNamespace(run=lambda app, **kwargs: captured.update(kwargs))
    monkeypatch.setenv("QNA_AUTH_MODE", auth_mode)
    monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
    from quant_nanggroe.api import app as api_module

    monkeypatch.setattr(api_module, "create_app", lambda: object())
    args = SimpleNamespace(port=8000, host=host, reload=False)
    return qna.run_api(args), captured


def test_local_auth_defaults_api_to_loopback(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="local", host=None)
    assert code == 0
    assert captured["host"] == "127.0.0.1"


def test_local_auth_refuses_non_loopback_api_bind(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="local", host="0.0.0.0")
    assert code == 2
    assert captured == {}


def test_authenticated_api_mode_keeps_explicit_network_bind(monkeypatch):
    code, captured = _run_api_with_stub(monkeypatch, auth_mode="api-key", host=None)
    assert code == 0
    assert captured["host"] == "0.0.0.0"


def test_dashboard_dev_and_start_default_to_loopback():
    package = json.loads((ROOT / "dashboard/package.json").read_text(encoding="utf-8"))
    assert "--hostname 127.0.0.1" in package["scripts"]["dev"]
    assert "--hostname 127.0.0.1" in package["scripts"]["start"]
