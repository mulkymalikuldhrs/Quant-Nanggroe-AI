"""The scan scope must actually exclude what it claims.

The failure this prevents is a CONFIDENT WRONG NUMBER, so every test here
compares a count against a known fixture rather than asserting a constant. A
test that pins a number would pass while the scope silently drifted.

Mutation notes: the three behaviours that must not be weakened are
  (a) archive/ is pruned,
  (b) a file inside a skipped directory is never yielded, even if the caller
      passes a nested path directly, and
  (c) data/ and config/ are NOT skipped, because real code reads them.
"""
from pathlib import Path

import pytest

from quant_nanggroe.engine.scan_scope import (
    DEBRIS_STEMS,
    SKIP_DIRS,
    SKIP_SUFFIXES,
    count_source,
    should_skip_dir,
    should_skip_file,
    walk_source,
)


# ── the hazard that motivated this: a full copy of the tree inside docs ──────
def test_a_nested_copy_of_the_tree_is_not_counted(tmp_path):
    """A docs/_attic holding 3 .py files must not add 3 to the count.

    This is the exact shape that produced 18,079 "Python files" and two audits
    disagreeing about whether there were 464 or 542 orphan modules.
    """
    (tmp_path / "quant_nanggroe").mkdir()
    (tmp_path / "quant_nanggroe" / "real.py").write_text("x = 1")
    attic = tmp_path / "docs" / "_attic" / "quant_nanggroe"
    attic.mkdir(parents=True)
    for i in range(3):
        (attic / f"copy{i}.py").write_text("y = 2")

    py = [p for p in walk_source(tmp_path) if p.suffix == ".py"]
    assert len(py) == 1, f"expected only the real module, got {[p.name for p in py]}"


def test_archive_is_pruned_not_merely_filtered(tmp_path):
    """archive/ holds 1,073 files; pruning must cost one stat, not 1,073 reads.

    Asserted through the result, because that is the observable behaviour: a
    file that only exists inside archive/ is never yielded.
    """
    arch = tmp_path / "archive" / "strategies"
    arch.mkdir(parents=True)
    (arch / "dead_strategy.py").write_text("pass")
    (tmp_path / "live.py").write_text("pass")

    names = {p.name for p in walk_source(tmp_path)}
    assert "live.py" in names
    assert "dead_strategy.py" not in names


def test_nested_archive_at_any_depth_is_skipped(tmp_path):
    """archive/ nested three levels down is still archive/."""
    deep = tmp_path / "docs" / "old" / "archive" / "engine"
    deep.mkdir(parents=True)
    (deep / "stale.py").write_text("pass")
    (tmp_path / "live.py").write_text("pass")

    assert "stale.py" not in {p.name for p in walk_source(tmp_path)}


# ── the opposite error: hiding state that real code reads ───────────────────
@pytest.mark.parametrize("keep", ["data", "config", "quant_nanggroe"])
def test_state_directories_are_not_hidden(tmp_path, keep):
    """A scan that hides data/ cannot answer "is the account policy wired?".

    account_policy.py reads config/mt5_accounts.yaml. If a counting tool
    excluded config/, it would report that the interlock has no configuration
    source, which is the opposite of the truth.
    """
    d = tmp_path / keep
    d.mkdir()
    (d / "evidence.py").write_text("pass")
    assert "evidence.py" in {p.name for p in walk_source(tmp_path)}


def test_the_tracked_safety_files_are_reachable_by_a_scan(tmp_path):
    """.gitignore ignores /data/ yet 25 files there are tracked and load-bearing."""
    data = tmp_path / "data"
    data.mkdir()
    for name in ("kill_switch_state.json", "trading_permission.json"):
        (data / name).write_text("{}")
    found = {p.name for p in walk_source(tmp_path) if p.is_file()}
    assert {"kill_switch_state.json", "trading_permission.json"} <= found


# ── build output and debris ────────────────────────────────────────────────
def test_build_artifacts_are_not_source(tmp_path):
    """3,864 .ts/.js/.map files in the attic were 46% of it and none were source."""
    (tmp_path / "app.js.map").write_text("{}")
    (tmp_path / "chunk.js").write_text("x")
    (tmp_path / "main.py").write_text("x")
    names = {p.name for p in walk_source(tmp_path)}
    assert names == {"main.py"}


@pytest.mark.parametrize("stem", sorted(DEBRIS_STEMS))
def test_windows_shell_debris_is_not_source(tmp_path, stem):
    """cmd.exe leaks files literally named NUL;, EXISTS, echo, if, -p.

    .gitignore already matches these. A scanner that does not reports them as
    real files, which is how a 92 KB metrics dump named "EXISTS" was once
    counted as a source file.
    """
    (tmp_path / f"{stem}.txt").write_text("junk")
    assert list(walk_source(tmp_path)) == []


def test_bytecode_and_cache_suffixes_are_skipped(tmp_path):
    for suffix in (".pyc", ".map", ".tsbuildinfo", ".db-wal"):
        (tmp_path / f"artifact{suffix}").write_text("x")
    assert list(walk_source(tmp_path)) == []


# ── the API contract itself ────────────────────────────────────────────────
def test_extra_skip_is_honoured_and_means_a_deviation(tmp_path):
    """A tool that needs a different scope must pass it, not edit SKIP_DIRS."""
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "third_party.py").write_text("pass")
    (tmp_path / "mine.py").write_text("pass")

    assert "third_party.py" in {p.name for p in walk_source(tmp_path)}
    pruned = {p.name for p in walk_source(tmp_path, extra_skip={"vendor"})}
    assert pruned == {"mine.py"}


def test_count_source_matches_the_walk(tmp_path):
    for i in range(5):
        (tmp_path / f"m{i}.py").write_text("x")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "old.py").write_text("x")
    assert count_source(tmp_path) == 5


def test_skipped_dirs_are_pruned_before_descending(tmp_path):
    """should_skip_dir is what walk_source calls; both must agree."""
    for name in SKIP_DIRS:
        assert should_skip_dir(name), f"{name} declared in SKIP_DIRS but not skipped"
    for name in ("quant_nanggroe", "data", "config", "tests", "docs"):
        assert not should_skip_dir(name), f"{name} is live and must never be skipped"


def test_should_skip_file_checks_every_path_part(tmp_path):
    """A file under a skipped dir is skipped even when named directly."""
    assert should_skip_file(Path("archive/strategies/dead.py"))
    assert should_skip_file(Path("docs/_attic/quant_nanggroe/real.py"))
    assert not should_skip_file(Path("quant_nanggroe/engine/risk/checks.py"))


def test_suffix_set_is_lowercase_and_matches_case_insensitively(tmp_path):
    (tmp_path / "CHUNK.JS.MAP").write_text("{}")
    assert list(walk_source(tmp_path)) == []
    assert all(s == s.lower() for s in SKIP_SUFFIXES)
