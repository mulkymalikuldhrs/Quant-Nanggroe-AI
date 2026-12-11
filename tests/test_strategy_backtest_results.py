"""Backtest-results reads a repository artifact, not a retired drive letter.

The route previously joined a hardcoded ``D:`` path that exists on no
checkout and returned ``{"strategies": [], "summary": {}}`` — an empty success
that read like "zero strategies were tested". Absence is now explicit.
"""

from __future__ import annotations

import asyncio

from quant_nanggroe.api.routes import strategies as routes


def test_missing_artifact_reports_unavailable_not_zero(tmp_path, monkeypatch):
    missing = tmp_path / "backtest_all_results.md"
    monkeypatch.setattr(routes, "_BACKTEST_RESULTS_PATH", missing)

    payload = asyncio.run(routes.get_backtest_results())

    assert payload["available"] is False
    assert payload["strategies"] == []
    assert payload["summary"] == {}
    assert payload["path"] == str(missing)
    assert "not present" in payload["note"]
    assert "D:" not in payload["path"]
