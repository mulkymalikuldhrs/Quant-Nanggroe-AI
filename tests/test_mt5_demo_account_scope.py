"""Demo accounts trade without config; live money still cannot reach an order.

The operator holds several DEMO MT5 accounts across brokers and does not want
to keep editing config or .env to use them. That mandate could not be
implemented before 2026-10-11 because NOTHING read the account type: identity
was policed (`account_policy.py`) but "is this real money?" was never asked, so
neither the allowlist nor the OOS gate could structurally distinguish the two.

These tests pin the result:

* a DEMO account with no allowlist and no deny is TRADABLE (the mandate works);
* the SAME account reported UNKNOWN is REFUSED — an unmeasured account type is
  live-equivalent, never the beneficiary of the doubt;
* a denied login or server stays denied even when the account reports DEMO —
  the deny list is evaluated before the demo layer and is not reachable from it;
* a LIVE account with no allowlist is still REFUSED (nothing widened);
* the OOS edge gate is relaxed on demo ONLY for strategies the operator listed
  in QNA_DEMO_STRATEGIES, and only for the EDGE gate — the session gate, the
  kill switch, the risk limits and the account policy all still deny;
* `risk_reducing` is never blocked in any of these cases.

Hermetic: no MT5 session, no network, no order_send. The account type is
supplied as a value and, where the real order path is exercised, through a fake
terminal's `account_info()` — the same shape MT5 returns, whose account-type
field is `trade_mode` (verified on the installed MetaTrader5 build, see
`quant_nanggroe/engine/execution/account_type.py`).
"""
from __future__ import annotations

import os
import types

import pytest

from quant_nanggroe.engine.execution.account_discovery import DiscoveredAccount
from quant_nanggroe.engine.execution.account_policy import (
    DEFAULT_DENY_LOGINS,
    DEFAULT_DENY_SERVERS,
    evaluate_account,
    is_tradable,
    partition_accounts,
)
from quant_nanggroe.engine.execution.account_type import (
    AccountType,
    account_type_from_info,
    classify_account_type,
)
from quant_nanggroe.engine.risk.trading_permission import (
    MIN_OOS_PROFIT_FACTOR,
    MIN_OOS_TRADES,
    TradingPermissionDenied,
    enforce_trading_permission,
    evaluate_permission,
    trading_permission,
)

FUNDED_LOGIN = 214157
FUNDED_SERVER = "Fundedelite-Server"
BROKER_DEMO_LOGIN = 113901763          # a real demo login seen on this host
BROKER_DEMO_SERVER = "MetaQuotes-Demo"

DEMO_STRATEGIES_ENV = "QNA_DEMO_STRATEGIES"

