"""Strategy registry API routes.

Provides discovery of live strategy registry via the StrategyRegistry singleton.
Supports listing and metadata queries for all registered trading strategies.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from quant_nanggroe.engine.strategies.registry import StrategyRegistry, get_strategy_metadata

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/registry")
async def strategy_registry() -> dict[str, Any]:
    """Return all registered strategies from the live StrategyRegistry.

    Wired to the real @StrategyRegistry.register decorator-based loader
    so the API always reflects what the engine can actually run.
    """
    names = StrategyRegistry.list_strategies()
    strategies = []
    for name in sorted(names):
        try:
            meta = get_strategy_metadata(name)
            # ponytail: some strategies define description as property object — coerce
            desc = meta.get("description", "")
            strategies.append({
                "id": name,
                "name": str(meta.get("name", name)),
                "description": desc if isinstance(desc, str) else str(desc),
            })
        except ValueError:
            strategies.append({"id": name, "name": name, "description": ""})
    return {"strategies": strategies, "count": len(strategies)}


@router.get("/registry/{name}")
async def strategy_detail(name: str) -> dict[str, Any]:
    """Return metadata for a single registered strategy."""
    try:
        meta = get_strategy_metadata(name)
        # ponytail: property-object description breaks pydantic → coerce (list endpoint :37 pattern)
        out = dict(meta)
        _desc = out.get("description", "")
        out["description"] = _desc if isinstance(_desc, str) else str(_desc)
        if not isinstance(out.get("name", name), str):
            out["name"] = str(out.get("name", name))
        return out
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Strategy '{name}' not found")
