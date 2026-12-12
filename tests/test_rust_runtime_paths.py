"""The Rust workspace lives outside this repository; these pin that contract.

The 2026-12-11 split moved the workspace to the sibling ``qna_rust`` project.
These tests do not need a compiled artifact: they prove where the loaders look
and that an explicit override still wins.
"""

from __future__ import annotations

from pathlib import Path

from quant_nanggroe.engine.risk import rust_drawdown
from quant_nanggroe.rust_runtime import RUST_ROOT_ENV, rust_root


def test_explicit_override_wins(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(RUST_ROOT_ENV, str(tmp_path))
    assert rust_root() == tmp_path


def test_default_root_is_the_sibling_project(monkeypatch) -> None:
    monkeypatch.delenv(RUST_ROOT_ENV, raising=False)
    repo_root = Path(__file__).resolve().parents[1]
    root = rust_root()
    assert root == repo_root.parent / "qna_rust"
    assert not (repo_root / "rust").exists(), "the in-repo Rust tree must stay removed"


def test_drawdown_candidates_resolve_in_the_sibling_project(monkeypatch) -> None:
    monkeypatch.delenv(rust_drawdown._DLL_ENV, raising=False)
    monkeypatch.delenv(RUST_ROOT_ENV, raising=False)
    candidates = rust_drawdown._candidate_paths()
    assert candidates, "the loader must always have candidate paths"
    first = candidates[0]
    assert first.parent == rust_root() / "target" / "release"
    assert first.name in rust_drawdown._library_names()
    # Workspace build output must precede the stale per-member copy.
    legacy = rust_root() / "qna-risk-core" / "target" / "release"
    assert any(p.parent == legacy for p in candidates)


def test_explicit_library_override_narrows_candidates(monkeypatch, tmp_path: Path) -> None:
    library = tmp_path / "qna_risk_core.dll"
    monkeypatch.setenv(rust_drawdown._DLL_ENV, str(library))
    assert rust_drawdown._candidate_paths() == [library]