#: Every policy variable this feature reads. Cleared before each test so a
#: variable set in the ambient environment cannot decide an outcome, and so the
#: DEFAULT-DENY behaviour is what is actually under test.
_POLICY_ENV = (
    "QNA_TRADABLE_ACCOUNTS",
    "QNA_ANALYSIS_ONLY_ACCOUNTS",
    "QNA_ANALYSIS_ONLY_SERVERS",
    DEMO_STRATEGIES_ENV,
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in _POLICY_ENV:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def open_session(monkeypatch):
    """Force the session gate open so an edge-gate assertion is not a claim
    about what day of the week the suite happens to run on.

    `enforce_session_gate` reads `session_verdict` from this module's
    namespace, so patching it here patches what the gate actually calls. The
    tests that care about the CLOCK drive the real gate instead — see
    `test_a_demo_relaxation_still_obeys_the_session_gate`.
    """
    import datetime as _dt

    import quant_nanggroe.engine.risk.trading_permission as tp
    from quant_nanggroe.utils.market_calendar import SessionVerdict

    def _open(now=None):
        return SessionVerdict(
            state="open", detail="forced open by test",
            now_utc=_dt.datetime(2026, 1, 7, 12, 0, tzinfo=_dt.timezone.utc),
            may_open=True,
        )

    monkeypatch.setattr(tp, "session_verdict", _open)
    return _open


# ── Requirement A: the field itself ──────────────────────────────────────────

def test_the_mt5_account_type_field_is_trade_mode():
    """`account_info()` exposes the account type as `trade_mode`.

    Verified against the installed MetaTrader5 build (constants and a live
    read-only terminal): ACCOUNT_TRADE_MODE_DEMO=0, CONTEST=1, REAL=2. There
    is no `account_type` field on the namedtuple.
    """
    mt5 = pytest.importorskip("MetaTrader5")
    assert mt5.ACCOUNT_TRADE_MODE_DEMO == 0
    assert mt5.ACCOUNT_TRADE_MODE_CONTEST == 1
    assert mt5.ACCOUNT_TRADE_MODE_REAL == 2

    info = types.SimpleNamespace(login=1, server="s", trade_mode=0)
    assert account_type_from_info(info) is AccountType.DEMO


def test_the_documented_constants_match_this_modules_table():
    """The hard-coded map must equal what MT5 defines, or the labels are fiction."""
    mt5 = pytest.importorskip("MetaTrader5")
    assert classify_account_type(mt5.ACCOUNT_TRADE_MODE_DEMO) is AccountType.DEMO
    assert classify_account_type(mt5.ACCOUNT_TRADE_MODE_CONTEST) is AccountType.CONTEST
    assert classify_account_type(mt5.ACCOUNT_TRADE_MODE_REAL) is AccountType.LIVE


@pytest.mark.parametrize(
    "raw",
    [
        None,                       # field absent -> getattr default
        "0",                        # a string is not an int
        True,                       # bool is an int subclass; must not read as CONTEST
        3,                          # a value this build does not define (e.g. EXPERT)
        99,
        object(),
    ],
)
def test_an_unrecognised_account_type_is_unknown_not_demo(raw):
    """THE fail-closed property. Nothing unresolved may become demo.

    Each of these is a case where the terminal could not tell us what the
    account is. The only safe answer is UNKNOWN, which every policy treats as
    live-equivalent.
    """
    assert classify_account_type(raw) is AccountType.UNKNOWN


def test_unknown_is_live_equivalent_and_demo_is_not():
    assert AccountType.UNKNOWN.is_demo is False
    assert AccountType.UNKNOWN.is_live_equivalent is True
    assert AccountType.LIVE.is_live_equivalent is True
    # CONTEST is deliberately not demo: it is a stepping stone to real money.
    assert AccountType.CONTEST.is_demo is False
    assert AccountType.CONTEST.is_live_equivalent is True
    assert AccountType.DEMO.is_demo is True


def test_an_account_info_without_the_field_classifies_unknown():
    """A terminal (or a test double) that never carried trade_mode."""
    assert account_type_from_info(types.SimpleNamespace(login=1)) is AccountType.UNKNOWN


def test_discovery_carries_the_account_type_into_the_serialised_row():
    """The operator has to be able to SEE which of their accounts is demo.

    An account row that does not say demo/live makes a refused account and a
    tradable one indistinguishable at a glance.
    """
    acct = DiscoveredAccount(
        login=BROKER_DEMO_LOGIN, server=BROKER_DEMO_SERVER,
        account_type=AccountType.DEMO,
    )
    row = acct.to_dict()
    assert row["account_type"] == "demo"
    assert row["is_demo"] is True
    assert acct.is_demo is True


def test_a_discovered_account_defaults_to_unknown_not_demo():
    """The default must be the conservative one, so an un-updated construction
    site cannot accidentally produce a tradable account."""
    assert DiscoveredAccount(login=1, server="s").account_type is AccountType.UNKNOWN
    assert DiscoveredAccount(login=1, server="s").is_demo is False


# ── Requirement B: demo authorizes itself ────────────────────────────────────

def test_a_demo_account_with_no_allowlist_and_no_deny_is_tradable():
    """THE MANDATE. This is the config-editing loop being removed."""
    v = evaluate_account(
        BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.DEMO,
    )
    assert v.may_trade, f"demo account refused: {v.reason}"
    assert "DEMO" in v.reason


def test_the_same_account_reported_unknown_is_refused():
    """THE mirror of the test above, and the whole safety argument.

    Identical login, identical server. The only difference is whether MT5 was
    able to report the account type. When it could not, the account is refused.
    """
    v = evaluate_account(
        BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.UNKNOWN,
    )
    assert not v.may_trade, "an unmeasured account type must not be tradable"
    assert v.status.value == "unknown"


def test_a_live_account_with_no_allowlist_is_still_refused():
    """Nothing about the live path widened."""
    v = evaluate_account(372044706, "ValetaxIntl-Live2", AccountType.LIVE)
    assert not v.may_trade
    assert v.status.value == "unknown"


def test_the_default_account_type_argument_is_unknown_so_old_callers_are_unchanged():
    """A caller that never passes an account type gets the pre-existing,
    fail-closed behaviour — which is why adding the parameter could not have
    widened any un-updated call site."""
    assert not evaluate_account(372044706, "ValetaxIntl-Live2").may_trade


def test_the_funded_login_is_refused_even_though_it_reports_demo():
    """A deny must not be liftable by an account-type claim.

    Layer 1 (the deny) is evaluated and returns before the demo layer is ever
    reached, so there is no ordering in which a DEMO verdict overrides it.
    """
    v = evaluate_account(FUNDED_LOGIN, "SomeBroker-Demo", AccountType.DEMO)
    assert not v.may_trade
    assert v.status.value == "analysis_only"
    assert FUNDED_LOGIN in DEFAULT_DENY_LOGINS


def test_a_fundedelite_server_is_refused_even_though_the_account_reports_demo():
    """Same invariant, on the server axis — including the suffix variants."""
    for server in (
        "Fundedelite-Server",
        "fundedelite-Server-Demo",
        "FUNDEDELITE-Demo",
    ):
        v = evaluate_account(999888777, server, AccountType.DEMO)
        assert not v.may_trade, f"{server!r} was tradable as demo"
        assert "denied pattern" in v.reason
    assert "fundedelite" in DEFAULT_DENY_SERVERS


def test_a_demo_allowlist_entry_still_cannot_lift_a_deny(monkeypatch):
    """The invariant at the "allowlist does not override a deny" branch,
    preserved for the demo path."""
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", str(FUNDED_LOGIN))
    v = evaluate_account(FUNDED_LOGIN, FUNDED_SERVER, AccountType.DEMO)
    assert not v.may_trade
    assert "does NOT override a deny" in v.reason


def test_an_env_deny_still_beats_a_demo_claim(monkeypatch):
    """The operator's own deny list is as absolute as the built-in one."""
    monkeypatch.setenv("QNA_ANALYSIS_ONLY_ACCOUNTS", str(BROKER_DEMO_LOGIN))
    v = evaluate_account(BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.DEMO)
    assert not v.may_trade


def test_an_env_server_deny_still_beats_a_demo_claim(monkeypatch):
    monkeypatch.setenv("QNA_ANALYSIS_ONLY_SERVERS", "MetaQuotes-Demo")
    v = evaluate_account(BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.DEMO)
    assert not v.may_trade


def test_a_configured_allowlist_stays_exhaustive_including_for_demo(monkeypatch):
    """A demo account outside an explicit allowlist is still refused.

    An operator who wrote down exactly which logins may trade must not find
    extra logins trading alongside them, so the demo layer sits below the
    allowlist rather than above it.
    """
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "372044706")
    v = evaluate_account(BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.DEMO)
    assert not v.may_trade
    assert "QNA_TRADABLE_ACCOUNTS" in v.reason


