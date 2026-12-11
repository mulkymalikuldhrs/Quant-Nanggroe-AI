#!/usr/bin/env python3
"""Audit walk_forward_registry.json for dead/archive entries."""
import json
from pathlib import Path

f = Path("data/walk_forward_registry.json")
d = json.loads(f.read_text())

print(f"Total strategies in WF registry: {len(d)}")

# Find archive strategies
archive = [k for k in d if k.startswith("archive_")]
print(f"Archive strategies: {len(archive)}")

# Find strategies with empty oos_sharpes
empty_oos = []
for strat, entry in d.items():
    oos = entry.get("oos_sharpes", [])
    if not oos or all(s == 0 for s in oos):
        empty_oos.append(strat)

print(f"Strategies with empty/zero oos_sharpes: {len(empty_oos)}")
for s in sorted(empty_oos):
    oos = d[s].get("oos_sharpes", [])
    print(f"  {s} | oos_sharpes: {oos}")

# Find strategies with status KILLED or disabled
killed = []
for strat, entry in d.items():
    status = entry.get("status", "")
    if status in ("KILLED", "disabled", "archived"):
        killed.append(strat)

print(f"\nStrategies with KILLED/disabled/archived status: {len(killed)}")
for s in sorted(killed):
    print(f"  {s} | status: {d[s].get('status')}")
