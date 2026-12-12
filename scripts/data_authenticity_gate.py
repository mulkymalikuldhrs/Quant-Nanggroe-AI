"""Provenance gate for research datasets — refuse unattributed or synthetic data.

Why this exists
---------------
``quant_nanggroe/engine/data/authenticity.py`` audits a *series* (OHLC
invariants, gap continuity) after it has been loaded. It cannot answer the
question a strategy researcher must answer first: **where did this data come
from, and is the attribution real?**

This gate validates the *dataset record*, not its values. A dataset is usable
by research only when every provenance field is present, well-formed, and
self-consistent, and when the producer explicitly declares it is observed
market data. Synthetic, simulated, forward-filled-as-real, or unattributed
data is refused with a reason code; it is never silently swapped for a proxy
and never defaulted to PASS.

Contract
--------
``validate_dataset(meta)`` is a pure function returning ``Verdict``.
``require_authentic(meta)`` raises ``DataAuthenticityError`` when the verdict
is not usable. The CLI exits 1 when any input record is refused.

Required metadata fields
------------------------
* ``dataset_id``            stable identifier (non-empty)
* ``source``                acquiring venue/vendor (non-empty)
* ``venue``                 instrument venue (non-empty)
* ``timezone``              IANA zone name (validated via zoneinfo)
* ``timestamp_convention``  ``open`` | ``close`` | ``event``
* ``schema_version``        ``v<int>`` (fonts like ``v1``, ``v2``)
* ``ingested_at``           ISO-8601 UTC timestamp, not in the future
* ``is_synthetic``          must be explicitly ``false``
* ``checks``                mapping of authenticity check -> bool; every
                            listed check must pass, and at least one must exist

Any missing, blank, malformed, or future-dated field denies the dataset.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

REQUIRED_FIELDS = (
    "dataset_id",
    "source",
    "venue",
    "timezone",
    "timestamp_convention",
    "schema_version",
    "ingested_at",
    "is_synthetic",
    "checks",
)

VALID_CONVENTIONS = frozenset({"open", "close", "event"})

# Reason codes are the audit vocabulary; keep them stable.
MISSING_FIELD = "MISSING_FIELD"
BLANK_FIELD = "BLANK_FIELD"
INVALID_TIMEZONE = "INVALID_TIMEZONE"
INVALID_CONVENTION = "INVALID_CONVENTION"
INVALID_SCHEMA_VERSION = "INVALID_SCHEMA_VERSION"
INVALID_INGESTED_AT = "INVALID_INGESTED_AT"
FUTURE_INGESTED_AT = "FUTURE_INGESTED_AT"
SYNTHETIC_DECLARED = "SYNTHETIC_DECLARED"
NO_AUTHENTICITY_CHECKS = "NO_AUTHENTICITY_CHECKS"
AUTHENTICITY_CHECK_FAILED = "AUTHENTICITY_CHECK_FAILED"


@dataclass(frozen=True)
class Verdict:
    """Result of validating one dataset record."""

    dataset_id: str
    usable: bool
    reason_codes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "usable": self.usable,
            "reason_codes": list(self.reason_codes),
        }


class DataAuthenticityError(RuntimeError):
    """Raised when a research consumer requests data that failed the gate."""

    def __init__(self, verdict: Verdict) -> None:
        self.verdict = verdict
        super().__init__(
            f"dataset {verdict.dataset_id!r} denied: {', '.join(verdict.reason_codes)}"
        )


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def valid_timezone(name: Any) -> bool:
    if not isinstance(name, str) or not name.strip():
        return False
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def parse_ingested_at(value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp into an aware UTC datetime, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def validate_dataset(meta: Mapping[str, Any], *, now: Optional[datetime] = None) -> Verdict:
    """Validate one dataset record. Pure: never raises on bad input."""
    dataset_id = str(meta.get("dataset_id") or "<unidentified>")
    reasons: list[str] = []

    for name in REQUIRED_FIELDS:
        if name not in meta:
            reasons.append(f"{MISSING_FIELD}:{name}")
        elif name != "checks" and name != "is_synthetic" and _blank(meta[name]):
            reasons.append(f"{BLANK_FIELD}:{name}")

    if "timezone" in meta and not _blank(meta["timezone"]):
        if not valid_timezone(meta["timezone"]):
            reasons.append(f"{INVALID_TIMEZONE}:{meta['timezone']!r}")

    convention = meta.get("timestamp_convention")
    if not _blank(convention) and convention not in VALID_CONVENTIONS:
        reasons.append(f"{INVALID_CONVENTION}:{convention!r}")

    schema = meta.get("schema_version")
    if not _blank(schema):
        if not isinstance(schema, str) or not schema.startswith("v") or not schema[1:].isdigit():
            reasons.append(f"{INVALID_SCHEMA_VERSION}:{schema!r}")

    if "ingested_at" in meta and not _blank(meta["ingested_at"]):
        parsed = parse_ingested_at(meta["ingested_at"])
        if parsed is None:
            reasons.append(f"{INVALID_INGESTED_AT}:{meta['ingested_at']!r}")
        else:
            reference = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
            if parsed > reference:
                reasons.append(FUTURE_INGESTED_AT)

    synthetic = meta.get("is_synthetic")
    if synthetic is not False:
        reasons.append(SYNTHETIC_DECLARED if synthetic else f"{MISSING_FIELD}:is_synthetic")

    checks = meta.get("checks")
    if not isinstance(checks, Mapping) or not checks:
        reasons.append(NO_AUTHENTICITY_CHECKS)
    else:
        failed = sorted(str(k) for k, ok in checks.items() if ok is not True)
        if failed:
            reasons.append(f"{AUTHENTICITY_CHECK_FAILED}:{','.join(failed)}")

    return Verdict(dataset_id=dataset_id, usable=not reasons, reason_codes=tuple(reasons))


def require_authentic(meta: Mapping[str, Any], *, now: Optional[datetime] = None) -> Verdict:
    """Return the verdict or raise; the fail-closed entry point for loaders."""
    verdict = validate_dataset(meta, now=now)
    if not verdict.usable:
        raise DataAuthenticityError(verdict)
    return verdict


def validate_records(records: Iterable[Mapping[str, Any]], *, now: Optional[datetime] = None) -> list[Verdict]:
    return [validate_dataset(r, now=now) for r in records]


def _load_records(path: Path) -> list[Mapping[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, Mapping):
        payload = [payload]
    if not isinstance(payload, list) or not all(isinstance(item, Mapping) for item in payload):
        raise ValueError(f"{path}: expected an object or array of objects")
    return payload


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("records", nargs="+", type=Path, help="JSON metadata file(s)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    verdicts: list[Verdict] = []
    for path in args.records:
        try:
            verdicts.extend(validate_records(_load_records(path)))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"{path}: cannot read dataset metadata: {exc}", file=sys.stderr)
            return 2

    refused = [v for v in verdicts if not v.usable]
    if args.json:
        print(json.dumps({"verdicts": [v.as_dict() for v in verdicts]}, indent=2))
    else:
        for verdict in verdicts:
            state = "USABLE" if verdict.usable else "DENIED"
            print(f"{state} {verdict.dataset_id}")
            for code in verdict.reason_codes:
                print(f"  - {code}")
    if refused:
        print(f"{len(refused)}/{len(verdicts)} dataset(s) refused", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