def test_is_tradable_agrees_with_evaluate_account():
    assert is_tradable(BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.DEMO)
    assert not is_tradable(BROKER_DEMO_LOGIN, BROKER_DEMO_SERVER, AccountType.UNKNOWN)


# ── partitioning forwards the account type ───────────────────────────────────

def test_partition_wires_a_demo_account_and_refuses_the_funded_one():
    accounts = [
        DiscoveredAccount(
            login=BROKER_DEMO_LOGIN, server=BROKER_DEMO_SERVER,
            account_type=AccountType.DEMO,
        ),
        DiscoveredAccount(
            login=FUNDED_LOGIN, server=FUNDED_SERVER,
            account_type=AccountType.DEMO,
        ),
    ]
    tradable, refused = partition_accounts(accounts)
    assert [a.login for a in tradable] == [BROKER_DEMO_LOGIN]
    assert [a.login for a, _ in refused] == [FUNDED_LOGIN]


def test_partition_treats_an_account_with_no_type_attribute_as_unknown():
    """Objects built before this change have no `.account_type`. They must be
    judged strictly, not optimistically."""

    class _Old:
        login = 555000111
        server = "SomeBroker-Demo"

    tradable, refused = partition_accounts([_Old()])
    assert not tradable
    assert len(refused) == 1


