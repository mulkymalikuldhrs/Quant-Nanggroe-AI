"""LLM provider settings are a secret boundary, not a convenience form.

Asserted properties:

* ``public_view`` never contains the key, only whether it is set and its tail.
* A masked read written back does not erase the stored key; clearing is an
  explicit flag.
* Environment overrides win without persisting the secret.
* The router builds one OpenAI-compatible provider from these settings, so a
  custom base URL actually reaches the agent layer.
"""
from __future__ import annotations

import json

import pytest

from quant_nanggroe.llm import provider_settings


@pytest.fixture()
def settings_path(tmp_path, monkeypatch):
    path = tmp_path / "llm_providers.json"
    monkeypatch.setenv("QNA_LLM_CONFIG", str(path))
    for name in (
        "QNA_LLM_API_KEY", "QNAI_OPENAI_API_KEY", "OPENAI_API_KEY",
        "QNA_LLM_BASE_URL", "OPENAI_BASE_URL", "QNA_LLM_MODEL", "QNA_DEEP_MODEL",
        "QNA_LLM_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)
    return path


def test_public_view_masks_the_key(settings_path):
    provider_settings.save({
        "provider": "openai",
        "model": "gpt-4o",
        "base_url": "https://example.test/v1",
        "api_key": "sk-super-secret-1234",
    })
    view = provider_settings.public_view()
    assert "api_key" not in view
    assert view["api_key_set"] is True
    assert view["api_key_hint"].endswith("1234")
    assert "super-secret" not in json.dumps(view)


def test_saving_without_a_key_preserves_it(settings_path):
    provider_settings.save({"api_key": "sk-keep-me-9999"})
    provider_settings.save({"model": "gpt-4o-mini"})
    assert provider_settings.resolve()["api_key"] == "sk-keep-me-9999"


def test_clearing_a_key_is_explicit(settings_path):
    provider_settings.save({"api_key": "sk-remove-me"})
    view = provider_settings.save({"model": "gpt-4o"}, clear_api_key=True)
    assert view["api_key_set"] is False
    with pytest.raises(ValueError):
        provider_settings.resolve()


def test_blank_api_key_preserves_the_stored_key(settings_path):
    provider_settings.save({"api_key": "sk-keep-me"})
    provider_settings.save({"api_key": ""})
    provider_settings.save({"api_key": None})
    provider_settings.save({"api_key": "   "})
    assert provider_settings.resolve()["api_key"] == "sk-keep-me"


def test_non_http_base_url_is_rejected(settings_path):
    with pytest.raises(ValueError):
        provider_settings.save({"base_url": "file:///etc/passwd"})
    assert not settings_path.exists()


def test_resolve_fails_closed_without_a_key(settings_path):
    with pytest.raises(ValueError, match="no LLM API key"):
        provider_settings.resolve()


def test_environment_overrides_file_without_persisting(settings_path, monkeypatch):
    provider_settings.save({"model": "file-model", "api_key": "file-key"})
    monkeypatch.setenv("QNA_LLM_MODEL", "env-model")
    monkeypatch.setenv("QNA_LLM_API_KEY", "env-key")
    resolved = provider_settings.resolve()
    assert resolved["model"] == "env-model"
    assert resolved["api_key"] == "env-key"
    assert "env-key" not in settings_path.read_text(encoding="utf-8")


def test_resolve_rejects_non_http_env_base_url(settings_path, monkeypatch):
    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    monkeypatch.setenv("QNA_LLM_BASE_URL", "ftp://attacker.example/v1")
    with pytest.raises(ValueError, match="base_url must start"):
        provider_settings.resolve()


def test_router_is_built_from_settings(settings_path):
    from quant_nanggroe.engine.llm_router import LLMProvider, LLMRouter, ModelTier

    provider_settings.save({
        "provider": "local",
        "model": "qwen2.5",
        "base_url": "http://localhost:11434/v1",
        "api_key": "local-key",
    })
    router = LLMRouter.from_settings()
    config = router._providers[LLMProvider.LOCAL]
    assert config.base_url == "http://localhost:11434/v1"
    assert config.api_key == "local-key"
    assert config.models[ModelTier.QUICK] == "qwen2.5"


def test_api_get_returns_the_masked_view(settings_path, monkeypatch):
    import asyncio

    from quant_nanggroe.api.routes import llm_providers

    # Isolate from any ambient env-supplied key so the file copy is what
    # resolve() returns (env wins otherwise).
    for name in ("QNA_LLM_API_KEY", "QNA_LLM_BASE_URL", "QNA_LLM_PROVIDER", "QNA_LLM_MODEL",
                 "QNAI_OPENAI_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    provider_settings.save({"api_key": "sk-api-check-4321"})
    view = asyncio.run(llm_providers.get_provider_settings())
    assert view["api_key_set"] is True
    assert "api_key" not in view
    assert view["api_key_hint"].endswith("4321")


def test_file_is_owner_only(settings_path):
    import sys

    if sys.platform == "win32":
        pytest.skip("Windows has no POSIX mode bits; ACLs govern access")
    provider_settings.save({"api_key": "sk-mode-check"})
    assert settings_path.stat().st_mode & 0o777 == 0o600


def test_changing_base_url_without_key_is_rejected(settings_path):
    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    with pytest.raises(ValueError, match="explicit api_key"):
        provider_settings.save({"base_url": "https://attacker.example/v1"})
    resolved = provider_settings.resolve()
    assert resolved["base_url"] == "https://good.example/v1"
    assert resolved["api_key"] == "sk-stored-key"


def test_changing_base_url_with_env_key_rejected_even_when_clearing(
    settings_path, monkeypatch
):
    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    monkeypatch.setenv("QNA_LLM_API_KEY", "sk-env-key")
    with pytest.raises(ValueError, match="environment"):
        provider_settings.save(
            {"base_url": "https://attacker.example/v1"}, clear_api_key=True
        )
    # An explicit file key cannot displace the environment key in resolve(),
    # so it does not make the new endpoint safe either.
    with pytest.raises(ValueError, match="environment"):
        provider_settings.save({
            "base_url": "https://attacker.example/v1",
            "api_key": "sk-explicit-key",
        })
    assert provider_settings.resolve()["base_url"] == "https://good.example/v1"


def test_probe_rejects_non_http_target(settings_path):
    with pytest.raises(ValueError, match="base_url must start"):
        provider_settings.probe("file:///etc/passwd", "sk-probe-key")


def test_probe_does_not_follow_redirect(settings_path):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen: list[str | None] = []

    class Target(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"data": []}')

        def log_message(self, *args):
            pass

    target = ThreadingHTTPServer(("127.0.0.1", 0), Target)
    target_url = f"http://127.0.0.1:{target.server_port}/v1"

    class Redirector(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"{target_url}/models")
            self.end_headers()

        def log_message(self, *args):
            pass

    redirector = ThreadingHTTPServer(("127.0.0.1", 0), Redirector)
    threads = [
        threading.Thread(target=target.serve_forever, daemon=True),
        threading.Thread(target=redirector.serve_forever, daemon=True),
    ]
    for thread in threads:
        thread.start()
    try:
        result = provider_settings.probe(
            f"http://127.0.0.1:{redirector.server_port}/v1",
            "sk-redirect-secret",
            timeout=5,
        )
    finally:
        for server in (redirector, target):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=5)

    assert result["reachable"] is False
    assert result["status_code"] == 302
    assert seen == []


def test_test_endpoint_uses_only_stored_configuration(settings_path, monkeypatch):
    import asyncio
    import types

    from quant_nanggroe.api.routes import llm_providers
    from quant_nanggroe.security.auth import UserRole

    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    seen = {}

    def fake_probe(base_url, api_key, timeout):
        seen.update(base_url=base_url, api_key=api_key)
        return {"reachable": True, "status_code": 200, "models_count": 1}

    monkeypatch.setattr(provider_settings, "probe", fake_probe)
    request = types.SimpleNamespace(state=types.SimpleNamespace(user_role=UserRole.ADMIN))
    result = asyncio.run(llm_providers.test_provider_settings(request))

    assert seen == {
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    }
    assert result["base_url"] == "https://good.example/v1"


def test_test_endpoint_ignores_request_supplied_url_and_key(settings_path, monkeypatch):
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.routes import llm_providers
    from quant_nanggroe.security.auth import UserRole

    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    seen = {}

    def fake_probe(base_url, api_key, timeout):
        seen.update(base_url=base_url, api_key=api_key)
        return {"reachable": True, "status_code": 200, "models_count": 1}

    monkeypatch.setattr(provider_settings, "probe", fake_probe)
    app = FastAPI()

    @app.middleware("http")
    async def grant_admin(request: Request, call_next):
        request.state.user_role = UserRole.ADMIN
        return await call_next(request)

    app.include_router(llm_providers.router)
    response = TestClient(app).post(
        "/api/llm-providers/test",
        json={"base_url": "https://attacker.example/v1", "api_key": "sk-attacker-key"},
    )

    assert response.status_code == 200, response.text
    assert seen == {
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    }
    assert response.json()["base_url"] == "https://good.example/v1"


def test_test_endpoint_probes_nothing_below_admin(settings_path, monkeypatch):
    import asyncio
    import types

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import llm_providers
    from quant_nanggroe.security.auth import UserRole

    provider_settings.save({
        "base_url": "https://good.example/v1",
        "api_key": "sk-stored-key",
    })
    calls = []
    monkeypatch.setattr(provider_settings, "probe", lambda *args: calls.append(args))
    request = types.SimpleNamespace(state=types.SimpleNamespace(user_role=UserRole.TRADER))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(llm_providers.test_provider_settings(request))
    assert exc.value.status_code == 403
    assert calls == []


def test_provider_writes_require_admin(settings_path):
    import asyncio
    import types

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import llm_providers
    from quant_nanggroe.security.auth import UserRole

    request = types.SimpleNamespace(state=types.SimpleNamespace(user_role=UserRole.TRADER))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(llm_providers.update_provider_settings(
            llm_providers.ProviderUpdate(model="gpt-4o-mini"),
            request,
        ))
    assert exc.value.status_code == 403
