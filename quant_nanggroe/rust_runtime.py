"""Locate the standalone QNA Rust project.

The Rust workspace was split out of this repository on 2026-12-11. Native
callers resolve its root through one function so a checkout can point at the
sibling project, an installed tree, or an explicit environment override.

Resolution order:

1. ``QNA_RUST_ROOT`` when set (must exist).
2. Sibling ``qna_rust`` directory next to the Python repository.
3. Legacy in-repository ``rust`` directory, kept as a fallback for existing
   packaged deployments.

A missing root is returned as the expected sibling path; callers that require a
native artifact must fail with their own error rather than fall back silently.
"""

from __future__ import annotations

import os
from pathlib import Path

RUST_ROOT_ENV = "QNA_RUST_ROOT"


def rust_root() -> Path:
    """Return the directory that holds the QNA Rust workspace."""
    override = os.environ.get(RUST_ROOT_ENV, "").strip()
    if override:
        return Path(override).expanduser()

    repo_root = Path(__file__).resolve().parents[1]
    sibling = repo_root.parent / "qna_rust"
    if sibling.is_dir():
        return sibling

    legacy = repo_root / "rust"
    if legacy.is_dir():
        return legacy
    return sibling


def rust_python_path(unit: str) -> Path:
    """Return ``<rust_root>/<unit>/python`` for a PyO3 unit."""
    return rust_root() / unit / "python"
