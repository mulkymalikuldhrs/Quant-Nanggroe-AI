"""Tests for scripts/weekly_secret_scan.py — read-only scanner self-test."""
# secret-scan-fixture-file: this test module intentionally contains synthetic secret patterns

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "weekly_secret_scan.py"

FAKE_SECRET_LINE = 'API_KEY = "sk-abcdef1234567890abcdef1234567890"'
CLEAN_LINE = 'api_url = "https://api.example.com"'


def _run_scan(tmp_path: Path, files: dict[str, str]) -> subprocess.CompletedProcess:
    """Write files into tmp_path, run scanner against that dir as cwd."""
    for name, content in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    # git-init the tmp dir so git ls-files works
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, capture_output=True)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )


def test_flags_injected_secret_and_redacts_value(tmp_path):
    """A fake secret must be flagged and its value must NOT appear in output."""
    result = _run_scan(tmp_path, {"app/config.py": FAKE_SECRET_LINE})
    out = result.stdout + result.stderr
    # Value must not leak
    assert "sk-abcdef1234567890abcdef1234567890" not in out, f"secret value leaked: {out}"
    # File:line + pattern name present
    assert "app/config.py" in out
    assert "OPENAI_API_KEY" in out
    assert "REDACTED" in out
    assert result.returncode == 1  # HIGH → exit 1


def test_clean_tree_passes(tmp_path):
    """A tree with no secrets passes with exit 0."""
    result = _run_scan(tmp_path, {"app/config.py": CLEAN_LINE})
    assert result.returncode == 0, f"clean tree should pass: {result.stdout} {result.stderr}"
    assert "PASS" in result.stdout


def test_private_key_header_flagged(tmp_path):
    result = _run_scan(
        tmp_path, {"key.pem": "-----BEGIN PRIVATE KEY-----\nMIIE...\n-----END PRIVATE KEY-----"}
    )
    out = result.stdout
    assert "PRIVATE_KEY_HEADER" in out
    assert "MIIE" not in out  # value redacted
    assert result.returncode == 1


def test_aws_access_key_flagged(tmp_path):
    result = _run_scan(tmp_path, {"creds.py": "AWS_KEY = 'AKIAIOSFODNN7EXAMPLE'"})
    out = result.stdout
    assert "AWS_ACCESS_KEY_ID" in out
    assert "AKIAIOSFODNN7EXAMPLE" not in out
    assert result.returncode == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


def test_fixture_marker_suppresses_only_annotated_line(tmp_path):
    result = _run_scan(
        tmp_path,
        {
            "app/config.py": (
                'API_KEY = "sk-abcdef1234567890abcdef1234567890"  # secret-scan-fixture\n'
                'REAL_KEY = "sk-abcdef1234567890abcdef1234567890"\n'
            )
        },
    )
    out = result.stdout + result.stderr
    assert "app/config.py:2" in out
    assert "app/config.py:1" not in out
    assert result.returncode == 1


def test_untracked_worktree_secret_is_scanned(tmp_path):
    (tmp_path / "tracked.py").write_text('value = "safe"\n', encoding="utf-8")
    import subprocess
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "add", "tracked.py"], cwd=tmp_path, capture_output=True, check=True)
    (tmp_path / "scratchpad").mkdir()
    (tmp_path / "scratchpad" / "untracked.py").write_text(
        'API_KEY = "sk-abcdef1234567890abcdef1234567890"\n', encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )
    out = result.stdout + result.stderr
    assert "scratchpad/untracked.py" in out
    assert "sk-abcdef1234567890abcdef1234567890" not in out
    assert result.returncode == 1


def test_lockfiles_suppress_manifest_range_noise(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("weekly_secret_scan", SCRIPT)
    scanner_module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(scanner_module)

    (tmp_path / "pyproject.toml").write_text(
        '[project]\ndependencies = ["demo>=1.0"]\n', encoding="utf-8"
    )
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    dashboard = tmp_path / "dashboard"
    dashboard.mkdir()
    (dashboard / "package.json").write_text(
        '{"dependencies":{"demo":"^1.0.0"}}\n', encoding="utf-8"
    )
    (dashboard / "package-lock.json").write_text('{"lockfileVersion":3}\n', encoding="utf-8")
    monkeypatch.setattr(scanner_module, "REPO", tmp_path)
    assert scanner_module.scan_dependencies() == []
