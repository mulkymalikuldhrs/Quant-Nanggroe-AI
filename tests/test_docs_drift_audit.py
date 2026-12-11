"""Tests for docs_drift_audit.py (T10.3)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "docs_drift_audit.py"
PYTHON = sys.executable


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    root = cwd or REPO
    return subprocess.run(
        [PYTHON, str(SCRIPT), "--root", str(root)] + args,
        cwd=str(root),
        capture_output=True,
        text=True,
    )


def test_clean_tree_exits_zero(tmp_path: Path):
    """A clean markdown tree with valid references exits 0."""
    # Create a temp repo structure
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (tmp_path / "README.md").write_text("# Root\n\nSee `scripts/foo.py` for details.\n")
    (docs_dir / "guide.md").write_text("# Guide\n\nRefer to `README.md` and `scripts/foo.py:10`.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "foo.py").write_text("# Line 1\n" * 20)

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 0
    assert "No drift detected" in result.stdout


def test_broken_file_line_exits_one(tmp_path: Path):
    """A markdown file with out-of-range line reference exits 1."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (tmp_path / "README.md").write_text("# Root\n\nSee `scripts/foo.py:999` for details.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "foo.py").write_text("# Line 1\n" * 10)  # Only 10 lines

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 1
    assert "DRIFT" in result.stdout or "line-out-of-range" in result.stdout
    # Row should name the claim
    assert "foo.py:999" in result.stdout


def test_missing_file_exits_one(tmp_path: Path):
    """A markdown file referencing a non-existent file exits 1."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (tmp_path / "README.md").write_text("# Root\n\nSee `scripts/missing.py` for details.\n")
    (tmp_path / "scripts").mkdir()

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 1
    assert "DRIFT" in result.stdout or "missing-file" in result.stdout or "path-not-exist" in result.stdout
    assert "missing.py" in result.stdout


def test_backtick_path_not_exist_exits_one(tmp_path: Path):
    """A backticked path that doesn't exist exits 1."""
    (tmp_path / "README.md").write_text("# Root\n\nSee `nonexistent/file.py` for details.\n")

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 1
    assert "path-not-exist" in result.stdout or "DRIFT" in result.stdout
    assert "nonexistent/file.py" in result.stdout


def test_write_report(tmp_path: Path):
    """--write saves the markdown report."""
    (tmp_path / "README.md").write_text("# Root\n\nSee `scripts/foo.py` for details.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "foo.py").write_text("# Line 1\n")

    report_path = tmp_path / "drift_report.md"
    result = _run(["--write", str(report_path)], cwd=tmp_path)
    assert result.returncode == 0
    assert report_path.exists()
    content = report_path.read_text()
    assert "No drift detected" in content or "|" in content  # table or clean message


def test_file_line_range_start_end(tmp_path: Path):
    """file:start-end range validated correctly."""
    (tmp_path / "README.md").write_text("# Root\n\nSee `scripts/foo.py:5-15` for details.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "foo.py").write_text("# Line 1\n" * 10)  # Only 10 lines

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 1
    assert "line-out-of-range" in result.stdout


def test_root_md_files_scanned(tmp_path: Path):
    """Root-level *.md files are scanned, not just docs/."""
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\nSee `scripts/bar.py`.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "bar.py").write_text("# ok\n")

    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 0


def test_excludes_archive_and_auto(tmp_path: Path):
    """Files under docs/archive/ and docs/auto/ are excluded."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "archive").mkdir()
    (tmp_path / "docs" / "auto").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n\nSee `scripts/foo.py`.\n")
    (tmp_path / "docs" / "archive" / "old.md").write_text("# Old\n\nSee `scripts/missing.py`.\n")
    (tmp_path / "docs" / "auto" / "gen.md").write_text("# Gen\n\nSee `scripts/missing.py`.\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "foo.py").write_text("# ok\n")

    # Should pass - archive/auto files with broken refs are ignored
    result = _run(["--check"], cwd=tmp_path)
    assert result.returncode == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))