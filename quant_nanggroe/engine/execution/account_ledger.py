"""Account Ledger — every broker account QNA has ever discovered.

Canonical key: ``"<broker>:<login>"`` (e.g. ``"mt5:113901763"``). Rows created
before 2026-11-26 were keyed by the bare login; ``normalize_ledger`` migrates
them in memory and the next save persists the canonical form.

``tradable`` is an OPERATOR decision recorded here. Discovery NEVER sets it:
new rows default to ``False`` and re-discovery leaves an existing value alone.
The API composes this flag with ``account_policy`` (policy AND operator), so a
row cannot by itself authorise trading a denied account.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List

LEDGER_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data", "account_ledger.json",
)


def _normalize_broker(broker: Any) -> str:
    return str(broker or "mt5").strip().lower() or "mt5"


def _broker_from_key(key: str) -> str:
    return str(key).split(":", 1)[0] if ":" in str(key) else "mt5"


def account_key(broker: Any, login: Any) -> str:
    """Canonical ledger key for one account: ``"<broker>:<login>"``."""
    return f"{_normalize_broker(broker)}:{int(login)}"


def normalize_ledger(raw: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Return the ledger keyed by ``<broker>:<login>``, without touching disk.

    Pure function: legacy bare-login rows gain ``broker="mt5"`` and the
    canonical key. Duplicate legacy/canonical rows are merged keeping the later
    ``last_seen``, the earlier ``first_seen``, the larger trade count. The
    ``tradable`` flag is never OR-ed — a duplicate cannot enable an account.
    """
    out: Dict[str, Dict[str, Any]] = {}
    for key, row in (raw or {}).items():
        if not isinstance(row, dict):
            continue
        broker = _normalize_broker(row.get("broker") or _broker_from_key(key))
        try:
            login = int(row["login"])
        except (KeyError, TypeError, ValueError):
            try:
                login = int(str(key).split(":")[-1])
            except (TypeError, ValueError):
                continue
        migrated = dict(row)
        migrated["broker"] = broker
        migrated["login"] = login
        migrated.setdefault("tradable", False)
        migrated.setdefault("trades", 0)
        nkey = account_key(broker, login)
        prev = out.get(nkey)
        if prev is None:
            out[nkey] = migrated
            continue
        if str(migrated.get("last_seen", "")) >= str(prev.get("last_seen", "")):
            keep, other = migrated, prev
        else:
            keep, other = prev, migrated
        first_seen = [s for s in (str(prev.get("first_seen") or ""), str(migrated.get("first_seen") or "")) if s]
        keep["first_seen"] = min(first_seen) if first_seen else keep.get("first_seen", "")
        keep["trades"] = max(int(prev.get("trades") or 0), int(migrated.get("trades") or 0))
        out[nkey] = keep
    return out


def load_ledger() -> Dict[str, Dict[str, Any]]:
    """Load the ledger in canonical form. Never writes."""
    if os.path.exists(LEDGER_PATH):
        try:
            with open(LEDGER_PATH, "r", encoding="utf-8") as f:
                return normalize_ledger(json.load(f))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_ledger(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(LEDGER_PATH), exist_ok=True)
    tmp_path = f"{LEDGER_PATH}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_path, LEDGER_PATH)


def record_account(login: int, server: str, name: str = "", broker: str = "mt5") -> str:
    """Record an account that connected. Updates ``last_seen``.

    Backward compatible with the MT5-only caller in ``builder.py``. Never
    changes ``tradable``.
    """
    ledger = load_ledger()
    broker = _normalize_broker(broker)
    key = account_key(broker, login)
    now = datetime.now(timezone.utc).isoformat()
    row = ledger.get(key)
    if row is None:
        row = {
            "login": int(login),
            "broker": broker,
            "first_seen": now,
            "trades": 0,
            "tradable": False,
        }
        ledger[key] = row
    row["last_seen"] = now
    if server:
        row["server"] = server
    if name:
        row["name"] = name
    _save_ledger(ledger)
    return key


def record_discovered_accounts(broker: str, accounts: Iterable[Dict[str, Any]]) -> int:
    """Persist ``broker.discover_accounts()`` output. Returns new-row count.

    New rows are written with ``tradable=False``; an existing operator decision
    is preserved. This is the only discovery write path, so no adapter can
    auto-enable an account.
    """
    ledger = load_ledger()
    broker = _normalize_broker(broker)
    now = datetime.now(timezone.utc).isoformat()
    new_rows = 0
    for acct in accounts or []:
        if not isinstance(acct, dict) or acct.get("login") is None:
            continue
        try:
            login = int(acct["login"])
        except (TypeError, ValueError):
            continue
        key = account_key(broker, login)
        row = ledger.get(key)
        if row is None:
            row = {
                "login": login,
                "broker": broker,
                "first_seen": now,
                "trades": 0,
                "tradable": False,
            }
            ledger[key] = row
            new_rows += 1
        row["last_seen"] = now
        for field in ("server", "name", "currency", "balance"):
            if acct.get(field) not in (None, ""):
                row[field] = acct[field]
    _save_ledger(ledger)
    return new_rows


def set_tradable(login: int, broker: str = "mt5", enabled: bool = False) -> bool:
    """Record an explicit operator toggle. Unknown account -> ``KeyError``.

    Only the operator-facing API calls this; discovery paths do not.
    """
    ledger = load_ledger()
    key = account_key(broker, login)
    if key not in ledger:
        raise KeyError(f"unknown account {key}")
    ledger[key]["tradable"] = bool(enabled)
    ledger[key]["tradable_updated_at"] = datetime.now(timezone.utc).isoformat()
    _save_ledger(ledger)
    return bool(enabled)


def get_all_accounts() -> List[Dict[str, Any]]:
    """Return all known accounts (canonical rows) as a list."""
    return list(load_ledger().values())


def increment_trade_count(login: int, broker: str = "mt5") -> None:
    """Increment the trade count for an account."""
    ledger = load_ledger()
    key = account_key(broker, login)
    if key in ledger:
        ledger[key]["trades"] = int(ledger[key].get("trades") or 0) + 1
        ledger[key]["last_seen"] = datetime.now(timezone.utc).isoformat()
        _save_ledger(ledger)
