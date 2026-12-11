"""Strategies Package — auto-load all strategies from canonical path.

All strategies live in this directory. The historical
``quant_nanggroe.engine.strategy.strategies`` shim was removed; no
backward-compat alias remains.
"""
from __future__ import annotations

import logging
import os as _os
from pathlib import Path

log = logging.getLogger('strategies')

_strategies_dir = Path(__file__).parent

_explicit_order = [
    'dhaher_system',
    'msnr_alchemist_pro',
    'tradebobby_smc_scanner',
]

_modules = list(_explicit_order)
_loaded = set(_explicit_order)

for f in sorted(_strategies_dir.glob('*.py')):
    mod_name = f.stem
    if mod_name.startswith('_') or mod_name in _loaded:
        continue
    _modules.append(mod_name)
    _loaded.add(mod_name)

for mod_name in _modules:
    try:
        __import__(f'quant_nanggroe.engine.strategies.{mod_name}', globals(), locals(), [], 0)
    except ImportError as e:
        log.warning("Skipped %s: %s", mod_name, e)

# The glob above only walks this directory. ML strategies live in the
# ``ml`` subpackage and were never registered, so the gate evaluated 115 of
# the 116 decorated strategies.
try:
    __import__('quant_nanggroe.engine.strategies.ml.strategies', globals(), locals(), [], 0)
except ImportError as e:
    log.warning("Skipped ml.strategies: %s", e)

# Archive subpackage is NOT auto-imported (P3-SIGNAL-QUALITY: registry =
# live strategies only; archive copies are research artifacts). Opt-in for
# offline research only: QNA_ALLOW_ARCHIVE=1.
if _os.environ.get("QNA_ALLOW_ARCHIVE") == "1":
    try:
        __import__('quant_nanggroe.engine.strategies.archive', globals(), locals(), [], 0)
    except Exception as e:
        log.warning("Skipped archive package: %s", e)

# ── Public convenience API ────────────────────────────────────
from quant_nanggroe.engine.strategies import registry as _registry_mod  # noqa: E402

_StrategyRegistry = _registry_mod.StrategyRegistry
_create_strategy = _registry_mod.create_strategy
_get_strategy_metadata = _registry_mod.get_strategy_metadata
_list_all_strategies = _registry_mod.list_strategies


def _is_live(name: str) -> bool:
    if name.startswith("archive_"):
        return False
    # Exclude fail-closed strategies requiring external models
    if name in {"kronos", "kronos_ensemble"}:
        return False
    return True


def create_strategy(name: str, lifecycle=None, **kwargs):
    """Create a LIVE strategy instance (archive_ names rejected, fail-closed)."""
    if not _is_live(name):
        log.warning("create_strategy rejected archive copy: %s", name)
        return None
    cls = _StrategyRegistry.get(name)
    if cls is not None and "archive" in getattr(cls, "__module__", "").split("."):
        log.warning("create_strategy rejected archive-module copy: %s", name)
        return None
    return _create_strategy(name, lifecycle=lifecycle, **kwargs)


def list_strategies() -> list[str]:
    """List LIVE strategy names (archive_ duplicates excluded)."""
    return [n for n in _list_all_strategies() if _is_live(n)]


def get_strategy_metadata(name: str) -> dict:
    """Get metadata for a LIVE strategy (archive_ names raise, fail-closed)."""
    if not _is_live(name):
        raise ValueError(f"Strategy '{name}' is an archive copy, not tradable")
    return _get_strategy_metadata(name)


StrategyRegistry = _StrategyRegistry

__all__ = ["create_strategy", "list_strategies", "get_strategy_metadata", "StrategyRegistry"]