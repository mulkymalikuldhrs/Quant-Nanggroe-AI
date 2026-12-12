"""Journal must not disappear just because no broker account is connected.

A REAL-ONLY refusal from the execution manager used to turn GET /api/journal
into a 503, hiding the canonical journal's real rows. The endpoint now falls
back to a read-only journal read.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from quant_nanggroe import services
from quant_nanggroe.api.routes import journal as journal_route


def test_real_only_refusal_serves_canonical_journal(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_app):
        raise RuntimeError(
            "REAL-ONLY mode: no MT5 account connected. "
            "PaperBroker removed — cannot trade on simulation."
        )

    monkeypatch.setattr(services, "get_execution_manager", refuse)
    response = asyncio.run(
        journal_route.get_journal(
            symbol=None,
            date_from=None,
            date_to=None,
            strategy=None,
            limit=5,
            http_request=SimpleNamespace(app=object()),
        )
    )
    assert response.total_count > 0
    assert len(response.trades) <= 5
    assert all(t.ticker for t in response.trades)
    assert all(t.timestamp.year > 2000 for t in response.trades)


def test_non_real_only_refusal_still_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_app):
        raise RuntimeError("wiring is broken")

    monkeypatch.setattr(services, "get_execution_manager", refuse)
    with pytest.raises(Exception) as excinfo:
        asyncio.run(
            journal_route.get_journal(
                symbol=None,
                date_from=None,
                date_to=None,
                strategy=None,
                limit=5,
                http_request=SimpleNamespace(app=object()),
            )
        )
    assert "Journal unavailable" in str(excinfo.value)
