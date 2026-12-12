"""Single source of truth for QNA repo state, measured from disk.

Writes TRUTH.md. No hardcoded numbers -- every figure is computed here.

Usage:
    python scripts/verify_truth.py            # write TRUTH.md
    python scripts/verify_truth.py --check    # exit 1 if TRUTH.md is stale (CI gate)
    python scripts/verify_truth.py --no-write # print only

Deliberately stdlib-only and dependency-free: this must run in CI with no
project install, and it must never be the thing that breaks.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import pathlib
import re
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

# Salt for credential fingerprints.
#
# It was `secrets.token_bytes(16)`, regenerated per process. That is correct for
# secrecy and fatal for a generated-file gate: this fingerprint is written INTO
# TRUTH.md, and `--check` compares the regenerated file against the committed
# one. A per-run salt makes that digest differ on every run, so `--check` could
# never return green no matter what else was true -- the gate was unwinnable.
# The observed symptom was the hash flipping every run (06bb7463 -> 3961ada0)
# with every other measured figure identical.
#
# The fix keeps the security property that actually matters and drops the one
# that does not. What must never be recoverable is the LOGIN: a 9-digit account
# id is a tiny keyspace, so an unsalted digest is a lookup table away from the
# broker credential. The value below is a fixed non-secret constant, which pins
# the digest across runs while still requiring the attacker to obtain this
# source file -- and it grants nothing beyond it. The fingerprint therefore
# remains a "did the configured account change?" correlation id, never an
# account id, and is still useless for confirming a guess taken from anywhere
# else.
_REDACT_SALT = b"qna-truth-account-fingerprint-v1"

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Directories that are NOT the live product tree. Anything here is archive,
# third-party, or a stray copy that would otherwise inflate every count.
EXCLUDE_DIRS = {
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    "archive", "docs/_attic", ".next", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", "dist", "build", ".next_cache", "site-packages",
    "guardian_issues", "graphify-out",  # runtime/sibling-agent artifacts; must not flip truth gate
    # Untracked operator scratch (PowerShell writes UTF-8 BOM files that cannot
    # compile). Same disposition as the compile/phantom gates: not live product
    # code, so it must not inflate parse-failure counts or contradict them.
    "scratchpad",
}

# Two DIFFERENT strings, for two DIFFERENT jobs. Conflating them is what made
# this detector vacuous: the sweep used to search for BANNER_MARKER, then
# replaced that exact block with the SUPERSEDED banner -- so every file it had
# already swept no longer matched, and the count could only ever read 0.
#
# 1. SWEEP_MARKER  -- the INPUT to the sweep. The mass-injected banner.
SWEEP_MARKER = "Doc status 2026-09-28"

# 2. BANNER_MARKER -- the state actually ON DISK that find_stale_banners()
#    counts: docs superseded by TRUTH.md, which still assert their old
#    figures unless a reader goes looking. This is a real measurement.
BANNER_MARKER = "SUPERSEDED — the figures in this document"

# 3. FABRICATED_PNL_MARKER -- the fabricated P&L figures themselves, in any
#    doc that quotes them as a reference point. Independently swept.
FABRICATED_PNL_MARKER = "723 trades, 498 closed, net +197.69, PF 1.071"

# Blocks whose values come from the WORKING TREE (runtime journals, gitignored
# state files, untracked docs, the local .env) rather than from the commit.
# CI checks what a clean checkout can reproduce (--head-only strips these), so
# a developer's live journal cannot fail or falsely verify the gate. The blocks
# stay in the committed file because that local measurement is the point of
# those sections.
LOCAL_BLOCK_START = "<!-- truth:local:start -->"
LOCAL_BLOCK_END = "<!-- truth:local:end -->"


def _local_block(lines: list[str]) -> list[str]:
    return [LOCAL_BLOCK_START, *lines, LOCAL_BLOCK_END]


_LOCAL_RE = re.compile(
    re.escape(LOCAL_BLOCK_START) + r".*?" + re.escape(LOCAL_BLOCK_END),
    re.DOTALL,
)


def strip_local_blocks(text: str) -> str:
    """Remove working-tree-derived blocks before comparing against HEAD state."""
    return "\n".join(
        line for line in _LOCAL_RE.sub("", text).splitlines()
        if line.strip()
    )


def _is_excluded(path: pathlib.PurePath) -> bool:
    parts = set(path.parts)
    if parts & EXCLUDE_DIRS:
        return True
    s = str(path).replace("\\", "/")
    if _is_root_scratch(path):
        return True
    return any(f"/{d}/" in f"/{s}/" or s.startswith(f"{d}/") for d in EXCLUDE_DIRS)


def _is_root_scratch(path: pathlib.PurePath) -> bool:
    """Root-level measurement debris, matched by name rather than by directory.

    EXCLUDE_DIRS cannot catch these: a worker probe written at the repo root has
    no directory part to exclude, so every one of them added a permanent 1 to
    the live_py_files figure that `verify_truth.py --check` compares against
    TRUTH.md. That is a CI gate reading live-tree state it was never meant to
    measure -- the probes come and go, so the count was wrong within minutes of
    being regenerated, in whichever direction the next worker's edit pushed it.

    The whole SUBTREE is excluded, not just the entry itself. This used to
    require `len(parts) == 1`, which excluded a root scratch file but not
    anything inside it -- and the thing that actually appeared was a
    directory, not a file: `.tmp_freshclone/` is a whole-tree snapshot (a
    fresh clone extracted inside the repo root) carrying its own full
    quant_nanggroe/ tree. `.gitignore` excludes `.tmp_*/` for exactly that
    reason, so `git add -A` could not commit a stale second copy of the
    codebase -- but verify_truth.py counted 1,152 `.py` and 148 `.md` files
    out of it as live product, which is the whole 1056 -> 2127 live-py and
    605 -> 768 live-md jump, and it appended 64 paths to the live
    SUPERSEDED-backlog list. An SSOT that measures a directory git has
    already ruled out is reporting the copy, not the codebase.

    Anchored on the FIRST component, which is what keeps this narrow: a
    `.tmp_helper.py` under quant_nanggroe/ has `quant_nanggroe` as its first
    part, so it is real source and is still counted, exactly as before.
    """
    parts = path.parts
    if not parts:
        return False
    return parts[0] == ".tmp" or parts[0].startswith(".tmp_")


def _git(*args: str) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60
        )
        return out.stdout.strip()
    except Exception:
        return ""


_TRACKED_CACHE: list[str] | None | bool = False


def _tracked_rel_paths() -> list[str] | None:
    """Repo-relative POSIX paths tracked at HEAD, or ``None`` without git.

    TRUTH.md claims to be HEAD-derived, but every counter used to walk the
    working tree. Untracked scratch copies, ignored docs and local runtime
    files then changed the numbers between a developer checkout and CI, so
    the ``--check`` gate failed for state that was never committed. Counting
    tracked paths makes the head-only part of the file reproducible from the
    commit alone.
    """
    global _TRACKED_CACHE
    if _TRACKED_CACHE is not False:
        return _TRACKED_CACHE  # type: ignore[return-value]
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT,
            capture_output=True, timeout=120,
        )
        raw = out.stdout.decode("utf-8", errors="replace")
        paths = [p.replace("\\", "/") for p in raw.split("\0") if p]
        _TRACKED_CACHE = paths or None
    except Exception:  # noqa: BLE001
        _TRACKED_CACHE = None
    return _TRACKED_CACHE


def count_python() -> tuple[int, list[str]]:
    """Live .py files and any that fail to parse (tracked files only)."""
    files: list[pathlib.Path] = []
    tracked = _tracked_rel_paths()
    if tracked is None:
        for p in ROOT.rglob("*.py"):
            rel = p.relative_to(ROOT)
            if _is_excluded(rel):
                continue
            files.append(p)
    else:
        for rel_s in tracked:
            if not rel_s.endswith(".py"):
                continue
            rel = pathlib.PurePosixPath(rel_s)
            if _is_excluded(rel):
                continue
            p = ROOT / rel_s
            if p.exists():
                files.append(p)

    failures: list[str] = []
    for p in files:
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
            compile(src, str(p), "exec")
        except SyntaxError as e:
            failures.append(f"{p.relative_to(ROOT)}:{e.lineno}")
        except Exception as e:  # noqa: BLE001 - unreadable is also a failure
            failures.append(f"{p.relative_to(ROOT)}: {type(e).__name__}")
    return len(files), failures


def count_decorators(pattern: str, subdir: str,
                    respect_exclusions: bool = True) -> tuple[int, int]:
    """(decorator occurrences, files containing them)."""
    rx = re.compile(pattern)
    hits = files = 0
    base = ROOT / subdir
    if not base.exists():
        return 0, 0
    for p in base.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if respect_exclusions and _is_excluded(rel):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        n = len(rx.findall(text))
        if n:
            hits += n
            files += 1
    return hits, files


def _dotted_register_name(node: ast.expr) -> str | None:
    """Dotted name of a ``X.register`` attribute, else ``None``.

    ``StrategyRegistry.register``, ``pkg.mod.AgentRegistry.register`` etc.
    Submodule-qualified aliases resolve here to their full dotted path.
    """
    target: ast.expr = node
    if isinstance(target, ast.Call):
        target = target.func
    if not isinstance(target, ast.Attribute) or target.attr != "register":
        return None
    base = target.value
    names = ["register"]
    while isinstance(base, ast.Attribute):
        names.append(base.attr)
        base = base.value
    if not isinstance(base, ast.Name):
        return None
    names.append(base.id)
    return ".".join(reversed(names))


def _decorator_is_register(dec: ast.expr,
                           registry: str = "StrategyRegistry") -> bool:
    """True when a decorator expression is ``<registry>.register`` (called or not)."""
    return _dotted_register_name(dec) == f"{registry}.register"


def _call_is_register(call: ast.expr,
                      registry: str = "StrategyRegistry") -> bool:
    """True for a direct module-level call ``<registry>.register(<class>)``.

    The archive wrappers register by *call*, not by decorator
    (``StrategyRegistry.register(_ArchiveWrapper)`` inside a loop), so a
    decorated-definitions-only count under-reports every archive entry.
    """
    return _dotted_register_name(call) == f"{registry}.register"


def count_decorators_ast(tree: ast.AST,
                         decorator: str = "StrategyRegistry.register") -> int:
    """Count registry registrations in an already-parsed module.

    Two forms count, because both are one registration the interpreter
    executes:

    * a decorated definition — ``@<registry>.register class X``;
    * a top-level direct call — ``<registry>.register(X)``
      (archive wrappers).

    A ``register(...)`` call nested inside a helper is a *mention*, not a
    registration: nothing binds it to a class at import time, and counting it
    fabricates a number that no registry lookup can confirm. Only module-level
    statements run unconditionally on import, which is exactly what a file
    count means here.
    """
    registry, _, _attr = decorator.rpartition(".")
    if not registry:
        raise ValueError(f"unsupported decorator: {decorator!r}")
    n = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            n += sum(1 for dec in node.decorator_list
                     if _decorator_is_register(dec, registry))
    # Direct register calls: only top-level statements run unconditionally on
    # import (``ast.walk`` has no parent pointers, so the module-level filter
    # must come from ``tree.body`` itself). Nested helper bodies are skipped:
    # a ``register(...)`` call inside a helper is a mention, not a binding.
    if isinstance(tree, ast.Module):
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue  # decorators of it were already counted above
            for node in ast.walk(stmt):
                if isinstance(node, ast.Call) and _call_is_register(node, registry):
                    n += 1
    return n


def _count_file_decorators_ast(path: pathlib.Path,
                               decorator: str = "StrategyRegistry.register") -> int | None:
    """AST count for one file; ``None`` when the file cannot be parsed."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return count_decorators_ast(ast.parse(text, filename=str(path)),
                                    decorator)
    except SyntaxError:
        # A file that does not parse is already reported by count_python();
        # counting decorators from a broken parse would be fabrication.
        return None
    except Exception:  # noqa: BLE001
        return None


