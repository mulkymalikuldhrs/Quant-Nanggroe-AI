#!/usr/bin/env python
"""Enforce the §51 OK/ERROR counterpart rule for categorized loggers.

A module that obtains a logger through ``get_logger(...)`` must emit both an
``ok`` and an ``error`` (or ``timeout``, which is an error status) call. The
rule is deliberately scoped to categorized loggers: legacy stdlib
``logger.error`` calls cannot produce ``.../OK`` files and are tracked
separately, not silently blessed here.

Exit 1 on any violation. Usage:
    .venv/Scripts/python.exe scripts/log_coverage.py [paths...]
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_PATHS = ["quant_nanggroe", "qna.py"]


def _categorized_aliases(tree: ast.AST) -> set[str]:
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        name = func.id if isinstance(func, ast.Name) else ""
        if name != "get_logger":
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                aliases.add(target.id)
    return aliases


def scan_file(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError) as exc:
        return [f"{path}: cannot parse: {exc}"]
    aliases = _categorized_aliases(tree)
    if not aliases:
        return []
    found: dict[str, int] = {"ok": 0, "error": 0}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        receiver = node.func.value
        if not isinstance(receiver, ast.Name) or receiver.id not in aliases:
            continue
        if node.func.attr == "ok":
            found["ok"] += 1
        elif node.func.attr in {"error", "timeout"}:
            found["error"] += 1
    problems: list[str] = []
    if found["ok"] == 0:
        problems.append(f"{path}: categorized logger has no ok() call")
    if found["error"] == 0:
        problems.append(f"{path}: categorized logger has no error()/timeout() call")
    return problems


def iter_targets(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute():
            path = REPO / path
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files.extend(
                p for p in sorted(path.rglob("*.py"))
                if "__pycache__" not in p.parts
            )
        else:
            files.append(path)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", default=DEFAULT_PATHS)
    args = parser.parse_args(argv)
    problems: list[str] = []
    scanned = 0
    for path in iter_targets(args.paths):
        if not path.exists():
            problems.append(f"{path}: missing")
            continue
        scanned += 1
        problems.extend(scan_file(path))
    if problems:
        print("log coverage: FAIL")
        for problem in problems:
            print(f"  {problem}")
        return 1
    print(f"log coverage: PASS ({scanned} Python files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
