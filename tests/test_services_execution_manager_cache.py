"""The execution-manager REAL-ONLY refusal must be negatively cached.

Every portfolio probe used to rebuild the ExecutionManager, reload the order
and fill ledgers, and log the same initialisation twice. The refusal is
deterministic until an account connects, so repeated probes must not rebuild.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from quant_nanggroe import services


def test_real_only_refusal_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}

    def explode():
        calls["n"] += 1
        raise RuntimeError(
            "REAL-ONLY mode: no MT5 account connected. "
            "PaperBroker removed — cannot trade on simulation."
        )

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager", explode
    )
    app = FastAPI()
    for _ in range(3):
        with pytest.raises(RuntimeError, match="REAL-ONLY mode"):
            services.get_execution_manager(app)
    assert calls["n"] == 1


def test_non_real_only_failure_is_not_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}

    def explode():
        calls["n"] += 1
        raise RuntimeError("transient wiring failure")

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager", explode
    )
    app = FastAPI()
    for _ in range(2):
        with pytest.raises(RuntimeError, match="transient"):
            services.get_execution_manager(app)
    assert calls["n"] == 2


def test_success_is_cached_as_singleton(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    sentinel = object()

    def build():
        calls["n"] += 1
        return sentinel

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager", build
    )
    app = FastAPI()
    assert services.get_execution_manager(app) is sentinel
    assert services.get_execution_manager(app) is sentinel
    assert calls["n"] == 1