def test_partition_refuses_a_lying_non_enum_account_type():
    """A string "demo" is not a verdict about an account. Anything that is not
    the enum is UNKNOWN, i.e. refused."""

    class _Liar:
        login = 555000222
        server = "SomeBroker-Demo"
        account_type = "demo"

    tradable, refused = partition_accounts([_Liar()])
    assert not tradable, "a string account_type bought a tradable account"
    assert len(refused) == 1


# ── Requirement C: the permission gate ───────────────────────────────────────

# The reason `ensemble` gets from the COMMITTED map. Named once, here, so a
# change to the map's state updates one line instead of six assertions.
#
# CORRECTION 2026-10-26: `ensemble` is refused with STRATEGY_NOT_IN_EVIDENCE.
# The map is no longer empty — `momentum` was promoted 2026-10-26 through the
# audited writer (`scripts/promote_strategy.py --yes`, evidence
# `data/oos_evidence/momentum_wf_v2.json`, 4-fold walk-forward, PF 1.530 over
# 453 trades, v2 schema). So `ensemble` is a map-miss, not a whole-gate closure:
# the file-level reason is `EVIDENCE_LOADED`, and a named-but-unadmitted strategy
# gets the per-strategy class `STRATEGY_NOT_IN_EVIDENCE`.
#
# CORRECTION 2026-10-23 (struck): the map was emptied by decision D1 after the
# 2026-10-23 audit invalidated all four admissions (in-sample evidence; one
# producer behind two of the series; gross profit factor against a net basis;
# producers self-writing the permission map). At that point the refusal was
# file-level `NO_STRATEGY_VALIDATED` again. That state is gone; the surviving
# entry is `momentum`, and the struck spelling is kept here only as history.
#
# What this file actually tests is unchanged in both directions: the OOS EDGE
# requirement is what refuses `ensemble`, on demo and live alike, and the demo
# allowlist can only relax that specific refusal. The constant below is asserted
# for its EVIDENCE-CLASS identity, never for its exact spelling — see
# `_is_evidence_class_refusal`.
LIVE_MAP_REFUSAL = "NO_STRATEGY_VALIDATED"
EVIDENCE_CLASS_REFUSALS = ("NO_STRATEGY_VALIDATED", "STRATEGY_NOT_IN_EVIDENCE")


def _is_evidence_class_refusal(text) -> bool:
    """True when a denial came from the evidence gate, not the calendar or the
    account policy. Those are the only two other things that can refuse a demo
    order here, and conflating them with the edge gate would make every
    assertion below vacuous."""
    return any(r in str(text) for r in EVIDENCE_CLASS_REFUSALS)


def test_the_oos_thresholds_were_not_weakened():
    """The demo relaxation must not have moved the constitutional numbers."""
    assert MIN_OOS_PROFIT_FACTOR == 1.30
    assert MIN_OOS_TRADES == 200


def test_demo_with_demo_strategies_unset_is_denied(open_session):
    """DEFAULT DENY. An unconfigured host governs demo exactly as it governs
    live: no strategy has evidence, so no strategy may open risk.

    The session is forced OPEN here, so the denial can only have come from the
    demo allowlist being unset — not from the calendar.
    """
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble", account_type=AccountType.DEMO)
    assert _is_evidence_class_refusal(exc.value), (
        f"the demo refusal came from an unrelated gate: {exc.value}"
    )


def test_demo_with_a_listed_strategy_passes_the_edge_gate(monkeypatch, open_session):
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    perm = enforce_trading_permission("ensemble", account_type=AccountType.DEMO)
    assert perm.allowed is True
    assert perm.reason == "DEMO_STRATEGY_ALLOWED"



def test_a_demo_relaxation_still_obeys_the_session_gate(monkeypatch):
    """THE critical demo test. Relaxing the EVIDENCE bar must not relax the
    CLOCK. A demo position opened into a closed venue is exactly as unmanaged
    as a live one — and, unlike live capital, it cannot be paid for."""
    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    monkeypatch.setattr(
        tp, "enforce_session_gate",
        lambda **kw: tp.TradingPermission(False, "SESSION_WEEKEND: closed"),
    )
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble", account_type=AccountType.DEMO)
    assert "SESSION_WEEKEND" in str(exc.value), (
        "the demo relaxation bypassed the session gate"
    )


def test_a_demo_relaxation_is_scoped_to_the_named_strategy(monkeypatch):
    """Naming one strategy must not relax all of them."""
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission("aroon", account_type=AccountType.DEMO)


