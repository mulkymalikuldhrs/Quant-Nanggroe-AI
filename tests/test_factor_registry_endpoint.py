"""Factor zoos must come from the registry, not file-definition counts."""

from __future__ import annotations

import asyncio


def test_backtest_factors_reports_registry_zoos():
    from quant_nanggroe.api.routes.backtest import list_factors
    from quant_nanggroe.engine.factors.registry import get_default_registry

    rows = asyncio.run(list_factors())
    registry = get_default_registry()
    expected = registry.health()["by_zoo"]
    got = {row["name"]: row["count"] for row in rows}
    assert got == {k: v for k, v in expected.items() if v > 0}
    assert all(row["count"] > 0 for row in rows)
