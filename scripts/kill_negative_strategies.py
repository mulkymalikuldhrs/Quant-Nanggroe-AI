#!/usr/bin/env python3
"""Kill strategies that a named piece of attributable evidence condemns.

This script used to rewrite ``paper_state/strategy_lifecycle.json`` directly,
bypassing ``StrategyLifecycleManager`` and its attribution guard. A direct JSON
edit also skipped state_history, atomic persistence, and any check that the
negative edge belongs to the named strategy.

Now every kill goes through ``mark_killed``. Without ``--evidence`` the run is
refused: a bulk kill from a hand-written name list is not evidence.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--evidence",
        type=Path,
        help='JSON object: {"<strategy>": "<reason + evidence path>"}',
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.evidence is None:
        print(
            "REFUSED: no --evidence supplied. Killing strategies from a name "
            "list without attributable evidence is not permitted.",
            file=sys.stderr,
        )
        return 3

    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    if not isinstance(evidence, dict) or not evidence:
        print("REFUSED: evidence must be a non-empty object", file=sys.stderr)
        return 3

    manager = StrategyLifecycleManager()
    for name, reason in evidence.items():
        if not isinstance(reason, str) or not reason.strip():
            print(f"REFUSED {name}: empty reason", file=sys.stderr)
            continue
        if args.dry_run:
            print(f"WOULD KILL {name}: {reason}")
            continue
        manager.mark_killed(name, reason, attributable=True)
        print(f"KILLED {name}: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