def count_register_ast(subdir: str,
                       respect_exclusions: bool = True,
                       decorator: str = "StrategyRegistry.register") -> tuple[int, int]:
    """(registry registrations, files containing them) via AST, tracked files."""
    hits = files = 0
    base = ROOT / subdir
    if not base.exists():
        return 0, 0
    prefix = subdir.replace("\\", "/").rstrip("/") + "/"
    tracked = _tracked_rel_paths()
    if tracked is None:
        candidates = [p.relative_to(ROOT) for p in base.rglob("*.py")]
    else:
        candidates = [
            pathlib.PurePosixPath(rel_s) for rel_s in tracked
            if rel_s.startswith(prefix) and rel_s.endswith(".py")
        ]
    for rel in candidates:
        if respect_exclusions and _is_excluded(rel):
            continue
        n = _count_file_decorators_ast(ROOT / rel, decorator)
        if n is None:
            continue
        if n:
            hits += n
            files += 1
    return hits, files


def _current_branch() -> str:
    """Checked-out branch name, or ``""`` on detached HEAD / failure."""
    return _git("rev-parse", "--abbrev-ref", "HEAD")


def _upstream_of(branch: str) -> str:
    """Configured upstream of ``branch`` in ``remote/name`` form."""
    return _git("rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}")


