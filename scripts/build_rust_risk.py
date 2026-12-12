#!/usr/bin/env python3
"""Build the Rust risk kernel shared library.

Usage:
    python scripts/build_rust_risk.py
    python scripts/build_rust_risk.py --debug

Cargo is looked up through QNA_CARGO, PATH, then the default rustup location.
The script fails closed: a missing toolchain or build failure is an error, not
a silent skip.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from quant_nanggroe.rust_runtime import rust_root

ROOT = Path(__file__).resolve().parents[1]
RUST = rust_root()
MANIFEST = RUST / "qna-risk-core" / "Cargo.toml"


def find_cargo() -> str:
    explicit = os.environ.get("QNA_CARGO")
    if explicit:
        return explicit
    found = shutil.which("cargo")
    if found:
        return found
    for name in ("cargo.exe", "cargo"):
        candidate = Path.home() / ".cargo" / "bin" / name
        if candidate.is_file():
            return str(candidate)
    raise SystemExit(
        "cargo not found; install Rust or set QNA_CARGO to the cargo executable"
    )


def artifact(profile: str) -> Path:
    # Workspace builds write to <workspace>/target, not the member directory.
    base = RUST / "target" / profile
    if os.name == "nt":
        return base / "qna_risk_core.dll"
    if sys.platform == "darwin":
        return base / "libqna_risk_core.dylib"
    return base / "libqna_risk_core.so"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true", help="build the debug profile")
    args = parser.parse_args()
    profile = "debug" if args.debug else "release"
    cargo = find_cargo()
    cmd = [cargo, "build", "--manifest-path", str(MANIFEST)]
    if not args.debug:
        cmd.append("--release")
    print(" ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, cwd=RUST, check=True)
    lib = artifact(profile)
    if not lib.is_file():
        raise SystemExit(f"build succeeded but artifact is missing: {lib}")
    print(lib)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
