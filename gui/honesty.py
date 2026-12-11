"""Honesty helpers for the native GUI.

Contract (mirrors the web dashboard):

* ``None`` / unmeasured / unparseable  -> ``—`` (never ``0``)
* loading                              -> skeleton, not a stale number
* empty                                -> cause **and** the operator action
* every displayed value carries provenance (source + timestamp)

A measured zero is a real value and renders as ``0``; only absence renders as
``—``. These functions are Qt-free so the contract is unit-testable without a
display.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

MISSING = "—"
LOADING = "…"


def is_measured(value: Any) -> bool:
    """True only for a finite real number. Bools are not measurements."""
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def format_number(value: Any, decimals: int = 2, *, suffix: str = "") -> str:
    """Format a measured number; anything unmeasured becomes ``—``."""
    if not is_measured(value):
        return MISSING
    return f"{float(value):,.{decimals}f}{suffix}"


def format_pct(value: Any, decimals: int = 1, *, fraction: bool = True) -> str:
    """Format a percentage.

    ``fraction=True`` means the payload carries 0.12 for 12%. Callers must say
    which convention they are displaying; guessing would silently 100x a value.
    """
    if not is_measured(value):
        return MISSING
    number = float(value) * 100.0 if fraction else float(value)
    return f"{number:,.{decimals}f}%"


def format_text(value: Any, *, missing: str = MISSING) -> str:
    if value is None:
        return missing
    text = str(value).strip()
    return text if text else missing


def format_timestamp(value: Any) -> str:
    if value is None or value == "":
        return MISSING
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    except ValueError:
        return str(value)


@dataclass(frozen=True)
class Provenance:
    source: str
    as_of: Any = None

    def label(self) -> str:
        if not self.source:
            return MISSING
        stamp = format_timestamp(self.as_of)
        return f"{self.source} · {stamp}" if stamp != MISSING else self.source


def empty_message(cause: str, action: str) -> str:
    """An empty state must say WHY it is empty and WHAT the operator can do."""
    if not cause or not action:
        raise ValueError("empty state requires both a cause and an action")
    return f"{cause}\nNext: {action}"


def pick(mapping: Any, *keys: str) -> Any:
    """First present key (``None`` counts as present, so a null stays null)."""
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}
