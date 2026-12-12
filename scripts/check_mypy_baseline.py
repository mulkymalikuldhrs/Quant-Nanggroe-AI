#!/usr/bin/env python3
"""Run mypy and fail only when type errors grow past the committed baseline.

The repository has never passed ``mypy --strict`` on ``quant_nanggroe/``; the
gate failed on every run and, because it ran before pytest, hid the test suite
too. Deleting the gate would hide new type errors; leaving it absolute keeps the
whole pipeline red. This ratchet records the current debt and fails a pull
request only when its error count increases.

Update the baseline deliberately after paying debt down:

    python scripts/check_mypy_baseline.py --update

The baseline stores the mypy version because error counts differ between
releases; CI pins the same version in ``pyproject.toml``.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = ROOT / ".github" / "mypy-baseline.json"
ERROR_LINE = re.compile(r": error: ")
SHOW_ON_FAILURE = 80


def run_mypy() -> tuple[str, int]:
    command = [
        sys.executable,
        "-m",
        "mypy",
        "quant_nanggroe/",
        "--ignore-missing-imports",
        "--no-error-summary",
        # Pin the platform so Windows and Linux runners produce the same count.
        "--platform",
        "linux",
    ]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return f"{completed.stdout}\n{completed.stderr}", completed.returncode


def mypy_version() -> str:
    completed = subprocess.run(
        [sys.executable, "-m", "mypy", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    raw = (completed.stdout or completed.stderr).strip()
    match = re.search(r"mypy\s+([0-9][^\s(]*)", raw)
    return match.group(1) if match else (raw or "unknown")


def count_errors(output: str) -> int:
    return sum(1 for line in output.splitlines() if ERROR_LINE.search(line))


def load_baseline() -> dict[str, object]:
    if not BASELINE_PATH.exists():
        raise SystemExit(f"missing baseline: {BASELINE_PATH}")
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def write_baseline(errors: int, version: str) -> None:
    payload = {"mypy_errors": errors, "mypy_version": version}
    BASELINE_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {BASELINE_PATH.relative_to(ROOT)}: {payload}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--update",
        action="store_true",
        help="record the current count instead of comparing it",
    )
    args = parser.parse_args()

    version = mypy_version()
    output, mypy_exit = run_mypy()
    errors = count_errors(output)
    print(f"mypy: {version}")
    print(f"mypy errors: {errors} (exit {mypy_exit})")

    if args.update:
        write_baseline(errors, version)
        return 0

    baseline = load_baseline()
    allowed = int(baseline["mypy_errors"])
    print(f"baseline: {allowed} errors ({baseline.get('mypy_version', 'unpinned')})")

    if str(baseline.get("mypy_version", "")) != version:
        print(
            "WARNING: mypy version differs from the baseline; the count may drift.",
            file=sys.stderr,
        )

    if errors > allowed:
        print(
            f"FAIL: type errors grew by {errors - allowed} "
            f"({errors} > {allowed}). Keep new code clean or pay debt down.",
            file=sys.stderr,
        )
        lines = [line for line in output.splitlines() if ERROR_LINE.search(line)]
        for line in lines[:SHOW_ON_FAILURE]:
            print(line, file=sys.stderr)
        if len(lines) > SHOW_ON_FAILURE:
            print(f"... {len(lines) - SHOW_ON_FAILURE} more", file=sys.stderr)
        return 1

    if errors < allowed:
        print(
            f"PASS: {allowed - errors} fewer errors than baseline. "
            "Run with --update to lock the improvement in."
        )
    else:
        print("PASS: no new type errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
