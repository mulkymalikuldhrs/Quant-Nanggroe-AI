"""SQLite sidecars must never be tracked by git.

`.gitignore` has ignored `*.db` for a long time. That rule does not match a
SQLite sidecar: the sidecar of `ticks.db` is `ticks.db-journal`, of
`data_cache.sqlite` it is `data_cache.sqlite-wal` / `-shm`. Because the suffix
does not end in `.db`, five live runtime artifacts were version-controlled:

    cache/data_cache.sqlite-wal
    cache/data_cache.sqlite-shm
    quant_nanggroe/data/evolution_journal.db-wal
    quant_nanggroe/data/evolution_journal.db-shm
    quant_nanggroe/data/ticks.db-journal

This is not cosmetic. A sidecar only means something next to its database.
`*.db` ignored the database itself, so a checkout received the journal and WAL
without the `.db` they belong to -- a hot journal that replays against a
database file that is not in the tree, or silently discarded by any SQLite
reader that finds no companion database. Worse, the tracked bytes churn on
every run (WAL mode is set at quant_nanggroe/data/cache.py:74 and
quant_nanggroe/engine/evolution/evolution_journal.py:93), so `git status` was
permanently dirty and a merge could resurrect a stale WAL over live state.

The fix is the ignore rules in `.gitignore` (the `*.db-*` / `*.sqlite-*` /
`*.sqlite3-*` family). This module pins the two properties that make it hold:
the sidecars are ignored, and the broad new patterns do not shadow real source
-- the same trap tests/test_launcher_consistency.py:234 guards for the Windows
device-name rules.

Delete this file when SQLite is no longer opened on any tracked path, i.e. when
`grep -rn "journal_mode=WAL" quant_nanggroe/` returns nothing.
"""

from __future__ import annotations

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent

# The artifacts that were actually tracked, discovered by
# `git ls-files | grep -E '\.(db|sqlite)(-(journal|wal|shm))?$'`.
KNOWN_SIDECARS = (
    "cache/data_cache.sqlite-wal",
    "cache/data_cache.sqlite-shm",
    "quant_nanggroe/data/evolution_journal.db-wal",
    "quant_nanggroe/data/evolution_journal.db-shm",
    "quant_nanggroe/data/ticks.db-journal",
)

# Real source that must survive any broad suffix rule. `data/cache.py` is here
# because it is the module that writes the two cache sidecars.
REAL_SOURCE = (
    "qna.py",
    "launch.sh",
    "launch.bat",
    "quant_nanggroe/data/cache.py",
    "quant_nanggroe/engine/evolution/evolution_journal.py",
    "quant_nanggroe/engine/execution/builder.py",
    "scripts/reachability.py",
    "dashboard/src/app/page.tsx",
)


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _is_ignored(rel: str) -> bool:
    """`git check-ignore --no-index` also judges untracked files, which is the
    case that matters: the whole point is that these artifacts are untracked,
    so an index-only query would answer about the wrong state."""
    return _git("check-ignore", "-q", "--no-index", "--", rel).returncode == 0


def test_no_sqlite_sidecar_is_tracked():
    """`git ls-files` must not list any `-journal`/`-wal`/`-shm` companion.

    Discovery-based rather than pinned to KNOWN_SIDECARS, so a seventh
    sidecar appearing later is caught instead of silently joining the set.
    """
    result = _git("ls-files", "-z")
    assert result.returncode == 0, result.stderr
    tracked = {p for p in result.stdout.split("\0") if p}
    offenders = {p for p in tracked if p.endswith(("-journal", "-wal", "-shm"))}
    assert not offenders, (
        "SQLite sidecars are runtime state, not fixtures, and they must not be "
        f"in the index: {sorted(offenders)}. Add the matching ignore rule and "
        "`git rm --cached` them (the files stay on disk)."
    )


def test_the_sidecars_that_were_tracked_are_now_ignored():
    """The concrete regression: all five artifacts must be ignored.

    Asserting the *named* set as well as the discovered one is deliberate. The
    discovery test above proves the index is clean today; this one names what
    broke, so the failure message identifies the defect instead of printing an
    empty-vs-set diff.
    """
    not_ignored = [rel for rel in KNOWN_SIDECARS if not _is_ignored(rel)]
    assert not not_ignored, (
        "these SQLite sidecars are not ignored by .gitignore; they were tracked "
        f"and will be re-added by any `git add`: {not_ignored}"
    )


def test_the_sidecar_rules_do_not_shadow_real_source():
    """`*.db-*` style patterns must not swallow a `.py`/`.tsx`/`.sh` file.

    The wildcard ends in a suffix, so this should hold by inspection -- but
    `.gitignore` is edited by hand and a `*.db*` typo would silently untrack
    real modules, which is the failure mode tests/test_launcher_consistency.py
    exists for. Checked with --no-index so it is the RULE under test, not the
    current index contents.
    """
    shadowed = [rel for rel in REAL_SOURCE if _is_ignored(rel)]
    assert not shadowed, f"real source is being shadowed by .gitignore: {shadowed}"
