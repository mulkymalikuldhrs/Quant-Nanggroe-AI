"""Public shim for the walk-forward strategy registry.

The implementation lives in ``_registry_impl``, a normal module in this
tracked package. It used to live in
``archive/strategy_legacy_2026-08-28/engine_strategy/registry.py`` and be
loaded by path with ``importlib.util.spec_from_file_location``. That was
unsound: ``/archive/`` is gitignored (``.gitignore``) and the file was
untracked, so every correctness fix in it was invisible to ``git status``
and lost on a fresh clone -- while this shim, which WAS tracked, kept
reloading the stale copy. The implementation is now a tracked module and
this shim is an ordinary import, so the code and its tests travel together.

This module keeps re-exporting exactly the public names it always did.
Importers must keep working unchanged, so do not narrow ``__all__``.
"""
from ._registry_impl import (
    StrategyMetadata,
    WalkForwardRegistry,
    WalkForwardResult,
    compute_factor_exposures,
    sharpe_ci_to_registry,
)

StrategyMetaRegistry = WalkForwardRegistry

__all__ = [
    "WalkForwardRegistry",
    "StrategyMetaRegistry",
    "WalkForwardResult",
    "StrategyMetadata",
    "compute_factor_exposures",
    "sharpe_ci_to_registry",
]
