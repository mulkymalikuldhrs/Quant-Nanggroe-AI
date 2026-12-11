"""Every order must carry its own strategy's magic, or say it does not know.

`connectors/mt5_broker.py::place_order` wrote `"magic": self.magic` — the
constructor default, 888888. The registry assigns 888888 to **ensemble**
(`engine/magic_registry.py:49`), so every live order reached the journal
labelled as an ensemble trade regardless of which strategy produced it.
Measured in the journal: 706 of 723 rows carry it.

The strategy name was already on the order (`Order.strategy` reads it from
`metadata`) and `magic_registry.magic_for_strategy` already returns a stable
distinct value for every name, registered or not. The write site simply
ignored both.

A second, quieter defect: with no strategy on the order, the default 888888
was still written. That is not a neutral outcome — it is a *positive* claim
that the trade was ensemble. Unknown origin is `UNKNOWN_MAGIC` (0).

NO TEST HERE OPENS AN MT5 SESSION. `MetaTrader5` is replaced in `sys.modules`
with a stub and the permission gate is stubbed to allow, so `place_order` runs
for real and the request dict is captured. `enforce_trading_permission` is
patched, not weakened in the source — the gate is unchanged and still runs.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from quant_nanggroe.connectors.broker_base import Order
from quant_nanggroe.engine.magic_registry import (
    UNKNOWN_MAGIC,
    magic_for_strategy,
    strategy_for_magic,
)

QNA = Path(__file__).resolve().parents[1]
BROKER = QNA / "quant_nanggroe" / "connectors" / "mt5_broker.py"


# ── stub broker ──────────────────────────────────────────────────────────


class _FakeMT5:
    """Minimal MetaTrader5 surface that place_order actually touches."""

    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    ORDER_TIME_GTC = 0
    TRADE_RETCODE_DONE = 10009

    def __init__(self):
        self.sent: list[dict] = []

    def account_info(self):
        return types.SimpleNamespace(
            login=372044706,
            server="ValetaxIntl-Live2",
            trade_mode=0,
            balance=10000.0,
            equity=10000.0,
            margin_free=10000.0,
        )

    def symbol_select(self, symbol, visible):
        return True

    def symbol_info(self, symbol):
        return types.SimpleNamespace(
            filling_mode=1, volume_min=0.01, volume_max=1.0, volume_step=0.01, digits=2
        )

    def symbol_info_tick(self, symbol):
        return types.SimpleNamespace(ask=1.0850, bid=1.0848)

    def order_send(self, req):
        self.sent.append(dict(req))
        return types.SimpleNamespace(
            retcode=self.TRADE_RETCODE_DONE, retcode_name="DONE", order=123
        )


@pytest.fixture
def broker(monkeypatch):
    """A connected MT5Broker whose orders land in `_fake.sent`."""
    fake = _FakeMT5()
    module = types.ModuleType("MetaTrader5")
    for key, value in vars(_FakeMT5()).items():
        setattr(module, key, value)
    module.__getattr__ = lambda name: getattr(_FakeMT5, name)
    monkeypatch.setitem(sys.modules, "MetaTrader5", module)

    # The permission gate is real and would deny every strategy today
    # (NO_STRATEGY_VALIDATED). Stub it so this test observes attribution, not
    # the trading gate. The source is untouched.
    permission = pytest.importorskip("quant_nanggroe.engine.risk.trading_permission")
    monkeypatch.setattr(permission, "enforce_trading_permission", lambda *a, **k: None)

    # Admission stages and the per-account risk book have their own coverage.
    # This suite observes magic attribution, so both gates are stubbed open —
    # the source is untouched and still refuses when they are not stubbed.
    from quant_nanggroe.engine.execution import builder as builder_mod
    from quant_nanggroe.engine.execution import order_gateway

    monkeypatch.setattr(order_gateway, "_gate_admission", lambda *a, **k: None)

    class _RiskManager:
        def check_trade(self, **_kwargs):
            return {"verdict": "APPROVED"}

    class _ExecutionManager:
        def get_risk_manager_for(self, _login):
            return _RiskManager()

    monkeypatch.setattr(
        builder_mod, "get_execution_manager_if_built", lambda: _ExecutionManager()
    )

    # Same reasoning for the account-policy gate added 2026-10-02. This fixture
    # constructs `MT5Broker()` with no login, so `login == 0` — "which
    # account?" is unmeasured, and the policy correctly refuses an unknown
    # account (fail-closed) at place_order, the last gate before order_send.
    # This test observes magic attribution, not account identity, so name a
    # concrete tradable account. The policy source is untouched.
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "372044706")

    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    instance = MT5Broker(login=372044706, server="ValetaxIntl-Live2")
    instance._mt5 = fake
    instance.connected = True
    instance._available_symbols = {"EURUSD": ("EURUSD", 2)}
    instance._fake = fake
    return instance


def _order(strategy: str | None) -> Order:
    meta = {"strategy_name": strategy} if strategy else {}
    return Order(
        symbol="EURUSD", side="buy", quantity=0.01, order_type="market", metadata=meta
    )


def _last_magic(instance) -> int:
    return instance._fake.sent[-1]["magic"]


# ── the defect ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("strategy", ["smc", "aroon", "mean_rev", "brand_new_strategy"])
def test_each_strategy_gets_its_own_magic(broker, strategy):
    """Two strategies must not share a magic; that is the whole defect.

    Before the fix every one of these wrote 888888.
    """
    broker.place_order(_order(strategy))
    assert _last_magic(broker) == magic_for_strategy(strategy)


def test_distinct_strategies_get_distinct_magics(broker):
    """The 888888 collision is gone, not merely renamed."""
    magics = set()
    for strategy in ("smc", "aroon", "ensemble", "ict", "momentum"):
        broker.place_order(_order(strategy))
        magics.add(_last_magic(broker))
    assert len(magics) == 5


def test_magics_round_trip_back_to_the_strategy_name(broker):
    """A magic must be invertible, or the journal cannot label the row."""
    for strategy in ("smc", "aroon", "a_strategy_nobody_registered"):
        broker.place_order(_order(strategy))
        assert strategy_for_magic(_last_magic(broker)) == strategy


def test_only_ensemble_keeps_the_888888_magic(broker):
    """888888 is a real, legitimate value — it must not be broadly reused.

    Guarding this keeps a future refactor from re-introducing a shared default
    under a different name.
    """
    broker.place_order(_order("ensemble"))
    assert _last_magic(broker) == 888888


def test_unattributed_order_is_unknown_not_ensemble(broker):
    """No strategy must not become a positive 'ensemble' claim.

    This is the quieter half of the defect. Falling back to the constructor
    default asserted an origin we do not have.
    """
    broker.place_order(_order(None))
    assert _last_magic(broker) == UNKNOWN_MAGIC
    assert _last_magic(broker) != 888888


def test_unattributed_order_does_not_claim_a_strategy_comment(broker):
    """The old code defaulted the comment to the literal 'qna'."""
    broker.place_order(_order(None))
    assert broker._fake.sent[-1]["comment"] == ""


def test_explicit_connector_magic_is_preserved(broker):
    """A caller that deliberately sets a magic must still win.

    hedge_fund and the exchange adapter are non-strategy producers with fixed
    magics. Overriding them would break attribution the other way.
    """
    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    # login/server name a real tradable account so the account-policy gate in
    # place_order passes; this test is about the magic, not account identity.
    fixed = MT5Broker(
        magic=20260718,  # hedge_fund_v3
        login=372044706,
        server="ValetaxIntl-Live2",
    )
    fixed._mt5 = broker._fake
    fixed.connected = True
    fixed._available_symbols = {"EURUSD": ("EURUSD", 2)}
    fixed.place_order(_order(None))
    assert broker._fake.sent[-1]["magic"] == 20260718


# ── source-level guards ──────────────────────────────────────────────────


def test_write_site_does_not_use_self_magic_directly():
    """`"magic": self.magic` in the request dict is the original bug.

    Anchored on the dict literal so an unrelated `self.magic` reference
    elsewhere in the method does not make this vacuous or over-strict.
    """
    import ast

    tree = ast.parse(BROKER.read_text(encoding="utf-8"))
    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values):
            if (
                isinstance(key, ast.Constant)
                and key.value == "magic"
                and isinstance(value, ast.Attribute)
                and value.attr == "magic"
            ):
                offenders.append(getattr(value.value, "id", "?"))
    assert not offenders, f"request dict still writes self.magic at line(s) {offenders}"


def test_write_site_uses_the_registry():
    """Attribution must come from the single source of truth, not a local map."""
    source = BROKER.read_text(encoding="utf-8")
    assert "magic_for_strategy" in source
    assert "from quant_nanggroe.engine.magic_registry import" in source
