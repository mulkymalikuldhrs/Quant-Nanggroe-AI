#!/usr/bin/env python3
"""The single sanctioned writer for ``data/trading_permission.json``.

Admission is evidence-driven, not operator-asserted. This tool re-runs the same
schema-v2 gate the order path uses, refuses duplicate trade lists, prints the
proposed entry, and writes only when ``--yes`` is given. It cannot change risk
limits, the kill switch, account policy, or any other authority.

Usage:
    python scripts/promote_strategy.py --strategy NAME --evidence FILE
    python scripts/promote_strategy.py --strategy NAME --evidence FILE --yes

Without ``--yes`` the run is a dry run: validation still happens, but the map is
left byte-for-byte unchanged.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from quant_nanggroe.engine.risk.trading_permission import (  # noqa: E402
    EVIDENCE_SCHEMA_KEY,
    EVIDENCE_SCHEMA_V2,
    SYMBOL_SCOPE_KEY,
    TRADE_LIST_HASH_KEY,
    TradingPermission,
    canonical_symbol,
    evaluate_permission,
    trade_list_sha256,
)

PERMISSION_PATH = REPO_ROOT / "data" / "trading_permission.json"


def _refuse(reason: str, detail: str = "") -> int:
    suffix = f" ({detail})" if detail else ""
    print(f"REFUSED: {reason}{suffix}", file=sys.stderr)
    return 1


def _load_map(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"version": 1, "strategies": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise ValueError("map is not a version-1 object")
    if not isinstance(payload.get("strategies"), dict):
        raise ValueError("map has no strategies object")
    return payload


def _canonical_symbol_list(raw: Any) -> Optional[list[str]]:
    if not isinstance(raw, list):
        return None
    out: list[str] = []
    for item in raw:
        canonical = canonical_symbol(item)
        if canonical is None:
            return None
        out.append(canonical)
    return list(dict.fromkeys(out)) if out else None

def _extract_entry(evidence: Any, strategy: str) -> Dict[str, Any]:
    """Accept a full map or a single entry; return one candidate entry."""
    if not isinstance(evidence, dict):
        raise ValueError("evidence is not a JSON object")
    if isinstance(evidence.get("strategies"), dict):
        candidates = evidence["strategies"]
        if strategy not in candidates:
            raise ValueError("strategy is not present in the evidence map")
        entry = candidates[strategy]
        if not isinstance(entry, dict):
            raise ValueError("evidence entry is not an object")
        return copy.deepcopy(entry)

    declared = evidence.get("strategy")
    if declared is not None and declared != strategy:
        raise ValueError(
            f"evidence names strategy {declared!r}, not {strategy!r}"
        )
    entry = copy.deepcopy(evidence)
    entry.pop("strategy", None)
    return entry


def _extract_entry_with_permission_block(evidence: Any, strategy: str) -> Dict[str, Any]:
    """Prefer a builder's flat ``permission_entry`` block when present.

    build_oos_evidence_v2.py emits a report payload (folds/aggregate) plus a
    flat schema-v2 ``permission_entry``. Without this, _extract_entry returns
    the report itself and the promoter refuses EVIDENCE_SCHEMA_V2_REQUIRED
    before evaluating any number (T13.4). The block is still fully re-gated
    by evaluate_permission; accepting it shapes the input, it does not admit.
    """
    if isinstance(evidence, dict):
        block = evidence.get("permission_entry")
        if isinstance(block, dict) and block:
            declared = evidence.get("strategy")
            if declared is not None and declared != strategy:
                raise ValueError(
                    f"evidence names strategy {declared!r}, not {strategy!r}"
                )
            return copy.deepcopy(block)
    return _extract_entry(evidence, strategy)


def _dedup_conflict(entry: Dict[str, Any], current: Dict[str, Any], strategy: str) -> Optional[str]:
    digest = entry.get(TRADE_LIST_HASH_KEY)
    if not isinstance(digest, str):
        return None
    for name, other in current.get("strategies", {}).items():
        if name == strategy or not isinstance(other, dict):
            continue
        if other.get(TRADE_LIST_HASH_KEY) == digest:
            return name
    for row in current.get("withdrawn", []):
        if not isinstance(row, dict) or row.get("strategy_name") == strategy:
            continue
        if row.get(TRADE_LIST_HASH_KEY) == digest:
            return str(row.get("strategy_name"))
    return None


def _atomic_write(permission_path: Path, payload: Dict[str, Any]) -> None:
    """Write and fsync a sibling temp file, then replace atomically."""
    body = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=str(permission_path.parent), prefix=".trading_permission.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, permission_path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parse_args(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate schema-v2 OOS evidence and promote one strategy.",
    )
    parser.add_argument("--strategy", required=True, help="strategy name to admit")
    parser.add_argument(
        "--evidence",
        required=True,
        help="JSON file: a single v2 entry or a map of strategy -> entry",
    )
    parser.add_argument(
        "--symbols",
        default=None,
        help="comma-separated symbols the evidence covers (e.g., EURUSD,GBPUSD)",
    )
    parser.add_argument(
        "--map",
        default=None,
        help=f"permission map to edit (default: {PERMISSION_PATH})",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="write the map; without it the run is a dry run",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="allow replacing an already-admitted strategy (gate still applies)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the machine-readable result",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    target = Path(args.map) if args.map else PERMISSION_PATH

    try:
        current = _load_map(target)
        raw = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        entry = _extract_entry_with_permission_block(raw, args.strategy)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return _refuse("EVIDENCE_OR_MAP_UNREADABLE", str(exc))

    if entry.get(EVIDENCE_SCHEMA_KEY) != EVIDENCE_SCHEMA_V2:
        return _refuse("EVIDENCE_SCHEMA_V2_REQUIRED")

    trades = entry.pop("trade_list", None)
    if trades is not None:
        if not isinstance(trades, list):
            return _refuse("TRADE_LIST_MALFORMED")
        computed = trade_list_sha256(trades)
        declared = entry.get(TRADE_LIST_HASH_KEY)
        if declared is not None and declared != computed:
            return _refuse("TRADE_LIST_HASH_MISMATCH")
        entry[TRADE_LIST_HASH_KEY] = computed

    if not entry.get(TRADE_LIST_HASH_KEY):
        return _refuse("TRADE_LIST_HASH_REQUIRED")

    if args.strategy in current["strategies"] and not args.replace:
        return _refuse("STRATEGY_ALREADY_ADMITTED", "pass --replace to re-admit")

    other = _dedup_conflict(entry, current, args.strategy)
    if other:
        return _refuse("DUPLICATE_TRADE_LIST", f"already used by {other}")

    now = datetime.now(timezone.utc).isoformat()
    entry.setdefault("source", "scripts/promote_strategy.py")
    entry["evidence_path"] = str(Path(args.evidence).resolve())
    entry["promoted_at"] = now

    # --- Symbol scope handling -------------------------------------------------
    # If evidence already declares symbols, validate them.
    existing_symbols = entry.get(SYMBOL_SCOPE_KEY)
    canonical_existing: Optional[list[str]] = None
    if existing_symbols is not None:
        # Must be a list of strings.
        if not isinstance(existing_symbols, list) or not all(isinstance(s, str) for s in existing_symbols):
            return _refuse("SYMBOL_SCOPE_MALFORMED")
        # Canonicalize to ensure consistency.
        canonical_existing = _canonical_symbol_list(existing_symbols)
        if canonical_existing is None:
            return _refuse("SYMBOL_SCOPE_MALFORMED")
        entry[SYMBOL_SCOPE_KEY] = canonical_existing

    # Apply CLI symbols if supplied.
    if args.symbols is not None:
        requested = [s.strip() for s in args.symbols.split(",") if s.strip()]
        if not requested:
            return _refuse("SYMBOLS_MALFORMED")
        canonical_requested = _canonical_symbol_list(requested)
        if canonical_requested is None:
            return _refuse("SYMBOLS_MALFORMED")
        if canonical_existing is not None and set(canonical_existing) != set(canonical_requested):
            return _refuse("SYMBOL_SCOPE_CONFLICT")
        entry[SYMBOL_SCOPE_KEY] = canonical_requested

    candidate = copy.deepcopy(current)
    candidate["strategies"][args.strategy] = entry

    # Ensure entry contains symbols before evaluation (gate may require it).
    symbols = entry.get(SYMBOL_SCOPE_KEY)
    if symbols is not None:
        # Pass first symbol to enforce scope membership; if none, gate skips.
        eval_symbol = symbols[0] if symbols else None
        verdict = evaluate_permission(
            TradingPermission(True, "EVIDENCE_LOADED", evidence=candidate),
            args.strategy,
            symbol=eval_symbol,
        )
    else:
        verdict = evaluate_permission(
            TradingPermission(True, "EVIDENCE_LOADED", evidence=candidate),
            args.strategy,
        )
    if not verdict.allowed:
        return _refuse(verdict.reason)

    result = {
        "strategy": args.strategy,
        "reason": verdict.reason,
        "oos_profit_factor": verdict.oos_profit_factor,
        "oos_trades": verdict.oos_trades,
        "trade_list_sha256": entry.get(TRADE_LIST_HASH_KEY),
        "map": str(target),
        "written": bool(args.yes),
    }
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            f"{'WROTE' if args.yes else 'DRY RUN'}: {args.strategy} "
            f"PF={verdict.oos_profit_factor} n={verdict.oos_trades} "
            f"hash={result['trade_list_sha256']}"
        )

    if not args.yes:
        return 0

    try:
        if args.map:
            _atomic_write(Path(args.map), candidate)
        else:
            _atomic_write(PERMISSION_PATH, candidate)
    except OSError as exc:
        return _refuse("WRITE_FAILED", str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
