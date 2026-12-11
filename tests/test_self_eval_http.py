"""GET /api/self-eval — the record over the wire, and its refusal to lie.

The endpoint's whole job is to answer "what does the book say, and can I trust
that answer?" A 200 alone proves nothing: an empty book, an unreadable record
and a measured-and-clean book are three different truths, and the first two
must never arrive as a reassuring payload.

So these tests are written against what a caller sees, with the state path
redirected at ``QNA_SELF_EVAL_STATE_PATH`` -- the real `data/` directory is
never read, so the assertions are knowable in advance.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from quant_nanggroe.api.routes import self_eval as self_eval_route
from quant_nanggroe.engine.analytics.self_eval import record

NOW = datetime.now(timezone.utc)
PNLS = [1.0, 0.5, -0.2, 0.8, 0.3, 1.2, -0.4, 0.6, 0.9, -0.1, 0.7, 0.4]

#: Every response must carry these keys, whatever went wrong. A missing key is
#: how a UI ends up reading `payload.strategies.length` off `undefined`.
CONTRACT_KEYS = {
    "state",
    "usable",
    "stale",
    "reason",
    "error",
    "generated_at",
    "window_days",
    "min_samples",
    "required_samples",
    "flagged",
    "blocked",
    "insufficient",
    "proposals",
    "strategies",
}


def client_for(tmp_path, monkeypatch) -> tuple[TestClient, object]:
    state_path = tmp_path / "self_eval_state.json"
    monkeypatch.setenv(self_eval_route.STATE_PATH_ENV, str(state_path))
    app = FastAPI()
    app.include_router(self_eval_route.router, prefix="/api")
    return TestClient(app), state_path


def book() -> list[dict]:
    return [
        {
            "strategy": "trend",
            "symbol": "EURUSD",
            "pnl": pnl,
            "close_time": (NOW - timedelta(days=i + 1)).timestamp(),
            "magic": 1111,
            "entry": 100.0,
            "sl": 99.0,
            "exit_price": 100.5 if pnl > 0 else 99.5,
        }
        for i, pnl in enumerate(PNLS)
    ]


def test_missing_record_is_200_with_an_explicit_unknown(tmp_path, monkeypatch):
    client, _ = client_for(tmp_path, monkeypatch)
    resp = client.get("/api/self-eval")

    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == CONTRACT_KEYS
    assert body["state"] == "insufficient_data"
    assert body["usable"] is False
    assert body["error"] == "SelfEvalError"
    assert "missing" in body["reason"]
    assert body["strategies"] == {}
    assert body["proposals"] == []


def test_fresh_record_is_mirrored_verbatim(tmp_path, monkeypatch):
    client, state_path = client_for(tmp_path, monkeypatch)
    written = record(book(), path=state_path, now=NOW)

    resp = client.get("/api/self-eval")
    assert resp.status_code == 200
    body = resp.json()

    assert body["state"] == written["state"] == "ok"
    assert body["usable"] is True
    assert body["stale"] is False
    assert body["generated_at"] == written["generated_at"]
    assert body["window_days"] == written["window_days"]
    assert body["required_samples"] == written["required_samples"]
    assert body["strategies"] == written["strategies"]
    assert body["flagged"] == written["flagged"]
    assert body["proposals"] == written["proposals"]
    assert body["insufficient"] == written["insufficient"]


def test_corrupt_record_is_200_with_the_reason_not_a_500(tmp_path, monkeypatch):
    client, state_path = client_for(tmp_path, monkeypatch)
    state_path.write_text('{"schema_version": 1, "state": ', encoding="utf-8")

    resp = client.get("/api/self-eval")
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "insufficient_data"
    assert body["usable"] is False
    assert "not valid JSON" in body["reason"]

    # Parses, but is not our schema: still refused, still named.
    state_path.write_text(json.dumps({"schema_version": 1, "state": "ok"}), encoding="utf-8")
    body = client.get("/api/self-eval").json()
    assert body["state"] == "insufficient_data"
    assert "does not match schema" in body["reason"]


def test_unreadable_path_still_returns_the_contract(tmp_path, monkeypatch):
    """A directory where a file is expected is an I/O error, not a crash."""
    state_dir = tmp_path / "state_dir"
    state_dir.mkdir()
    monkeypatch.setenv(self_eval_route.STATE_PATH_ENV, str(state_dir))
    app = FastAPI()
    app.include_router(self_eval_route.router, prefix="/api")

    resp = TestClient(app, raise_server_exceptions=False).get("/api/self-eval")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == CONTRACT_KEYS
    assert body["state"] == "insufficient_data"
    assert body["usable"] is False
    assert body["reason"]  # never an empty explanation


def test_route_is_mounted_in_the_real_app(monkeypatch):
    """A handler no app mounts is the same defect as one that does not exist."""
    # create_app refuses to boot without a strong JWT secret (api/app.py:211).
    # This test only reads the route table, so it supplies one instead of
    # depending on whatever the workstation environment happens to hold.
    monkeypatch.setenv("QNAI_JWT_SECRET", "self-eval-http-test-secret-0123456789abcdef")
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    assert "/api/self-eval" in paths, sorted(p for p in paths if "self" in p)
    assert "get" in paths["/api/self-eval"]
