"""Regression: the scheduler-to-pipeline seams that no test crossed.

Two controls existed and were never reached from the default daemon:

G-49 — the weekly KEEP/TUNE/KILL/ARCHIVE review was callable only from
       `run_batch()`, but `CandleScheduler:739` and `qna.py:971` both reach
       `pipeline.run()`. The self-improvement loop had never executed.

G-50 — `_ensemble_signal` appended gene strategies *after* the CPCV gate, so
       they were never evidence-checked. Removing the QNA_ALLOW_UNVALIDATED
       hatch did not close this; it was a separate hole.

Both were invisible because every unit test exercises `run_batch()` directly,
so each piece passed in isolation and the join was never verified. These tests
assert the ordering, which is the property that actually matters.
"""
import ast
from pathlib import Path

import pytest

AUTONOMOUS = (
    Path(__file__).resolve().parents[1]
    / "quant_nanggroe"
    / "engine"
    / "agentic"
    / "autonomous.py"
)


@pytest.fixture(scope="module")
def tree():
    return ast.parse(AUTONOMOUS.read_text(encoding="utf-8"))


def _body(tree, name, is_async=False):
    for node in ast.walk(tree):
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and node.name == name:
            return ast.get_source_segment(AUTONOMOUS.read_text(encoding="utf-8"), node)
    raise AssertionError(f"{name} not found")


# ── G-49 ────────────────────────────────────────────────────────────────

def test_weekly_gate_is_reachable_from_run(tree):
    """The default daemon calls run(); the gate must be on that path."""
    assert "run_self_improvement_review()" in _body(tree, "run")


def test_weekly_gate_still_reachable_from_run_batch(tree):
    """Guard against fixing one path by breaking the other."""
    assert "run_self_improvement_review()" in _body(tree, "run_batch")


def test_gate_runs_inside_the_finally_block(tree):
    """It must not be able to skip when a cycle raises."""
    run_src = _body(tree, "run")
    finally_block = run_src[run_src.index("finally:"):]
    assert "run_self_improvement_review()" in finally_block


def test_position_guard_precedes_self_improvement(tree):
    """Liquidation guard first: it protects capital, the review does not."""
    run_src = _body(tree, "run")
    finally_block = run_src[run_src.index("finally:"):]
    assert (
        finally_block.index("_run_cot_position_guard()")
        < finally_block.index("run_self_improvement_review()")
    )


def test_lock_released_last(tree):
    """A review that raises must not leave the pipeline locked."""
    run_src = _body(tree, "run")
    assert run_src.rstrip().rstrip().endswith("self._run_lock.release()")


# ── G-50 ────────────────────────────────────────────────────────────────

def test_genes_merged_before_the_admission_gate(tree):
    """The bug: genes were appended after admitted_for_symbol()."""
    body = _body(tree, "_ensemble_signal")
    assert body.index("get_all_gene_names()") < body.index("admitted_for_symbol")


def test_genes_face_the_same_evidence_check(tree):
    """Merging before the gate is only meaningful if all_names is passed in."""
    body = _body(tree, "_ensemble_signal")
    assert "all_strategies=all_names" in body
    # and the merge must actually feed all_names, not a throwaway variable
    assert "all_names = all_names + [" in body


def test_gene_loader_failure_is_not_silent(tree):
    """Swallowing this hid why candidates vanished. Now it logs."""
    body = _body(tree, "_ensemble_signal")
    seg = body[body.index("get_all_gene_names()") - 400:
               body.index("get_all_gene_names()") + 400]
    assert "logger.debug" in seg or "logger.warning" in seg