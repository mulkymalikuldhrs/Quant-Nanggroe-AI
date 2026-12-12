"""Mutating routes must refuse a read-only token before doing any work."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.security.auth import UserRole


def _viewer() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(user_id="viewer", user_role=UserRole.VIEWER))


@pytest.mark.asyncio
async def test_backtest_run_requires_trader_role():
    from quant_nanggroe.api.routes.backtest import submit_backtest

    with pytest.raises(HTTPException) as exc:
        await submit_backtest(SimpleNamespace(), _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_walk_forward_requires_trader_role():
    from quant_nanggroe.api.routes.backtest import run_walk_forward

    with pytest.raises(HTTPException) as exc:
        await run_walk_forward({}, _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_tune_requires_trader_role():
    from quant_nanggroe.api.routes.backtest import tune_strategy

    with pytest.raises(HTTPException) as exc:
        await tune_strategy({}, _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_batch_walk_forward_requires_trader_role():
    from quant_nanggroe.api.routes.backtest import batch_walk_forward

    with pytest.raises(HTTPException) as exc:
        await batch_walk_forward(None, http_request=_viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_channel_send_requires_trader_role():
    from quant_nanggroe.api.routes.channels import send_channel_message

    with pytest.raises(HTTPException) as exc:
        await send_channel_message("telegram", {"content": "hi"}, _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_memory_store_requires_trader_role():
    from quant_nanggroe.api.routes.memory import memory_store

    with pytest.raises(HTTPException) as exc:
        await memory_store({"content": "x"}, _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_legacy_config_yaml_write_requires_admin():
    from quant_nanggroe.api.routes.config_files import ConfigFileWrite, write_file

    with pytest.raises(HTTPException) as exc:
        await write_file("config.yaml", ConfigFileWrite(data={"trading": {}}), _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_self_improvement_review_requires_trader_role():
    from quant_nanggroe.api.routes.autonomous import run_self_improvement_review

    with pytest.raises(HTTPException) as exc:
        await run_self_improvement_review(_viewer(), force=True)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_colony_create_requires_trader_role():
    from quant_nanggroe.api.routes.colony import colony_create

    with pytest.raises(HTTPException) as exc:
        await colony_create({"name": "probe"}, _viewer())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_colony_run_requires_trader_role():
    from quant_nanggroe.api.routes.colony import colony_run_task

    with pytest.raises(HTTPException) as exc:
        await colony_run_task("missing", {"task": "analyze"}, _viewer())
    assert exc.value.status_code == 403
