"""A script path that does not exist is a silent no-op, not a safety net.

This session found the same defect three times:

  1. `scripts/qnai` was renamed to `scripts/qnai.py`. `scripts/auto-init.sh`
     still tested `-f "$REPO/scripts/qnai"`, so the whole block stopped
     running — no output, no error, no exit code. An operator running
     auto-init believed the CLI had been set up.
  2. `deploy/deploy.sh` passed `$SCRIPT_DIR/e2b.toml` to `e2b build` while
     the template had moved to `deploy/platform/e2b.toml`.
  3. The `.gitattributes` rule pinning `scripts/qnai eol=lf` now matches
     nothing, so the renamed file has no explicit EOL policy (reported, not
     asserted here — that file is owned elsewhere).

All three are one shape: something moved or was renamed, the caller kept the
old string, and because the caller *guarded* on the path instead of asserting
it, the breakage produced silence. `auto-init.sh` is the dangerous one. It is
a setup script: the operator's only signal is its output, so a block that
cannot fire reports success it never verified.

The general invariant these tests pin is therefore not "auto-init mentions
qnai.py" — that only catches this one rename. It is:

    every file path a live shell script reads must exist on disk.

Reads only. A path that is *written* (a log, a pidfile, a generated report)
legitimately does not exist before the script runs, and requiring it would
force a hand-maintained exemption list — the kind of list that rots and hides
the next real orphan. Genuinely-absent-by-design artifacts are recognised by
.gitignore, which is the repo's own declaration of "this is generated, not
shipped", so no per-path allowlist is needed anywhere.

The extractor resolves `$VAR/...` through the script's own assignments, so it
tracks indirection (`PID_FILE="$QNA_DIR/data/qna.pid"`) instead of giving up
at the first `$`. Test assertions below are deliberately aimed at the
extractor's real behaviour on known-good and known-broken references, because
an extractor that silently finds nothing would make every test here pass
while checking nothing — which is exactly the failure mode being defended
against.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Directories whose contents are vendored copies, build output, or archives of
# dead code, not live scripts this repo runs. `scripts/qnai` was found here.
EXCLUDED_DIRS = {
    ".git",
    ".tmp-ll-venv",
    ".venv",
    "archive",
    "external_backup",
    "node_modules",
    "_attic",
}

# Variables whose value is the repo root (or the script's own directory).
_ROOT_VARS = {
    "REPO",
    "PROJECT_ROOT",
    "PROJECT_DIR",
    "QNA_DIR",
    "QNA_HOME",
    "QNA_ROOT",
    "DIR",
    "SCRIPT_DIR",
}

_ASSIGN_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$')
# A double-quoted path that starts with a variable, e.g. "$REPO/scripts/x.py".
_TOKEN_RE = re.compile(r'"(\$\{?[A-Za-z_][A-Za-z0-9_]*\}?/[^"$\s]+)"')
# A bare `$VAR` — no trailing path. `mkdir -p "$OUT"` is the canonical form: the
# variable alone carries the whole directory. _TOKEN_RE requires a `/` after the
# name, so it matched nothing here and the mkdir never registered as "this line
# creates that path".
_BARE_VAR_RE = re.compile(r'"(\$\{?[A-Za-z_][A-Za-z0-9_]*\}?)"')
_TEE_ARG_RE = re.compile(r'\btee\s+(-\w+\s+)*$')
_WRITE_CMDS_RE = re.compile(r'^\s*(mkdir|touch|cp|rm|mv|git mv|install|chmod)\b')
_ABSOLUTE_RE = re.compile(r'^[A-Za-z]:[\\/]|^/')


def shell_scripts() -> list[Path]:
    """Live shell scripts: everything in the tree that we actually run."""
    found = []
    for path in REPO.rglob("*.sh"):
        rel = path.relative_to(REPO)
        if set(rel.parts) & EXCLUDED_DIRS:
            continue
        # docs/_attic holds retired copies; docs is documentation, not code.
        if "docs" in rel.parts:
            continue
        found.append(path)
    return sorted(found)


def _assignments(lines: list[str]) -> dict[str, str]:
    """Literal `VAR="..."` assignments, in definition order."""
    out: dict[str, str] = {}
    for line in lines:
        match = _ASSIGN_RE.match(line)
        if not match:
            continue
        value = match.group(2).strip()
        # Only fully-quoted literals. `REPO="$(cd ...)"` still qualifies: the
        # substitution is what makes REPO the root, and _resolve knows that.
        if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
            out[match.group(1)] = value[1:-1]
    return out


def _resolve(token: str, assigns: dict[str, str], script_dir: Path) -> str:
    """Expand `$VAR/rest` chains into an absolute path.

    `$SCRIPT_DIR`/`$REPO`-style variables anchor at the script's directory or
    the repo root respectively, so a reference stays correct regardless of the
    caller's working directory. Remaining variables are expanded from the
    script's own assignments, which is what lets `PID_FILE="$QNA_DIR/data/…"`
    be followed instead of skipped.

    A BARE `$VAR` is also expanded — `mkdir -p "$OUT"` is the canonical form,
    where the variable alone carries the whole directory. The chain below
    requires a trailing "/", so without this case the raw text "$OUT" leaks
    through unresolved.
    """
    raw = token
    for _ in range(8):
        bare = re.match(r'^\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?$', raw)
        if bare:
            var = bare.group(1)
            if var == "SCRIPT_DIR":
                return Path(script_dir).as_posix()
            if var in _ROOT_VARS:
                return Path(REPO).as_posix()
            if var in assigns:
                return _resolve(assigns[var], assigns, script_dir)
            break
        match = re.match(r'^\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?/(.*)$', raw)
        if not match:
            break
        var, rest = match.group(1), match.group(2)
        if var == "SCRIPT_DIR":
            base = script_dir
        elif var in _ROOT_VARS:
            base = REPO
        elif var in assigns:
            base = _resolve(assigns[var], assigns, script_dir)
        else:
            break
        raw = (Path(base) / rest).as_posix()
    return raw


def _is_write_target(line: str, token_start: int) -> bool:
    """Is this token an output path (redirect/tee/mkdir/...) rather than an input?

    Decided per token, not per line: `e2b build --template "$X" … | tee -a "$Y"`
    reads `$X` and writes `$Y` on one line, and a line-level rule would drop the
    read and stop covering that file at all.
    """
    before = line[:token_start]
    if re.search(r">>\s*$", before) or re.search(r"(?<![0-9>])>\s*$", before):
        return True
    if _TEE_ARG_RE.search(before):
        return True
    if _WRITE_CMDS_RE.match(line):
        return True
    # An assignment target is a DEFINITION, not a read. `OUT="$REPO/docs/auto/api"`
    # does not fail because the directory is absent — the very next line is
    # `mkdir -p "$OUT"`, and that mkdir is itself excluded as a write. So the
    # path was reported missing by a test that had excluded every legitimate
    # creator of it.
    #
    # This was a real failure on master before 2026-10-02 (verified by stashing
    # the working tree), not something a recent change introduced: three
    # scripts — auto-docs.sh, auto-review.sh, auto-list-files.sh — all create
    # their own output directory before writing to it. A gate that cries wolf
    # on well-formed scripts is a gate nobody reads, so the extractor is fixed
    # rather than the scripts.
    assign = _ASSIGN_RE.match(line)
    if assign and assign.start(2) == token_start:
        return True
    return False


def _is_file_candidate(rel: str) -> bool:
    """Does this repo-relative path name a file rather than a directory or a
    port/protocol token?

    A leaf containing a dot is a file. An extensionless leaf is ambiguous —
    `"$BACKUP_DIR/db"` is a container, `"$SSH_PORT/tcp"` is not a path at all —
    so it counts only when its parent directory already exists. That keeps
    directories out without an allowlist, and deliberately does NOT require a
    dot: `scripts/qnai` was exactly the case that started this, and a filter
    that skipped extensionless paths would be blind to it in the same way both
    quality gates were.
    """
    name = rel.rsplit("/", 1)[-1]
    if not name or name in (".", ".."):
        return False
    if "." in name:
        return True
    return (REPO / rel).parent.is_dir()


def _top_level_names() -> set[str]:
    """Top-level repo entries, used to confirm a path is repo-anchored."""
    return {entry.name for entry in REPO.iterdir()}


def referenced_paths(script: Path) -> list[tuple[str, str]]:
    """Return `(relative_path, "script:line")` for every file a script reads."""
    lines = script.read_text(encoding="utf-8", errors="replace").splitlines()
    assigns = _assignments(lines)
    seen: list[tuple[str, str]] = []
    # Paths this script CREATES. Tracked in order, because "written before the
    # read" is what makes a later read legitimate — auto-list-files.sh builds
    # docs/auto/FILE_LIST.md on its first write and then counts its lines, and
    # that read is of a file the script just made, not a missing repo input.
    #
    # An assignment (`ENGINE="$QNA_DIR/quant_nanggroe/live_engine.py"`) is a
    # DEFINITION. It names a path the script depends on, so it is still reported
    # and still checked — a definition pointing at a file that does not exist
    # is exactly the broken path worth catching. What it is not is a WRITE, so
    # it must not be recorded as self-created.
    # A `mkdir -p` creates the directory; a redirect or `tee` writes a file into
    # a directory that must already exist. Both are excluded as reads, but only
    # mkdir means "this path was not here before the script ran".
    #
    # Collected UP FRONT rather than in line order: the canonical shape is
    #   OUT="$REPO/docs/auto/api"      <- line 4, the definition under test
    #   mkdir -p "$OUT"                <- line 5, the thing that satisfies it
    # so a forward scan reaches the definition before it knows the mkdir is
    # coming. A directory is created for the whole run, not for the lines below.
    self_made_dirs: set[str] = set()
    for line in lines:
        if not re.match(r"\s*mkdir\b", line):
            continue
        for m in _BARE_VAR_RE.finditer(line):
            raw = _resolve(m.group(1), assigns, script.parent)
            if _ABSOLUTE_RE.match(raw) and "$" not in raw:
                try:
                    self_made_dirs.add(Path(raw).relative_to(REPO).as_posix())
                except ValueError:
                    pass
    self_written: set[str] = set()
    for lineno, line in enumerate(lines, start=1):
        if line.lstrip().startswith("#"):
            continue
        # Both forms: "$VAR/rest" and a bare "$VAR" (which `mkdir -p` uses).
        # Deduped by span so a "$VAR/rest" token is not scanned twice.
        tokens = {m.span(): m.group(1)
                  for rx in (_TOKEN_RE, _BARE_VAR_RE)
                  for m in rx.finditer(line)}
        for (start, _end), tok in sorted(tokens.items()):
            assign = _ASSIGN_RE.match(line)
            is_definition = bool(assign) and assign.start(2) == start
            is_mkdir = re.match(r"\s*mkdir\b", line) is not None
            is_write = (not is_definition) and _is_write_target(line, start)
            raw = _resolve(tok, assigns, script.parent)
            if not _ABSOLUTE_RE.match(raw):
                continue
            # Globs and unresolved variables: not a concrete path.
            if any(char in raw for char in '*?$'):
                continue
            # Relativize natively. `raw` comes from _resolve, which joins with
            # the OS separator and carries whatever drive/root the script used;
            # parsing it with a POSIX-only type would keep that drive as a path
            # segment and make every repo-anchored reference look external.
            # Everything downstream is defined in posix terms.
            try:
                rel = Path(raw).relative_to(REPO).as_posix()
            except ValueError:
                continue
            if is_write or is_mkdir:
                # Excluded as a read in both cases. Recorded in self_written for
                # either: a redirect creates the file it names, and a mkdir
                # creates the directory — both mean the path was not here
                # before the script ran, so a later read of it is legitimate.
                self_written.add(rel)
                continue
            if not is_definition and rel in self_written:
                continue
            if is_definition and (rel in self_made_dirs
                                  or any(d.startswith(rel + "/") for d in self_made_dirs)):
                # `OUT="$REPO/docs/auto/api"` followed by `mkdir -p "$OUT"`.
                # The definition names a path the script creates itself.
                continue
            if rel.split("/")[0] not in _top_level_names():
                continue
            if not _is_file_candidate(rel):
                continue
            seen.append((rel, f"{script.relative_to(REPO).as_posix()}:{lineno}"))
    return seen


def _gitignored(rel: str) -> bool:
    """Is `rel` a generated artifact rather than shipped source?

    Uses the repo's own .gitignore instead of a hand-written allowlist, so the
    set stays correct as the ignore rules change.
    """
    result = subprocess.run(
        ["git", "check-ignore", "-q", rel],
        cwd=REPO,
        capture_output=True,
    )
    return result.returncode == 0


def missing_references() -> list[tuple[str, str]]:
    """(referenced_path, "script:line") for every read of a path that is absent
    and is not a generated artifact."""
    missing = []
    for script in shell_scripts():
        for rel, origin in referenced_paths(script):
            if (REPO / rel).exists():
                continue
            if _gitignored(rel):
                continue
            missing.append((rel, origin))
    return missing


# ── The extractor must actually work ────────────────────────────────────
# Without these, every other test here could pass by finding nothing at all,
# which is precisely the "gate that passes because it never looked" defect.


def test_extractor_finds_a_known_good_reference():
    """`qnai.sh` execs the CLI by path, and the CLI is really there."""
    refs = dict(
        (rel, origin) for rel, origin in referenced_paths(REPO / "scripts" / "qnai.sh")
    )
    assert "scripts/qnai.py" in refs, (
        "extractor failed to follow $DIR/scripts/qnai.py in qnai.sh; "
        f"it found only {sorted(refs)}"
    )


def test_extractor_follows_indirection_through_assignments():
    """`$ENGINE` is assigned from another variable, two hops from a root var."""
    refs = dict(
        (rel, origin)
        for rel, origin in referenced_paths(REPO / "scripts" / "qna-heartbeat.sh")
    )
    assert "quant_nanggroe/live_engine.py" in refs, (
        "extractor cannot resolve ENGINE=\"$QNA_DIR/quant_nanggroe/live_engine.py\"; "
        f"it found only {sorted(refs)}"
    )


def test_extractor_distinguishes_reads_from_write_targets():
    """A piped write on the same line must not hide the read beside it.

    `e2b build --template "$T" … | tee -a "$LOG"` reads the template. A
    line-level read/write rule would classify the whole line as a write and
    stop covering this file, which is how a real orphan slips past.
    """
    refs = dict(
        (rel, origin)
        for rel, origin in referenced_paths(REPO / "deploy" / "deploy.sh")
    )
    assert "deploy/platform/e2b.toml" in refs, (
        "extractor dropped the --template read on a line that also has `tee`; "
        f"it found only {sorted(refs)}"
    )


def test_extractor_ignores_port_protocol_tokens():
    """`"$SSH_PORT/tcp"` is not a path and must not be reported as missing."""
    refs = dict((rel, origin) for rel, origin in referenced_paths(REPO / "scripts" / "harden.sh"))
    assert not [rel for rel in refs if rel.endswith("tcp")], (
        f"port/protocol token misparsed as a path: {sorted(refs)}"
    )


# ── The invariant ───────────────────────────────────────────────────────


def test_shell_scripts_reference_only_existing_paths():
    """No live shell script may read a repo path that does not exist.

    This is the third time a rename has orphaned a caller in this repo, and
    all three times the breakage was silent because the caller *guarded* on
    the path instead of asserting it. A guarded reference to a missing file
    reads as protection while being unable to fire.
    """
    missing = missing_references()
    assert not missing, (
        "shell scripts reference repo paths that do not exist:\n"
        + "\n".join(f"  {origin} -> {rel}" for rel, origin in sorted(missing))
    )


def test_orphaned_qnai_reference_is_not_silently_skipped():
    """The auto-init block must not be a no-op that reports nothing.

    The concrete regression: `-f "$REPO/scripts/qnai"` after the rename to
    `qnai.py`. The guard was simply false, so nothing ran and nothing was
    reported while the operator read the surrounding output as success.
    """
    text = (REPO / "scripts" / "auto-init.sh").read_text(encoding="utf-8")
    assert "scripts/qnai\"" not in text and '"$REPO/scripts/qnai"' not in text, (
        "scripts/auto-init.sh still references the pre-rename scripts/qnai; "
        "the block is a silent no-op"
    )
    assert '"$REPO/scripts/qnai.py"' in text, (
        "scripts/auto-init.sh must set up the CLI via scripts/qnai.py"
    )


def test_auto_init_fails_closed_when_cli_is_missing():
    """auto-init is a setup script: silence would read as success.

    It must not merely skip the block. An operator who runs auto-init has no
    other signal, so a missing CLI entry point has to stop the run with an
    error rather than report a clean setup.
    """
    text = (REPO / "scripts" / "auto-init.sh").read_text(encoding="utf-8")
    block = text.split("Setting up qnai CLI", 1)[1].split("\nfi", 1)[0]
    assert "exit 1" in block, (
        "the qnai CLI block must fail closed (exit 1) when the entry point is "
        "missing; a bare `if [ -f … ]; then … fi` reports success it never verified"
    )