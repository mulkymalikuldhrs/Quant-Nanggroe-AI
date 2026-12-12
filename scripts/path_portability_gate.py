"""PATH PORTABILITY GATE - fail on machine-pinned absolute paths in tracked files.

WHY THIS EXISTS
A repository that hardcodes a drive letter or a UNC share only runs on the
machine that wrote it. Those literals leak in through copy-paste: a debug
script, a launcher, a test fixture. They are invisible on the author's host and
fatal on CI, on a second workstation, and on any fresh clone. The parallel
"D: path" cleanup found dozens of them; without a gate they come back on the
next commit, because nothing rejects them.

WHAT IS SCANNED
Only files git tracks (`git ls-files`), filtered to code/config/shell
extensions. Untracked scratch, virtualenvs, and archived trees are excluded so
the gate reports on the tree that actually ships.

WHAT IS REPORTED
  * a drive-letter absolute path: one letter, a colon, then a slash or a
    backslash (either separator).
  * a UNC path: two backslashes followed by a host token and a separator.

ALLOWLIST
`ALLOW` is empty by default, on purpose. It exists only for a genuine
historical or quoted example that must keep its literal to stay meaningful.
Every entry is keyed by exact (repo-relative posix path, 1-based line number)
and carries a reason comment. It suppresses that one line and nothing else:
reusing the same literal on another line is still a violation. An allowlist
that covers files or patterns would hide new violations, which is the failure
mode this gate is meant to prevent.

Exit codes: 0 clean, 1 violations found or the gate could not be evaluated,
2 bad usage.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Extensions that ship executable or configuration content.
EXTS = frozenset({
    ".py", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".sh", ".bat", ".ps1",
})

# Directory names never scanned. `archive`, `plan/archive`, and `docs/archive`
# are all covered by the bare `archive` component; `data` covers runtime state
# trees; `.venv*` covers every virtualenv variant this repo has used.
SKIP_PARTS = frozenset({"archive", "data"})

# (repo-relative posix path, 1-based line) -> reason. Only two rows, both
# negative assertions that MUST quote the removed drive-letter literal to prove
# the fix; a new literal anywhere else still fails. No per-file suppression.
ALLOW: dict[tuple[str, int], str] = {
    ("scripts/qna_autonomous_cycle.py", 49):
        "negative assertion: names the removed decoy drive-letter literal",
    ("tests/test_entrypoint_kill_switch.py", 352):
        "negative assertion: regression docstring names the removed literal",
}

# Negative lookbehind keeps URLs and labels out: `http:/` is not a drive path
# because the letter before the colon is part of a word. The token continues
# through the path so the report shows the literal a human has to fix.
_DRIVE = re.compile(r"""(?<![\w+.\-])([A-Za-z]:[\\/][^\s"'`<>|)]*)""")
# A UNC literal is a leading doubled separator, a host token, a separator, and
# a share name. Requiring the share character after the separator rejects
# LaTeX/escaped text such as doubled separators around a command word, and the
# lookbehind rejects the separator pair inside an already-detected drive path
# (a doubled backslash preceded by a word character) and escaped control
# sequences. Without both, ordinary escape-heavy source produced false shares.
_UNC = re.compile(
    r"""(?<![\w\\/:.\-+])(\\\\[A-Za-z0-9._$-]{2,}[\\/](?=[A-Za-z0-9._$-])[^\s"'`<>|)]*)"""
)


class Violation(tuple):
    """(path, line, literal) with stable field access."""

    __slots__ = ()

    def __new__(cls, path: str, line: int, literal: str):
        return super().__new__(cls, (path, line, literal))

    @property
    def path(self) -> str:
        return self[0]

    @property
    def line(self) -> int:
        return self[1]

    @property
    def literal(self) -> str:
        return self[2]


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    for part in parts[:-1]:
        if part in SKIP_PARTS or part.startswith(".venv"):
            return True
    return False


def tracked_files(root: Path) -> list[str]:
    """Tracked paths relative to `root`, or raise if git cannot list them."""
    proc = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=str(root), capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git ls-files failed in {root}: "
            f"{proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    return [
        p.decode("utf-8", "replace")
        for p in proc.stdout.split(b"\0")
        if p
    ]


def eligible(rel: str) -> bool:
    return rel.endswith(tuple(EXTS)) and not _excluded(rel)


def find_violations(root: Path, files: list[str]) -> list[Violation]:
    """Scan `files` (relative to `root`) for machine-pinned path literals."""
    found: list[Violation] = []
    for rel in files:
        if not eligible(rel):
            continue
        p = root / rel
        if not p.is_file():
            # `git ls-files` reports index entries, including paths deleted in
            # the working tree (an in-flight consolidation). A path that is not
            # on disk ships no literal, so there is nothing to scan; treating it
            # as unreadable would make the gate unevaluable mid-refactor.
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise RuntimeError(f"cannot read {rel}: {exc}") from exc
        for lineno, line in enumerate(text.splitlines(), start=1):
            key = (rel, lineno)
            if key in ALLOW:
                continue
            for rx in (_DRIVE, _UNC):
                for m in rx.finditer(line):
                    found.append(Violation(rel, lineno, m.group(1)))
    # A line matched by both patterns is still one violation location; keep the
    # first literal but never emit the same (path, line, literal) twice.
    unique: list[Violation] = []
    seen: set[tuple[str, int, str]] = set()
    for v in found:
        if v not in seen:
            seen.add(v)
            unique.append(v)
    return unique


def scan(root: Path = REPO) -> list[Violation]:
    return find_violations(root, tracked_files(root))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-report", type=int, default=50,
                    help="cap the printed violation list (default 50)")
    ap.add_argument("--all", action="store_true",
                    help="print every violation, no truncation")
    args = ap.parse_args(argv)

    try:
        violations = scan(REPO)
    except Exception as exc:  # noqa: BLE001 - an unevaluable gate must not pass
        print(f"PATH GATE: FAIL - cannot evaluate: {exc}")
        return 1

    if not violations:
        print(f"PATH GATE: PASS - 0 violations (allowlisted: {len(ALLOW)})")
        return 0

    print(f"PATH GATE: FAIL - {len(violations)} violation(s) "
          f"(allowlisted: {len(ALLOW)})")
    shown = violations if args.all else violations[: args.max_report]
    for v in shown:
        print(f"  {v.path}:{v.line}: {v.literal}")
    if len(violations) > len(shown):
        print(f"  ... and {len(violations) - len(shown)} more (use --all)")
    print("Replace machine-pinned paths with Path(__file__)-relative resolution, "
          "an env var, or a repo-relative config value.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