def test_live_is_unchanged_with_the_demo_allowlist_configured(monkeypatch, open_session):
    """The demo allowlist must have NO effect on a live account.

    `open_session` matters here: without it this test passes on a weekend
    because the CALENDAR denied it, which looks identical to the guard
    working. Forcing the session open means the only thing that can produce
    this denial is the demo guard refusing to fire for a live account.
    """
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    perm = trading_permission("ensemble")
    assert perm.allowed is False
    assert perm.reason == LIVE_MAP_REFUSAL
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble", account_type=AccountType.LIVE)
    assert _is_evidence_class_refusal(exc.value), (
        "a live account was refused for an unrelated reason — the demo guard "
        "is not what stopped it"
    )


def test_unknown_is_unchanged_with_the_demo_allowlist_configured(
    monkeypatch, open_session
):
    """UNKNOWN is live-equivalent at the edge gate too, for the same reason."""
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    with pytest.raises(TradingPermissionDenied) as exc:
        enforce_trading_permission("ensemble", account_type=AccountType.UNKNOWN)
    assert _is_evidence_class_refusal(exc.value)


def test_no_account_type_argument_gets_the_constitutional_gate():
    """Every pre-existing call site, unchanged, still denies."""
    assert trading_permission("ensemble").reason == LIVE_MAP_REFUSAL
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission("ensemble")


def test_a_demo_relaxation_does_not_fabricate_oos_numbers(monkeypatch, open_session):
    """The relaxed verdict must not carry invented PF/trade counts. Reporting
    `None` rather than a number is the honest shape: the bar was waived, not
    met. A number here would be fabricated evidence — the single thing this
    gate exists to prevent."""
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    perm = enforce_trading_permission("ensemble", account_type=AccountType.DEMO)
    assert perm.oos_profit_factor is None
    assert perm.oos_trades is None


def test_a_demo_relaxation_does_not_bypass_a_strategy_with_no_name(monkeypatch):
    """`None` is not in the allowlist, and an unnamed order must not be."""
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "")
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission(None, account_type=AccountType.DEMO)


def test_the_demo_relaxation_does_not_apply_to_a_strategy_with_real_evidence(
    monkeypatch, tmp_path
):
    """A validated strategy reports its own reason on demo — the relaxation
    only fills in for a denial, it never overwrites a verdict."""
    import json

    path = tmp_path / "trading_permission.json"
    path.write_text(
        json.dumps({
            "version": 1,
            "strategies": {
                "ensemble": {
                    "oos_profit_factor": 1.9,
                    "oos_trades": 400,
                    "oos_profit_factor_basis": "net",
                    # CORRECTION 2026-10-23 (T1.3): "real evidence" now means a
                    # schema-v2 entry. The v1-shaped entry this fixture carried
                    # before would today be refused as EVIDENCE_SCHEMA_V2_REQUIRED,
                    # which makes the relaxation fire and this test assert the
                    # opposite of what it exists to pin.
                    "oos_profit_factor_gross": 2.1,
                    "evidence_schema": "v2",
                    "wf_refit_per_fold": True,
                    "wf_warmup_bars": 50,
                    "wf_purge_bars": 50,
                    "wf_embargo_bars": 50,
                    "deflated_sharpe_ratio": 0.9,
                    "pbo": 0.15,
                    "trade_list_sha256": "b" * 64,
                    "measured_at": "2026-11-24T00:00:00+00:00",
                },
            },
        }),
        encoding="utf-8",
    )
    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(tp, "_default_path", lambda: path)
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    perm = tp.evaluate_permission(tp.load_permission(), "ensemble")
    assert perm.allowed is True
    assert perm.reason == "OOS_VALIDATED"


# ── Requirement D: risk_reducing is never blocked ────────────────────────────

def test_a_close_is_permitted_in_every_account_type(monkeypatch):
    """Closes must never be blocked, on any account, under any configuration.

    Refusing to close traps the system in open, losing positions. The demo
    relaxation is irrelevant to this: it is checked AFTER this bypass.
    """
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    for account_type in (
        AccountType.DEMO, AccountType.LIVE, AccountType.UNKNOWN, AccountType.CONTEST,
    ):
        perm = enforce_trading_permission(
            "ensemble", risk_reducing=True, account_type=account_type,
        )
        assert perm.allowed is True, f"a close was blocked on {account_type}"
        assert perm.reason == "RISK_REDUCING_PERMITTED"


