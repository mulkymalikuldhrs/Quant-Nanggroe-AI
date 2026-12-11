#!/usr/bin/env python3
"""Admission Evidence Gate — verifies trading_permission.json against evidence and registry.

Exit codes: 0 clean, 1 violations found, 2 bad usage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
DATA_DIR = REPO / "data"
PLAN_REPORTS_DIR = REPO / "plan" / "reports"


class Violation(Exception):
    """Gate violation with structured details."""

    def __init__(
        self,
        code: str,
        message: str,
        strategy_id: str | None = None,
        expected: Any = None,
        actual: Any = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.strategy_id = strategy_id
        self.expected = expected
        self.actual = actual


def find_evidence_file(evidence_path: str) -> Path | None:
    """Resolve evidence file path from ledger reference."""
    # First try the literal path (may be absolute from another machine)
    p = Path(evidence_path)
    if p.exists():
        return p

    # Try filename in data/
    name = p.name
    for search_dir in (DATA_DIR, PLAN_REPORTS_DIR):
        candidate = search_dir / name
        if candidate.exists():
            return candidate

    # Try recursive search in data/
    for candidate in DATA_DIR.rglob(name):
        if candidate.is_file():
            return candidate

    # Try recursive search in plan/reports/
    for candidate in PLAN_REPORTS_DIR.rglob(name):
        if candidate.is_file():
            return candidate

    return None


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 of file contents."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def load_ledger() -> dict:
    """Load trading_permission.json ledger."""
    ledger_path = DATA_DIR / "trading_permission.json"
    if not ledger_path.exists():
        raise Violation("LEDGER_MISSING", f"Ledger not found: {ledger_path}")
    with open(ledger_path, "r", encoding="utf-8") as f:
        return json.load(f)


def check_registry_import() -> tuple[bool, str | None]:
    """Try to import StrategyRegistry and create_strategy.

    Returns (success, error_message). Does not raise on failure.
    """
    try:
        # Guard the import so gate works on broken tree
        import importlib

        # Try the package-level public API (quant_nanggroe.engine.strategies)
        spec = importlib.util.find_spec("quant_nanggroe.engine.strategies")
        if spec is None:
            return False, "quant_nanggroe.engine.strategies not found"

        strategies_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(strategies_module)

        # Verify create_strategy exists
        if not hasattr(strategies_module, "create_strategy"):
            return False, "create_strategy not found in strategies module"

        # Verify list_strategies exists
        if not hasattr(strategies_module, "list_strategies"):
            return False, "list_strategies not found in strategies module"

        return True, None
    except Exception as e:
        return False, f"Registry import failed: {e}"


def is_strategy_registered(strategy_id: str) -> tuple[bool, str | None]:
    """Check if strategy_id is registered in the engine registry.

    Returns (is_registered, error_message). Does not raise on failure.
    """
    try:
        import importlib

        spec = importlib.util.find_spec("quant_nanggroe.engine.strategies")
        if spec is None:
            return False, "Strategies module not found"

        strategies_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(strategies_module)

        # Use list_strategies() to get all registered (package-level API)
        strategies = strategies_module.list_strategies()
        if strategy_id in strategies:
            return True, None

        # Also try create_strategy as a secondary check
        instance = strategies_module.create_strategy(strategy_id)
        if instance is not None:
            return True, None

        return False, f"Strategy '{strategy_id}' not found in registry"
    except Exception as e:
        return False, f"Registry lookup failed: {e}"


def compare_values(
    ledger_val: Any, evidence_val: Any, field: str, strategy_id: str, tolerance: float = 1e-6
) -> Violation | None:
    """Compare ledger value with evidence value."""
    if ledger_val is None and evidence_val is None:
        return None
    if ledger_val is None or evidence_val is None:
        return Violation(
            "FIELD_MISMATCH",
            f"{strategy_id}: {field} missing in one source",
            strategy_id=strategy_id,
            expected=evidence_val,
            actual=ledger_val,
        )

    # For floats, use tolerance
    if isinstance(ledger_val, float) and isinstance(evidence_val, float):
        if abs(ledger_val - evidence_val) > tolerance:
            return Violation(
                "FIELD_MISMATCH",
                f"{strategy_id}: {field} mismatch (ledger={ledger_val}, evidence={evidence_val})",
                strategy_id=strategy_id,
                expected=evidence_val,
                actual=ledger_val,
            )
    elif ledger_val != evidence_val:
        return Violation(
            "FIELD_MISMATCH",
            f"{strategy_id}: {field} mismatch (ledger={ledger_val}, evidence={evidence_val})",
            strategy_id=strategy_id,
            expected=evidence_val,
            actual=ledger_val,
        )
    return None


def validate_strategy(strategy_id: str, strategy_data: dict, ledger_sha256_map: dict) -> list[Violation]:
    """Validate a single admitted strategy against its evidence and registry."""
    violations = []

    evidence_path = strategy_data.get("evidence_path")
    if not evidence_path:
        violations.append(
            Violation("NO_EVIDENCE_PATH", f"{strategy_id}: no evidence_path in ledger", strategy_id=strategy_id)
        )
        return violations

    evidence_file = find_evidence_file(evidence_path)
    if evidence_file is None:
        violations.append(
            Violation(
                "EVIDENCE_NOT_FOUND",
                f"{strategy_id}: evidence file not found: {evidence_path}",
                strategy_id=strategy_id,
            )
        )
        return violations

    # Load evidence file
    try:
        with open(evidence_file, "r", encoding="utf-8") as f:
            evidence = json.load(f)
    except Exception as e:
        violations.append(
            Violation(
                "EVIDENCE_READ_ERROR",
                f"{strategy_id}: failed to read evidence {evidence_file}: {e}",
                strategy_id=strategy_id,
            )
        )
        return violations

    # Compare key fields
    fields_to_compare = [
        ("oos_trades", "oos_trades", "trades"),
        ("oos_profit_factor", "oos_profit_factor", "net_pf"),
        ("oos_profit_factor_gross", "oos_profit_factor_gross", "gross_pf"),
        ("wf_purge_bars", "wf_purge_bars", "purge_bars"),
        ("wf_embargo_bars", "wf_embargo_bars", "embargo_bars"),
        ("deflated_sharpe_ratio", "deflated_sharpe_ratio", "dsr"),
        ("pbo", "pbo", "pbo"),
    ]

    for ledger_key, evidence_key, label in fields_to_compare:
        ledger_val = strategy_data.get(ledger_key)
        evidence_val = evidence.get(evidence_key)
        v = compare_values(ledger_val, evidence_val, label, strategy_id)
        if v:
            violations.append(v)

    # Compare trade_list_sha256
    ledger_sha = strategy_data.get("trade_list_sha256")
    if ledger_sha:
        evidence_sha = evidence.get("trade_list_sha256")
        if evidence_sha:
            v = compare_values(ledger_sha, evidence_sha, "trade_list_sha256", strategy_id)
            if v:
                violations.append(v)
        else:
            # Compute from evidence file if trade_list present
            trade_list = evidence.get("trade_list") or evidence.get("trades")
            if trade_list:
                computed_sha = hashlib.sha256(json.dumps(trade_list, sort_keys=True).encode()).hexdigest()
                v = compare_values(ledger_sha, computed_sha, "trade_list_sha256", strategy_id)
                if v:
                    violations.append(v)

    # Track sha256 for duplicate detection
    if ledger_sha:
        if ledger_sha in ledger_sha256_map:
            violations.append(
                Violation(
                    "DUPLICATE_SHA256",
                    f"{strategy_id}: shares trade_list_sha256 {ledger_sha[:16]}... with {ledger_sha256_map[ledger_sha]}",
                    strategy_id=strategy_id,
                    expected="unique sha256",
                    actual=f"shared with {ledger_sha256_map[ledger_sha]}",
                )
            )
        else:
            ledger_sha256_map[ledger_sha] = strategy_id

    return violations


def run_gate(max_report: int | None = None, json_output: bool = False) -> tuple[bool, list[Violation], str]:
    """Run the admission evidence gate.

    Returns (success, violations, report_text).
    """
    all_violations: list[Violation] = []
    report_lines: list[str] = []

    # 1. Load ledger
    try:
        ledger = load_ledger()
    except Violation as e:
        all_violations.append(e)
        return False, all_violations, str(e)

    strategies = ledger.get("strategies", {})
    if not strategies:
        report_lines.append("No strategies in ledger.")
        return True, [], "\n".join(report_lines)

    report_lines.append(f"Admission Evidence Gate — checking {len(strategies)} admitted strategy(s)")
    report_lines.append(f"Ledger: data/trading_permission.json (version {ledger.get('version', '?')})")
    report_lines.append("")

    # 2. Check registry import
    registry_ok, registry_err = check_registry_import()
    if not registry_ok:
        v = Violation("REGISTRY_IMPORT_FAILED", f"Registry import broken: {registry_err}")
        all_violations.append(v)
        report_lines.append(f"REGISTRY IMPORT FAILED: {registry_err}")
        report_lines.append("")

    # 3. Validate each strategy
    sha256_map: dict[str, str] = {}
    for strategy_id, strategy_data in strategies.items():
        report_lines.append(f"--- {strategy_id} ---")

        # Check registry registration
        if registry_ok:
            registered, reg_err = is_strategy_registered(strategy_id)
            if not registered:
                v = Violation(
                    "UNREGISTERED_STRATEGY",
                    f"{strategy_id}: not registered in engine StrategyRegistry ({reg_err})",
                    strategy_id=strategy_id,
                )
                all_violations.append(v)
                report_lines.append(f"  UNREGISTERED: {reg_err}")
            else:
                report_lines.append("  Registered: OK")
        else:
            report_lines.append("  Registry check SKIPPED (import failed)")

        # Validate against evidence
        violations = validate_strategy(strategy_id, strategy_data, sha256_map)
        for v in violations:
            all_violations.append(v)
            report_lines.append(f"  VIOLATION [{v.code}]: {v.message}")

        # No "PASSED" line here: per-strategy violations and the
        # UNREGISTERED_STRATEGY violation are already in all_violations, and
        # the summary below is the authoritative verdict. The previous
        # `not violations and (registry_ok or True)` printed PASSED for a
        # strategy that had just failed the registry check.

        report_lines.append("")

    # 4. Summary
    report_lines.append("=" * 60)
    if all_violations:
        report_lines.append(f"FAIL — {len(all_violations)} violation(s) found")
        for v in all_violations[:max_report] if max_report else all_violations:
            report_lines.append(f"  [{v.code}] {v.message}")
        if max_report and len(all_violations) > max_report:
            report_lines.append(f"  ... and {len(all_violations) - max_report} more")
    else:
        report_lines.append("PASS — all admitted strategies match evidence and registry")

    report_text = "\n".join(report_lines)

    if json_output:
        return (
            len(all_violations) == 0,
            all_violations,
            json.dumps(
                {
                    "success": len(all_violations) == 0,
                    "violations": [
                        {
                            "code": v.code,
                            "message": v.message,
                            "strategy_id": v.strategy_id,
                            "expected": v.expected,
                            "actual": v.actual,
                        }
                        for v in all_violations
                    ],
                },
                indent=2,
            ),
        )

    return len(all_violations) == 0, all_violations, report_text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    ap.add_argument("--max-report", type=int, default=None, help="Limit violations in text report")
    ap.add_argument("--quiet", action="store_true", help="Only print summary line")
    args = ap.parse_args()

    success, violations, report = run_gate(max_report=args.max_report, json_output=args.json)

    if args.quiet:
        status = "PASS" if success else "FAIL"
        print(f"permission_evidence_gate: {status} ({len(violations)} violations)")
    else:
        print(report)

    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())