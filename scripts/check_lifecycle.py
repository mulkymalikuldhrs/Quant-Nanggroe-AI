#!/usr/bin/env python
"""Check that every registered strategy has an admission stage.

``StrategyRegistry.list_strategies()`` answers "which classes exist". The
lifecycle ledger (``paper_state/strategy_registry.json``) answers "which
admission stage each strategy is allowed to occupy". A class with no ledger
entry has no stage, so no evidence requirement applies to it — that is the gap
this check closes.

Usage:
    python scripts/check_lifecycle.py                 # report gaps, exit 1 if any
    python scripts/check_lifecycle.py --seed-candidates
                                                      # admit missing classes at
                                                      # CANDIDATE, then report

Seeding only ever *admits* (CANDIDATE, one-shot). It never transitions, never
carries GateEvidence, and never promotes: promotion remains a reviewed act.
Exit codes: 0 every strategy has a stage, 1 gaps remain, 2 usage/plan error.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.strategies.registry import (  # noqa: E402
    LifecycleStage,
    StrategyLifecycleRegistry,
    list_strategies,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-candidates", action="store_true",
                        help="admit classes with no ledger entry at CANDIDATE")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args()

    names = sorted(list_strategies())
    ledger = StrategyLifecycleRegistry()
    snapshot = ledger.snapshot()

    missing = [n for n in names if n not in snapshot]
    extra = sorted(set(snapshot) - set(names))

    if args.seed_candidates and missing:
        for name in missing:
            ledger.admit(name, reason="seed-candidates: registered class without an admission stage (T4.5)")
        snapshot = ledger.snapshot()
        missing = [n for n in names if n not in snapshot]

    by_stage: dict[str, int] = {}
    for name in names:
        stage = snapshot.get(name)
        key = stage.value if isinstance(stage, LifecycleStage) else "missing"
        by_stage[key] = by_stage.get(key, 0) + 1

    if args.json:
        import json as _json
        print(_json.dumps({"registered": len(names), "by_stage": by_stage,
                           "missing": missing, "ledger_only": extra,
                           "path": str(ledger.path)}, indent=2))
    else:
        print(f"registry: {len(names)} strategy class(es)")
        print(f"ledger:   {ledger.path}")
        for stage, count in sorted(by_stage.items()):
            print(f"  {stage:<12} {count}")
        if extra:
            print(f"  ledger-only (no registered class): {extra}")
        if missing:
            print(f"MISSING STAGE ({len(missing)}): {missing[:10]}{' ...' if len(missing) > 10 else ''}")
            print("LIFECYCLE CHECK: FAIL")
            return 1
    print("LIFECYCLE CHECK: PASS — 0 missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