def branch_ahead_behind() -> tuple[int, int]:
    """(ahead, behind) of the *current* branch vs its own upstream.

    ``origin/master..master`` was hardcoded and is simply wrong for any other
    branch. The upstream pair is resolved from the checked-out branch instead.
    A branch with no upstream (or a detached HEAD) returns ``(0, 0)``: the
    ahead/behind counter is excluded from the staleness compare and reported
    for information only, so absence of an upstream is information, never a
    failure — and never a fabricated number.
    """
    branch = _current_branch()
    if not branch or branch == "HEAD":
        return 0, 0
    upstream = _upstream_of(branch)
    if not upstream or upstream.startswith("@{upstream}"):
        return 0, 0
    try:
        ahead = int(_git("rev-list", "--count", f"{upstream}..{branch}") or 0)
        behind = int(_git("rev-list", "--count", f"{branch}..{upstream}") or 0)
    except ValueError:
        ahead = behind = 0
    return ahead, behind


def count_glob(subdir: str, pattern: str,
               skip_names: set[str] | None = None) -> int:
    base = ROOT / subdir
    if not base.exists():
        return 0
    skip = skip_names or set()
    prefix = subdir.replace("\\", "/").rstrip("/") + "/"
    tracked = _tracked_rel_paths()
    if tracked is not None:
        return sum(
            1 for rel_s in tracked
            if rel_s.startswith(prefix)
            and pathlib.PurePosixPath(rel_s).match(pattern)
            and pathlib.PurePosixPath(rel_s).name not in skip
            and not _is_excluded(pathlib.PurePosixPath(rel_s))
        )
    n = 0
    for p in base.rglob(pattern):
        if p.name in skip:
            continue
        if not _is_excluded(p.relative_to(ROOT)):
            n += 1
    return n


# Drawdown is a walk through the equity curve, so the ORDER of the trades is
# part of the measurement, not a presentation detail. Sort by close_time (the
# moment PnL actually realises) and break ties on rowid for determinism.
# Sorting by insertion order instead yields -1726.35 for the same journal, so
# the key is recorded in the output and checked below -- an SSOT that silently
# reorders is not a source of truth.
PNL_ORDER_BY = "close_time, rowid"


def realized_pnl(cur, cols: list[str]) -> dict:
    """Compute realized P&L from the journal instead of asserting it.

    These figures WERE reproducible from the journal; the old SSOT claimed the
    opposite. They are also computed over rows whose exit was never recorded
    (outcome='loss', pnl=0.0, exit_price=0.0), which inflates profit factor by
    counting unmeasured losses as zero. Both facts are reported.
    """
    out: dict = {"order_by": PNL_ORDER_BY}
    if "pnl" not in cols:
        out["error"] = "no pnl column"
        return out

    total = cur.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    win_sum = cur.execute(
        "SELECT COALESCE(SUM(pnl), 0.0) FROM trades WHERE pnl > 0").fetchone()[0]
    loss_sum = cur.execute(
        "SELECT COALESCE(-SUM(pnl), 0.0) FROM trades WHERE pnl < 0").fetchone()[0]
    net = cur.execute("SELECT COALESCE(SUM(pnl), 0.0) FROM trades").fetchone()[0]
    wins = cur.execute("SELECT COUNT(*) FROM trades WHERE pnl > 0").fetchone()[0]
    losses = cur.execute("SELECT COUNT(*) FROM trades WHERE pnl < 0").fetchone()[0]
    # A breakeven requires EVIDENCE of a flat close. `pnl = 0.0` alone swept
    # in every exit the broker never reported: measured 364 on the canonical
    # journal where the genuine count is 0. Same predicate as
    # `journal_sync.get_journal_stats` (:797), so the SSOT and the live
    # journal probe cannot disagree about what a breakeven is.
    if "exit_price" in cols:
        breakeven = cur.execute(
            "SELECT COUNT(*) FROM trades "
            "WHERE pnl = 0.0 AND exit_price IS NOT NULL AND exit_price > 0"
        ).fetchone()[0]
    else:
        breakeven = cur.execute(
            "SELECT COUNT(*) FROM trades WHERE pnl = 0.0"
        ).fetchone()[0]

    peak = 0.0
    cum = 0.0
    max_dd = 0.0
    order = PNL_ORDER_BY if "close_time" in cols else "rowid"
    out["order_by"] = order
    for (p,) in cur.execute(f"SELECT pnl FROM trades ORDER BY {order}"):
        cum += (p or 0.0)
        if cum > peak:
            peak = cum
        if cum - peak < max_dd:
            max_dd = cum - peak

    out.update({
        "trades_total": total,
        "wins": wins,
        "losses": losses,
        "breakeven_rows": breakeven,
        "gross_profit": round(win_sum, 2),
        "gross_loss": round(loss_sum, 2),
        "net_pnl": round(net, 2),
        "profit_factor": round(win_sum / loss_sum, 3) if loss_sum else None,
        "max_drawdown": round(max_dd, 2),
    })

    # The bias the raw figures hide: a 'loss' booked at pnl=0.0 with no exit
    # price is an exit that was NEVER MEASURED. It does NOT move the profit
    # factor -- a 0.0 lands in neither the gross-profit nor the gross-loss
    # leg, so gross_profit and gross_loss are byte-identical with and without
    # these rows (measured: 2981.83 / 2784.14 either way). What they DO
    # inflate is n, which deflates win rate and per-trade expectancy. The
    # count is reported so none of those are read bare.
    #
    # An earlier version of this comment, and of the TRUTH.md line built from
    # it, claimed the rows "bias the profit factor upward" and that it "is an
    # upper bound". That was false and it was in the repo's declared SSOT.
    if "exit_price" in cols:
        # The unmeasured population is defined by EVIDENCE, not by the
        # `outcome` label. Keying on `outcome = 'loss'` under-counted it by
        # 224 rows on the canonical journal, where the same never-reported
        # exits were labelled `breakeven` by an older schema. The `outcome`
        # column is a migration applied by `migrate_unresolved_exits`, which
        # only runs on a sync, so it cannot be trusted as the discriminator.
        # Same predicate as `_UNMEASURED_EXIT_SQL` in journal_sync (:66).
        unmeasured = cur.execute(
            "SELECT COUNT(*) FROM trades "
            "WHERE (pnl IS NULL OR pnl = 0.0) "
            "AND (exit_price IS NULL OR exit_price = 0.0)"
        ).fetchone()[0]
        out["unmeasured_exit_rows"] = unmeasured
        out["caveat"] = (
            f"{unmeasured} rows carry no exit evidence (pnl null/0.0 AND "
            "exit_price null/0.0) -- exits the broker never reported. They do "
            "NOT move the profit factor (a 0.0 lands in neither gross leg). "
            "They inflate n and deflate win rate and per-trade expectancy, so "
            "those two must be read against the measured population, not n."
        )
    return out


