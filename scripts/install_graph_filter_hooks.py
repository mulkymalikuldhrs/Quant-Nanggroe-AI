"""Install the graph-scope filter into the graphify git hooks.

WHY THIS EXISTS

graphify installs its own post-commit and post-checkout hooks, and both call
_rebuild_code(), which writes graph.json from graphify's own file walk. That
walk's exclusion list (graphify/detect.py::_SKIP_DIRS) is a hardcoded frozenset
with no config hook and no `archive` entry. So every commit and every branch
switch reintroduces ~1,037 nodes sourced from docs/archive/ and the superseded
strategies under quant_nanggroe/engine/strategies/archive/.

Editing .git/hooks/ by hand is not a fix: that directory is not tracked, so the
change does not survive a fresh clone, and `git clone` of this repo would
silently go back to indexing the archive. So the hook edit is generated,
idempotent, and installable.

    python scripts/install_graph_filter_hooks.py          # install / update
    python scripts/install_graph_filter_hooks.py --check  # report only

Idempotent: running twice makes no change the second time. The markers are
delimited so the block can be found and replaced rather than duplicated.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOKS = REPO / ".git" / "hooks"
ANCHOR = "_rebuild_code(_root"
START = "# qna-filter-start"
END = "# qna-filter-end"

BLOCK = '''    # qna-filter-start
    # Added by scripts/install_graph_filter_hooks.py — DO NOT EDIT BY HAND.
    # _rebuild_code writes graph.json from graphify's own file walk, whose
    # hardcoded _SKIP_DIRS has no entry for the archive directory, so this hook
    # would reintroduce ~1,037 nodes from docs/archive/ and from the superseded
    # strategies under engine/strategies/archive/. Re-apply the pinned scan
    # scope in the same process. Best-effort: never fail a commit or a checkout.
    #
    # SAFETY: this block is injected into a shell double-quoted python -c
    # payload. A backtick there triggers command substitution and a double quote
    # terminates the string. An earlier version of this comment had a backtick:
    # the shell ran a command named archive, the Python payload lost three
    # lines, the filter never ran, and the rebuild died with IndentationError.
    # install() now refuses to install a block containing either character, and
    # the repo gate asserts this block is clean.
    _flt = 'scripts/graph_filter.py'
    if os.path.exists(_flt):
        try:
            # Self-contained on purpose. This block is exec'd inside the hook's
            # own _src namespace, which imports os, signal, sys and Path -- not
            # subprocess. Borrowing the host's imports made the block's success
            # depend on a file this repo does not own: a graphify upgrade that
            # renamed or dropped an import would break the filter silently, with
            # only a print in the rebuild log. Import what the block uses.
            import subprocess
            subprocess.run([sys.executable, _flt], timeout=300)
        except Exception as _exc:
            print(f'[qna] graph_filter failed: {_exc}')
    # qna-filter-end
'''


def _strip_existing(text: str) -> str:
    """Remove any previously installed block, so install is idempotent."""
    out = []
    skipping = False
    for line in text.splitlines(keepends=True):
        if line.strip() == START:
            skipping = True
            continue
        if line.strip() == END:
            skipping = False
            continue
        if not skipping:
            out.append(line)
    return "".join(out)


def _insert(text: str) -> str | None:
    """Insert the block after the _rebuild_code call, preserving indentation."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if ANCHOR not in line:
            continue
        # Measure the indentation of the BODY the block joins, not of the anchor
        # line. The anchor sits inside a nested `if` in the hook's _src string, so
        # its own indent is one level deeper than the statements around it. Using
        # the anchor's indent put the block a level too deep and the payload died
        # with "unexpected indent"; using no indent put it a level too shallow and
        # the payload died with "expected an indented block". Both shipped as a
        # filter that never ran.
        anchor_indent = re.match(r"^(\s*)", line).group(1)
        # Shift the block as a unit, preserving its RELATIVE indentation. Using
        # lstrip() on each line instead would flatten the nested try/except body
        # to column 0 while its `try:` header kept its own indent, producing
        # "expected 'except' or 'finally' block" -- a third distinct way for this
        # payload to be silently broken.
        block = "".join(
            (anchor_indent[:-4] + ln if ln.strip() else ln)
            for ln in BLOCK.splitlines(keepends=True)
        )
        return "".join(lines[: i + 1]) + block + "".join(lines[i + 1:])
    return None


def _unsafe_chars(block: str) -> list[str]:
    """Characters that break the shell payload this block is injected into.

    The block lands inside a shell double-quoted `python -c "..."` string, so
    a backtick opens a command substitution and a double quote closes the
    string. A dollar sign does the same to any following name. All three can
    silently truncate the Python payload -- the interpreter then fails with an
    IndentationError far from the real cause, and the filter never runs.
    """
    found = []
    if "`" in block:
        found.append("backtick")
    if '"' in block:
        found.append("double-quote")
    if "$" in block:
        found.append("dollar-sign")
    if "\\" in block:
        found.append("backslash")
    return found


def _assert_payload_safe(block: str) -> None:
    unsafe = _unsafe_chars(block)
    if unsafe:
        raise ValueError(
            "refusing to install: the filter block contains "
            + ", ".join(unsafe)
            + ". These characters are interpreted by the shell that owns the "
            "python -c payload, and would truncate the injected code. Remove "
            "them from BLOCK before reinstalling."
        )


def process(path: Path, check_only: bool) -> str:
    _assert_payload_safe(BLOCK)
    if not path.is_file():
        return f"SKIP  {path.name} (absent)"
    original = path.read_text(encoding="utf-8", errors="replace")
    stripped = _strip_existing(original)
    updated = _insert(stripped)
    if updated is None:
        return f"WARN  {path.name}: no {ANCHOR!r} call found — graphify may have changed"

    if updated == original:
        return f"OK    {path.name}: filter already installed"

    if check_only:
        return f"DRIFT {path.name}: filter missing or stale"

    path.write_text(updated, encoding="utf-8")
    return f"INSTALLED {path.name}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="report whether the filter is installed; change nothing")
    args = ap.parse_args()

    if not (REPO / ".git" / "HEAD").exists():
        print("not a git repo")
        return 1

    print("graph-scope filter -> git hooks")
    results = [process(HOOKS / n, args.check) for n in ("post-commit", "post-checkout")]
    for r in results:
        print("  " + r)

    # Verify rather than assert: confirm the block is actually present.
    if not args.check:
        bad = []
        for name in ("post-commit", "post-checkout"):
            p = HOOKS / name
            if p.is_file() and START not in p.read_text(encoding="utf-8", errors="replace"):
                bad.append(name)
        if bad:
            print(f"  FAILED to install into: {bad}")
            return 1
        print("  verified: both hooks re-apply the pinned scope")

    drift = [r for r in results if r.startswith(("WARN", "DRIFT"))]
    return 1 if drift else 0


if __name__ == "__main__":
    raise SystemExit(main())