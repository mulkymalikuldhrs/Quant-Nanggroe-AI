"""Build the native risk-reduction verifier and install it at the repo root.

The live fail-closed rule F-01 depends on this extension: when
``qna_reduction.pyd``/``.so`` is absent, every caller-asserted
``reduce_only`` is treated as opening risk, so a genuine close is refused
under a LEVEL_1 halt. The artifact is therefore load-bearing and must be
reproducible from source.

Usage:
    .venv/Scripts/python.exe scripts/build_reduction_bridge.py
    .venv/Scripts/python.exe scripts/build_reduction_bridge.py --check

``--check`` recompiles nothing; it only verifies that the installed module
imports and exposes ``verify_risk_reducing``. Exit codes: 0 success,
1 build/install/verification failure, 2 bad usage.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from quant_nanggroe.rust_runtime import rust_root

REPO = Path(__file__).resolve().parents[1]
RUST = rust_root()
PACKAGE = "qna-reduction-py"
ARTIFACT_WINDOWS = RUST / "target" / "release" / "qna_reduction.dll"
ARTIFACT_UNIX = RUST / "target" / "release" / "libqna_reduction.so"
INSTALLED_WINDOWS = REPO / "qna_reduction.pyd"
INSTALLED_UNIX = REPO / "qna_reduction.so"


def _cargo() -> str:
    override = os.environ.get("CARGO")
    if override:
        return override
    found = shutil.which("cargo")
    if found:
        return found
    fallback = Path.home() / ".cargo" / "bin" / ("cargo.exe" if os.name == "nt" else "cargo")
    if fallback.is_file():
        return str(fallback)
    raise SystemExit("cargo not found; set CARGO or add it to PATH")


def build() -> Path:
    env = dict(os.environ)
    env["PYO3_PYTHON"] = sys.executable
    subprocess.run(
        [_cargo(), "build", "-p", PACKAGE, "--release"],
        cwd=RUST,
        env=env,
        check=True,
    )
    source = ARTIFACT_WINDOWS if os.name == "nt" else ARTIFACT_UNIX
    target = INSTALLED_WINDOWS if os.name == "nt" else INSTALLED_UNIX
    if not source.is_file():
        raise SystemExit(f"expected artifact missing: {source}")
    shutil.copy2(source, target)
    return target


def verify() -> None:
    sys.path.insert(0, str(REPO))
    import qna_reduction  # type: ignore[import-not-found]

    assert callable(qna_reduction.verify_risk_reducing)
    assert qna_reduction.verify_risk_reducing(
        "sell", 1.0, "EURUSD", [("EURUSD", "buy", 1.0)]
    ) is True
    assert qna_reduction.verify_risk_reducing(
        "buy", 1.0, "EURUSD", [("EURUSD", "buy", 1.0)]
    ) is False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify only")
    args = parser.parse_args()
    if not args.check:
        target = build()
        print(f"installed {target}")
    verify()
    print("verified qna_reduction.verify_risk_reducing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
