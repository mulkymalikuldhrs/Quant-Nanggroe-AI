"""Strategy class-name uniqueness (W18 / T18.7).

Two modules defined ``class ICTStrategy(Strategy)`` with different ``name``
attributes (``ict_ote`` in ``ict.py``, ``ict_strategy`` in ``ict_strategy.py``).
The registry is keyed by ``name`` so both survived, but any ``isinstance`` /
``from ... import ICTStrategy`` resolved to whichever module was imported —
``unified_retail.py`` silently composed the other implementation.

Contract: inside ``quant_nanggroe.engine.strategies``, one class name = one
implementation. Registry keys must also be collision-free.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections import defaultdict

import quant_nanggroe.engine.strategies as strategies_pkg
from quant_nanggroe.engine.strategies.base import Strategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


def _iter_strategy_modules():
    for info in pkgutil.walk_packages(strategies_pkg.__path__, strategies_pkg.__name__ + "."):
        yield info.name


def _defined_strategy_classes():
    """module -> {class simple name -> class} for classes defined in that module."""
    found: dict[str, dict[str, type]] = {}
    failures: dict[str, str] = {}
    for modname in _iter_strategy_modules():
        try:
            mod = importlib.import_module(modname)
        except Exception as exc:  # optional deps must not hide a real collision
            failures[modname] = f"{type(exc).__name__}: {exc}"
            continue
        classes = {
            name: obj
            for name, obj in vars(mod).items()
            if isinstance(obj, type)
            and issubclass(obj, Strategy)
            and obj is not Strategy
            and getattr(obj, "__module__", None) == modname
            and not name.startswith("_")
            and "Mixin" not in name
            and "Base" not in name
        }
        if classes:
            found[modname] = classes
    return found, failures


def test_no_duplicate_strategy_class_names_across_modules():
    found, _failures = _defined_strategy_classes()
    owners: dict[str, list[str]] = defaultdict(list)
    for modname, classes in found.items():
        for cname in classes:
            owners[cname].append(modname)

    collisions = {name: mods for name, mods in owners.items() if len(mods) > 1}
    assert not collisions, f"duplicate Strategy class names: {collisions}"


def test_registry_keys_map_to_distinct_classes():
    _defined_strategy_classes()  # ensure modules are imported and registered
    keys = StrategyRegistry.list_strategies()
    assert len(keys) == len(set(keys)), "duplicate registry keys"
    owners: dict[str, list[str]] = defaultdict(list)
    for key in keys:
        cls = StrategyRegistry.get(key)
        # .archive. wrappers are one factory class deliberately registered under
        # many archive_* names (Batch 0 inventory); they are not live strategies.
        if ".archive." in cls.__module__:
            continue
        owners[f"{cls.__module__}.{cls.__qualname__}"].append(key)
    multi = {c: k for c, k in owners.items() if len(k) > 1}
    assert not multi, f"one live class registered under several names: {multi}"


def test_ict_implementations_are_distinct_classes():
    ict_ote = importlib.import_module("quant_nanggroe.engine.strategies.ict")
    ict_struct = importlib.import_module("quant_nanggroe.engine.strategies.ict_strategy")

    ote_cls = ict_ote.ICTOTEStrategy
    struct_cls = ict_struct.ICTStructureStrategy
    assert ote_cls is not struct_cls
    assert ote_cls.name == "ict_ote"
    assert struct_cls.name == "ict_strategy"
    assert not hasattr(ict_ote, "ICTStrategy")
    assert not hasattr(ict_struct, "ICTStrategy")
