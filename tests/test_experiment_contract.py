"""Negative controls for pre-registered experiment contracts (blueprint §12)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from quant_nanggroe.research.experiment_contract import (
    ExperimentContract,
    ExperimentContractError,
    load_contract,
    register_contract,
    require_contract_for_backtest,
)


def payload(**overrides):
    base = {
        "strategy_id": "ema_cross_probe",
        "hypothesis": "EMA(12) above EMA(48) on 1h XAUUSD predicts positive next-bar return after costs.",
        "null_hypothesis": "Conditional mean next-bar return after costs is not positive.",
        "benchmark": "buy-and-hold XAUUSD plus cash",
        "parameter_grid": {"fast": [8, 12, 16], "slow": [40, 48, 56]},
        "oos_plan": "rolling 70/30 WFO, purge = full holding horizon, untouched final 20% holdout",
        "trial_ids": ["T-ema-001"],
        "registered_at": "2026-11-30T00:00:00Z",
    }
    base.update(overrides)
    return base


def test_register_and_load_roundtrip(tmp_path):
    path = register_contract(payload(), directory=tmp_path)
    assert path.exists()
    contract = load_contract("ema_cross_probe", directory=tmp_path)
    assert contract.strategy_id == "ema_cross_probe"
    assert contract.contract_hash
    assert contract.parameter_grid["fast"] == (8, 12, 16)


def test_backtest_without_contract_refused(tmp_path):
    with pytest.raises(ExperimentContractError):
        require_contract_for_backtest("never_registered", directory=tmp_path)


def test_empty_strategy_id_refused(tmp_path):
    with pytest.raises(ExperimentContractError):
        require_contract_for_backtest("  ", directory=tmp_path)


def test_missing_null_hypothesis_refused():
    meta = payload()
    meta.pop("null_hypothesis")
    with pytest.raises(ExperimentContractError):
        ExperimentContract.from_dict(meta)


def test_empty_grid_refused():
    with pytest.raises(ExperimentContractError):
        ExperimentContract.from_dict(payload(parameter_grid={}))


def test_grid_axis_without_values_refused():
    with pytest.raises(ExperimentContractError):
        ExperimentContract.from_dict(payload(parameter_grid={"fast": []}))


def test_duplicate_registration_refused(tmp_path):
    register_contract(payload(), directory=tmp_path)
    with pytest.raises(ExperimentContractError):
        register_contract(payload(), directory=tmp_path)


def test_tampered_file_refused(tmp_path):
    path = register_contract(payload(), directory=tmp_path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["hypothesis"] = "rewritten after seeing OOS results"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ExperimentContractError):
        load_contract("ema_cross_probe", directory=tmp_path)


def test_unreadable_contract_refused(tmp_path):
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ExperimentContractError):
        load_contract("broken", directory=tmp_path)


def test_api_backtest_submission_requires_contract(tmp_path, monkeypatch):
    from fastapi import HTTPException

    from quant_nanggroe.api.routes import backtest as route
    from quant_nanggroe.api.schemas import BacktestRequest

    monkeypatch.setenv("QNA_EXPERIMENT_CONTRACTS_DIR", str(tmp_path))
    request = BacktestRequest(symbol="XAUUSD", strategy="unregistered_probe", start_date="2025-01-01", end_date="2025-12-01")

    from quant_nanggroe.security.auth import UserRole

    http_request = SimpleNamespace(state=SimpleNamespace(user_role=UserRole.TRADER))
    import asyncio

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(route.submit_backtest(request, http_request))
    assert excinfo.value.status_code == 428