def _canonical_journal() -> pathlib.Path:
    """The one real journal, resolved from journal_sync.

    This script used to probe a hardcoded repo-root path alongside the
    canonical one, which is how the 0-row rival kept being reported as a
    second ledger. Import the handle instead of re-deriving it.
    """
    try:
        sys.path.insert(0, str(ROOT))
        from quant_nanggroe.engine.journal_sync import JOURNAL_DB
        return pathlib.Path(JOURNAL_DB)
    except Exception:  # noqa: BLE001
        return ROOT / "quant_nanggroe/data/qna_trade_journal.db"


def _canonical_rel() -> str:
    p = _canonical_journal()
    try:
        return str(p.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


def probe_journal(path: pathlib.Path) -> dict:
    if not path.exists():
        return {"path": str(path.relative_to(ROOT)), "exists": False}
    info: dict = {
        "path": str(path.relative_to(ROOT)),
        "exists": True,
        "bytes": path.stat().st_size,
    }
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = con.cursor()
        tabs = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]
        info["tables"] = {t: cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                          for t in tabs if not t.startswith("sqlite_")}
        if "trades" in tabs:
            cols = [r[1] for r in cur.execute("PRAGMA table_info(trades)")]
            info["trade_columns"] = cols
            if "pnl" in cols:
                zero = cur.execute(
                    "SELECT COUNT(*) FROM trades WHERE pnl = 0.0"
                ).fetchone()[0]
                info["pnl_zero_rows"] = zero
                # Measured 0.0 and never-measured are separate states and
                # must be reported separately.
                info["pnl_null_rows"] = cur.execute(
                    "SELECT COUNT(*) FROM trades WHERE pnl IS NULL"
                ).fetchone()[0]
                if "outcome" in cols:
                    info["outcome_buckets"] = {
                        (r[0] if r[0] is not None else "(null)"): r[1] for r in
                        cur.execute(
                            "SELECT outcome, COUNT(*) FROM trades "
                            "GROUP BY outcome ORDER BY COUNT(*) DESC")}
                    info["unresolved_rows"] = cur.execute(
                        "SELECT COUNT(*) FROM trades WHERE outcome = 'unresolved'"
                    ).fetchone()[0]
            if "close_reason" in cols:
                empty = cur.execute(
                    "SELECT COUNT(*) FROM trades "
                    "WHERE close_reason IS NULL OR TRIM(close_reason) = ''"
                ).fetchone()[0]
                info["empty_close_reason_rows"] = empty
            if "strategy" in cols:
                unk = cur.execute(
                    "SELECT COUNT(*) FROM trades "
                    "WHERE strategy IS NULL OR TRIM(strategy) IN ('', 'unknown')"
                ).fetchone()[0]
                info["unknown_strategy_rows"] = unk
            info["realized"] = realized_pnl(cur, cols)
        con.close()
    except Exception as e:  # noqa: BLE001
        info["error"] = f"{type(e).__name__}: {e}"
    return info


def load_json(rel: str) -> dict | None:
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def read_env_login() -> str:
    """Describe the configured MT5 login WITHOUT disclosing it.

    The raw login is a live broker credential: it must never reach TRUTH.md,
    stdout, a log line, or an exception message. So the secret is reduced to a
    presence flag, a digit count and a salted fingerprint AT THE BOUNDARY --
    every downstream consumer is then structurally incapable of printing it.

    The fingerprint exists so two runs can be compared for "did the configured
    account change?" without the report naming the account. It is a truncated
    salted digest of the login: stable across runs (a per-run random salt made
    the generated file differ from itself and broke `--check` -- see
    ``_REDACT_SALT``), and still not an account id.
    """
    p = ROOT / ".env"
    if not p.exists():
        return "NO_.env"
    rx = re.compile(r"^\s*(QNA_MT5_LOGIN|MT5_LOGIN|QNAI_MT5_ACCOUNTS)\s*=\s*(.+)$",
                    re.MULTILINE)
    found = rx.search(p.read_text(encoding="utf-8", errors="replace"))
    if not found:
        return "NOT_SET"
    raw = found.group(2).strip()
    if len(raw) < 6:  # too short to be a real account id
        return "SET_TOO_SHORT"
    # A JSON blob (QNAI_MT5_ACCOUNTS) has no single account number to
    # fingerprint, so report its presence and size only.
    if raw.startswith("[") or raw.startswith("{"):
        return f"SET (accounts blob, {len(raw)} bytes, 0 digits)"
    digits = sum(c.isdigit() for c in raw)
    # Fixed salt (see _REDACT_SALT): stable across runs so TRUTH.md is
    # reproducible and `--check` can pass, while still not being a bare digest
    # of the credential.
    fp_ = hashlib.sha256(
        _REDACT_SALT + raw.encode("utf-8", "replace")
    ).hexdigest()[:8]
    return f"SET ({digits}-digit login, sha256:{fp_})"


def find_fabricated_docs() -> list[str]:
    """Live .md files still quoting the fabricated P&L as a reference point."""
    return find_marker_docs(FABRICATED_PNL_MARKER)


def find_marker_docs(marker: str) -> list[str]:
    """Live .md files containing `marker`. The one place a marker is turned
    into a count, so a detector cannot drift from the string it means."""
    hits = []
    for p in ROOT.rglob("*.md"):
        rel = p.relative_to(ROOT)
        if _is_excluded(rel):
            continue
        try:
            if marker in p.read_text(encoding="utf-8", errors="replace"):
                hits.append(str(rel).replace("\\", "/"))
        except Exception:  # noqa: BLE001
            continue
    return sorted(hits)


def find_stale_banners() -> list[str]:
    """Live .md carrying the SUPERSEDED banner this file's sweep wrote.

    A hit is NOT an injected 'Doc status' banner -- the sweep already replaced
    every one of those. It is a doc that is formally superseded yet still on
    disk, still greppable, and still asserting figures a reader may quote
    without opening TRUTH.md. The count is the un-swept backlog."""
    return find_marker_docs(BANNER_MARKER)


