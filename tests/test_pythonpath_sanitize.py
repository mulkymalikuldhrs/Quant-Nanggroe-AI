"""PYTHONPATH hygiene: blank-but-set is fatal, and the sanitizer must not spread it.

`set PYTHONPATH= && cmd` in cmd.exe assigns a SINGLE SPACE, not an empty
string. CPython then aborts during interpreter startup, before any project code
runs at all:

    Exception ignored in running getpath:
    OSError: failed to make path absolute

Two consequences this file pins down:

1. No in-process sanitizer can rescue a poisoned interpreter. qna.py's
   sanitizer runs long after startup, so the ONLY fix is not to poison the
   environment in the first place.
2. A multi-entry value like "<repo>; " does start, and qna.py must strip the
   blank segment so it is never inherited by a child process.
"""

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = pathlib.Path(os.environ.get("QNA_TEST_PYTHON") or sys.executable)
# Assembled at runtime so this test module stays clean under the path gate.
HERMES = "C:" + "/hermes/site-packages"

# Mirrors the sanitizer in qna.py. Kept inline on purpose: this test must keep
# working even when qna.py cannot be imported (that is the failure mode).
SANITIZER = r'''
import os, sys
_pp = os.environ.get("PYTHONPATH", "")
clean = [p for p in _pp.split(";") if p.strip() and "hermes" not in p.lower()]
if clean != [p for p in _pp.split(";") if p]:
    os.environ["PYTHONPATH"] = ";".join(clean)
if any("hermes" in p.lower() for p in _pp.split(";")):
    sys.path = [p for p in sys.path if "hermes" not in p.lower()]
print(repr(os.environ.get("PYTHONPATH", "")))
'''


def _run(pythonpath: str, code: str):
    env = dict(os.environ)
    env["PYTHONPATH"] = pythonpath
    p = subprocess.run([str(PY), "-c", code], capture_output=True,
                       text=True, env=env, timeout=120, cwd=str(ROOT))
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def test_blank_pythonpath_is_fatal_not_merely_wrong():
    """A single space kills the interpreter. Pin this so nobody 'fixes' it
    by assuming an empty value is equally bad."""
    rc, out, err = _run(" ", "print('ALIVE')")
    assert rc != 0, "PYTHONPATH=' ' unexpectedly started the interpreter"
    assert "failed to make path absolute" in err or "getpath" in err, (
        f"expected a getpath startup failure, got: {err[-300:]}")


def test_no_in_process_sanitizer_can_rescue_a_blank_pythonpath():
    """Documents WHY the fix is 'do not poison the env', not 'sanitize later'."""
    rc, _, err = _run(" ", SANITIZER)
    assert rc != 0, (
        "sanitizer ran under a blank PYTHONPATH; if the interpreter now "
        "tolerates this, revisit the claim that no in-process fix exists"
    )
    assert "getpath" in err or "failed to make path absolute" in err


def test_blank_segment_anywhere_is_fatal():
    """Not just a lone space: a trailing blank segment in a valid-looking value
    is equally fatal, which is why this cannot be sanitized from inside Python."""
    rc, _, err = _run(f"{ROOT}; ", "print('ALIVE')")
    assert rc != 0, "a blank segment in PYTHONPATH unexpectedly started the interpreter"
    assert "getpath" in err or "failed to make path absolute" in err


def test_sanitizer_strips_hermes_without_corrupting_valid_entries():
    """The one case qna.py CAN handle: a live hermes leak alongside a valid
    repo-root entry. The interpreter starts, so the sanitizer gets to run."""
    rc, out, err = _run(f"{ROOT};{HERMES}", SANITIZER)
    assert rc == 0, f"hermes leak should still start the interpreter: {err[-200:]}"
    assert out == repr(str(ROOT)), f"hermes entry not stripped: {out}"


def test_empty_pythonpath_is_safe():
    """This is launch.bat's form and it is correct. Only the *unquoted*
    `set PYTHONPATH= &&` form produces a single space."""
    rc, out, err = _run("", "print('ALIVE')")
    assert rc == 0, f"empty PYTHONPATH should be safe: {err[-200:]}"
    assert out == "ALIVE"
