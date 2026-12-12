#!/usr/bin/env python3
"""Order-send path gate: only allowlisted files may contain raw order_send calls.

WHY THIS EXISTS
Every broker order must travel the one ExecutionManager path so that sizing,
risk gating and journaling cannot be skipped. A new direct `order_send` call
compiles fine and trades without those steps, so the rule needs a gate.

WHAT IS SCANNED
Only files git tracks. Untracked scratch, virtualenvs, test temp trees and the
archive are out of scope: a gate that walks the filesystem fails on whatever a
concurrent pytest run left behind, which makes it noise instead of a signal.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP_PARTS = frozenset({
    "tests", "archive", "data", "logs", "backups", "cache", "results",
    "audit_evidence", "paper_state", "graphify-out", "electron-app",
    "node_modules", "_attic",
})
ALLOWED = {}


def _tracked_python_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout
    files = [p for p in out.split("\0") if p]
    return [p for p in files if not (SKIP_PARTS & set(Path(p).parts))]


def _is_order_send(call):
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr == "order_send"
    return isinstance(func, ast.Name) and func.id == "order_send"


def main() -> int:
    found = {}
    unparsable = []
    for relative in _tracked_python_files():
        path = REPO / relative
        if not path.is_file():
            # Index entries include paths deleted in the working tree; a file
            # not on disk contributes no call sites to the shipped tree.
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            unparsable.append(relative)
            continue
        count = sum(1 for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and _is_order_send(node))
        if count:
            found[relative] = count
    if unparsable:
        print("ORDER_SEND GATE: FAIL - unparsable tracked files: " + ", ".join(unparsable))
        return 1
    if found != ALLOWED:
        print("ORDER_SEND GATE: FAIL - raw order_send call sites changed")
        print(f"  found: {found}")
        print(f"  allowed: {ALLOWED}")
        return 1
    print("ORDER_SEND GATE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