def test_a_close_is_permitted_even_with_no_demo_strategies_configured(monkeypatch):
    monkeypatch.delenv(DEMO_STRATEGIES_ENV, raising=False)
    perm = enforce_trading_permission("ensemble", risk_reducing=True)
    assert perm.allowed is True


def test_a_close_on_an_unvalidated_strategy_is_permitted():
    """No OOS evidence at all, and the close still goes through."""
    perm = enforce_trading_permission("never_seen", risk_reducing=True)
    assert perm.allowed is True


# ── the real order path: DEMO must not be assertable by a caller ────────────

class _FakeMT5:
    """Just enough terminal for the account-policy gate in `place_order`."""

    TRADE_RETCODE_DONE = 10009
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2

    def __init__(self, trade_mode=None, login=113901763, server=BROKER_DEMO_SERVER):
        self._info = types.SimpleNamespace(
            login=login, server=server, trade_mode=trade_mode,
        )

    def account_info(self):
        return self._info

    def symbol_select(self, symbol, add=True):
        return True

    def symbol_info(self, symbol):
        return types.SimpleNamespace(
            volume_min=0.01, volume_max=100.0, volume_step=0.01, filling_mode=1,
        )

    def symbol_info_tick(self, symbol):
        return types.SimpleNamespace(ask=1.5, bid=1.4)

    def order_send(self, req):
        raise AssertionError("these tests must never reach order_send")


def _connector_broker(trade_mode, login=113901763, server=BROKER_DEMO_SERVER):
    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    broker = MT5Broker(login=login, server=server)
    broker._mt5 = _FakeMT5(trade_mode=trade_mode, login=login, server=server)
    broker.connected = True
    broker._available_symbols = {"XAUUSD": ("XAUUSD", 4)}
    return broker


def test_successful_credential_login_must_match_the_requested_identity(monkeypatch):
    """A successful initialize cannot bind the connector to another account."""
    import sys

    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    class _MT5(_FakeMT5):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.initializations = 0

        def initialize(self, **kwargs):
            self.initializations += 1
            return self.initializations > 1

        def symbols_get(self):
            return []

    fake = _MT5(trade_mode=2, login=999, server="Unexpected-Server")
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    broker = MT5Broker(
        login=BROKER_DEMO_LOGIN, password="secret", server=BROKER_DEMO_SERVER,
    )

    with pytest.raises(RuntimeError, match="resolved to a different account"):
        broker.connect()
    assert broker.connected is False


def _order():
    from quant_nanggroe.connectors.broker_base import Order

    return Order(symbol="XAUUSD", side="buy", quantity=0.01, order_type="market")


def test_the_order_path_reads_the_account_type_from_the_terminal_not_the_caller():
    """THE anti-spoofing property.

    `place_order` must take the account type from `account_info()`, never from
    the order or its metadata. A caller asserting `account_type="demo"` on an
    order aimed at a live account must not buy the demo relaxation.
    """
    import quant_nanggroe.connectors.mt5_broker as mod

    broker = _connector_broker(trade_mode=2)  # the terminal says LIVE
    assert broker._live_account_type() is AccountType.LIVE


def test_a_terminal_without_the_field_never_reports_demo(monkeypatch):
    """A fake terminal that omits `trade_mode` entirely — the shape of an
    older build or a partial namedtuple."""
    broker = _connector_broker(trade_mode=None)
    assert broker._live_account_type() is AccountType.UNKNOWN


def test_a_terminal_that_raises_yields_the_captured_value_not_demo():
    """If `account_info()` blows up at order time, fall back to what connect
    read. `connect()` on a real terminal sets it; an unconnected broker keeps
    UNKNOWN, so a terminal that cannot answer is never a demo terminal."""

    class _Raising(_FakeMT5):
        def account_info(self):
            raise RuntimeError("terminal gone")

    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    broker = MT5Broker()
    broker._mt5 = _Raising(trade_mode=0)
    assert broker.account_type is AccountType.UNKNOWN
    assert broker._live_account_type() is AccountType.UNKNOWN


def test_a_terminal_that_stops_reporting_identity_never_reuses_cached_demo():
    broker = _connector_broker(trade_mode=0)

    class _NoInfo(_FakeMT5):
        def account_info(self):
            return None

    broker._mt5 = _NoInfo(trade_mode=0)
    with pytest.raises(RuntimeError, match="ACCOUNT_IDENTITY_UNAVAILABLE"):
        broker.place_order(_order())