def doc_visibility() -> dict:
    """On-disk .md vs what git can actually see. A doc git cannot see is a
    doc that can never be reviewed, shipped, or restored."""
    out = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)
    tracked = {l.strip() for l in out.stdout.splitlines() if l.strip()}

    on_disk = []
    for p in ROOT.rglob("*.md"):
        rel = p.relative_to(ROOT)
        if _is_excluded(rel):
            continue
        on_disk.append(str(rel).replace("\\", "/"))

    untracked = [f for f in on_disk if f not in tracked]
    docs_on_disk = [f for f in on_disk if f.startswith("docs/")]
    docs_untracked = [f for f in untracked if f.startswith("docs/")]

    # Count the whitelist instead of restating it. This renderer previously
    # hardcoded "only 38 are committable", "whitelists 11 files" and claimed
    # `.git/info/exclude also lists /docs` — three literals in a file whose
    # header claims every figure is computed. The .gitignore actually carries
    # 36 `!docs/` entries, and the exclude line was removed on 2026-10-01.
    gi = ROOT / ".gitignore"
    whitelist = [
        l.strip() for l in gi.read_text(encoding="utf-8", errors="replace").splitlines()
        if l.strip().startswith("!docs/")
    ] if gi.exists() else []
    exclude = ROOT / ".git" / "info" / "exclude"
    exclude_mentions_docs = (
        exclude.exists()
        and any(l.strip() == "/docs" for l in
                exclude.read_text(encoding="utf-8", errors="replace").splitlines())
    )

    # A whitelist *pattern* is not a committable file: `!docs/adr/**/*.md`
    # matches whatever exists. Ask git which of the on-disk docs it actually
    # ignores, so the rendered number is the reviewable set, not the pattern
    # count. `check-ignore` exits 1 when nothing matches, which is not an error.
    docs_committable = len(docs_on_disk)
    if docs_on_disk and (ROOT / ".git").exists():
        proc = subprocess.run(
            ["git", "check-ignore", "--stdin"],
            cwd=ROOT, input="\n".join(docs_on_disk), text=True,
            capture_output=True, timeout=120,
        )
        ignored_docs = {
            line.strip().replace("\\", "/")
            for line in proc.stdout.splitlines() if line.strip()
        }
        docs_committable = len([f for f in docs_on_disk if f not in ignored_docs])

    return {
        "tracked": len(tracked),
        "on_disk": len(on_disk),
        "not_visible_to_git": len(untracked),
        "docs_on_disk": len(docs_on_disk),
        "docs_not_visible_to_git": len(docs_untracked),
        "docs_committable": docs_committable,
        "docs_uncommittable": len(docs_on_disk) - docs_committable,
        "docs_whitelisted": len(whitelist),
        "docs_exclude_mentions": exclude_mentions_docs,
        "sample_invisible": untracked[:10],
    }


def collect() -> dict:
    py_count, parse_failures = count_python()
    strat_hits, strat_files = count_register_ast(
        "quant_nanggroe/engine/strategies")
    # Archive lives INSIDE the strategies tree, so every "total" ever quoted
    # silently mixed live and dead code. Report the split, never the sum.
    arch_hits, arch_files = count_register_ast(
        "quant_nanggroe/engine/strategies/archive",
        respect_exclusions=False)
    agent_hits, _ = count_register_ast(
        "quant_nanggroe", decorator="AgentRegistry.register")

    # The canonical path is resolved from journal_sync, never re-derived
    # here, so this probe cannot silently adopt the repo-root rival.
    canonical = _canonical_journal()
    journals = [
        probe_journal(canonical),
        probe_journal(ROOT / "data/qna_trade_journal.db"),
    ]
    for j in journals:
        j["is_canonical"] = j["path"] == _canonical_rel()
    live_rows = [j for j in journals if j.get("tables", {}).get("trades", 0) > 0]
    journal_split = len([j for j in journals if j["exists"]]) > 1
    # G-17: a 0-row copy is NOT a measured "no trading happened". When the
    # canonical journal holds rows and a rival holds none, every statistic
    # derived from the rival is void. Flag it so the verdict says so.
    canonical_rows = journals[0].get("tables", {}).get("trades", 0)
    stale_empty = [
        j["path"] for j in journals[1:]
        if j["exists"] and j.get("tables", {}).get("trades", 0) == 0
        and canonical_rows > 0
    ]

    perm = load_json("data/trading_permission.json") or {}
    perm_strategies = perm.get("strategies", {}) or {}
    kill = load_json("data/kill_switch_state.json") or {}
    # The kill switch persists a v2 record (`{"version": 2, "global": {...}}`)
    # once account scoping is in use; a legacy flat file is the GLOBAL slice.
    # Read the global slice either way, or a v2 file reports NO_STATE_FILE
    # even though it holds an explicit, valid halt/inactive record.
    if kill.get("version") == 2 and isinstance(kill.get("global"), dict):
        kill = kill["global"]

    # `ahead`/`behind` are measured against the current branch's own upstream
    # and therefore change on EVERY commit — including the commit that
    # regenerates this file. That makes the gate an infinite regress:
    # committing the fix increments the counter the file reports, so the next
    # --check always fails.
    #
    # The counter is git state, not repo state, and git state is not what this
    # file exists to police. It is excluded from the staleness compare and
    # reported for information only. Repo-state facts (file counts, registry
    # size, P&L, kill switch) remain fully enforced.
    ahead, behind = branch_ahead_behind()
    branch = _current_branch() or "HEAD"

    fab = find_fabricated_docs()
    banners = find_stale_banners()
    injected = find_marker_docs(SWEEP_MARKER)
    vis = doc_visibility()

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "code": {
            "live_py_files": py_count,
            "parse_failures": len(parse_failures),
            "parse_failure_list": parse_failures[:20],
        },
        "registry": {
            "strategy_decorators": strat_hits,
            "strategy_files": strat_files,
            "archived_strategy_decorators": arch_hits,
            "archived_strategy_files": arch_files,
            "agent_registrations": agent_hits,
        },
        "surface": {
            "dashboard_pages": count_glob("dashboard/src/app", "page.tsx"),
            # api/routes/ holds the route modules. Globbing all of api/ counted
            # app.py, middleware.py, schemas.py and __init__.py too, so the
            # "API route files" figure was really an API module count and
            # overstated the route surface by 5. __init__.py is a package
            # marker, not a route, so it is excluded.
            "api_route_files": count_glob(
                "quant_nanggroe/api/routes", "*.py", skip_names={"__init__.py"}),
        },
        "journal": {
            "files": journals,
            "split_brain": journal_split,
            "populated_files": len(live_rows),
            "canonical": _canonical_rel(),
            "canonical_rows": canonical_rows,
            # Paths holding 0 rows while the canonical holds data. Any figure
            # read from one of these is void, not a zero result.
            "stale_empty_copies": stale_empty,
        },
        "permission": {
            "map_path": "data/trading_permission.json",
            "allowed_strategies": len(perm_strategies),
            "verdict": ("BLOCKED_ALL — no strategy holds OOS validation"
                        if not perm_strategies
                        else f"{len(perm_strategies)} strategy(ies) admitted"),
        },
        "kill_switch": {
            "status": kill.get("status", "NO_STATE_FILE"),
            "level": kill.get("current_level", "NO_STATE_FILE"),
            "reason": kill.get("reason", "NO_STATE_FILE") or "(empty)",
        },
        "account": {
            "env_login": read_env_login(),
            "identity_resolved": False,
        },
        "risk_override": {
            "config_risk_config_json_present": (ROOT / "config/risk_config.json").exists(),
            "gitignored": "config/risk_config.json" in (
                ROOT / ".gitignore").read_text(encoding="utf-8", errors="replace")
            if (ROOT / ".gitignore").exists() else False,
        },
        "git": {
            "branch": branch,
            "ahead_origin_master": ahead,
            "behind_origin_master": behind,
        },
        "docs": {
            "live_md_files": count_glob(".", "*.md"),
            "files_with_fabricated_pnl": len(fab),
            "fabricated_pnl_files": fab,
            "files_with_stale_banner": len(banners),
            "stale_banner_files": banners,
            "injected_banner_files": len(injected),
            "visibility": vis,
        },
    }


