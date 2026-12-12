"""Tests for one-directional Obsidian vault sync."""
from __future__ import annotations

import hashlib
import importlib.util
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = REPO_ROOT / "scripts" / "sync_obsidian_vault.py"
_spec = importlib.util.spec_from_file_location("sync_obsidian_vault", _MODULE_PATH)
assert _spec is not None and _spec.loader is not None
sync_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync_mod)
sync = sync_mod.sync  # type: ignore  # noqa: E402


def test_sync_creates_notes_with_front_matter():
    with tempfile.TemporaryDirectory() as td:
        vault = Path(td) / "vault"
        result = sync(vault)
        assert result["errors"] == [], result["errors"]
        assert result["created"] > 0
        notes = list(vault.rglob("*.md"))
        assert notes, "no notes created"
        for note in notes:
            text = note.read_text(encoding="utf-8")
            assert text.startswith("---\n"), f"missing front-matter: {note}"
            assert "title:" in text
            assert "type:" in text
            assert "source:" in text
            assert "status:" in text


def test_sync_idempotent():
    with tempfile.TemporaryDirectory() as td:
        vault = Path(td) / "vault"
        r1 = sync(vault)
        assert r1["errors"] == []
        created_first = r1["created"]
        # snapshot hashes
        hashes_before = {
            p: hashlib.sha256(p.read_bytes()).hexdigest() for p in vault.rglob("*.md")
        }
        r2 = sync(vault)
        assert r2["errors"] == []
        assert r2["created"] == 0, "second run created new notes"
        hashes_after = {
            p: hashlib.sha256(p.read_bytes()).hexdigest() for p in vault.rglob("*.md")
        }
        assert hashes_before == hashes_after, "content changed on second run"


def test_sync_does_not_modify_repo():
    # Record repo file mtimes/hashes for a source file before sync.
    src = REPO_ROOT / "AGENTS.md"
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as td:
        vault = Path(td) / "vault"
        sync(vault)
    after = hashlib.sha256(src.read_bytes()).hexdigest()
    assert before == after, "sync modified a repo source file"
