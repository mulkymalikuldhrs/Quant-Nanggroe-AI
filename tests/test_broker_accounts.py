"""Broker account discovery + ledger tests (T16.1).

Negative controls:
* an unknown broker returns an empty account list;
* discovery NEVER enables trading;
* an operator toggle survives re-discovery;
* legacy bare-login rows migrate to broker-scoped keys;
* a broker that raises does not stop discovery of the others.
"""

from __future__ import annotations

import asyncio

import pytest

import quant_nanggroe.engine.execution.account_ledger as ledger
from quant_nanggroe.exchange.base import ExchangeConfig
from quant_nanggroe.exchange.factory import ExchangeFactory
from quant_nanggroe.exchange.mt5_broker import MT5Broker


@pytest.fixture(autouse=True)
def _tmp_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "LEDGER_PATH", str(tmp_path / "account_ledger.json"))


class _GhostBroker:
    async def discover_accounts(self):
        return []


class _OneAccountBroker:
    async def discover_accounts(self):
        return [
            {
                "login": 42,
                "server": "Demo",
                "name": "qna",
                "currency": "USD",
                "balance": 1000.0,
            }
        ]


class _BrokenBroker:
    async def discover_accounts(self):
        raise RuntimeError("terminal gone")


def test_unknown_broker_returns_empty_account_list():
    result = asyncio.run(
        ExchangeFactory().discover_all_accounts({"ghost": _GhostBroker()})
    )
    assert result == {"ghost": []}
    assert ledger.load_ledger() == {}


def test_discovery_never_enables_trading():
    new_rows = ledger.record_discovered_accounts(
        "mt5", [{"login": 42, "server": "Demo", "name": "qna"}]
    )
    assert new_rows == 1
    assert ledger.load_ledger()["mt5:42"]["tradable"] is False

    # Re-discovery must not flip the flag either.
    ledger.record_discovered_accounts("mt5", [{"login": 42}])
    assert ledger.load_ledger()["mt5:42"]["tradable"] is False


def test_operator_toggle_survives_rediscovery():
    ledger.record_discovered_accounts("mt5", [{"login": 42}])
    ledger.set_tradable(42, "mt5", True)
    ledger.record_discovered_accounts("mt5", [{"login": 42}])
    assert ledger.load_ledger()["mt5:42"]["tradable"] is True


def test_set_tradable_unknown_account_is_refused():
    with pytest.raises(KeyError):
        ledger.set_tradable(999, "mt5", True)


def test_legacy_bare_login_rows_migrate_to_broker_keys():
    raw = {
        "113901763": {
            "login": 113901763,
            "server": "MetaQuotes-Demo",
            "name": "qna",
            "first_seen": "2026-10-14T02:21:30+00:00",
            "last_seen": "2026-10-30T20:38:22+00:00",
            "trades": 3,
        }
    }
    out = ledger.normalize_ledger(raw)
    assert set(out) == {"mt5:113901763"}
    row = out["mt5:113901763"]
    assert row["broker"] == "mt5"
    assert row["tradable"] is False
    assert row["trades"] == 3
    assert row["server"] == "MetaQuotes-Demo"


def test_duplicate_merge_never_ors_tradable():
    raw = {
        "42": {
            "login": 42,
            "last_seen": "2026-01-01T00:00:00+00:00",
            "tradable": True,
        },
        "mt5:42": {
            "login": 42,
            "last_seen": "2026-02-01T00:00:00+00:00",
            "tradable": False,
        },
    }
    out = ledger.normalize_ledger(raw)
    assert set(out) == {"mt5:42"}
    assert out["mt5:42"]["tradable"] is False
    assert out["mt5:42"]["last_seen"].startswith("2026-02")


def test_failing_broker_is_isolated():
    result = asyncio.run(
        ExchangeFactory().discover_all_accounts(
            {"one": _OneAccountBroker(), "broken": _BrokenBroker()}
        )
    )
    assert result["one"][0]["login"] == 42
    assert result["broken"] == []
    assert ledger.load_ledger()["one:42"]["tradable"] is False


def test_mt5_discovery_without_terminal_is_empty():
    broker = MT5Broker(ExchangeConfig(exchange_id="mt5"))
    assert asyncio.run(broker.discover_accounts()) == []