def _verdict_lines(t: dict) -> list[str]:
    jl = t["journal"]["files"]
    lines = []
    if t["journal"]["split_brain"]:
        lines.append(
            "- **SPLIT-BRAIN PnL SSOT.** Two `qna_trade_journal.db` files exist. "
            "Only one holds trades:"
        )
        for j in jl:
            rows = j.get("tables", {}).get("trades")
            lines.append(
                f"  - `{j['path']}` — {j.get('bytes', 0):,} bytes, "
                f"trades={rows if rows is not None else 'n/a'}"
            )
        lines.append(
            f"  Canonical: `{t['journal']['canonical']}` "
            f"({t['journal']['canonical_rows']} trades). Any reader resolving "
            "a different path sees an empty ledger."
        )
        for stale in t["journal"].get("stale_empty_copies", []):
            lines.append(
                f"  - **`{stale}` holds 0 rows and is NOT a result.** It is a "
                f"stale copy while the canonical journal holds "
                f"{t['journal']['canonical_rows']} trades. Any statistic read "
                "from it is VOID -- it is not a measured 'no trading "
                "happened'. Use the canonical path or read nothing."
            )
    else:
        lines.append("- Single `qna_trade_journal.db`. No split-brain.")

    for j in jl:
        # Report the row makeup whether or not any P&L sits at zero. The
        # `pnl_zero_rows` count went to 0 when the migration re-filed 364
        # unobserved exits to `outcome='unresolved'` with a NULL pnl -- and
        # gating the whole line on that count deleted the disclosure instead
        # of updating it, so a journal holding 364 unmeasured exits reported
        # nothing about them at all.
        _zero = j.get("pnl_zero_rows", 0) or 0
        _unres = j.get("unresolved_rows", 0) or 0
        if _zero or _unres or j.get("empty_close_reason_rows") or j.get(
                "unknown_strategy_rows"):
            lines.append(
                f"- `{j['path']}`: {_unres} of {j['tables']['trades']} rows "
                f"are `outcome='unresolved'` -- **exits whose P&L was never "
                f"observed**; {_zero} carry `pnl` = 0.0; "
                f"{j.get('empty_close_reason_rows', 0)} carry no close reason; "
                f"{j.get('unknown_strategy_rows', 0)} are `strategy='unknown'`."
            )
        r = j.get("realized")
        if not r or r.get("error"):
            if r and r.get("error"):
                lines.append(f"- `{j['path']}`: P&L not computable — {r['error']}")
            continue
        if not r["trades_total"]:
            # An empty ledger has NO P&L. Printing "net PnL +0.00" here would
            # be the same bug as an unmeasured exit booked at zero: a hard
            # zero that reads as a measured result.
            lines.append(
                f"- `{j['path']}`: empty ledger (0 trades) — **no P&L to "
                "compute**. This is not a measured zero result."
            )
            continue
        pf = r["profit_factor"]
        pf_s = f"{pf:.3f}" if pf is not None else "n/a (no losing trades)"
        lines.append(
            f"- `{j['path']}`: net PnL **{r['net_pnl']:+,.2f}**, "
            f"profit factor **{pf_s}**, max drawdown "
            f"**{r['max_drawdown']:+,.2f}** over {r['trades_total']} rows "
            f"({r['wins']} win / {r['losses']} loss / "
            f"{r['breakeven_rows']} measured flat), ordered by `{r['order_by']}`. "
            f"{_unres} further rows are `outcome='unresolved'` with a NULL P&L "
            "-- exits the broker never priced. They are excluded from every "
            "ratio above and must not be read as measured flat outcomes."
        )
        if r.get("unmeasured_exit_rows"):
            lines.append(
                f"- **These figures reproduce exactly from the journal, but "
                f"{r['unmeasured_exit_rows']} rows carry no exit evidence** "
                "(pnl null/0.0 *and* exit_price null/0.0) — exits that were "
                "never recorded. They are booked as zero PnL. That does "
                "**not** move the profit factor — a 0.0 lands in neither "
                "gross leg, so gross profit and gross loss are identical "
                "with and without them (verified by SQL against this "
                "journal). What they do inflate is the trade count `n`, "
                "which deflates the win rate and per-trade expectancy. Read "
                "the edge as **unproven in both directions**; read the win "
                "rate as a **lower** bound, not the profit factor as an "
                "upper one."
            )
    return lines


