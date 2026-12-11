"""The root-file allowlist in ``docs/REPO_LAYOUT.md`` must match git.

T1b.1 asks for an allowlist and a manifest. The live working directory also
contains untracked and gitignored runtime files (venvs, caches, logs), so a
literal ``ls`` comparison cannot be empty. The property that matters is that
the set of files **tracked at the repository root** is intentional: adding a
new root file requires updating the allowlist, and deleting a tracked root file
without updating it fails too.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "docs" / "REPO_LAYOUT.md"
MANIFEST = ROOT / "archive" / "REPO_CLEANUP_MANIFEST.md"

_ROOT_BLOCK = re.compile(
    r"Root files tracked by git \((\d+)\):\*\*(.*?)\n\n",
    re.DOTALL,
)


def tracked_root_files() -> set[str]:
    """Root files git tracks *and* that still exist in this worktree.

    An unstaged deletion (`` D .env.template``) stays in the index until it is
    committed, but the file is gone. The allowlist describes the live root, so
    a deleted file must not keep it failing.
    """
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return {
        line
        for line in result.stdout.splitlines()
        if line and "/" not in line and (ROOT / line).exists()
    }


def documented_allowlist() -> tuple[int, set[str]]:
    text = LAYOUT.read_text(encoding="utf-8")
    match = _ROOT_BLOCK.search(text)
    assert match, "docs/REPO_LAYOUT.md has no 'Root files tracked by git' block"
    declared = int(match.group(1))
    entries = set(re.findall(r"`([^`]+)`", match.group(2)))
    return declared, entries


def allowlist_diff(entries: set[str], tracked: set[str]) -> dict[str, set[str]]:
    return {
        "untracked_in_allowlist": entries - tracked,
        "tracked_but_unlisted": tracked - entries,
    }


def test_layout_and_manifest_exist():
    assert LAYOUT.is_file()
    assert MANIFEST.is_file()


def test_documented_allowlist_matches_tracked_root_files():
    declared, entries = documented_allowlist()
    tracked = tracked_root_files()
    assert declared == len(entries), (
        f"REPO_LAYOUT declares {declared} root files but lists {len(entries)}"
    )
    diff = allowlist_diff(entries, tracked)
    assert diff == {"untracked_in_allowlist": set(), "tracked_but_unlisted": set()}, diff


def test_new_tracked_root_file_is_detected():
    _, entries = documented_allowlist()
    tracked = tracked_root_files() | {"NEW_ROOT_FILE.md"}
    diff = allowlist_diff(entries, tracked)
    assert diff["tracked_but_unlisted"] == {"NEW_ROOT_FILE.md"}
