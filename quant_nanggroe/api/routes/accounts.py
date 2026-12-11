"""Account ledger and operator-toggle API.

Two authorities govern whether QNA may place an order on an account:

* ``account_policy`` — the safety verdict (deny lists, allowlist, demo rules).
* the ledger's ``tradable`` flag — an explicit operator decision.

This module exposes both separately and only reports ``tradable=True`` when
the policy permits the account AND the operator enabled it. Enabling a
policy-denied account is refused with 409; disabling is always allowed.
Discovery writes rows with ``tradable=False`` and can never enable one.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, is_dataclass
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from quant_nanggroe.api.audit_sink import record as record_audit
from quant_nanggroe.engine.execution.account_ledger import (
    get_all_accounts,
    record_discovered_accounts,
    set_tradable,
)
from quant_nanggroe.engine.execution.account_policy import evaluate_account

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/accounts", tags=["Accounts"])


class ToggleRequest(BaseModel):
    enabled: bool
    broker: str = Field(default="mt5", min_length=1)


def _require_admin(request: Request | None) -> None:
    """Fail-closed ADMIN gate: absent role (getattr-None) -> 403."""
    from quant_nanggroe.security.auth import UserRole

    role = getattr(getattr(request, "state", None), "user_role", None)
    if role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")


def _composed_row(acct: dict[str, Any]) -> dict[str, Any]:
    """One ledger row with the policy verdict and the operator flag separated."""
    try:
        login = int(acct["login"])
    except (KeyError, TypeError, ValueError):
        login = 0
    server = str(acct.get("server", "") or "")
    verdict = evaluate_account(login, server)
    operator_enabled = bool(acct.get("tradable", False))
    tradable = bool(verdict.may_trade and operator_enabled)

    if tradable:
        refusal_reason = None
    elif not verdict.may_trade:
        refusal_reason = verdict.reason
    else:
        refusal_reason = "operator has not enabled this account"

    row = dict(acct)
    row["login"] = login
    row["tradable"] = tradable
    row["operator_enabled"] = operator_enabled
    row["policy_may_trade"] = verdict.may_trade
    row["policy_status"] = verdict.status.value
    row["policy_reason"] = verdict.reason
    row["refusal_reason"] = refusal_reason
    return row


def _composed_rows() -> list[dict[str, Any]]:
    return [_composed_row(acct) for acct in get_all_accounts()]


def _ledger_payload(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tradable = [r for r in rows if r["tradable"]]
    return {
        "accounts": rows,
        "count": len(rows),
        "tradable_count": len(tradable),
        # Explicit: "nothing tradable" must not read as "nothing discovered".
        "any_tradable": bool(tradable),
    }


def _discover_mt5() -> list[dict[str, Any]]:
    """Scan logged-in MT5 terminals. Imported lazily: MetaTrader5 is optional."""
    from quant_nanggroe.engine.execution.account_discovery import discover_accounts

    rows: list[dict[str, Any]] = []
    for acct in discover_accounts():
        rows.append(asdict(acct) if is_dataclass(acct) else dict(acct))
    return rows


@router.get("/ledger")
async def get_account_ledger() -> dict[str, Any]:
    """Every account ever seen, with policy verdict and effective tradability.

    The ledger is HISTORICAL (a login once connected, no trade_mode), so the
    account type is UNKNOWN and the policy verdict is conservative. The live
    per-terminal view remains ``/api/trading/accounts``.
    """
    return _ledger_payload(_composed_rows())


@router.post("/discover")
async def discover_accounts_endpoint(request: Request) -> dict[str, Any]:
    """Scan terminals and persist new accounts. Never enables trading."""
    _require_admin(request)
    try:
        discovered = _discover_mt5()
    except ImportError as exc:  # MetaTrader5 not installed on this host
        raise HTTPException(status_code=503, detail=f"MT5 discovery unavailable: {exc}")
    except Exception as exc:  # terminal scan failure is an unmeasured result
        logger.warning("account discovery failed: %s", exc)
        raise HTTPException(status_code=503, detail=f"discovery failed: {exc}")

    new_rows = record_discovered_accounts("mt5", discovered)
    rows = _composed_rows()
    return {
        "broker": "mt5",
        "discovered": len(discovered),
        "new_accounts": new_rows,
        **_ledger_payload(rows),
    }


@router.post("/{login}/toggle")
async def toggle_account(
    login: int, body: ToggleRequest, request: Request
) -> dict[str, Any]:
    """Set the operator flag. Enabling a policy-denied account is a 409."""
    _require_admin(request)
    broker = body.broker.strip().lower()

    row = next(
        (r for r in _composed_rows() if r["login"] == login and str(r.get("broker", "mt5")).lower() == broker),
        None,
    )
    if row is None:
        raise HTTPException(
            status_code=404, detail=f"unknown account {broker}:{login}"
        )

    if body.enabled and not row["policy_may_trade"]:
        raise HTTPException(
            status_code=409,
            detail=(
                "account policy refuses this account; the operator toggle cannot "
                f"override it: {row['policy_reason']}"
            ),
        )

    try:
        enabled = set_tradable(login, broker=broker, enabled=body.enabled)
    except KeyError:
        raise HTTPException(
            status_code=404, detail=f"unknown account {broker}:{login}"
        )

    updated = next(
        (r for r in _composed_rows() if r["login"] == login and str(r.get("broker", "mt5")).lower() == broker),
        None,
    )
    record_audit(
        request.app,
        "EXECUTION",
        "WARNING" if enabled else "INFO",
        f"account tradable set to {enabled}",
        {"broker": broker, "login": login, "enabled": enabled},
    )
    return {"account": updated, "enabled": enabled}


# ── Connection registry (monitor / add / edit / test) ────────────────────────
#
# Connectivity only. Trading permission stays in account_policy + the ledger's
# `tradable` flag; new connections are data_only and never connect on add.

class ConnectionPayload(BaseModel):
    id: str | None = None
    name: str | None = None
    type: str | None = None
    login: int | None = None
    server: str | None = None
    password: str | None = None
    terminal_path: str | None = None
    binary: str | None = None
    worker: str | None = None
    exchange: str | None = None
    api_key: str | None = None
    api_secret: str | None = None
    passphrase: str | None = None
    enabled: bool | None = None

    model_config = {"extra": "forbid"}


class ActivateRequest(BaseModel):
    role: str
    confirm: bool = False

    model_config = {"extra": "forbid"}


def _connections():
    from quant_nanggroe.accounts import connections

    return connections


def _register_exchange_manager(request: Request | None) -> Any:
    app = getattr(request, "app", None)
    state = getattr(app, "state", None)
    if state is None:
        return None
    em = getattr(state, "exchange_manager", None)
    if em is not None:
        return em
    try:
        return state._services.get("exchange_manager")
    except Exception:
        return None


def _http(exc: Exception) -> HTTPException:
    from quant_nanggroe.accounts import connections

    if isinstance(exc, connections.ConnectionNotFound):
        return HTTPException(status_code=404, detail="connection not found")
    if isinstance(exc, connections.ConnectionError_):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, (json.JSONDecodeError, OSError)):
        return HTTPException(status_code=503, detail=f"credential store unavailable: {exc}")
    return HTTPException(status_code=500, detail=str(exc))


@router.get("/connections")
def list_connections() -> dict[str, Any]:
    """Masked connection list. Raw secrets never leave the process."""
    try:
        rows = _connections().list_connections()
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return {"connections": rows, "count": len(rows)}


@router.post("/connections")
def add_connection(payload: ConnectionPayload, request: Request) -> dict[str, Any]:
    _require_admin(request)
    try:
        conn = _connections().add_connection(payload.model_dump(exclude_unset=True))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    registration = _connections().register_connection(
        _register_exchange_manager(request), _connections().get_connection(conn["id"])
    )
    return {"connection": conn, "registration": registration}


@router.patch("/connections/{conn_id}")
def update_connection(conn_id: str, payload: ConnectionPayload, request: Request) -> dict[str, Any]:
    _require_admin(request)
    service = _connections()
    em = _register_exchange_manager(request)
    try:
        before = service.get_connection(conn_id)
        # Persist the edit first: an invalid payload must leave the previous
        # registration untouched instead of dropping conn_<id>.
        conn = service.update_connection(conn_id, payload.model_dump(exclude_unset=True))
        try:
            service.unregister_connection(em, before)
            registration = service.register_connection(em, service.get_connection(conn_id))
        except Exception:
            # Restore the prior registration so a failed re-register does not
            # silently remove a venue that was working before the edit.
            try:
                service.register_connection(em, before)
            except Exception:
                pass
            raise
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return {"connection": conn, "registration": registration}


@router.delete("/connections/{conn_id}")
def delete_connection(conn_id: str, request: Request) -> dict[str, Any]:
    _require_admin(request)
    service = _connections()
    em = _register_exchange_manager(request)
    try:
        record = service.get_connection(conn_id)
        service.unregister_connection(em, record)
        service.remove_connection(conn_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return {"deleted": conn_id}


@router.get("/connections/{conn_id}/monitor")
def monitor_connection(conn_id: str, request: Request) -> dict[str, Any]:
    """Read-only status. Never connects; unknown values stay null."""
    service = _connections()
    try:
        record = service.get_connection(conn_id)
        return service.monitor_connection(record, _register_exchange_manager(request))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/connections/{conn_id}/test")
def test_connection(conn_id: str, request: Request) -> dict[str, Any]:
    """Explicit probe. ADMIN-only because it can authenticate to a venue."""
    _require_admin(request)
    service = _connections()
    try:
        return service.test_connection(service.get_connection(conn_id))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/connections/{conn_id}/activate")
def activate_connection(conn_id: str, payload: ActivateRequest, request: Request) -> dict[str, Any]:
    """Explicit execution activation. Default add/edit can never do this."""
    _require_admin(request)
    service = _connections()
    em = _register_exchange_manager(request)
    role = payload.role.strip().lower()
    if role != "data_only" and not payload.confirm:
        raise HTTPException(status_code=400, detail="activation requires confirm=true")
    try:
        before = service.get_connection(conn_id)
        service.unregister_connection(em, before)
        conn = service.set_role(conn_id, role)
        registration = service.register_connection(em, service.get_connection(conn_id))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return {"connection": conn, "registration": registration}
