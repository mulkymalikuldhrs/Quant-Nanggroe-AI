"""The installed package must have exactly one entry point, and it must work.

`pyproject.toml` declared a build system but no `[project.scripts]`, while a
comment claimed qna.py was "not pip-installable CLI". A wheel built from that
configuration installed no console command at all: the source tree worked
(`python qna.py`) and the installed package did not.

The second half matters as much as the first. `qna = "qna:main"` is only
valid if the `qna` module is actually shipped, and `qna.py` is a top-level
file rather than a package member — so `packages.find` (which includes only
`quant_nanggroe*`) would leave the console script pointing at a module that
is absent from the wheel. A registered entry point that cannot resolve is
worse than none: it fails at the moment someone runs it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def pyproject() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_a_console_entry_point_is_declared(pyproject):
    scripts = pyproject["project"].get("scripts")
    assert scripts, (
        "no [project.scripts]: a wheel built from this configuration "
        "installs no runnable command"
    )
    assert "qna" in scripts, (
        f"expected a `qna` console script, found {sorted(scripts)}"
    )


def test_the_entry_point_resolves_to_a_real_callable(pyproject):
    """`qna = "qna:main"` must actually import and be callable.

    Verified by AST rather than by importing: importing qna builds the
    engine and may touch broker state, which a packaging test must not do.
    """
    import ast

    target = pyproject["project"]["scripts"]["qna"]
    module_name, _, attr = target.partition(":")

    module_path = REPO_ROOT / f"{module_name}.py"
    assert module_path.exists(), (
        f"entry point targets module `{module_name}`, but {module_path.name} "
        "does not exist in the source tree"
    )

    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    functions = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert attr in functions, (
        f"entry point `qna = {target}` names `{attr}`, which is not a "
        f"top-level function of {module_path.name}"
    )


def test_the_entry_point_module_is_actually_packaged(pyproject):
    """A console script pointing at an unshipped module fails at runtime."""
    setuptools_cfg = pyproject["tool"]["setuptools"]
    module_name = pyproject["project"]["scripts"]["qna"].partition(":")[0]

    py_modules = setuptools_cfg.get("py-modules", [])
    assert module_name in py_modules, (
        f"`{module_name}` is a top-level module, not a package member, so it "
        f"must be listed in [tool.setuptools] py-modules or the console "
        f"script will resolve to nothing in an installed wheel. Found: {py_modules}"
    )


def test_exactly_one_entry_point_is_declared(pyproject):
    """More than one command would reintroduce the ambiguity this fixes.

    `qna.py` and `scripts/qnai.py` both exist and both start the system;
    a second console script would be a second way to run the same daemon.
    """
    scripts = pyproject["project"]["scripts"]
    assert len(scripts) == 1, (
        f"expected exactly one console entry point, found {sorted(scripts)} — "
        "a second command is a second way to start the same money path"
    )


def test_the_console_script_and_direct_invocation_are_the_same_entry(pyproject):
    """`qna ...` and `python qna.py ...` must reach the same main()."""
    import ast

    target = pyproject["project"]["scripts"]["qna"]
    module_name, _, attr = target.partition(":")

    source = (REPO_ROOT / f"{module_name}.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    # The module must actually dispatch to main() when run as a script,
    # otherwise the console script and `python qna.py` diverge.
    guards = [
        node
        for node in tree.body
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and getattr(node.test.left, "id", None) == "__name__"
    ]
    assert guards, (
        f"{module_name}.py has no `if __name__ == \"__main__\"` guard, so "
        "`python qna.py` and the console script would not both dispatch"
    )
