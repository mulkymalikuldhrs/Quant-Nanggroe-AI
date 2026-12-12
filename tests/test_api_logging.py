"""Backend request logging maps paths to stable categories and both outcomes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from quant_nanggroe.api.app import _api_log_category, create_app
from quant_nanggroe.observability import configure_logging, reset_logging


def test_category_drops_api_prefix_and_dynamic_segments() -> None:
    assert _api_log_category("/api/strategies") == "backend/api/strategies"
    assert _api_log_category("/api/accounts/123/positions") == "backend/api/accounts/positions"
    assert _api_log_category("/api/risk/drawdown/550e8400-e29b-41d4-a716-446655440000") == (
        "backend/api/risk/drawdown"
    )
    assert _api_log_category("/health") == "backend/api/health"


def test_middleware_writes_ok_and_rejection(tmp_path, monkeypatch) -> None:
    root = tmp_path / "logs"
    monkeypatch.setenv("QNA_LOG_DIR", str(root))
    monkeypatch.setenv("QNAI_API_KEY", "log-test-key")
    configure_logging(root=root, force=True)
    try:
        client = TestClient(create_app())
        headers = {"Authorization": "ApiKey log-test-key"}
        assert client.get("/api/strategies", headers=headers).status_code == 200
        assert client.get("/api/not-a-route").status_code == 401
    finally:
        reset_logging()

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ok_file = root / "backend/api/strategies/OK" / f"{day}.log"
    warn_file = root / "backend/api/not-a-route/WARN" / f"{day}.log"
    assert "[OK] backend/api/strategies api_request_ok" in ok_file.read_text(encoding="utf-8")
    assert "401" in warn_file.read_text(encoding="utf-8")
