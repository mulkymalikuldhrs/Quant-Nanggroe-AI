"""``mlanalytics`` must never make itself trading-eligible.

``quant_nanggroe.engine.registry.AutoRegistry`` auto-walks ``engine.strategies``
and friends (``registry.py:26-36``) and registers ANY class that passes
``_is_strategy_class`` (``registry.py:175-179``), with no lifecycle gate at
registration time. ``engine.strategies.registry.StrategyRegistry`` is the
decorator-side registry merged into it (``registry.py:347-366``).

The failure this guards against is silent and expensive: a class in an analytics
module that subclasses ``Strategy`` — or merely looks like one — becomes a
tradable entry the moment the module is imported, with no gate, no log line a
reader would notice, and no test failing until a live account trades it.

``mlanalytics`` is an analytics package: functions and frozen dataclasses only.
Importing it must change no registry state whatsoever.

This file deliberately imports NOTHING from ``mlanalytics`` except to trigger
the import; the registry state is sampled around a *fresh* import so the check
survives the module already being in ``sys.modules`` from an earlier test.
"""

from __future__ import annotations

import importlib
import sys

import pytest

MLANALYTICS_MODULES = (
    "quant_nanggroe.engine.mlanalytics",
    "quant_nanggroe.engine.mlanalytics.labeling",
    "quant_nanggroe.engine.mlanalytics.meta_labeling",
    "quant_nanggroe.engine.mlanalytics.cross_sectional",
    "quant_nanggroe.engine.mlanalytics.sparse_alpha",
)


def _auto_registry() -> object:
    """Return the live ``AutoRegistry`` singleton."""
    from quant_nanggroe.engine.registry import AutoRegistry

    return AutoRegistry()


def _auto_registry_state() -> dict[str, str]:
    """Snapshot ``AutoRegistry()._registry`` as ``{name: defining module}``."""
    registry = _auto_registry()
    return {name: getattr(cls, "__module__", "") for name, cls in registry.list_strategies().items()}  # type: ignore[attr-defined]


def _decorator_registry_state() -> list[str]:
    """Snapshot ``StrategyRegistry.list_strategies()``."""
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    return list(StrategyRegistry.list_strategies())


def _reimport_fresh(name: str) -> None:
    """Drop ``name`` (and its submodules) from ``sys.modules`` and re-import it.

    ``importlib.invalidate_caches()`` is required so the re-import actually
    re-executes the module body — without it Python may hand back a cached
    compile without re-running the top-level statements, and the side effect
    under test would appear not to happen at all.
    """
    for cached in [m for m in sys.modules if m == name or m.startswith(f"{name}.")]:
        del sys.modules[cached]
    importlib.invalidate_caches()
    importlib.import_module(name)


@pytest.mark.parametrize("module_name", MLANALYTICS_MODULES)
def test_importing_mlanalytics_registers_no_strategy(module_name: str) -> None:
    """A fresh import must leave both registries byte-identical.

    The defect: a ``Strategy`` subclass, or a class the registry's shape check
    mistakes for one, defined anywhere in the package. Because
    ``registry.py:175-179`` registers on sight, the enrollment happens as an
    import side effect — invisible in the module that causes it.
    """
    before_auto = _auto_registry_state()
    before_decorator = _decorator_registry_state()

    _reimport_fresh(module_name)

    assert _auto_registry_state() == before_auto, (
        "importing an mlanalytics module changed AutoRegistry; the package must not "
        "make any class trading-eligible as an import side effect"
    )
    assert _decorator_registry_state() == before_decorator, (
        "importing an mlanalytics module changed StrategyRegistry; only strategies "
        "may register there, and this package defines none"
    )


@pytest.mark.parametrize("module_name", MLANALYTICS_MODULES)
def test_no_mlanalytics_name_appears_in_either_registry(module_name: str) -> None:
    """No registry entry may originate from this package.

    The defect: a module already in ``sys.modules`` before this test runs (an
    earlier test imported it) enrolls a class into a registry the first time it
    executed, and the before/after snapshot above would then compare two
    already-polluted states and pass. Checking provenance directly catches that
    regardless of import order.
    """
    auto_modules = set(_auto_registry_state().values())
    assert not any(m.startswith("quant_nanggroe.engine.mlanalytics") for m in auto_modules), (
        f"AutoRegistry holds entries defined in {sorted(m for m in auto_modules if 'mlanalytics' in m)}; "
        "an analytics package must contribute zero tradable strategies"
    )

    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    for name in StrategyRegistry.list_strategies():
        cls = StrategyRegistry.get(name)
        assert getattr(cls, "__module__", "") != "quant_nanggroe.engine.mlanalytics", (
            f"{name!r} is registered from mlanalytics; it must not be trading-eligible"
        )


