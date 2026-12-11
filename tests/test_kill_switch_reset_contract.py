"""A rejected kill-switch reset must not look like a successful one."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes.agents import reset_kill_switch
from quant_nanggroe.api.schemas import KillSwitchResetRequest
from quant_nanggroe.engine.risk.kill_switch import RESET_CONFIRMATION
from quant_nanggroe.security.auth import UserRole


def _admin_request() -> SimpleNamespace:
    return SimpleNamespace(
        state=SimpleNamespace(user_id="admin", user_role=UserRole.ADMIN),
        app=SimpleNamespace(),
    )


@pytest.mark.asyncio
async def test_wrong_reset_confirmation_is_400_and_does_not_echo_the_phrase():
    with pytest.raises(HTTPException) as exc:
        await reset_kill_switch(
            KillSwitchResetRequest(confirmation="not-the-phrase"),
            _admin_request(),
        )

    assert exc.value.status_code == 400
    assert RESET_CONFIRMATION not in str(exc.value.detail)
