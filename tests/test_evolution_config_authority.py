"""Evolution config writes must be local, admin-only, and non-risk.

The audit found a CWD-relative default path (configuration silently depended on
where the process started) and a POST endpoint with no role check that could
set any key, including ``max_drawdown_allowed``. These tests pin the path and
the authority boundary.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import evolution as route
from quant_nanggroe.engine.evolution import evolution_config as ec
from quant_nanggroe.security.auth import UserRole


def _request(role):
    return SimpleNamespace(state=SimpleNamespace(user_role=role))


@pytest.fixture()
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "data" / "evolution_config.json"
    monkeypatch.setattr(ec, "_DEFAULT_PATH", path)
    return path


def test_default_config_path_is_repository_anchored():
    assert ec._DEFAULT_PATH.is_absolute()
    assert ec._DEFAULT_PATH.parent.name == "data"
    assert ec._DEFAULT_PATH.name == "evolution_config.json"


def test_non_admin_cannot_write(config_path):
    with pytest.raises(HTTPException) as exc:
        route.update_config("threshold_trades", "25", _request(UserRole.TRADER))
    assert exc.value.status_code == 403
    assert not config_path.exists()


def test_missing_role_cannot_write(config_path):
    with pytest.raises(HTTPException) as exc:
        route.update_config("threshold_trades", "25", _request(None))
    assert exc.value.status_code == 403
    assert not config_path.exists()


@pytest.mark.parametrize(
    "key",
    ["max_drawdown_allowed", "min_sharpe", "min_win_rate", "drawdown_trigger"],
)
def test_risk_threshold_key_is_not_writable(key, config_path):
    with pytest.raises(HTTPException) as exc:
        route.update_config(key, "999", _request(UserRole.ADMIN))
    assert exc.value.status_code == 400
    assert not config_path.exists()


def test_unknown_key_is_not_writable(config_path):
    with pytest.raises(HTTPException) as exc:
        route.update_config("anything_else", "1", _request(UserRole.ADMIN))
    assert exc.value.status_code == 400
    assert not config_path.exists()


def test_allowed_key_is_written_with_its_declared_type(config_path):
    assert route.update_config(
        "threshold_trades", "25", _request(UserRole.ADMIN)
    ) == {"success": True}
    cfg = ec.EvolutionConfig()
    assert cfg.get("threshold_trades") == 25
    assert isinstance(cfg.get("threshold_trades"), int)


def test_bool_value_is_not_stored_as_truthy_string(config_path):
    route.update_config("evolve_on_schedule", "false", _request(UserRole.ADMIN))
    assert ec.EvolutionConfig().get("evolve_on_schedule") is False


def test_invalid_typed_value_is_rejected(config_path):
    with pytest.raises(HTTPException) as exc:
        route.update_config("threshold_trades", "twenty", _request(UserRole.ADMIN))
    assert exc.value.status_code == 400
