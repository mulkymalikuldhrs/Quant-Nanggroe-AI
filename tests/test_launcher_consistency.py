"""The two launchers must make the SAME decision about money.

`launch.bat` and `launch.sh` are documented mirrors of each other. They were
not: `launch.bat all` deliberately skipped the trading daemon ("fail-closed"),
while `launch.sh all` ran `nohup qna.py daemon &`. An operator on Windows got
API + dashboard + tray and no trading loop; the same operator on Linux or macOS
got the trading loop started in the background with no prompt. Whether real
capital was at risk depended on which OS the operator happened to be running.

They also disagreed on the generated-.env default: launch.bat wrote
QNA_LIVE_TRADING=0, launch.sh wrote QNA_LIVE_TRADING=1.

These tests pin the agreement. They assert on the *committed* file content, not
on runtime behaviour, because the behaviour under test is a decision that only
ever executes on the operator's machine.
"""

from __future__ import annotations

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LAUNCH_BAT = ROOT / "launch.bat"
LAUNCH_SH = ROOT / "launch.sh"


def _read(path: pathlib.Path) -> str:
    """Read a launcher as text regardless of its on-disk line endings."""
    return path.read_text(encoding="utf-8", errors="replace")


def _all_branch(path: pathlib.Path, *, bat: bool) -> str:
    """The body of the `all` branch, i.e. the part an operator runs.

    Isolating the branch is what makes this a real assertion: `launch.sh`
    legitimately contains `nohup qna.py daemon` nowhere else, but `launch.sh
    daemon` (the explicit subcommand) MUST keep launching the daemon. A naive
    "does the file mention qna.py daemon" check would forbid the very command
    the safe design depends on.
    """
    text = _read(path)
    if bat:
        start = text.index(":all\r\n") if ":all\r\n" in text else text.index(":all\n")
        # `:all` runs to the next top-level label or EOF.
        rest = text[start + 1:]
        end = rest.find("\r\n:") if "\r\n:" in rest else rest.find("\n:")
        return rest[:end] if end != -1 else rest
    start = text.index("\n  all)\n")
    end = text.index("\n  *)", start)
    return text[start:end]


# --------------------------------------------------------------------------
# Finding 1: the two launchers must agree on daemon auto-start
# --------------------------------------------------------------------------


def test_both_launchers_declare_the_same_daemon_autostart_decision():
    """`all` starts the daemon on exactly one platform, or neither — never both."""
    bat_starts = "qna.py daemon" in _all_branch(LAUNCH_BAT, bat=True)
    sh_starts = "qna.py daemon" in _all_branch(LAUNCH_SH, bat=False)
    assert bat_starts == sh_starts, (
        "launch.bat `all` starts the trading daemon = "
        f"{bat_starts}, but launch.sh `all` = {sh_starts}. The launchers must "
        "make the same decision; `all` is the path an operator runs without "
        "reading either file."
    )


def test_all_does_not_autostart_the_trading_daemon():
    """The safe default: `all` never starts money-moving software.

    Backgrounding the daemon means it is live the moment the launcher exits,
    with no prompt on the console the operator is watching. `launch.bat` already
    documented this intent; launch.sh did the opposite.
    """
    assert "qna.py daemon" not in _all_branch(LAUNCH_BAT, bat=True)
    assert "qna.py daemon" not in _all_branch(LAUNCH_SH, bat=False)


def test_explicit_daemon_subcommand_still_launches_the_daemon():
    """Guards the fix against over-correction.

    Making `all` fail-closed must not disable the deliberate path: an operator
    who asks for the daemon by name must still get it, on both platforms.
    """
    assert "qna.py daemon" in _read(LAUNCH_BAT)
    assert "qna.py daemon" in _read(LAUNCH_SH)


# --------------------------------------------------------------------------
# Finding 1 (second half): the generated-.env live-trading default
# --------------------------------------------------------------------------


def test_both_launchers_write_the_same_generated_live_trading_default():
    bat = re.search(r"QNA_LIVE_TRADING=(\d)", _read(LAUNCH_BAT))
    sh = re.search(r"QNA_LIVE_TRADING=(\d)", _read(LAUNCH_SH))
    assert bat and sh, "both launchers must still write a QNA_LIVE_TRADING default"
    assert bat.group(1) == sh.group(1), (
        f"launch.bat writes QNA_LIVE_TRADING={bat.group(1)} but launch.sh writes "
        f"{sh.group(1)}. On first run (no .env present) the two platforms opt "
        "into live trading differently."
    )


def test_generated_env_defaults_live_trading_off():
    """The generated .env must not opt a fresh install into real capital."""
    for path in (LAUNCH_BAT, LAUNCH_SH):
        value = re.search(r"QNA_LIVE_TRADING=(\d)", _read(path))
        assert value, f"{path.name} no longer writes a QNA_LIVE_TRADING default"
        assert value.group(1) == "0", (
            f"{path.name} generates .env with QNA_LIVE_TRADING="
            f"{value.group(1)}; the first-run default must be 0 (off)."
        )


# --------------------------------------------------------------------------
# Finding 2: the launcher default is not the live-trading authority
# --------------------------------------------------------------------------


@pytest.mark.parametrize("path", [LAUNCH_BAT, LAUNCH_SH], ids=lambda p: p.name)
def test_launcher_states_where_live_trading_is_actually_decided(path):
    """Both launchers must name the real authority, and disclaim being it.

    The generated .env only applies on a first run with no .env present; an
    operator edit or any script setting the variable overrides it. A launcher
    that reads as the live-trading gate is false confidence, so both files are
    required to point at the money path instead.
    """
    head = _read(path)[:2000]
    assert "build_execution_manager" in head, (
        f"{path.name} must name quant_nanggroe.../builder.py::"
        "build_execution_manager() as where live trading is decided."
    )
    assert re.search(r"NOT the authority", head, re.I), (
        f"{path.name} must explicitly disclaim being the live-trading authority."
    )


