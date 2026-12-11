#!/usr/bin/env python3
"""Purge dead archive entries from walk_forward_registry.json.

Archive entries are research leftovers, not lifecycle state, so this only
touches registry keys prefixed ``archive_``. It writes a timestamped backup
before mutating and refuses to run without ``--confirm``.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "data" / "walk_forward_registry.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    del args

    if not REGISTRY.is_file():
        print(f"REFUSED: registry not found at {REGISTRY}", file=sys.stderr)
        return 1
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        print("REFUSED: registry is not a JSON object", file=sys.stderr)
        return 1

    before = len(data)
    archive_keys = [k for k in data if k.startswith("archive_")]
    for key in archive_keys:
        del data[key]

    backup = REGISTRY.with_suffix(f".json.bak-{int(time.time())}")
    backup.write_bytes(REGISTRY.read_bytes())
    tmp = REGISTRY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(REGISTRY)

    after = len(data)
    print(f"Purged {before - after} archive entries ({before} -> {after})")
    print(f"Backup: {backup}")
    live_with_data = sum(
        1 for v in data.values()
        if isinstance(v, dict) and isinstance(v.get("oos_sharpes", []), list) and v["oos_sharpes"]
    )
    print(f"Live strategies with WF data: {live_with_data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
