"""G-01/G-02: the COT position guard must run on BOTH pipeline entry points.

THE INVARIANT
  `AutonomousPipeline` has two entry points and the daemon can be running
  either one:

    * `run()`       — reached only by `candle_scheduler.py:704`
                      (`await pipeline.run(...)`)
    * `run_batch()` — reached by `scheduler.py:156` and by the manual
                      trigger route `api/routes/scheduler.py:83`

  `qna.py:548-558` starts `CandleScheduler` FIRST and falls back to
  `PipelineScheduler` only on exception, so `run()` is the default trading
  path. `scan_and_close_conflicts` (the guard, `cot_position_guard.py:146`)
  had exactly ONE call site, inside `run_batch()`. In the default daemon
  configuration the guard therefore never executed at all.

  The invariant pinned here: EACH entry point, considered on its own, must
  reach the COT guard. Asserting "the module contains a call to the guard"
  would be vacuous — that was the pre-existing broken state and it passed
  such a check. So this walks the AST per function.

HOW THE AST ASSERTION WORKS
  `_guard_calls(fn)` collects, from within a single function definition,
  every call that either (a) invokes `scan_and_close_conflicts` by name, or
  (b) invokes `_run_cot_position_guard()`. Case (b) is legitimate: both
  entry points route through one shared helper, which makes the two paths
  symmetric by construction rather than by discipline.

  Collection is scoped to one `FunctionDef` node, so a call living in
  `run_batch()` contributes NOTHING to `run()`'s verdict and vice versa.
  `test_guard_removal_from_either_entry_point_is_detected` exercises that
  directly by mutating each function in isolation.

  `scan_and_close_conflicts` CLOSES REAL MONEY
  (`cot_position_guard.py:130-136`: only when COT conflicts AND pnl < 0).
  So `run()` runs it on every completed cycle — including cycles that bailed
  out because data fetch died or risk vetoed, matching `run_batch`, whose
  guard also runs after per-symbol failures — but NOT on a cycle that unwinds
  by raising. Pinned by the two cadence tests at the end.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
from pathlib import Path
from typing import Any

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

# The guard function. Either spelling of the import is accepted.
_GUARD_NAMES = {"scan_and_close_conflicts"}
# The shared helper both entry points are required to call.
_GUARD_HELPER = "_run_cot_position_guard"

_MODULE_PATH = Path(inspect.getfile(AutonomousPipeline)).parent / "autonomous.py"
assert _MODULE_PATH.is_file(), f"autonomous.py not found at {_MODULE_PATH}"


# ── AST helpers ─────────────────────────────────────────────────────


def _class_methods() -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    tree = ast.parse(_MODULE_PATH.read_text(encoding="utf-8"))
    cls = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.ClassDef) and n.name == "AutonomousPipeline"
    )
    return {
        n.name: n for n in cls.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _entry_point(name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    return _class_methods()[name]


def _callee_name(node: ast.Call) -> str | None:
    f = node.func
    return getattr(f, "attr", None) or getattr(f, "id", None)


def _is_guard_call(node: ast.Call) -> bool:
    """True for a direct guard call or a shared-helper call."""
    return _callee_name(node) in _GUARD_NAMES | {_GUARD_HELPER}


def _guard_calls(fn: ast.AST) -> list[int]:
    """Line numbers of COT-guard invocations reachable from this function."""
    return sorted(
        node.lineno for node in ast.walk(fn)
        if isinstance(node, ast.Call) and _is_guard_call(node)
    )


# ── The invariant: per entry point ──────────────────────────────────


def test_run_reaches_the_cot_guard():
    """`run()` is the DEFAULT daemon path — it must guard."""
    lines = _guard_calls(_entry_point("run"))
    assert lines, (
        "AutonomousPipeline.run() never invokes the COT position guard. "
        "CandleScheduler (the default daemon, qna.py:548-558) reaches the "
        "guard only through run(), so without this call the COT conflict "
        "exit never executes in production (G-01)."
    )


def test_run_batch_reaches_the_cot_guard():
    """`run_batch()` was the only guarded path; it must stay guarded."""
    lines = _guard_calls(_entry_point("run_batch"))
    assert lines, (
        "AutonomousPipeline.run_batch() no longer invokes the COT position "
        "guard. This is the path the API lifespan and the manual trigger "
        "route take; removing it silently disables a live risk control."
    )


def test_both_entry_points_route_through_one_shared_helper():
    """Symmetry must come from a single definition, not two copies.

    Two independently-edited call sites are exactly what let the paths
    drift apart in the first place. Each entry point calls the same helper
    exactly once, and that helper is what actually invokes the guard.
    """
    for name in ("run", "run_batch"):
        calls = _guard_calls(_entry_point(name))
        assert len(calls) == 1, (
            f"{name}() invokes the COT guard {len(calls)} times (lines "
            f"{calls}); expected exactly one shared-helper call so the two "
            f"scheduler paths cannot diverge."
        )

    helper = _entry_point(_GUARD_HELPER)
    direct = [
        node.lineno for node in ast.walk(helper)
        if isinstance(node, ast.Call) and _callee_name(node) in _GUARD_NAMES
    ]
    assert direct, (
        f"{_GUARD_HELPER}() does not itself call scan_and_close_conflicts; "
        f"the entry points would call a helper that guards nothing."
    )


def test_the_guard_helper_is_the_only_invocation_site():
    """No stale duplicate call site may linger beside the shared helper.

    A second, independently-edited invocation is how this defect returns:
    one copy gets fixed, the other silently rots.
    """
    tree = ast.parse(_MODULE_PATH.read_text(encoding="utf-8"))
    sites = sorted(
        node.lineno for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _callee_name(node) in _GUARD_NAMES
    )
    assert len(sites) == 1, (
        f"scan_and_close_conflicts is invoked at lines {sites}; expected "
        f"exactly one site, inside {_GUARD_HELPER}()."
    )


# ── The guard must report itself ────────────────────────────────────


def _bare_pipeline() -> AutonomousPipeline:
    """An AutonomousPipeline with no broker, no network, no disk state.

    `__new__` bypasses `_init_services()`: these tests exercise only the
    guard helper's own accounting, which is pure local state.
    """
    pipe = AutonomousPipeline.__new__(AutonomousPipeline)
    pipe._em = None
    pipe._cot_guard_invocations = 0
    pipe._cot_guard_failures = 0
    pipe._cot_positions_closed = 0
    return pipe


@pytest.fixture
def patched_guard():
    """Swap `scan_and_close_conflicts` in the guard module; restore after."""
    from quant_nanggroe.engine.risk import cot_position_guard

    original = cot_position_guard.scan_and_close_conflicts

    def _install(fake):
        cot_position_guard.scan_and_close_conflicts = fake

    yield _install
    cot_position_guard.scan_and_close_conflicts = original


def test_guard_helper_counts_invocations_and_closes(patched_guard):
    """A guard that runs invisibly is the same as one that does not run."""
    pipe = _bare_pipeline()
    seen: list[Any] = []

    def _one_close(em):
        seen.append(em)
        return [{"ticket": 7, "symbol": "EURUSD", "side": "buy", "pnl": -12.5}]

    patched_guard(_one_close)
    assert pipe._run_cot_position_guard() == 1
    assert seen == [None], "the guard must receive this pipeline's _em"
    assert pipe._cot_guard_invocations == 1
    assert pipe._cot_positions_closed == 1
    assert pipe._cot_guard_failures == 0

    patched_guard(lambda em: [])
    assert pipe._run_cot_position_guard() == 0
    assert pipe._cot_guard_invocations == 2, "a 0-close run still ran"
    assert pipe._cot_positions_closed == 1


def test_guard_helper_counts_a_crash_instead_of_hiding_it(patched_guard):
    """Fail closed on reporting: a crash is counted, not silently swallowed."""

    def _boom(em):
        raise RuntimeError("guard exploded")

    pipe = _bare_pipeline()
    patched_guard(_boom)
    assert pipe._run_cot_position_guard() == 0, "a crash must not propagate"
    assert pipe._cot_guard_invocations == 1
    assert pipe._cot_guard_failures == 1, (
        "a guard that reports healthy because it crashed is worse than an "
        "absent guard; the failure must be counted."
    )


# ── Cadence: completed cycles guard, aborted cycles do not ──────────


def _runnable_pipeline() -> AutonomousPipeline:
    """Enough of a pipeline for run() to reach its guard clause and stop.

    `run()` fails at Step 1 (data fetch) when no broker is present, which is
    a COMPLETED cycle that returns a result — the exact cadence pinned here.
    Nothing touches MT5, the network, or the kill switch.
    """
    from quant_nanggroe.engine.agentic.self_correction import SelfCorrection

    pipe = _bare_pipeline()
    pipe._run_lock = asyncio.Lock()
    pipe.correction = SelfCorrection()

    async def _no_data(*a, **kw):
        return None

    pipe._fetch_data = _no_data
    return pipe


async def test_a_completed_cycle_runs_the_guard():
    """A failed cycle is still a completed cycle: it guards, like run_batch."""
    pipe = _runnable_pipeline()
    calls: list[int] = []
    pipe._run_cot_position_guard = lambda: calls.append(1)

    result = await pipe.run("EURUSD")

    assert result.success is False, "sanity: data fetch failed this cycle"
    assert calls == [1], (
        "run() completed normally and did not run the COT guard; a bailed-out "
        "cycle must still guard, or the guard's cadence differs between the "
        "two entry points."
    )


async def test_an_aborted_cycle_does_not_run_the_guard():
    """A cancelled cycle must NOT liquidate real positions.

    `scan_and_close_conflicts` closes real money. Scheduler shutdown cancels
    the in-flight `run()`; liquidating on that unwind would be a new
    money-path defect introduced by the fix.
    """

    async def _cancelled(*a, **kw):
        raise asyncio.CancelledError()

    pipe = _runnable_pipeline()
    pipe._fetch_data = _cancelled
    calls: list[int] = []
    pipe._run_cot_position_guard = lambda: calls.append(1)

    with pytest.raises(asyncio.CancelledError):
        await pipe.run("EURUSD")

    assert calls == [], "an aborted cycle must not run the COT guard"
    assert not pipe._run_lock.locked(), "the run lock must still be released"


# ── The mutation proof ──────────────────────────────────────────────


def _guard_statement_span(name: str) -> tuple[int, int]:
    """Line span of the statement that carries an entry point's guard call.

    `run()` guards inside `if sys.exc_info()[0] is None:` and `run_batch()`
    guards as a bare expression statement. A mutation therefore cannot just
    delete one line — removing the sole body of an `if` is a syntax error.
    Returns (first_line, last_line) of the innermost enclosing statement.
    """
    fn = _entry_point(name)
    calls = [
        n for n in ast.walk(fn)
        if isinstance(n, ast.Call) and _callee_name(n) == _GUARD_HELPER
    ]
    assert len(calls) == 1, (
        f"{name}() is expected to hold exactly one {_GUARD_HELPER} call to "
        f"locate a mutation target; found {len(calls)}"
    )
    call = calls[0]
    stmt: ast.stmt = call
    for cand in ast.walk(fn):
        if not isinstance(cand, ast.stmt) or cand is call:
            continue
        if cand.lineno <= call.lineno <= (cand.end_lineno or cand.lineno):
            # Innermost = smallest span that still contains the call.
            if (cand.end_lineno or cand.lineno) - cand.lineno <= (
                (stmt.end_lineno or stmt.lineno) - stmt.lineno
            ):
                stmt = cand
    return (stmt.lineno, stmt.end_lineno or stmt.lineno)


@pytest.mark.parametrize("victim", ["run", "run_batch"])
def test_guard_removal_from_either_entry_point_is_detected(victim):
    """Mutation proof: drop the guard from EITHER path and be caught.

    This is what makes the per-function AST assertion non-vacuous. Removing
    the call from `run()` must be detected even though `run_batch()` still
    calls it, and vice versa.
    """
    src = _MODULE_PATH.read_text(encoding="utf-8")
    start, end = _guard_statement_span(victim)
    other = "run_batch" if victim == "run" else "run"
    other_before = _guard_calls(_entry_point(other))

    mutated = src.splitlines(keepends=True)
    indent = " " * (len(mutated[start - 1]) - len(mutated[start - 1].lstrip()))
    original = "".join(mutated[start - 1 : end])
    assert _GUARD_HELPER in original, (
        f"mutation did not apply: lines {start}-{end} are {original!r}, "
        f"expected them to contain a {_GUARD_HELPER} call"
    )
    mutated[start - 1 : end] = [f"{indent}pass  # MUTANT: guard removed\n"]

    cls = next(
        n for n in ast.walk(ast.parse("".join(mutated)))
        if isinstance(n, ast.ClassDef) and n.name == "AutonomousPipeline"
    )
    fns = {
        n.name: n for n in cls.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    assert not _guard_calls(fns[victim]), (
        f"mutation failed to remove the guard from {victim}()"
    )
    assert _guard_calls(fns[other]) == other_before, (
        f"sanity check failed: mutating {victim}() also disturbed {other}(); "
        f"the two entry points must stay independently mutable, otherwise "
        f"the per-function assertion cannot tell them apart."
    )
    assert _guard_calls(fns[_GUARD_HELPER]), (
        "sanity check failed: the shared helper itself lost its guard call"
    )
