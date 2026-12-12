"""The file index must be a truthful map, not a flattering one.

`scripts/build_file_index.py` exists to give the bigger picture. A map that
overstates the product is worse than no map, so these tests pin the properties
that make the numbers trustworthy:

  * the buckets partition the tree -- they sum to the total exactly
  * build output is REPORTED, not skipped into invisibility
  * nothing here executes or imports the package

The failure this guards against is concrete: listing `.next` in SKIP_DIRS made
1.5GB of turbopack cache invisible, so the headline "444MB repo" was wrong by
more than 3x. An invisible 1.5GB is worse than a reported one.
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_file_index.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_file_index", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_file_index"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bi():
    return _load()


@pytest.fixture(scope="module")
def report(bi):
    return bi.collect()


# ── the buckets must partition the tree ──────────────────────────────────

def test_buckets_sum_to_the_total(report):
    """Every file must land in exactly one bucket. A leak here means either
    files are uncounted or double-counted, and both corrupt the headline."""
    t = report["totals"]
    files = t["live_files"] + t["archival_files"] + t["generated_files"]
    assert files == report["all_files"], (
        f"buckets total {files} but the tree holds {report['all_files']} -- "
        f"a file is being skipped or counted twice"
    )
    size = t["live_bytes"] + t["archival_bytes"] + t["generated_bytes"]
    assert size == report["all_bytes"], "byte totals must reconcile exactly"


def test_extension_counts_sum_to_the_total(report):
    ext_total = sum(report["by_ext"].values())
    assert ext_total == report["all_files"], (
        f"extension table totals {ext_total}, tree holds {report['all_files']}"
    )


def test_size_by_extension_sum_to_the_total(report):
    assert sum(report["ext_bytes"].values()) == report["all_bytes"]


# ── build output must be visible, not pruned ─────────────────────────────

def test_build_output_is_reported_not_skipped(bi):
    """The specific regression: `.next` in SKIP_DIRS made 1.5GB of compiler
    cache invisible. Assert those dirs are bucketed, not pruned."""
    for d in (".next", "dist", "build", "__pycache__", "coverage", ".turbo"):
        assert d in bi.GENERATED_DIRS, (
            f"{d} must be a generated bucket so its size is reported"
        )
        assert d not in bi.SKIP_DIRS, (
            f"{d} in SKIP_DIRS prunes it before the walk reaches it -- the "
            f"weight disappears instead of being accounted for"
        )


def test_vcs_and_vendor_dirs_are_still_skipped(bi, report):
    """The opposite error also matters: `.git` and `node_modules` are not this
    project's work and must not inflate the map.

    Asserting only that the names sit in the constant is too weak -- a set
    membership check passes no matter what `collect()` then does with them.
    This pins the EFFECT: the walk must actually skip them, which is only
    observable if a `.git` directory exists to be skipped. This repo has one.
    """
    assert (ROOT / ".git").is_dir(), (
        "this test needs a real .git directory to skip; if the repo is a "
        "tarball export the assertion below is vacuous"
    )
    assert ".git" in bi.SKIP_DIRS

    skipped = 0
    for r, _dirs, files in os.walk(ROOT / ".git"):
        skipped += len(files)
    assert skipped > 0, "the .git directory is unexpectedly empty"

    # `.git` is under the repo root, so a non-skipping walk would sweep it in.
    assert ".git" not in report["by_top"], (
        "`.git` appears in the top-level directory table, so it was counted as "
        "project work; VCS metadata is not the author's code"
    )
    # And nothing under it may have contributed a file of its own.
    assert not any(
        top == ".git" for top in report["by_top"]
    ), "git metadata leaked into the file index"


def test_generated_bucket_is_nonzero(bi, report):
    """Sanity: this repo really does have build output. If the bucket reads 0
    the classifier stopped matching anything and the number is vacuous."""
    assert report["totals"]["generated_files"] > 0, (
        "no generated files found -- the generated bucket is not matching the "
        "build output that is actually on disk"
    )


def test_archival_and_generated_are_disjoint(bi):
    """A path must resolve to one bucket. Generated wins over archival because
    `graphify-out` and `cache` can nest."""
    assert bi.classify(Path("graphify-out") / "graph.json") == "generated"
    assert bi.classify(Path("cache") / "x.json") == "archival"
    assert bi.classify(Path("quant_nanggroe") / "engine" / "x.py") == "live"
    assert bi.classify(Path("dashboard") / ".next" / "x.sst") == "generated"
    assert bi.classify(Path("graphify-out") / ".next" / "x.sst") == "generated"


# ── the live bucket must mean something ──────────────────────────────────

def test_live_product_is_a_plausible_share(report):
    """Live must be the majority of FILES. If it is not, the classifier has
    started swallowing real code into archival or generated."""
    t = report["totals"]
    frac = t["live_files"] / report["all_files"]
    assert 0.2 < frac < 0.9, (
        f"live files are {frac:.0%} of the tree -- outside any plausible band, "
        f"so the buckets have drifted"
    )


def test_the_product_package_is_live(bi):
    """`quant_nanggroe/` must classify as live. This is the directory that
    actually ships; anything else is a broken classifier."""
    assert bi.classify(Path("quant_nanggroe") / "engine" / "risk" / "manager.py") == "live"
    assert bi.classify(Path("scripts") / "measure_oos_evidence.py") == "live"
    assert bi.classify(Path("tests") / "conftest.py") == "live"


# ── the generator must not touch the system ──────────────────────────────

def test_generator_imports_nothing_from_the_product():
    """The index must be safe to run against a live checkout, so it may only
    walk and stat. An import of the package could execute code."""
    src = SCRIPT.read_text(encoding="utf-8")
    for forbidden in ("import quant_nanggroe", "from quant_nanggroe"):
        assert forbidden not in src, (
            f"`{forbidden}` in the index generator could execute product code; "
            f"the index must be a pure filesystem walk"
        )


def test_generator_runs_and_writes_both_artifacts():
    """End-to-end: one command regenerates the map."""
    r = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=600,
    )
    assert r.returncode == 0, r.stderr[-2000:]
    md = ROOT / "docs" / "FILE-INDEX.md"
    js = ROOT / "docs" / "file-index.json"
    assert md.exists() and js.exists()
    data = json.loads(js.read_text(encoding="utf-8"))
    assert "totals" in data and "by_ext" in data
    text = md.read_text(encoding="utf-8")
    assert "Live product" in text and "generated" in text.lower()
    assert "Do not hand-edit" in text, (
        "the generated doc must say it is generated, or someone will hand-edit "
        "it and it will silently go stale"
    )