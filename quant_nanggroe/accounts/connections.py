"""Account/broker connection registry.

Separates CONNECTIVITY from TRADING PERMISSION:

* this registry answers "what can QNA connect to / monitor?"
* ``data/account_ledger.json`` still owns the operator ``tradable`` flag;
* ``engine.execution.account_policy.evaluate_account`` still owns whether an
  MT5 identity may trade;
* every order still traverses kill switch, risk gate and permission gate.

Safety rules encoded here:
* adding/editing a connection NEVER connects it;
* MT5 profiles are never credential-logged-in in-process (that re-points the
  process-global terminal); they are matched against ``discover_accounts()``;
* new direct-API keys default to ``data_only`` and cannot become an order
  destination until an explicit ``activate`` call;
* a denied/unknown MT5 identity is stored for visibility but never registered
  for execution;
* secrets live only in ``config/credentials.json`` (ACL/atomic writer in
  ``api.routes.credentials``); API/CLI output is masked.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from quant_nanggroe.api.routes import credentials as credential_store
from quant_nanggroe.engine.execution.account_policy import evaluate_account

logger = logging.getLogger(__name__)

CONNECTION_TYPES = ("mt5", "mt5x", "direct_api")
ROLES = ("data_only", "failover", "primary")
DEFAULT_ROLE = "data_only"

_SECRET_FIELDS = ("password", "api_key", "api_secret", "passphrase")
_SECRET_MASKS = {
    "password": ("has_password", "password_last4"),
    "api_key": ("has_api_key", "api_key_last4"),
    "api_secret": ("has_api_secret", "api_secret_last4"),
    "passphrase": ("has_passphrase", "passphrase_last4"),
}
_ID_RE = re.compile(r"[^a-z0-9_-]+")


class ConnectionError_(ValueError):
    """Invalid connection request (maps to HTTP 400)."""


class ConnectionNotFound(KeyError):
    """Unknown connection id (maps to HTTP 404)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(value: str) -> str:
    out = _ID_RE.sub("-", (value or "").strip().lower()).strip("-_")
    return out[:64] or "connection"


def _store() -> Dict[str, Any]:
    data = credential_store.load_store(strict=True)
    data.setdefault("brokers", [])
    if not isinstance(data["brokers"], list):
        raise ConnectionError_("credentials store 'brokers' is not a list")
    return data


def _write(data: Dict[str, Any]) -> None:
    credential_store.save_store(data)


def _existing_ids(records: Iterable[Dict[str, Any]], exclude: str = "") -> set[str]:
    return {str(r.get("id") or "") for r in records if str(r.get("id") or "") != exclude}