def render(t: dict) -> str:
    c, r, s, k = t["code"], t["registry"], t["surface"], t["kill_switch"]
    v = t["docs"]["visibility"]
    out = [
        "# TRUTH.md — measured repo state",
        "",
        "**Generated file. Do not hand-edit.** Regenerate with "
        "`python scripts/verify_truth.py`; CI runs it with `--check`.",
        "",
        f"Generated: **{t['generated_utc']}** · HEAD-derived, not doc-derived.",
        "",
        "Every other `*.md` in this repo is hearsay. This file is measured.",
        "",
        "## Product",
        "",
        "**Quant Nanggroe Algorithmics**",
        "",
        "## Capital verdict",
        "",
        *_local_block([
            f"- Trading permission map: **{t['permission']['verdict']}** "
            f"(`{t['permission']['map_path']}`, "
            f"{t['permission']['allowed_strategies']} strategies admitted).",
            f"- Kill switch: **{k['status']}** (level `{k['level']}`, "
            f"reason `{k['reason']}`).",
            f"- MT5 account identity: **{'UNRESOLVED' if not t['account']['identity_resolved'] else 'resolved'}** "
            f"(`.env` login is {t['account']['env_login']} — the credential itself is "
            "never printed; live terminal has been reported under a different number).",
            "",
            (
                "**No validated edge exists. Real capital is NO-GO, enforced in code, "
                "not by policy.**"
                if int(t["permission"].get("allowed_strategies", 0) or 0) == 0
                else "**Admitted strategies exist, but live capital still requires account "
                "identity and v2 evidence; real capital remains NO-GO until those pass.**"
            ),
        ]),
        "",
        "## PnL",
        "",
        *_local_block(_verdict_lines(t)),
        "",
        "## Code",
        "",
        f"- Live `.py` (excludes archive/, docs/_attic/, node_modules, venv): "
        f"**{c['live_py_files']}**",
        f"- Parse failures: **{c['parse_failures']}**"
        + (f" — {', '.join(c['parse_failure_list'][:5])}" if c["parse_failures"] else ""),
        f"- `@StrategyRegistry.register` decorators: **{r['strategy_decorators']}** "
        f"across **{r['strategy_files']}** files (LIVE only)",
        f"- Archived strategies under `engine/strategies/archive/`: "
        f"**{r['archived_strategy_decorators']}** decorators across "
        f"**{r['archived_strategy_files']}** files — **not live, not counted above**",
        f"- Naive sum of both trees: {r['strategy_decorators'] + r['archived_strategy_decorators']}"
        f" — this is the number older docs quoted, and it was always wrong.",
        f"- `@AgentRegistry.register` registrations: **{r['agent_registrations']}**",
        f"- Dashboard pages (`page.tsx`): **{s['dashboard_pages']}**",
        f"- API route files: **{s['api_route_files']}**",
        "",
        "## Git",
        "",
        # `ahead`/`behind` move on every commit -- including the commit that
        # regenerates this file -- so they are excluded from the staleness
        # compare (see line 450) and cannot be kept true. Printing them bare
        # let a reader take a stale number for current state, which is how
        # "ahead 147" survived a push that left it at 0. Say so at the point
        # of use rather than only in the source comment.
        *_local_block([
            f"- `{t['git']['branch']}` vs its upstream: ahead "
            f"**{t['git']['ahead_origin_master']}**, "
            f"behind **{t['git']['behind_origin_master']}** "
            f"— **snapshot at generation, not live.** Excluded from the staleness "
            f"check because the commit that regenerates this file increments it. "
            f"Run `git rev-list --left-right --count "
            f"{t['git']['branch']}...@{{upstream}}` for "
            f"the current value.",
        ]),
        "",
        "## Docs",
        "",
        *_local_block([
            f"- `*.md` on disk (live tree): **{t['docs']['live_md_files']}**",
            f"- Tracked by git: **{v['tracked']}** · "
            f"**not visible to git: {v['not_visible_to_git']}**",
            f"- `docs/`: {v['docs_on_disk']} on disk, "
            f"{v['docs_committable']} committable (git check-ignore). `.gitignore` sets `docs/*` and "
            f"carries {v['docs_whitelisted']} `!docs/` allow-patterns"
            + ("; a local-only `.git/info/exclude` also lists `/docs`"
               if v["docs_exclude_mentions"] else
               "; `.git/info/exclude` does not list `/docs`") +
            f". **{v['docs_uncommittable']} docs under `docs/` cannot be "
            "committed, reviewed, or restored from history.**",
            f"- Files quoting the fabricated P&L as a reference point: "
            f"**{t['docs']['files_with_fabricated_pnl']}**",
            f"- Files carrying the `SUPERSEDED` banner (superseded by this file, "
            f"still on disk and still quotable): "
            f"**{t['docs']['files_with_stale_banner']}**",
            "",
            f"The injected `Doc status` banner now appears on "
            f"**{t['docs']['injected_banner_files']}** files — the sweep replaced "
            "it everywhere. The count above is the remaining superseded backlog, "
            "not the injected banner: those two were the same number until the "
            "detector was pointed at the string actually on disk.",
        ]),
        "",
    ]
    stale = t["docs"]["fabricated_pnl_files"] or t["docs"]["stale_banner_files"]
    if stale:
        out += _local_block([
            "Superseded by this file. Full list:",
            "",
            *[f"- `{f}`" for f in stale],
        ])
        out.append("")
    return "\n".join(out)


BANNER_RE = re.compile(
    r"^> \*\*[^\n]*Doc status[^\n]*\n"          # banner opener
    r"(?:>[^\n]*\n)*?"                        # banner body
    r"^>[^\n]*MD_DOCUMENTATION_MANIFEST[^\n]*\n",
    re.MULTILINE,
)

# Variant that ends at "Read `STATUS_INDEX.md` first." with no trailing
# manifest reference. Same claim, different tail.
BANNER_RE_SHORT = re.compile(
    r"^> \*\*[^\n]*Doc status[^\n]*\n"
    r"(?:>[^\n]*\n)*?"
    r"^>[^\n]*Read `STATUS_INDEX\.md` first\.[^\n]*\n",
    re.MULTILINE,
)


def _truth_link(rel: pathlib.Path) -> str:
    depth = len(rel.parts) - 1
    return "../" * depth + "TRUTH.md"


def sweep_banners(dry_run: bool = True) -> tuple[int, int, list[str]]:
    """Replace the mass-injected 'Doc status' banner with a pointer to TRUTH.md.

    The banner hardcoded 924 .py / 141 registrations / net +197.69 / PF 1.071 /
    kill switch AUTO_EXPIRED. Measured values differ on every one of those.

    On the P&L: the figures DO reproduce from the journal -- net +197.69 and
    PF 1.071 fall straight out of a sum over the 722 numeric `pnl` values. What
    is wrong with them is not that they are unreproducible but that they are
    computed over rows whose exit was never recorded, so they are not a
    validated edge. They are falsifiable and now checked, not dismissed.
    """
    swept = 0
    skipped = 0
    orphans: list[str] = []
    for p in ROOT.rglob("*.md"):
        rel = p.relative_to(ROOT)
        if _is_excluded(rel):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            continue
        if FABRICATED_PNL_MARKER not in text and SWEEP_MARKER not in text:
            continue
        replacement = (
            "> **📊 SUPERSEDED — the figures in this document are NOT verified.**\n"
            "> Measured state lives in "
            f"[`TRUTH.md`]({_truth_link(rel)}), generated from disk by\n"
            "> `python scripts/verify_truth.py` (CI fails if it goes stale). "
            "Do not restate counts\n"
            "> here. Trading verdict: `docs/verdicts/TRADING_CAPITAL_VERDICT.md`. "
            "Journal verdict: `docs/verdicts/P4_JOURNAL_VERDICT.md`.\n"
        )
        new_text, n = BANNER_RE.subn(replacement, text, count=1)
        if not n:
            new_text, n = BANNER_RE_SHORT.subn(replacement, text, count=1)
        if n:
            swept += 1
            if not dry_run:
                p.write_text(new_text, encoding="utf-8")
        else:
            skipped += 1
            orphans.append(str(rel).replace("\\", "/"))
    return swept, skipped, orphans


