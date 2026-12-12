"""An endpoint that schedules nothing must refuse, never fabricate intent.

``POST /api/trading/slice-order`` used to return slices with
``"status": "pending"`` while no scheduler, queue, or gateway call existed.
That is a fabricated execution state: the response claims work is in flight
when nothing owns it. The endpoint now returns 501.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes.trading import slice_order
from quant_nanggroe.security.auth import UserRole


def _request(role):
    return SimpleNamespace(state=SimpleNamespace(user_role=role))


def test_slice_order_refuses_with_501():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            slice_order(
                {"symbol": "EURUSD", "side": "buy", "quantity": 1.0, "num_slices": 5},
                _request(UserRole.ADMIN),
            )
        )
    assert exc.value.status_code == 501
    assert "not implemented" in exc.value.detail.lower()


def test_slice_order_never_returns_pending_status():
    """The old fabricated state must not survive as a response field."""
    try:
        response = asyncio.run(
            slice_order(
                {"symbol": "EURUSD", "side": "buy", "quantity": 1.0, "num_slices": 5},
                _request(UserRole.ADMIN),
            )
        )
    except HTTPException as exc:
        assert "pending" not in str(exc.detail).lower()
        return
    assert "pending" not in str(response).lower(), (
        f"slice-order returned fabricated pending slices: {response!r}"
    )


def test_slice_order_still_requires_trader_role():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            slice_order({}, _request(UserRole.VIEWER))
        )
    assert exc.value.status_code == 403