# --------------------------------------------------------------------------
# Finding 3: line endings
# --------------------------------------------------------------------------


def test_posix_launcher_is_lf_only():
    """`launch.sh` must have LF endings or /bin/sh fails with "\\r: command not found".

    A CR at end of a shell line is parsed as part of the argument, so `cd "$ROOT"`
    targets a directory named "...\r". Measured on this tree, launch.sh was
    already LF in both the index and the worktree; this test pins that state so
    an editor or a Windows autocrlf checkout cannot silently reintroduce CRLF.
    """
    data = LAUNCH_SH.read_bytes()
    assert b"\r\n" not in data, "launch.sh contains CRLF; it must be LF-only"
    assert b"\n" in data, "launch.sh has no newlines at all"
    assert data.startswith(b"#!/usr/bin/env bash\n"), "launch.sh shebang must be LF-terminated"


def test_windows_launcher_is_crlf():
    """`launch.bat` must be CRLF: cmd.exe cannot parse an LF-only batch file.

    This is the mirror of the rule above and asserts the opposite on purpose —
    the two launchers differ here by necessity, not by accident.
    """
    data = LAUNCH_BAT.read_bytes()
    lines = data.split(b"\n")
    assert data.endswith(b"\r\n"), "launch.bat must end with CRLF"
    assert all(line.endswith(b"\r") for line in lines[:-1]), (
        "launch.bat contains a bare LF; a mixed-ending .bat is not reliably parsed."
    )


def test_run_qna_sh_is_executable():
    """`run_qna.sh` is invoked as `./run_qna.sh`; mode 100644 fails with EACCES."""
    import subprocess

    mode = subprocess.run(
        ["git", "ls-files", "-s", "run_qna.sh"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()[0]
    assert mode == "100755", (
        f"run_qna.sh is mode {mode}, not 100755. `./run_qna.sh` fails with "
        "permission denied on a POSIX host without the executable bit."
    )


def test_gitattributes_pins_shell_script_eol():
    """Pin EOL per file class so autocrlf cannot reintroduce the problem.

    The repo had no .gitattributes while depending on each developer's local
    autocrlf setting. That is what let worktree CRLF and index LF drift apart.
    """
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert re.search(r"^\*\.sh\s+text\s+eol=lf$", attrs, re.M), (
        "*.sh must be pinned to eol=lf in .gitattributes"
    )
    assert re.search(r"^\*\.bat\s+text\s+eol=crlf$", attrs, re.M), (
        "*.bat must be pinned to eol=crlf in .gitattributes"
    )


# --------------------------------------------------------------------------
# Finding 4: junk must not be able to land again
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "junk",
    ["NUL;", "NUL", "%TEMP%/count_exts.bat", ".qna_pid", "EXISTS/", "echo/", "if/"],
)
def test_windows_junk_class_is_ignored(junk):
    """These names come from cmd.exe quoting failures and are junk by construction.

    `--no-index` is essential: an already-tracked junk file stays tracked (removal
    is a separate, deliberate act), and we are asserting only that the NEXT one
    cannot land.
    """
    import subprocess

    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", "--", junk],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, (
        f"{junk!r} is not ignored; a Windows shell-quoting failure can land it again."
    )


def test_gitignore_rules_do_not_shadow_real_source():
    """The broad device-name rules must not swallow legitimate code."""
    import subprocess

    keep = [
        "qna.py",
        "launch.sh",
        "launch.bat",
        "quant_nanggroe/engine/execution/builder.py",
        "dashboard/src/app/page.tsx",
        "scripts/reachability.py",
    ]
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", "--"] + keep,
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode != 0, f"real source is being shadowed by .gitignore: {keep}"


# --------------------------------------------------------------------------
# Finding 5: reachability must know its real entry points
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "entry",
    [
        "qna.py",
        "qna_tray.py",
        "quant_nanggroe/api/app.py",
        "scripts/qna-cli.py",
        "scripts/launch_full.py",
        "scripts/start_production.py",
        "scripts/qna_autonomous_cycle.py",
    ],
)
def test_reachability_declares_module_entry_points(entry):
    """An under-declared root reports reachable code as ORPHAN.

    An ORPHAN verdict reads as permission to delete, so a missing root is worse
    than no scan at all.
    """
    from scripts.reachability import ENTRY_MODULES

    assert entry in ENTRY_MODULES, f"{entry} missing from ENTRY_MODULES"


@pytest.mark.parametrize(
    "entry",
    [
        "launch.bat",
        "launch.sh",
        "run_qna.sh",
        "electron-app/main.js",
        "scripts/activate-trading.sh",
        "scripts/qna-heartbeat.sh",
        "scripts/qnai.py",
    ],
)
def test_reachability_declares_script_entry_points(entry):
    from scripts.reachability import ENTRY_SCRIPTS

    assert entry in ENTRY_SCRIPTS, f"{entry} missing from ENTRY_SCRIPTS"


def test_reachability_entry_points_all_exist_and_are_unique():
    """A root pointing at a deleted path silently shrinks the reachable set."""
    from scripts.reachability import ENTRY_MODULES, ENTRY_SCRIPTS

    declared = ENTRY_MODULES + ENTRY_SCRIPTS
    assert len(declared) == len(set(declared)), "duplicate entry point declared"
    missing = [e for e in declared if not (ROOT / e).exists()]
    assert not missing, f"declared entry points do not exist: {missing}"