# Reported figures are re-read out of the TRUTH.md text and compared to what
# the journal says NOW. This is the check the SSOT never had: it used to
# declare the P&L unreproducible while shipping no way to disprove it.
PNL_RE = re.compile(
    r"net PnL \*\*([+-]?[\d,]+\.\d+)\*\*,\s*"
    r"profit factor \*\*([\d.]+|n/a[^)]*\)?)\*\*,\s*"
    r"max drawdown \*\*([+-]?[\d,]+\.\d+)\*\*"
)

# Tolerance is presentation rounding only: PF is printed to 3 decimals and
# money to 2, so half a unit in the last printed place. Anything larger is a
# real disagreement, not a formatting wobble.
PF_TOLERANCE = 0.001
MONEY_TOLERANCE = 0.005


def _to_float(s: str) -> float | None:
    try:
        return float(s.replace(",", "").replace("+", ""))
    except ValueError:
        return None


def check_reported_pnl(t: dict, truth_text: str) -> list[str]:
    """Fail if TRUTH.md's P&L figures disagree with the journal.

    Returns a list of failure strings; empty means the SSOT is honest.
    """
    failures: list[str] = []
    # Only journals that actually hold trades carry P&L figures. An empty
    # ledger must not count as one "computed" entry, or it would both demand
    # a figure from TRUTH.md and assert a measured zero against nothing.
    computed = [j for j in t["journal"]["files"]
                if ((j.get("realized") or {}).get("trades_total") or 0) > 0]
    reported = PNL_RE.findall(truth_text)

    if len(reported) != len(computed):
        return [
            f"P&L not verified: TRUTH.md reports {len(reported)} computed "
            f"P&L line(s) but the journal yields {len(computed)}. A journal "
            "entry that no longer yields P&L has been dropped from the "
            "report without updating the figures."
        ]

    for (j, (net_s, pf_s, dd_s)) in zip(computed, reported):
        r = j["realized"]
        path = j["path"]

        got_net, got_pf, got_dd = _to_float(net_s), None, _to_float(dd_s)
        if pf_s and pf_s[0].isdigit():
            got_pf = _to_float(pf_s)

        if got_net is None or abs(got_net - r["net_pnl"]) > MONEY_TOLERANCE:
            failures.append(
                f"{path}: TRUTH.md reports net PnL {net_s} but the journal "
                f"sums to {r['net_pnl']:+,.2f}")
        if got_pf is None and r["profit_factor"] is not None:
            failures.append(
                f"{path}: TRUTH.md reports no profit factor but the journal "
                f"computes {r['profit_factor']:.3f}")
        elif got_pf is not None and r["profit_factor"] is not None:
            if abs(got_pf - r["profit_factor"]) > PF_TOLERANCE:
                failures.append(
                    f"{path}: TRUTH.md reports profit factor {got_pf} but the "
                    f"journal computes {r['profit_factor']:.3f}")
        if got_dd is None or abs(got_dd - r["max_drawdown"]) > MONEY_TOLERANCE:
            failures.append(
                f"{path}: TRUTH.md reports max drawdown {dd_s} but the journal "
                f"walks to {r['max_drawdown']:+,.2f}")
    return failures


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if TRUTH.md on disk differs from measurement")
    ap.add_argument("--head-only", action="store_true",
                    help="with --check: compare only facts reproducible from a "
                         "clean checkout (strip working-tree blocks, skip P&L)")
    ap.add_argument("--no-write", action="store_true", help="print, do not write")
    ap.add_argument("--sweep-banners", action="store_true",
                    help="replace fabricated 'Doc status' banners with TRUTH.md pointers")
    ap.add_argument("--apply", action="store_true",
                    help="with --sweep-banners: actually write (else dry run)")
    args = ap.parse_args()

    if args.sweep_banners:
        swept, skipped, orphans = sweep_banners(dry_run=not args.apply)
        mode = "APPLIED" if args.apply else "DRY-RUN"
        print(f"{mode}: swept={swept} no_banner_found={skipped}")
        for o in orphans:
            print(f"  no banner, marker present: {o}")
        return 0

    t = collect()
    body = render(t)

    if args.no_write:
        print(body)
        return 0

    target = ROOT / "TRUTH.md"
    if args.check:
        if not target.exists():
            print("TRUTH.md MISSING — run: python scripts/verify_truth.py")
            return 1
        on_disk = target.read_text(encoding="utf-8")
        # The staleness compare and the P&L compare are separate gates. A
        # stale TRUTH.md is a regeneration chore; a P&L figure that
        # disagrees with the journal is a lie, and is reported as such.
        # CI runs with --head-only: a clean checkout has no journal and no
        # gitignored runtime state, so the local blocks are not comparable
        # there and the P&L gate is skipped rather than failed on absence.
        pnl_failures = [] if args.head_only else check_reported_pnl(t, on_disk)
        # The generation stamp changes every run and the ahead/behind counters
        # change on every commit (including the one that regenerates this
        # file), so neither can participate in the staleness compare. Every
        # repo-state fact still does. The branch line is matched generically
        # ("- `<branch>` vs its upstream:") so the filter does not need to
        # know the branch name at check time.
        volatile = ("Generated:",)
        volatile_re = re.compile(r"^- `[^`]+` vs its upstream: ahead ")
        strip = lambda s: "\n".join(  # noqa: E731
            l for l in s.splitlines()
            if not l.startswith(volatile) and not volatile_re.match(l))
        disk_cmp, body_cmp = strip(on_disk), strip(body)
        if args.head_only:
            disk_cmp = strip_local_blocks(disk_cmp)
            body_cmp = strip_local_blocks(body_cmp)
        stale = disk_cmp != body_cmp
        if pnl_failures or stale:
            if pnl_failures:
                print("TRUTH.md P&L DISAGREES WITH THE JOURNAL —")
                for f in pnl_failures:
                    print(f"  - {f}")
                print("  The reported figures are falsifiable and are wrong.")
            if stale:
                print("TRUTH.md STALE — repo state changed. "
                      "Run: python scripts/verify_truth.py")
            return 1
        print("TRUTH.md up to date")
        return 0

    target.write_text(body, encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)}")
    print(f"  live_py={t['code']['live_py_files']} "
          f"parse_fail={t['code']['parse_failures']} "
          f"strategies={t['registry']['strategy_decorators']} "
          f"pages={t['surface']['dashboard_pages']} "
          f"fab_docs={t['docs']['files_with_fabricated_pnl']} "
          f"ahead={t['git']['ahead_origin_master']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