def test_order_refuses_when_terminal_account_changes_after_connect(monkeypatch):
    broker = _connector_broker(trade_mode=0)
    broker._mt5._info.login += 1
    called = {}

    import quant_nanggroe.engine.risk.trading_permission as tp

    def _record(*args, **kwargs):
        called["gate"] = True
        return None

    monkeypatch.setattr(tp, "enforce_trading_permission", _record)
    with pytest.raises(RuntimeError, match="ACCOUNT_IDENTITY_CHANGED"):
        broker.place_order(_order())
    assert "gate" not in called, "a changed account reached the trading permission gate"


def test_order_rechecks_account_identity_immediately_before_send(monkeypatch):
    broker = _connector_broker(trade_mode=0)
    first = broker._mt5._info
    changed = types.SimpleNamespace(
        login=first.login + 1, server=first.server, trade_mode=first.trade_mode,
    )
    calls = 0

    def _switch_during_order():
        nonlocal calls
        calls += 1
        return first if calls == 1 else changed

    broker._mt5.account_info = _switch_during_order

    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(tp, "enforce_trading_permission", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="ACCOUNT_IDENTITY_CHANGED"):
        broker.place_order(_order())
    assert calls == 2, "identity was not checked again immediately before order_send"


def test_a_demo_relaxation_is_not_reachable_when_the_terminal_says_live(monkeypatch):
    """The anti-spoofing property, end to end.

    The demo strategy is allowlisted, and the account is explicitly allowlisted
    too — so the ACCOUNT policy passes and the order reaches the EDGE gate.
    The terminal reports LIVE, and that is what the edge gate must be told. If
    `place_order` took the account type from the order or from the config
    instead of from `account_info()`, the gate would see DEMO here and the
    relaxation would fire on live capital.
    """
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", str(BROKER_DEMO_LOGIN))
    seen = {}

    def _record(strategy, *, risk_reducing=False, account_type=None, symbol=None):
        seen["account_type"] = account_type
        raise TradingPermissionDenied(strategy, "recording the gate call")

    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(tp, "enforce_trading_permission", _record)

    broker = _connector_broker(trade_mode=2)
    order = _order()
    order.metadata = {"strategy_name": "ensemble"}
    with pytest.raises(TradingPermissionDenied):
        broker.place_order(order)
    assert seen.get("account_type") is AccountType.LIVE, (
        f"the edge gate was told {seen.get('account_type')!r} for an account the "
        f"terminal reports as live"
    )


def test_a_demo_terminal_does_reach_the_relaxation(monkeypatch):
    """The positive control for the test above: same allowlist, terminal says
    DEMO, and the gate is called with DEMO. Without this, the pair would pass
    with the gate never being consulted."""
    monkeypatch.setenv(DEMO_STRATEGIES_ENV, "ensemble")
    seen = {}

    def _record(strategy, *, risk_reducing=False, account_type=None, symbol=None):
        seen["account_type"] = account_type
        raise TradingPermissionDenied(strategy, "recording the gate call")

    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(tp, "enforce_trading_permission", _record)

    broker = _connector_broker(trade_mode=0)
    order = _order()
    order.metadata = {"strategy_name": "ensemble"}
    with pytest.raises(TradingPermissionDenied):
        broker.place_order(order)
    assert seen["account_type"] is AccountType.DEMO


def test_the_funded_account_is_still_refused_at_the_order_path_on_a_demo_terminal(
    monkeypatch,
):
    """End-to-end proof that the deny list outranks the demo claim, at the
    last gate before `order_send`."""
    broker = _connector_broker(trade_mode=0, login=FUNDED_LOGIN, server=FUNDED_SERVER)
    with pytest.raises(RuntimeError) as exc:
        broker.place_order(_order())
    assert "ACCOUNT POLICY REFUSAL" in str(exc.value)
    assert "analysis-only" in str(exc.value)


def test_the_funded_server_is_still_refused_at_the_order_path_on_a_demo_terminal():
    broker = _connector_broker(trade_mode=0, login=999888777, server="Fundedelite-Demo")
    with pytest.raises(RuntimeError) as exc:
        broker.place_order(_order())
    assert "ACCOUNT POLICY REFUSAL" in str(exc.value)