def test_mlanalytics_defines_no_strategy_subclass() -> None:
    """No class in the package may subclass ``Strategy``.

    The defect: an analytics class inheriting from ``Strategy`` — perhaps to
    reuse a config dataclass — which makes it an instant registry hit. Checking
    the subclass graph directly does not depend on import order or on the
    registry having been populated.
    """
    from quant_nanggroe.engine.strategies.base import Strategy

    for module_name in MLANALYTICS_MODULES:
        module = importlib.import_module(module_name)
        for attr in vars(module).values():
            if not isinstance(attr, type):
                continue
            assert not issubclass(attr, Strategy), (
                f"{module_name}.{attr.__name__} subclasses Strategy; it would be auto-registered "
                "as a tradable strategy on import"
            )


def test_mlanalytics_imports_neither_strategies_nor_registry() -> None:
    """No module may import from ``engine.strategies`` or ``engine.registry``.

    The defect: reaching into a strategy base class or the registry to wire the
    analytics in "properly". Importing the registry runs its module-level
    ``scan_all()`` (``registry.py:408-411``) as a side effect of importing this
    package — pulling the whole tradable surface in behind an analytics call.
    """
    import ast
    from pathlib import Path

    package_root = Path(importlib.import_module("quant_nanggroe.engine.mlanalytics").__file__).parent
    forbidden = ("quant_nanggroe.engine.strategies", "quant_nanggroe.engine.registry")

    offenders: list[str] = []
    for source in sorted(package_root.glob("*.py")):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if any(node.module == f or node.module.startswith(f"{f}.") for f in forbidden):
                    offenders.append(f"{source.name}: from {node.module} import ...")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if any(alias.name == f or alias.name.startswith(f"{f}.") for f in forbidden):
                        offenders.append(f"{source.name}: import {alias.name}")

    assert not offenders, f"mlanalytics must not import the strategy or registry packages: {offenders}"


def test_no_module_level_optional_ml_dependencies() -> None:
    """``torch``/``lightgbm``/``arch``/``pywt`` must never be imported at module level.

    These are absent from the base install and present only in the ``ml`` extra,
    so a module-level import would make the whole package unimportable on a base
    environment. The check is AST-level and unconditional — it asserts the
    SOURCE does not import them at module scope, so it behaves identically on a
    dev box where the packages are missing and in CI where ``.[dev,ml,data]``
    installs them. A ``find_spec``-based check would pass locally (nothing is
    installed, so nothing is found) and could not detect the CI-only failure.
    """
    import ast
    from pathlib import Path

    optional = {"torch", "lightgbm", "arch", "pywt"}
    package_root = Path(importlib.import_module("quant_nanggroe.engine.mlanalytics").__file__).parent

    offenders: list[str] = []
    for source in sorted(package_root.glob("*.py")):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        module_level: list[ast.stmt] = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module_level.append(node)
            elif isinstance(node, (ast.If, ast.Try)):
                # Conditional/guarded module-level imports count too: they still
                # execute on import and still gate the package behind an extra.
                module_level.append(node)

        def collect(statements: list[ast.stmt]) -> None:
            for stmt in statements:
                if isinstance(stmt, ast.Import):
                    for alias in stmt.names:
                        root = alias.name.split(".")[0]
                        if root in optional:
                            offenders.append(f"{source.name}: module-level import {alias.name}")
                elif isinstance(stmt, ast.ImportFrom):
                    if stmt.module and stmt.module.split(".")[0] in optional:
                        offenders.append(f"{source.name}: module-level from {stmt.module} import ...")
                elif isinstance(stmt, (ast.If, ast.Try)):
                    collect(stmt.body + stmt.orelse + stmt.handlers)

        collect(module_level)

    assert not offenders, (
        f"optional ML dependencies must not be imported at module level: {offenders}. "
        "Import them inside the function that needs them, so one absent package costs one call."
    )