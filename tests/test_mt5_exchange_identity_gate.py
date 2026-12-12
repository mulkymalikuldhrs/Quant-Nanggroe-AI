"""The exchange-layer MT5 broker must refuse the funded account itself.

CANONICAL.md 4a requires account identity to be enforced at the layer that
opens risk, so that "a check at the factory catches today's callers; a check
at order_send catches tomorrow's". Section 5.10 names the failure this exists
to prevent: identity checked only at the broker factory is bypassed by the
first caller that constructs a broker another way.

There are TWO MT5 broker classes and only one of them enforced the policy:

    quant_nanggroe/connectors/mt5_broker.py    -- evaluate_account at :204
    quant_nanggroe/exchange/mt5_broker.py      -- NO policy check at all

The second one was not dead code. It is constructed in production by
`services.py:207` via `ExchangeFactory.create("mt5", ...)` straight from
`QNAI_MT5_ACCOUNTS`, and registered with `role="primary"`. Its `place_order`
called `mt5.order_send` behind only the OOS permission gate, with nothing
between the funded account and a live order.

So the funded account was one env var away from being traded. The permission
map is empty today, which closes the path for now -- but that is a different
gate, on a different file, that can be opened by a deliberate owner decision.
An account-identity denial is not supposed to depend on that staying closed.
"""
import asyncio
from types import SimpleNamespace

import pytest

from quant_nanggroe.exchange.base import ExchangeConfig, ExchangeState
from quant_nanggroe.exchange.mt5_broker import MT5Broker

FUNDED_LOGIN = 214157
FUNDED_SERVER = "Fundedelite-Server"


class _Account:
    """The shape MT5's account_info() returns."""

    def __init__(self, login, server):
        self.login = login
        self.server = server


class _FakeMT5:
    """Enough MT5 surface for `connect()` to reach the identity check.

    `initialize` succeeds and `account_info` reports the account the terminal
    is genuinely sitting on -- which is the whole point. A terminal left
    logged into the funded account satisfies `initialize()` with no
    credentials at all, so the CONFIG can say one thing while the SESSION is
    another.
    """

    def __init__(self, login, server):
        self._account = _Account(login, server)
        self.shutdown_called = False

    def initialize(self, **kwargs):
        return True

    def account_info(self):
        return self._account

    def last_error(self):
        return (0, "ok")

    def shutdown(self):
        self.shutdown_called = True
        return True


def _broker(login=FUNDED_LOGIN, server=FUNDED_SERVER, mt5_login=FUNDED_LOGIN,
            mt5_server=FUNDED_SERVER):
    config = ExchangeConfig(
        exchange_id="mt5",
        api_key=str(login),
        api_secret="irrelevant",
        options={"server": server},
    )
    broker = MT5Broker(config)
    broker._mt5 = _FakeMT5(mt5_login, mt5_server)
    return broker


def _connect(broker):
    # `connect()` calls `import MetaTrader5`; give it ours so the rest runs.
    import sys
    import types

    module = types.ModuleType("MetaTrader5")
    for name in dir(broker._mt5):
        if not name.startswith("__"):
            setattr(module, name, getattr(broker._mt5, name))
    sys.modules["MetaTrader5"] = module
    try:
        return asyncio.run(broker.connect())
    finally:
        sys.modules.pop("MetaTrader5", None)


# ── the funded account is refused ────────────────────────────────────────────


def test_the_funded_account_is_refused():
    """THE DEFECT. This class had no identity check; `order_send` was live."""
    with pytest.raises(Exception) as exc:
        _connect(_broker())
    msg = str(exc.value)
    assert "POLICY" in msg.upper(), f"expected an account-policy refusal, got: {msg}"
    assert str(FUNDED_LOGIN) in msg, "the refusal must name the account"


def test_a_refused_account_is_never_marked_connected():
    """A refusal that still reported CONNECTED would be worse than none."""
    broker = _broker()
    with pytest.raises(Exception):
        _connect(broker)
    assert broker._state is not ExchangeState.CONNECTED


def test_the_funded_server_is_refused_even_under_a_new_login():
    """The server deny is substring and case-insensitive on purpose.

    A re-registered login under a new number must not be a way around it --
    that is the whole reason the rule is written against the server too.
    """
    with pytest.raises(Exception) as exc:
        _connect(_broker(login=55512345, server=FUNDED_SERVER,
                         mt5_login=55512345, mt5_server=FUNDED_SERVER))
    assert "POLICY" in str(exc.value).upper()


# ── the identity is read from the SESSION, not the config ────────────────────