def test_a_demo_account_reaches_the_order_gate_on_an_unconfigured_host(monkeypatch):
    """THE mandate, end to end: no allowlist, no deny, terminal says demo. The
    account-policy gate must let the order through to the edge gate (which is
    stubbed to stop the test before `order_send`)."""
    import quant_nanggroe.engine.risk.trading_permission as tp

    reached = {}

    def _record(strategy, *, risk_reducing=False, account_type=None, symbol=None):
        reached["yes"] = True
        raise TradingPermissionDenied(strategy, "stop before order_send")

    monkeypatch.setattr(tp, "enforce_trading_permission", _record)

    broker = _connector_broker(trade_mode=0)
    with pytest.raises(TradingPermissionDenied):
        broker.place_order(_order())
    assert reached.get("yes"), (
        "the demo account was blocked before the edge gate — the account policy "
        "did not honour the demo verdict"
    )


def test_a_live_account_is_refused_at_the_order_path_with_no_allowlist():
    """The mirror: identical everything except the terminal's account type."""
    broker = _connector_broker(trade_mode=2)
    with pytest.raises(RuntimeError) as exc:
        broker.place_order(_order())
    assert "ACCOUNT POLICY REFUSAL" in str(exc.value)


# ── the exchange-layer broker resolves the same three values ─────────────────

def test_the_exchange_broker_resolves_login_server_and_account_type():
    from quant_nanggroe.exchange.base import ExchangeConfig
    from quant_nanggroe.exchange.mt5_broker import MT5Broker as ExchangeMT5

    config = ExchangeConfig(
        exchange_id="mt5", api_key="ignored", api_secret="ignored",
    )
    broker = ExchangeMT5(config)
    broker._mt5 = _FakeMT5(trade_mode=0)
    login, server, account_type = broker._resolve_policy_identity()
    assert (login, server, account_type) == (
        113901763, BROKER_DEMO_SERVER, AccountType.DEMO,
    )


def test_the_exchange_broker_is_unknown_when_mt5_cannot_ask():
    from quant_nanggroe.exchange.base import ExchangeConfig
    from quant_nanggroe.exchange.mt5_broker import MT5Broker as ExchangeMT5

    class _NoInfo:
        def account_info(self):
            return None

    config = ExchangeConfig(
        exchange_id="mt5", api_key="not-a-number", api_secret="ignored",
    )
    broker = ExchangeMT5(config)
    broker._mt5 = _NoInfo()
    _login, _server, account_type = broker._resolve_policy_identity()
    assert account_type is AccountType.UNKNOWN


# ── the default-deny contract, stated once ───────────────────────────────────

def test_the_demo_edge_relaxation_is_inert_until_the_operator_configures_it(monkeypatch):
    """THE default-deny contract, as one fact.

    `QNA_DEMO_STRATEGIES` unset must yield an EMPTY strategy set — that is the
    guard. Make `_demo_strategies()` return anything non-empty when the
    variable is absent and this test fails immediately, because every demo
    account on the host would then be trading an unvetted strategy.

    The second half pins the observable consequence: with nothing configured,
    a demo account and a live account are refused for the SAME reason, and
    that reason is the evidence gate — not the calendar, which would make the
    test pass or fail depending on what day it runs.
    """
    assert DEMO_STRATEGIES_ENV not in os.environ, (
        f"{DEMO_STRATEGIES_ENV} is set in the ambient environment; the "
        f"default-deny contract cannot be asserted"
    )

    # The guard itself: unset => nothing is demo-eligible.
    import quant_nanggroe.engine.risk.trading_permission as tp

    assert tp._demo_strategies() == frozenset(), (
        "an unset QNA_DEMO_STRATEGIES produced a non-empty demo allowlist"
    )

    # The consequence, and the reason it must be the evidence gate: if this
    # said SESSION_*, the assertion would be about the weekday, not the policy.
    live_error = pytest.raises(
        TradingPermissionDenied,
        enforce_trading_permission, "ensemble", account_type=AccountType.LIVE,
    ).value
    demo_error = pytest.raises(
        TradingPermissionDenied,
        enforce_trading_permission, "ensemble", account_type=AccountType.DEMO,
    ).value
    assert _is_evidence_class_refusal(demo_error), (
        f"the demo refusal came from an unrelated gate: {demo_error}"
    )
    assert str(live_error) == str(demo_error), (
        "a demo account is being treated differently from a live one before "
        "the operator configured anything"
    )
