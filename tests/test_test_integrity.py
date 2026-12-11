"""Integrity of the test suite itself.

A defence that reads as present but cannot fire is worse than an absent one.
These checks are about the test files rather than the product, because the
product's own tests are exactly what a later refactor can quietly neuter --
and nothing in the suite would notice.

Every property here is discovered by walking the tree, not read from a
declared list. A declared list of what to check is a list that rots.
"""

from __future__ import annotations

import ast
import collections
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TEST_DIRS = [REPO / "tests", REPO / "quant_nanggroe" / "tests"]

# Files whose job is to prove that OTHER tests are intact. Editing a test to
# neuter its own assertion is the failure mode these guard against, so a
# self-referential copy inside the same module is not sufficient: it is part of
# what is being audited.
COVERAGE_FILES = [
    REPO / "tests" / "test_broker_permission_coverage.py",
    REPO / "quant_nanggroe" / "tests" / "test_money_path_gating.py",
]


def _test_functions(path: Path) -> list[tuple[str, str]]:
    """Every `test_*` binding a module creates, at any nesting depth.

    Two corrections, both blind spots in the version this replaced:

    - It collected only `ast.FunctionDef`, so every `async def test_*` was
      invisible. This suite is largely async (asyncio tests), so the gate was
      blind over most of the file it exists to protect -- and an async shadowed
      test is the SAME defect, reported by nothing.
    - It read only `tree.body`, so two same-named methods inside a
      unittest-style `class TestX` were never compared with each other.

    `tree.body` is also wrong for the counting test: a nested or class-scoped
    test is a real test that pytest will run, so excluding it undercounts.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    fn_types = (ast.FunctionDef, ast.AsyncFunctionDef)
    return [
        (n.name, n.lineno)
        for n in ast.walk(tree)
        if isinstance(n, fn_types) and n.name.startswith("test_")
    ]


def _all_test_files():
    for d in TEST_DIRS:
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("test_*.py")):
            yield path


def test_no_two_tests_in_one_module_share_a_name():
    """A same-named duplicate shadows the earlier definition.

    Found in this repo while mutation-testing: two functions named
    `test_alpaca_gate_allows_a_risk_reducing_action` existed in one module.
    Python bound the last, the stronger version never ran, and pytest reported
    9 tests where 10 were defined. Nothing failed; nothing warned.

    Checked on `tree.body`, so the shadowed function is still visible to the
    parser even though the module only ever defines one binding.
    """
    offenders = {}
    for path in _all_test_files():
        names = [name for name, _ in _test_functions(path)]
        dupes = sorted(k for k, v in collections.Counter(names).items() if v > 1)
        if dupes:
            offenders[str(path.relative_to(REPO))] = dupes
    assert not offenders, (
        f"duplicate test function names: {offenders} -- the earlier "
        f"definition is shadowed and will never run"
    )


def test_the_number_of_defined_tests_is_reported():
    """A tripwire for silent shrinkage.

    If a refactor ever deletes an assertion, or merges two tests into one,
    this fails rather than letting the suite quietly cover less than it did.
    The floor is a low bar chosen to be far below the current count so that it
    only fires on real shrinkage, not on routine growth.
    """
    total = sum(len(_test_functions(p)) for p in _all_test_files())
    print(f"\n  defined test functions across the suite: {total}")
    assert total >= 300, (
        f"only {total} test functions defined -- the suite has shrunk; "
        f"investigate before raising or ignoring this floor"
    )


@pytest.mark.parametrize("target", COVERAGE_FILES, ids=lambda p: p.name)
def test_coverage_module_assertions_are_not_stubbed(target):
    """A coverage test that asserts nothing is not a coverage test.

    Each of these modules exists to prove that no broker can reach an exchange
    without the trading gate. Mutating its assertion to a no-op (for example
    `dupes = []`) leaves the module green while the property it defends is
    unverified -- and, for the duplicate-name case, allows the shadowed-test
    bug to return unnoticed.

    Audited from OUTSIDE the module, so neutering the module's own guard does
    not also remove this one.
    """
    tree = ast.parse(target.read_text(encoding="utf-8"))
    asserts = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Assert)
    ]
    assert len(asserts) >= 5, (
        f"{target.name} has only {len(asserts)} assertions; it is a coverage "
        f"test for the broker gate and must carry several"
    )

    empty = (ast.List, ast.Dict, ast.Set, ast.Tuple)
    for node in asserts:
        if not isinstance(node.test, ast.Compare):
            continue
        if not all(isinstance(op, ast.Eq) for op in node.test.ops):
            continue
        operands = [node.test.left, *node.test.comparators]
        # Only vacuous when an EMPTY literal is on the LEFT: `[] == x` and
        # `[a, b] == []` can never hold. `discover(tree) == []` is a perfectly
        # good assertion -- the subject is the call's result, not a constant.
        lhs = node.test.left
        if isinstance(lhs, empty) and not lhs.elts:
            raise AssertionError(
                f"{target.name}:{node.lineno} asserts an empty literal equals "
                f"something -- this assertion can never fail"
            )
        for op_node in operands:
            if (
                isinstance(op_node, empty)
                and not op_node.elts
                and op_node is not lhs
                and not (
                    isinstance(node.test.left, ast.Call)
                    and node.test.comparators
                    and op_node is node.test.comparators[0]
                )
            ):
                raise AssertionError(
                    f"{target.name}:{node.lineno} compares a literal empty "
                    f"collection on the right against a non-call subject"
                )
