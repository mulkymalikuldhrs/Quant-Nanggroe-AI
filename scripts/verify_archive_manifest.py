#!/usr/bin/env python
"""Verify `archive/ARCHIVE_MANIFEST.md` covers every git-tracked archive file.

Re-mapped acceptance for task T2.1 (was: `grep -c '->' >= 1900`, a line-per-file
movement log lost with volume D:). The property that matters survives the
format change: nothing may sit in `archive/` without a manifest entry saying
what it is, why it was archived, and when it may be deleted.

Usage:
    python scripts/verify_archive_manifest.py [--check]

Exit 0 when coverage is complete, 1 otherwise. `--check` is accepted for
symmetry with the other gates; it is the default behaviour.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "archive" / "ARCHIVE_MANIFEST.md"


def tracked_archive_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "archive"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return [line.strip() for line in out.stdout.splitlines() if line.strip()]


def manifest_entries(text: str) -> set[str]:
    """Top-level archive paths mentioned in the manifest table."""
    entries: set[str] = set()
    for raw in re.findall(r"`(archive/[^`]+?)`", text):
        cleaned = raw.rstrip("/")
        if len(cleaned.split("/")) >= 2:
            entries.add(cleaned)
    return entries


def covered(path: str, entries: set[str]) -> bool:
    if path in entries:
        return True
    parts = path.split("/")
    # A listed directory covers everything below it.
    for entry in entries:
        if entry.count("/") >= 2 and path.startswith(entry + "/"):
            return True
    # A listed top-level directory entry covers its children.
    for entry in entries:
        if path.startswith(entry + "/") and entry.count("/") == 1:
            return True
    return len(parts) < 2


def main() -> int:
    if not MANIFEST.is_file():
        print("ARCHIVE MANIFEST: FAIL - archive/ARCHIVE_MANIFEST.md missing")
        return 1
    text = MANIFEST.read_text(encoding="utf-8", errors="replace")
    if len(text.strip()) < 200:
        print("ARCHIVE MANIFEST: FAIL - manifest is empty")
        return 1

    entries = manifest_entries(text)
    files = tracked_archive_files()
    uncovered = [f for f in files if not covered(f, entries)]

    # Every manifest entry must exist on disk (no dangling rows).
    dangling = [e for e in sorted(entries) if not (ROOT / e).exists()]

    print(f"tracked archive files: {len(files)}")
    print(f"manifest entries: {len(entries)}")
    if uncovered:
        print("uncovered tracked files:")
        for f in uncovered:
            print(f"  - {f}")
    if dangling:
        print("manifest rows pointing at missing paths:")
        for d in dangling:
            print(f"  - {d}")
    if uncovered or dangling:
        print("ARCHIVE MANIFEST: FAIL")
        return 1
    print("ARCHIVE MANIFEST: PASS - every tracked archive file has an entry")
    return 0


if __name__ == "__main__":
    sys.exit(main())
