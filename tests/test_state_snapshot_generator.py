"""STATE.md must report the canonical capital verdict, not UNKNOWN.

The generator scraped verify_truth.py's stdout for a phrase and fell back to
``UNKNOWN`` when it did not match, so STATE.md contradicted TRUTH.md's explicit
NO-GO. It also timed out verify_truth at 60s and booked a passing check as
FAIL. These tests pin the corrected behaviour.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load_generator():
    path = REPO / "scripts" / "generate_state_snapshot.py"
    spec = importlib.util.spec_from_file_location("_state_gen_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def gen():
    return _load_generator()


def test_read_capital_verdict_returns_the_no_go_sentence(gen, monkeypatch, tmp_path):
    truth = tmp_path / "TRUTH.md"
    truth.write_text(
        "## Capital verdict\n\n"
        "- Trading permission map: **BLOCKED_ALL**\n\n"
        "**No validated edge exists. Real capital is NO-GO, enforced in code.**\n\n"
        "## PnL\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(gen, "ROOT", tmp_path)

    verdict = gen.read_capital_verdict()

    assert "NO-GO" in verdict, verdict
    assert verdict != "UNKNOWN"


def test_read_capital_verdict_unknown_when_no_sentence(gen, monkeypatch, tmp_path):
    truth = tmp_path / "TRUTH.md"
    truth.write_text("## Capital verdict\n\n- nothing here\n", encoding="utf-8")
    monkeypatch.setattr(gen, "ROOT", tmp_path)

    assert gen.read_capital_verdict() == "UNKNOWN"


def test_state_md_shows_the_canonical_verdict(gen):
    git_info = {
        "head": "abc123", "head_short": "abc123", "branch": "main",
        "commit_time": "2026-11-27T00:00:00+00:00",
        "staged": 0, "unstaged": 1, "untracked": 2, "ahead": 0, "behind": 0,
    }
    body = gen.generate_state_md(
        git_info,
        {"done": 3},
        {"exit_code": 0, "stdout": "", "stderr": "", "passed": True},
        {"exit_code": 0, "stdout": "", "stderr": "", "passed": True},
        "2026-11-27T00:00:00+00:00",
        capital_verdict="No validated edge exists. Real capital is NO-GO, enforced in code.",
    )
    assert "NO-GO" in body
    assert "Capital Verdict" in body
    assert "UNKNOWN" not in body.split("## Capital Verdict")[1]


def test_state_md_warns_when_truth_is_stale(gen):
    git_info = {
        "head": "abc123", "head_short": "abc123", "branch": "main",
        "commit_time": "", "staged": 0, "unstaged": 0, "untracked": 0,
        "ahead": 0, "behind": 0,
    }
    body = gen.generate_state_md(
        git_info,
        {"done": 1},
        {"exit_code": 1, "stdout": "TRUTH.md STALE — repo state changed",
         "stderr": "", "passed": False},
        {"exit_code": 0, "stdout": "", "stderr": "", "passed": True},
        "",
        capital_verdict="No validated edge exists. Real capital is NO-GO.",
    )
    assert "STALE" in body
    assert "NO-GO" in body


def test_verify_truth_runs_with_a_generous_timeout(gen, monkeypatch):
    """The 60s default timed out a ~70s check and reported PASS as FAIL."""
    seen = {}

    def _fake_run_cmd(cmd, cwd=None, capture=True, timeout=60):
        seen["timeout"] = timeout
        return 0, "ok", ""

    monkeypatch.setattr(gen, "run_cmd", _fake_run_cmd)
    gen.run_verify_truth_check()
    assert seen["timeout"] >= 120
