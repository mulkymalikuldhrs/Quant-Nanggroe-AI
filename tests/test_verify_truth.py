"""AST-based decorator counting and branch-agnostic git facts (W19 / T19.1).

The regex counter in ``scripts/verify_truth.py`` (``count_decorators`` with
``@StrategyRegistry.register``) inflated the live strategy count because the
pattern also matches inside comments, docstrings, and the factored
``_register_*`` helper forms the repo actually uses. The count must come from
the AST, the same parse the interpreter sees.

The branch facts were pinned to ``origin/master..master`` while the working
branch is ``reconstruct_rust`` — a hardcoded upstream is wrong for any branch
that is not master. Branch/upstream must be resolved dynamically, and a branch
without an upstream must degrade to information-only (never a failure), which
is what the staleness-compare exclusion in verify_truth already promises.
"""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

from scripts.verify_truth import (
    branch_ahead_behind,
    count_decorators_ast,
)

# --- AST decorator counting -------------------------------------------------


def _tree(src: str) -> ast.AST:
    return ast.parse(textwrap.dedent(src))


def test_calls_inside_helper_definitions_are_not_counted():
    """The counter must not fabricate registrations it cannot bind.

    ``StrategyRegistry.register(cls)`` inside a helper that never runs in this
    module's import is a *mention*, not a registration. Module-level calls and
    decorated definitions are what the interpreter actually executes on import;
    that is exactly the two forms the registry supports
    (``tests/test_strategy_class_uniqueness.py`` exercises both surfaces).
    """
    src = """
        def _register_named(cls):
            return StrategyRegistry.register(cls)  # never executed here

        def later():
            if cond():
                StrategyRegistry.register(make())  # also never executed here

        @StrategyRegistry.register
        class AStrategy(Strategy):
            pass
    """
    assert count_decorators_ast(_tree(src)) == 1


def test_submodule_member_and_attribute_access_counted():
    src = """
        from quant_nanggroe.engine.strategies.registry import StrategyRegistry

        @StrategyRegistry.register
        class FStrategy(Strategy):
            pass
    """
    assert count_decorators_ast(_tree(src)) == 1


def test_non_registry_decorators_ignored():
    src = """
        @staticmethod
        @AgentRegistry.register
        class G:
            pass
    """
    assert count_decorators_ast(_tree(src)) == 0


def test_nested_classes_counted_once():
    src = """
        @StrategyRegistry.register
        class Outer(Strategy):
            @StrategyRegistry.register
            class Inner(Strategy):
                pass
    """
    assert count_decorators_ast(_tree(src)) == 2


def test_ast_count_beats_regex_on_archive_wrappers_file():
    """The regression that motivated T19.1: same file, two answers.

    The regex counted ``@StrategyRegistry.register`` text; the AST counts
    decorated ``class`` definitions, which is what the registry itself does.
    """
    src = """
        # factored: @StrategyRegistry.register mentioned in a comment
        def _mention():
            '''@StrategyRegistry.register'''
            return "@StrategyRegistry.register"

        @StrategyRegistry.register
        class RealStrategy(Strategy):
            pass
    """
    assert count_decorators_ast(_tree(src)) == 1


# --- dynamic branch facts ----------------------------------------------------


def test_ahead_behind_uses_the_current_branch(monkeypatch):
    """The upstream pair must be derived from the checked-out branch."""
    calls: list[list[str]] = []

    def fake_git(*args: str) -> str:
        calls.append(list(args))
        if args[:1] == ("rev-parse",) and "--abbrev-ref" in args:
            # Distinguish "name the current branch" from "name its upstream":
            # both are rev-parse --abbrev-ref calls.
            target = args[-1]
            if "@{upstream}" in target:
                return "origin/reconstruct_rust"
            return "reconstruct_rust"
        if args[:2] == ("rev-list", "--count") and len(args) >= 3:
            range_ = args[2]
            return "7" if range_ == "origin/reconstruct_rust..reconstruct_rust" else "0"
        return ""

    monkeypatch.setattr("scripts.verify_truth._git", fake_git)
    ahead, behind = branch_ahead_behind()

    assert (ahead, behind) == (7, 0)
    assert any("origin/reconstruct_rust..reconstruct_rust" in " ".join(c) for c in calls)


def test_branch_without_upstream_is_information_only(monkeypatch):
    """A missing upstream must not fabricate a number and must not raise."""

    def fake_git(*args: str) -> str:
        if args[:1] == ("rev-parse",) and "--abbrev-ref" in args:
            return "reconstruct_rust"
        return ""  # upstream query and rev-list both fail

    monkeypatch.setattr("scripts.verify_truth._git", fake_git)
    ahead, behind = branch_ahead_behind()

    assert ahead == behind == 0


def test_detached_head_is_information_only(monkeypatch):
    def fake_git(*args: str) -> str:
        return ""  # no branch name at all

    monkeypatch.setattr("scripts.verify_truth._git", fake_git)
    assert branch_ahead_behind() == (0, 0)
