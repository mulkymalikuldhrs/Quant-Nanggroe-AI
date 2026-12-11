"""Tests for /api/readiness HTTP surface (T9.2).

Behavioural only — the scoring logic is tested in test_readiness_score.py.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure repo root is on sys.path so quant_nanggroe imports work
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

# Set test JWT secret BEFORE importing app (auth is configured at import time).
# The API key is forced per test by the autouse fixture below: importing app
# loads .env, whose real key would otherwise win over a module-level default.
os.environ.setdefault("QNAI_JWT_SECRET", "test-secret-strong-enough-for-ci-32-chars-minimum")

from quant_nanggroe.api.app import create_app


@pytest.fixture(autouse=True)
def _test_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_app() registers the key from QNAI_API_KEY at call time."""
    monkeypatch.setenv("QNAI_API_KEY", "test-admin-key")


def _client() -> TestClient:
    """Create a TestClient with auth header."""
    c = TestClient(create_app())
    c.headers = {"Authorization": "ApiKey test-admin-key"}
    return c


def test_readiness_real_repo_returns_expected_keys() -> None:
    """GET /api/readiness on real repo returns 200 with score, max_score, verdict, components."""
    client = _client()
    r = client.get("/api/readiness")
    assert r.status_code == 200
    data = r.json()
    # Required keys per acceptance criteria
    assert "score" in data
    assert "max_score" in data
    assert "verdict" in data
    assert "components" in data
    # Types
    assert isinstance(data["score"], (int, float))
    assert isinstance(data["max_score"], (int, float))
    assert isinstance(data["verdict"], str)
    assert isinstance(data["components"], list)
    # Verdict format
    assert data["verdict"].startswith("CAPITAL:")


def test_readiness_nonexistent_root_returns_insufficient_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """QNA_READINESS_ROOT pointed at nonexistent dir -> 200 + state: insufficient_data."""
    nonexistent = tmp_path / "does_not_exist"
    monkeypatch.setenv("QNA_READINESS_ROOT", str(nonexistent))
    # Create fresh client with modified env
    client = _client()
    r = client.get("/api/readiness")
    assert r.status_code == 200
    data = r.json()
    assert data.get("state") == "insufficient_data"
    assert data["score"] == 0
    assert data["max_score"] == 0
    assert data["verdict"] == "CAPITAL: NO-GO"
    assert data["components"] == []


def test_readiness_broken_module_still_returns_200(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """Route never raises when scoring module is broken (monkeypatch loader to raise)."""
    import quant_nanggroe.api.routes.readiness as readiness_route

    original_load = readiness_route._load_module

    def broken_load():
        raise RuntimeError("simulated module load failure")

    monkeypatch.setattr(readiness_route, "_load_module", broken_load)
    try:
        client = _client()
        r = client.get("/api/readiness")
        assert r.status_code == 200
        data = r.json()
        assert data.get("state") == "insufficient_data"
        assert data["score"] == 0
        assert data["max_score"] == 0
        assert data["verdict"] == "CAPITAL: NO-GO"
        assert data["components"] == []
        assert "error" in data
        assert data["error"] == "RuntimeError"
    finally:
        monkeypatch.setattr(readiness_route, "_load_module", original_load)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))