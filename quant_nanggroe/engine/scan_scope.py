"""Canonical scope for any repository-wide scan.

WHY THIS EXISTS
---------------
A repo-wide walk that does not pin its scope reports wrong numbers confidently.
That is not hypothetical here: `docs/_attic/` held a full earlier copy of the
codebase (1,168 files, 502 .py) plus 3,864 build artifacts, and any tool that
walked it counted roughly **double** the real tree. Its own README recorded that
orphan modules were reported as 464 in one audit and 542 in another, and file
totals as 3,750 versus 4,764 -- with neither auditor at fault. The scope was
never pinned.

The same class of error appeared in this session: an inventory reported 18,079
Python files because it had walked `archive/` and `docs/_attic/`.

So the exclusion list lives in ONE place, and every counting tool imports it
instead of writing its own. A tool that needs a different scope passes
`extra_skip` explicitly, which makes the deviation visible in the call site
rather than hidden in a local set.

WHAT IS EXCLUDED, AND WHY
-------------------------
Never counted as live source:
  archive/                superseded strategies, kept in git deliberately
  docs/_attic/            a full earlier copy of the tree (removed 2026-10-02)
  docs/_work/             scratch
Never counted as source at all:
  .git .venv .tmp-ll-venv node_modules .next dist build out
  __pycache__ .mypy_cache .pytest_cache .ruff_cache
  graphify-out            regenerated AST cache, hook-owned
  logs backups results paper_state cache
Never counted as strategy source:
  .audit-memory .neuralmemory

Deliberately NOT excluded: `quant_nanggroe/data`, `data`, `config`. They hold
runtime and configuration state that real code reads. A scan that hides them
cannot answer "is the account policy wired to the account file?".
"""

from __future__ import annotations

from pathlib import Path

#: Directory names never descended into during a repository-wide scan.
SKIP_DIRS: frozenset[str] = frozenset({
    # version control and environments
    ".git", ".venv", ".tmp-ll-venv", "venv", "env",
    "node_modules", ".next", "dist", "build", "out", ".nuxt",
    # python/tool caches
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".eggs",
    "*.egg-info",
    # superseded copies of the tree -- the double-count hazard
    "archive", "_attic", "_work",
    # generated caches
    "graphify-out",
    # runtime state, not source
    "logs", "backups", "results", "paper_state", "cache",
    # Agent memory stores. `.neuralmemory` was removed 2026-10-02; it stays in
    # the list so a regenerated one is still excluded rather than re-counted.
    ".audit-memory", ".neuralmemory",
})

#: File suffixes that are never source, whatever directory they sit in.
SKIP_SUFFIXES: frozenset[str] = frozenset({
    ".pyc", ".pyo", ".pyd", ".so", ".map", ".tsbuildinfo",
    ".lock", ".log", ".db-wal", ".db-shm",
    # Compiled frontend output. `.js` is excluded, not just its `.map`: the attic
    # held 1,721 .js against 3,011 .ts, and counting emitted bundles as source is
    # how "how many Python files" becomes an unanswerable question.
    # A HAND-WRITTEN .js is skipped too, deliberately: this module answers "how
    # much live source is there", and hand-written JS lives in dashboard/src and
    # electron-app, which callers reach by explicit path rather than by walking.
    ".js", ".cjs", ".mjs", ".jsx",
})

#: Windows shell-quoting debris. `.gitignore` already matches these; a scan that
#: does not skip them reports files named "NUL;" or "EXISTS" as real.
DEBRIS_STEMS: frozenset[str] = frozenset({
    "nul", "exists", "echo", "if", "-p",
})


def should_skip_dir(name: str, extra_skip: frozenset[str] | set[str] = frozenset()) -> bool:
    """True when a directory with this basename must not be descended into."""
    return name in SKIP_DIRS or name in extra_skip


def should_skip_file(path: Path, extra_skip: frozenset[str] | set[str] = frozenset()) -> bool:
    """True when this file is not live source.

    `path` may be absolute or relative; only the name and parts are examined.
    """
    name = path.name
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    stem = name.split(".")[0].lower()
    if stem in DEBRIS_STEMS:
        return True
    return any(part in SKIP_DIRS or part in extra_skip for part in path.parts)


def walk_source(root: Path, extra_skip: frozenset[str] | set[str] = frozenset()):
    """Yield every live source file under `root`, honouring the shared scope.

    A directory is pruned as soon as its name matches, so `archive/` costs one
    stat rather than 1,073 file reads.
    """
    root = Path(root)
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = list(current.iterdir())
        except (OSError, PermissionError):
            continue
        for entry in entries:
            if entry.is_dir():
                if not should_skip_dir(entry.name, extra_skip):
                    stack.append(entry)
            elif entry.is_file() and not should_skip_file(entry, extra_skip):
                yield entry


def count_source(root: Path, extra_skip: frozenset[str] | set[str] = frozenset()) -> int:
    """Number of live source files under `root`. Pin the scope, then count."""
    return sum(1 for _ in walk_source(root, extra_skip))


__all__ = [
    "SKIP_DIRS", "SKIP_SUFFIXES", "DEBRIS_STEMS",
    "should_skip_dir", "should_skip_file", "walk_source", "count_source",
]