def _normalise(
    payload: Dict[str, Any],
    *,
    existing: Optional[Dict[str, Any]] = None,
    records: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    base = dict(existing or {})
    kind = str(payload.get("type", base.get("type", "mt5")) or "mt5").strip().lower()
    if kind not in CONNECTION_TYPES:
        raise ConnectionError_(f"type must be one of {', '.join(CONNECTION_TYPES)}")

    name = str(payload.get("name", base.get("name", "")) or "").strip()
    if not name:
        raise ConnectionError_("name is required")

    raw_id = str(payload.get("id", base.get("id", "")) or "").strip() or name
    conn_id = _slug(raw_id)
    if records is not None and conn_id in _existing_ids(records, exclude=str(base.get("id") or "")):
        raise ConnectionError_(f"connection id '{conn_id}' already exists")

    record: Dict[str, Any] = dict(base)
    record.update(
        {
            "id": conn_id,
            "name": name,
            "type": kind,
            "enabled": bool(payload.get("enabled", base.get("enabled", True))),
            "updated_at": _now(),
        }
    )
    record.setdefault("created_at", _now())

    # Role can only change through activate/deactivate; add/edit never widens it.
    role = str(base.get("role") or DEFAULT_ROLE)
    if role not in ROLES:
        role = DEFAULT_ROLE
    record["role"] = role

    if kind in ("mt5", "mt5x"):
        login_raw = payload.get("login", base.get("login"))
        try:
            login = int(login_raw)
        except (TypeError, ValueError):
            raise ConnectionError_("login must be a positive integer") from None
        if login <= 0:
            raise ConnectionError_("login must be a positive integer")
        server = str(payload.get("server", base.get("server", "")) or "").strip()
        if not server:
            raise ConnectionError_("server is required")
        record["login"] = login
        record["server"] = server
        record["terminal_path"] = str(
            payload.get("terminal_path", base.get("terminal_path", "")) or ""
        ).strip()
        if kind == "mt5x":
            record["binary"] = str(payload.get("binary", base.get("binary", "")) or "").strip()
            record["worker"] = str(payload.get("worker", base.get("worker", "")) or "").strip()
        else:
            record.pop("binary", None)
            record.pop("worker", None)
        record.pop("exchange", None)
    else:
        exchange = str(payload.get("exchange", base.get("exchange", "")) or "").strip().lower()
        if not exchange:
            raise ConnectionError_("exchange is required for direct_api")
        # MT5 under direct_api would construct an in-process MT5Broker from
        # api_key/password and credential-log the process-global terminal,
        # bypassing the "MT5 never logs in in-process" rule. MT5 belongs to
        # type=mt5 (discovery/monitor only) or type=mt5x (subprocess gateway).
        if exchange in ("mt5", "metatrader5", "metaquotes"):
            raise ConnectionError_("use type=mt5 or type=mt5x for MT5; direct_api does not accept MT5")
        from quant_nanggroe.exchange.factory import SUPPORTED_EXCHANGES

        if exchange not in SUPPORTED_EXCHANGES:
            raise ConnectionError_(
                f"unsupported exchange '{exchange}'; known: {', '.join(sorted(SUPPORTED_EXCHANGES))}"
            )
        record["exchange"] = exchange
        record.pop("login", None)
        record.pop("server", None)
        record.pop("terminal_path", None)
        record.pop("binary", None)
        record.pop("worker", None)

    for field in _SECRET_FIELDS:
        if field in payload:
            value = payload[field]
            if value is None:
                # Explicit null clears; omitted leaves the stored secret.
                record.pop(field, None)
            elif str(value) != "":
                record[field] = str(value)

    # Never persist derived fields from an API payload.
    for field in ("policy", "execution_eligible", "load_error", "status"):
        record.pop(field, None)
    return record


def _verdict(record: Dict[str, Any], account_type: Any = None) -> Dict[str, Any]:
    if record.get("type") not in ("mt5", "mt5x"):
        return {"status": "not_applicable", "may_trade": True, "reason": "non-MT5 connection"}
    kwargs = {}
    if account_type is not None:
        kwargs["account_type"] = account_type
    v = evaluate_account(int(record.get("login") or 0), str(record.get("server") or ""), **kwargs)
    return {
        "status": v.status.value,
        "may_trade": v.may_trade,
        "reason": v.reason,
        "login": v.login,
        "server": v.server,
    }


def _public(record: Dict[str, Any], *, verdict: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = {k: v for k, v in record.items() if k not in _SECRET_FIELDS}
    for field, (present, last4) in _SECRET_MASKS.items():
        value = record.get(field)
        out[present] = bool(value)
        out[last4] = str(value)[-4:] if value else ""
    policy = verdict if verdict is not None else _verdict(record)
    out["policy"] = policy
    out["execution_eligible"] = bool(
        record.get("enabled", True)
        and record.get("type") in ("mt5x", "direct_api")
        and policy.get("may_trade", False)
        and record.get("role") != "data_only"
    )
    return out


def list_connections() -> List[Dict[str, Any]]:
    return [_public(r) for r in _store()["brokers"]]


def get_connection(conn_id: str) -> Dict[str, Any]:
    for record in _store()["brokers"]:
        if str(record.get("id")) == str(conn_id):
            return record
    raise ConnectionNotFound(conn_id)


def add_connection(payload: Dict[str, Any]) -> Dict[str, Any]:
    data = _store()
    records = data["brokers"]
    record = _normalise(payload, records=records)
    records.append(record)
    _write(data)
    logger.info("connection registered: %s type=%s enabled=%s", record["id"], record["type"], record["enabled"])
    return _public(record)


def update_connection(conn_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = _store()
    records = data["brokers"]
    for idx, current in enumerate(records):
        if str(current.get("id")) == str(conn_id):
            merged = dict(current)
            # Password/key fields omitted in the body survive the edit.
            for field in _SECRET_FIELDS:
                if field in payload and payload[field] in (None, ""):
                    merged.pop(field, None)
                elif field in payload:
                    merged[field] = payload[field]
            request = {k: v for k, v in payload.items() if k not in _SECRET_FIELDS}
            updated = _normalise(request, existing=merged, records=records)
            records[idx] = updated
            _write(data)
            return _public(updated)
    raise ConnectionNotFound(conn_id)


def remove_connection(conn_id: str) -> None:
    data = _store()
    records = data["brokers"]
    kept = [r for r in records if str(r.get("id")) != str(conn_id)]
    if len(kept) == len(records):
        raise ConnectionNotFound(conn_id)
    data["brokers"] = kept
    _write(data)


def set_enabled(conn_id: str, enabled: bool) -> Dict[str, Any]:
    return update_connection(conn_id, {"enabled": bool(enabled)})


def set_role(conn_id: str, role: str) -> Dict[str, Any]:
    """Explicit activation. Only this path can make a connection executable."""
    role = str(role or "").strip().lower()
    if role not in ROLES:
        raise ConnectionError_(f"role must be one of {', '.join(ROLES)}")
    data = _store()
    records = data["brokers"]
    for idx, current in enumerate(records):
        if str(current.get("id")) == str(conn_id):
            record = dict(current)
            if role != "data_only" and record.get("type") in ("mt5", "mt5x"):
                verdict = _verdict(record)
                if not verdict.get("may_trade"):
                    raise ConnectionError_(
                        f"account policy refuses execution: {verdict.get('status')} "
                        f"({verdict.get('reason')})"
                    )
            record["role"] = role
            record["updated_at"] = _now()
            records[idx] = record
            _write(data)
            return _public(record)
    raise ConnectionNotFound(conn_id)


def _connector_name(record: Dict[str, Any]) -> str:
    return f"conn_{record['id']}"


def build_broker(record: Dict[str, Any]):
    """Construct (never connect) a broker object for a direct-API/MT5X record."""
    kind = record.get("type")
    if kind == "mt5x":
        from quant_nanggroe.connectors.mt5x_broker import MT5XBroker

        return MT5XBroker(
            login=int(record.get("login") or 0),
            password=str(record.get("password") or ""),
            server=str(record.get("server") or ""),
            terminal_path=str(record.get("terminal_path") or ""),
            binary=str(record.get("binary") or "") or None,
            worker=str(record.get("worker") or "") or None,
        )
    if kind == "direct_api":
        from quant_nanggroe.exchange.factory import ExchangeFactory

        return ExchangeFactory().create(
            str(record.get("exchange") or ""),
            api_key=str(record.get("api_key") or ""),
            api_secret=str(record.get("api_secret") or ""),
            passphrase=str(record.get("passphrase") or ""),
        )
    raise ConnectionError_("MT5 terminal profiles are not constructed in-process")


def register_connection(exchange_manager: Any, record: Dict[str, Any]) -> Dict[str, Any]:
    """Register a direct-API connection if (and only if) explicitly activated.

    MT5 profiles are never registered: the logged-in terminal is discovered by
    the execution builder. MT5X is managed by its own gateway and its sync
    connector cannot be awaited by ExchangeManager.
    """
    kind = record.get("type")
    if kind != "direct_api":
        return {"registered": False, "reason": f"{kind} is not ExchangeManager-registered"}
    if not record.get("enabled", True):
        return {"registered": False, "reason": "disabled"}
    if record.get("role") == "data_only":
        return {"registered": False, "reason": "data_only until explicitly activated"}
    if exchange_manager is None:
        return {"registered": False, "reason": "exchange manager unavailable"}

    name = _connector_name(record)
    existing = exchange_manager.get(name) if hasattr(exchange_manager, "get") else None
    if existing is not None:
        return {"registered": True, "reason": "already registered"}
    try:
        broker = build_broker(record)
        exchange_manager.register(name, broker, role=str(record.get("role") or "data_only"))
        return {"registered": True, "reason": "registered without connecting"}
    except Exception as exc:  # noqa: BLE001 - persistence must survive load failure
        logger.warning("connection %s could not be registered: %s", record.get("id"), exc)
        return {"registered": False, "reason": str(exc)}


def unregister_connection(exchange_manager: Any, record: Dict[str, Any]) -> None:
    if exchange_manager is None or record.get("type") != "direct_api":
        return
    name = _connector_name(record)
    if hasattr(exchange_manager, "unregister"):
        exchange_manager.unregister(name)


def register_persisted_connections(exchange_manager: Any) -> List[str]:
    out: List[str] = []
    try:
        records = _store()["brokers"]
    except Exception as exc:  # noqa: BLE001 - corrupt store must not crash boot
        logger.warning("connection registry unreadable; nothing registered: %s", exc)
        return out
    for record in records:
        result = register_connection(exchange_manager, record)
        if result.get("registered"):
            out.append(str(record.get("id")))
    return out


def _discover_mt5(record: Dict[str, Any]) -> Dict[str, Any]:
    """Match a stored MT5 profile against already-logged-in terminals.

    Never passes credentials to ``mt5.initialize``; discovery only reads the
    account a terminal is already authenticated as.
    """
    from quant_nanggroe.engine.execution.account_discovery import discover_accounts

    wanted_login = int(record.get("login") or 0)
    wanted_server = str(record.get("server") or "").strip().lower()
    accounts = discover_accounts()
    for account in accounts:
        if int(account.login) != wanted_login:
            continue
        if wanted_server and wanted_server not in str(account.server).strip().lower():
            continue
        item = account.to_dict()
        verdict = _verdict(record, account.account_type)
        return {
            "connected": True,
            "source": account.source,
            "terminal_path": account.terminal_path,
            "account": item,
            "policy": verdict,
            # type=mt5 is discovery/monitor-only. Execution eligibility is
            # granted by _public() only for mt5x/direct_api.
            "execution_eligible": False,
            "connect_attempted": False,
        }
    return {
        "connected": False,
        "source": "mt5_terminal_scan",
        "account": None,
        "policy": _verdict(record),
        "connect_attempted": False,
        "error": "no logged-in terminal matches this login/server",
    }


def monitor_connection(record: Dict[str, Any], exchange_manager: Any = None) -> Dict[str, Any]:
    """Read-only status probe. Never connects and never fabricates values."""
    base = {"id": record.get("id"), "name": record.get("name"), "type": record.get("type")}
    if not record.get("enabled", True):
        return {**base, "connected": False, "state": "disabled", "connect_attempted": False}
    if record.get("type") == "mt5":
        result = _discover_mt5(record)
        return {**base, "state": "connected" if result.get("connected") else "offline", **result}
    if record.get("type") == "mt5x":
        return {
            **base,
            "connected": False,
            "state": "managed_by_gateway",
            "connect_attempted": False,
            "policy": _verdict(record),
            "error": "use test to probe the MT5X gateway; monitor does not connect",
        }
    # direct_api
    registration = None
    if exchange_manager is not None and hasattr(exchange_manager, "get"):
        registration = exchange_manager.get(_connector_name(record))
    if registration is None:
        return {
            **base,
            "connected": False,
            "state": "not_registered",
            "connect_attempted": False,
            "reason": "data_only or not activated",
        }
    connected = bool(getattr(registration.exchange, "is_connected", False))
    return {
        **base,
        "connected": connected,
        "state": "connected" if connected else "disconnected",
        "connect_attempted": False,
    }


def test_connection(record: Dict[str, Any]) -> Dict[str, Any]:
    """Explicit connectivity probe. Disconnects afterwards; MT5 never logs in."""
    base = {"id": record.get("id"), "name": record.get("name"), "type": record.get("type")}
    if record.get("type") == "mt5":
        result = _discover_mt5(record)
        return {
            **base,
            "ok": bool(result.get("connected")),
            "state": "ok" if result.get("connected") else "offline",
            **result,
        }

    broker = None
    try:
        broker = build_broker(record)
        if record.get("type") == "mt5x":
            ok = bool(broker.connect())
            account = broker.account_snapshot() if ok else {}
            balance = account.get("balance")
            equity = account.get("equity")
            return {
                **base,
                "ok": ok,
                "state": "ok" if ok else "offline",
                "account": account,
                "balance": balance,
                "equity": equity,
                "policy": _verdict(record, getattr(broker, "account_type", None)),
                "connect_attempted": True,
            }
        import asyncio

        async def _probe() -> Dict[str, Any]:
            ok = await broker.connect()
            balances = await broker.get_balance() if ok else {}
            return {
                **base,
                "ok": bool(ok),
                "state": "ok" if ok else "offline",
                "balance": balances,
                "connect_attempted": True,
            }

        return asyncio.run(_probe())
    except Exception as exc:  # noqa: BLE001 - report, never fake success
        return {**base, "ok": False, "state": "error", "error": str(exc), "connect_attempted": True}
    finally:
        if broker is not None:
            try:
                result = broker.disconnect()
                if hasattr(result, "__await__"):
                    import asyncio

                    asyncio.run(result)
            except Exception:  # noqa: BLE001
                logger.debug("connection probe disconnect failed", exc_info=True)
