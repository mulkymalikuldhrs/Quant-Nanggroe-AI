"""Broker detection and terminal-catalog suffix resolution.

The terminal's symbol list is the only authority. These tests use synthetic
catalogs shaped like the three target brokers so a suffix table can never pass
for evidence:

* Exness appends ``m``/``m2`` or uses cents accounts (``.c``/``dm``);
* Valetax uses lowercase ``.vx``/``.vcx``;
* TickMill uses bare, ``.pro`` or ``m`` names.

A pair the terminal does not host must stay unresolved. Returning a bare
``XAUUSD`` that the terminal never listed is the failure mode that turns a
resolver bug into an order refusal (or, worse, the wrong instrument).
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.execution.broker_profiles import (
    BrokerSymbolCatalog,
    detect_broker,
    is_forex_pair,
    select_account,
)
from quant_nanggroe.engine.fx_symbols import normalize_fx_symbol


class Account:
    def __init__(self, login: int, server: str, name: str = "") -> None:
        self.login = login
        self.server = server
        self.name = name


# ── broker identity ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "field,value,want",
    [
        ("server", "Exness-MT5Real8", "exness"),
        ("server", "ExnessKE-MT5Trial9", "exness"),
        ("company", "Exness Technologies Ltd", "exness"),
        ("server", "ValetaxIntl-Live2", "valetax"),
        ("company", "Valetax LLC", "valetax"),
        ("server", "TickmillUK-Live", "tickmill"),
        ("company", "Tickmill Ltd", "tickmill"),
        ("server", "MetaQuotes-Demo", "unknown"),
        ("server", "", "unknown"),
    ],
)
def test_detect_broker_by_server_or_company(field, value, want):
    kwargs = {"server": "", "company": "", "name": ""}
    kwargs[field] = value
    identity = detect_broker(**kwargs)
    assert identity.broker_id == want
    assert identity.is_supported is (want != "unknown")


def test_detect_broker_prefers_server_over_account_name():
    identity = detect_broker(
        server="ValetaxIntl-Live2",
        company="",
        name="exness-handle",
    )
    assert identity.broker_id == "valetax"
    assert identity.matched_field == "server"


def test_unknown_broker_has_no_suffix_guesses():
    identity = detect_broker(server="MetaQuotes-Demo", company="MetaQuotes Ltd")
    assert identity.profile.suffix_hints == ()


# ── terminal catalog resolution ──────────────────────────────────────────


def _exness(symbols):
    return BrokerSymbolCatalog(symbols, server="Exness-MT5Real8")


def _valetax(symbols):
    return BrokerSymbolCatalog(symbols, company="Valetax LLC")


def _tickmill(symbols):
    return BrokerSymbolCatalog(symbols, server="TickmillUK-Live")


def test_exness_unpunctuated_suffix_resolves():
    catalog = _exness({"XAUUSDm": 4, "EURUSDm": 4, "GBPUSDm": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name == "XAUUSDm"
    assert match.canonical == "XAUUSD"
    assert match.suffix == "m"
    assert match.source == "broker_hint"


def test_exness_cent_account_keeps_lowercase_suffix():
    catalog = _exness({"XAUUSD.c": 4, "EURUSD.c": 4, "GBPUSD.c": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name == "XAUUSD.c"
    assert match.suffix == "c"


def test_exness_dm_suffix_resolves():
    catalog = _exness({"XAUUSDm": 4, "XAUUSD.dm": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name in {"XAUUSDm", "XAUUSD.dm"}
    assert match.trade_mode == 4


def test_disabled_exact_symbol_is_not_selected():
    catalog = _exness({"XAUUSD": 0, "XAUUSDm": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name == "XAUUSDm"


def test_exact_hosted_symbol_wins_and_preserves_case():
    catalog = _valetax({"XAUUSD.vx": 4, "XAUUSD.vcx": 4})
    match = catalog.resolve("XAUUSD.vx")
    assert match is not None
    assert match.name == "XAUUSD.vx"
    assert match.source == "exact"


def test_valetax_vcx_resolves_for_canonical_input():
    catalog = _valetax({"XAUUSD.vcx": 4, "EURUSD.vcx": 4})
    match = catalog.resolve("XAU/USD")
    assert match is not None
    assert match.name == "XAUUSD.vcx"
    assert match.suffix == "vcx"


def test_tickmill_pro_suffix_resolves():
    catalog = _tickmill({"XAUUSD.pro": 4, "EURUSD.pro": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name == "XAUUSD.pro"


def test_tickmill_bare_symbol_resolves():
    catalog = _tickmill({"XAUUSD": 4, "EURUSD": 4})
    match = catalog.resolve("xauusd")
    assert match is not None
    assert match.name == "XAUUSD"
    assert match.source == "exact"


def test_uppercase_exness_suffix_is_recognised_only_from_broker_hints():
    catalog = _exness({"XAUUSDM": 4, "EURUSDM": 4})
    match = catalog.resolve("XAUUSD")
    assert match is not None
    assert match.name == "XAUUSDM"


def test_unknown_broker_does_not_guess_uppercase_tail():
    catalog = BrokerSymbolCatalog({"XAUUSDM": 4}, server="MetaQuotes-Demo")
    assert catalog.resolve("XAUUSD") is None


def test_unhosted_pair_is_never_invented():
    catalog = _exness({"XAUUSDm": 4, "EURUSDm": 4})
    assert catalog.resolve("GBPUSD") is None
    assert catalog.resolve("USDJPY") is None
    assert catalog.resolve_name("GBPUSD") is None


def test_index_name_is_not_split_into_a_pair():
    catalog = _exness({"TECHDE30": 4, "USTECH100M": 4})
    assert catalog.resolve("TECHDE30") is None
    assert catalog.resolve("USTECH100") is None


# ── forex-only scope ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "pair", ["EURUSD", "XAUUSD", "GBPJPY", "USDJPY", "AUDCAD", "XAGUSD"]
)
def test_forex_and_metals_are_in_scope(pair):
    assert is_forex_pair(pair)


@pytest.mark.parametrize(
    "pair", ["BTCUSD", "ETHUSD", "US30", "NAS100", "TECHDE30", "EUR", ""]
)
def test_crypto_and_indices_are_out_of_scope(pair):
    assert not is_forex_pair(pair)


@pytest.mark.parametrize(
    "raw,want",
    [
        ("XAUUSDm", "XAU/USD"),
        ("XAUUSDm2", "XAU/USD"),
        ("XAUUSD.c", "XAU/USD"),
        ("XAUUSD.dm", "XAU/USD"),
        ("XAUUSD.vcx", "XAU/USD"),
        ("XAUUSD.vx", "XAU/USD"),
        ("XAUUSD=X", "XAU/USD"),
        ("xauusd", "XAU/USD"),
        ("XAU/USD", "XAU/USD"),
    ],
)
def test_fx_normalizer_accepts_every_target_broker_suffix(raw, want):
    assert normalize_fx_symbol(raw) == want


def test_fx_normalizer_rejects_unknown_symbol():
    with pytest.raises(ValueError):
        normalize_fx_symbol("BTCUSD")


# ── deterministic account selection ──────────────────────────────────────


def test_select_account_single_is_automatic():
    account = Account(101, "Exness-MT5Real8")
    selection = select_account([account])
    assert selection.account is account
    assert selection.broker_id == "exness"
    assert selection.reason == "single_candidate"


def test_select_account_is_fail_closed_when_ambiguous():
    accounts = [
        Account(101, "Exness-MT5Real8"),
        Account(202, "ValetaxIntl-Live2"),
    ]
    selection = select_account(accounts)
    assert selection.account is None
    assert selection.reason == "ambiguous"
    assert "QNA_ACCOUNT_LOGIN" in selection.detail


def test_select_account_honours_preferred_broker():
    accounts = [
        Account(101, "Exness-MT5Real8"),
        Account(202, "ValetaxIntl-Live2"),
    ]
    selection = select_account(accounts, preferred_broker="valetax")
    assert selection.account is accounts[1]
    assert selection.broker_id == "valetax"
    assert selection.reason == "preferred_broker"


def test_select_account_honours_preferred_login():
    accounts = [
        Account(101, "Exness-MT5Real8"),
        Account(202, "ValetaxIntl-Live2"),
    ]
    selection = select_account(accounts, preferred_login=202)
    assert selection.account is accounts[1]
    assert selection.reason == "preferred_login"


def test_select_account_unknown_preference_is_refusal():
    accounts = [Account(101, "MetaQuotes-Demo")]
    selection = select_account(accounts, preferred_broker="exness")
    assert selection.account is None
    assert selection.reason == "preferred_broker_not_found"