def test_the_live_session_decides_not_the_configured_login():
    """Config says a tradable account; the terminal is really on the funded one.

    This is the case a config-only check misses entirely.
    """
    with pytest.raises(Exception) as exc:
        _connect(_broker(login=999001, server="Some-Tradable-Server",
                         mt5_login=FUNDED_LOGIN, mt5_server=FUNDED_SERVER))
    assert str(FUNDED_LOGIN) in str(exc.value), (
        "the refusal must name the account actually connected to, not the "
        "one that was configured"
    )


def test_an_unresolvable_identity_is_refused_not_guessed():
    """No session info and an unparseable config login => deny.

    Failing closed here is the point. Coercing an unknown login to 0 would be
    neither the real account nor an honest "unknown", and would let an
    unidentified account through by accident.

    Two guards can refuse this and which one wins is an implementation detail:
    the credential parser rejects a non-numeric login before the policy is
    consulted. Both are denials, so the contract asserted here is the
    observable one -- it does not connect, and it does not connect as 0.
    """
    broker = _broker(login="not-a-number", server="Whatever",
                     mt5_login=0, mt5_server="")
    with pytest.raises(Exception):
        _connect(broker)
    assert broker._state is not ExchangeState.CONNECTED


# ── a permitted account still connects ──────────────────────────────────────


def test_a_configured_tradable_account_still_connects(monkeypatch):
    """The gate must not be "refuse everything" -- that is not a protection.

    With no allowlist configured, `account_policy` denies every account by
    design (documented: "no trading account policy configured"). So this
    configures one, and the connect must then SUCCEED.
    """
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "999001")
    broker = _broker(login=999001, server="Some-Tradable-Server",
                     mt5_login=999001, mt5_server="Some-Tradable-Server")
    assert _connect(broker) is True
    assert broker._state is ExchangeState.CONNECTED


def test_allowlisting_the_funded_account_does_not_buy_access(monkeypatch):
    """CANONICAL.md 5.8: an allowlist entry never lifts a deny.

    "Someone added the funded login to the allowlist to fix a refusal" is the
    realistic failure mode, so the deny wins and the reason says so.
    """
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", f"{FUNDED_LOGIN},999001")
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)
    with pytest.raises(Exception) as exc:
        _connect(_broker())
    assert "POLICY" in str(exc.value).upper()


# ── the identity is re-proved at the order boundary, not just at connect ─────


def test_a_terminal_switched_after_connect_is_refused_before_send(monkeypatch):
    """Connect is not the order boundary; the session can change afterwards."""
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "999001")
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)
    broker = _broker(login=999001, server="Some-Tradable-Server",
                     mt5_login=999001, mt5_server="Some-Tradable-Server")
    fake = broker._mt5
    assert _connect(broker) is True

    fake._account = _Account(FUNDED_LOGIN, FUNDED_SERVER)
    with pytest.raises(Exception) as exc:
        broker._assert_account_policy_at_send()
    assert "POLICY" in str(exc.value).upper()


def test_an_unreadable_identity_at_send_is_refused(monkeypatch):
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "999001")
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)
    broker = _broker(login=999001, server="Some-Tradable-Server",
                     mt5_login=999001, mt5_server="Some-Tradable-Server")
    fake = broker._mt5
    assert _connect(broker) is True

    fake._account = None
    with pytest.raises(Exception) as exc:
        broker._assert_account_policy_at_send()
    assert "POLICY" in str(exc.value).upper()


def test_a_policy_refusal_blocks_cancel_modify_and_close(monkeypatch):
    """A refused identity must stop every risk-reducing send, not just place_order."""
    broker = _broker(login=999001, server="Some-Tradable-Server",
                     mt5_login=999001, mt5_server="Some-Tradable-Server")
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "999001")
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)

    def deny():
        raise RuntimeError("ACCOUNT_POLICY_REFUSAL")

    sent = []
    monkeypatch.setattr(broker, "_assert_account_policy_at_send", deny)
    monkeypatch.setattr(
        "quant_nanggroe.exchange.mt5_broker.send_order_request",
        lambda *args, **kwargs: sent.append((args, kwargs)),
    )
    broker._mt5.positions_get = lambda ticket: [
        SimpleNamespace(ticket=ticket, symbol="EURUSD", sl=0.0, tp=0.0)
    ]
    assert _connect(broker) is True

    with pytest.raises(Exception) as exc:
        asyncio.run(broker.cancel_order("1"))
    assert "POLICY" in str(exc.value).upper()

    modified = asyncio.run(broker.modify_position(1, stop_loss=1.0, take_profit=2.0))
    assert modified["success"] is False
    assert "POLICY" in modified["error"].upper()

    closed = asyncio.run(broker.close_position(1))
    assert closed["success"] is False
    assert "POLICY" in closed["error"].upper()

    assert sent == []
