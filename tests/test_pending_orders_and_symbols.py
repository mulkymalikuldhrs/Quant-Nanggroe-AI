"""Pending-order cancellation and broker symbol detection.

Two properties are asserted here, and both are fail-closed properties — the
direction in which being wrong is expensive.

## Pending orders

A resting LIMIT/STOP order is invisible to every position-based risk check and
to the equity curve, yet it can still fill. So a book that reports flat is not
necessarily flat.

The distinction that matters throughout: **`None` means "could not ask the
broker", which is not "there were none".** MT5's `orders_get()` returns `None`
when the call itself fails and `[]` when the book is genuinely empty. Collapsing
those two is how a system concludes "nothing to cancel" while an order sits
resting, and it is asserted against directly below.

Cancelling is also asserted to be *risk-reducing*: `TRADE_ACTION_REMOVE` can
only reduce exposure. The module therefore must never gate itself behind the
permission gate — a gate there would strand the very orders it exists to clear.

## Broker symbols

The same pair is `EURUSD`, `EURUSD.vx`, `EURUSDm` or `EURUSD.pro` depending on
the broker. Two defects are pinned:

* `EURUSDm` must canonicalise to `EURUSD`, not `EURUSDM` — the latter is a
  different, untradeable string, and it silently stops resolving on every ECN.
* A symbol the terminal reports as DISABLED (`trade_mode == 0`) must never be
  reported as tradable. The lookup key is lowercased while the terminal's own
  name keeps its casing, and a case mismatch there silently falls through to a
  default of 4 (FULL) — turning an unmeasured value into a measured one.
"""

from __future__ import annotations

import types
from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.risk.pending_orders import (
    cancel_pending,
    enumerate_pending,
    plan_pending_cancels,
)
from quant_nanggroe.utils.broker_symbols import (
    BrokerSymbolMap,
    canonical,
    split_suffix,
)

SATURDAY = datetime(2026, 10, 3, 14, 0, tzinfo=timezone.utc)
WEDNESDAY = datetime(2026, 10, 7, 14, 0, tzinfo=timezone.utc)


class _Order:
    def __init__(self, ticket, symbol, price):
        self.ticket = ticket
        self.symbol = symbol
        self.type = "ORDER_TYPE_BUY_LIMIT"
        self.volume_current = 0.5
        self.price_open = price


class _Broker:
    TRADE_ACTION_REMOVE = 2
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010

    def __init__(self, orders, fail_on=()):
        self._orders = orders
        self._fail = set(fail_on)
        self.sent = []

    def orders_get(self):
        return self._orders

    def order_send(self, request):
        self.sent.append(request)
        if request["order"] in self._fail:
            return types.SimpleNamespace(retcode=10013, comment="Invalid request")
        return types.SimpleNamespace(retcode=10009, comment="Done")


# ── "Could not ask" is not "nothing there" ──────────────────────────────────

def test_a_failed_order_read_is_not_an_empty_book():
    """MT5 returns None on a failed call and [] on an empty book.

    If those collapse, the system concludes "nothing to cancel" while a
    resting order fills at the next open — which the position-based risk
    checks never see.
    """
    assert enumerate_pending(_Broker(None)) is None

    plan = plan_pending_cancels(_Broker(None), now=SATURDAY)
    assert plan.enumerable is False
    assert plan.should_cancel is False
    assert "NOT" in plan.reason  # the reason must not read as a clean book


def test_no_cancel_is_attempted_against_an_unreadable_broker():
    """An unreachable broker must produce zero order_send calls.

    Cancelling into a broker you cannot read is guessing, and guessing on the
    money path is the failure mode this repo keeps paying for.
    """
    broker = _Broker(None)
    result = cancel_pending(broker, plan_pending_cancels(broker, now=SATURDAY))
    assert result["attempted"] is False
    assert result["cancelled"] == 0
    assert broker.sent == []


def test_a_genuinely_empty_book_is_certain_and_needs_no_cancel():
    """The control: an empty book is a different, knowable fact."""
    plan = plan_pending_cancels(_Broker([]), now=SATURDAY)
    assert plan.enumerable is True
    assert plan.orders == []

    broker = _Broker([])
    result = cancel_pending(broker, plan_pending_cancels(broker, now=SATURDAY))
    assert result["attempted"] is False
    assert broker.sent == []


# ── Cancelling actually happens, and partially is visible ────────────────────

def test_resting_orders_are_cancelled_once_the_session_is_closed():
    broker = _Broker([_Order(111, "EURUSD.vx", 1.0950),
                      _Order(222, "GBPUSD.vx", 1.2500)])
    plan = plan_pending_cancels(broker, now=SATURDAY)
    assert plan.should_cancel is True

    result = cancel_pending(broker, plan)
    assert result["attempted"] is True
    assert result["cancelled"] == 2
    assert result["failed"] == 0
    # Every cancel must name the order it removed, by the broker's own ticket.
    assert {r["ticket"] for r in result["results"]} == {111, 222}


def test_a_partial_cancel_reports_itself_as_partial():
    """One refusal must not render as a clean book.

    Reporting a partial cancel as a success is how a resting order survives a
    "book is flat" log line.
    """
    broker = _Broker([_Order(111, "EURUSD.vx", 1.0950),
                      _Order(222, "GBPUSD.vx", 1.2500)], fail_on=(222,))
    result = cancel_pending(broker, plan_pending_cancels(broker, now=SATURDAY))
    assert result["cancelled"] == 1
    assert result["failed"] == 1


def test_resting_orders_survive_while_the_session_is_open():
    """No cancel without cause: an open session needs no clearing."""
    broker = _Broker([_Order(111, "EURUSD.vx", 1.0950)])
    plan = plan_pending_cancels(broker, now=WEDNESDAY)
    assert plan.session_state == "open"
    assert plan.should_cancel is False

    result = cancel_pending(broker, plan)
    assert result["attempted"] is False
    assert broker.sent == []


# ── Pending cancellation is risk-reducing and must not be gated ─────────────

def test_cancelling_does_not_require_trading_permission():
    """`TRADE_ACTION_REMOVE` can only reduce exposure.

    A gate here would refuse to clear resting orders at the session boundary,
    which is exactly the "protection that reads as present but cannot fire"
    defect. The module must not call enforce_trading_permission at all.
    """
    import inspect

    from quant_nanggroe.engine.risk import pending_orders

    source = inspect.getsource(pending_orders)
    assert "enforce_trading_permission" not in source
    assert "enforce_session_gate" not in source


# ── Broker symbol suffixes ──────────────────────────────────────────────────

@pytest.mark.parametrize(
    "raw,expected_base,expected_suffix",
    [
        ("EURUSD.vx", "EURUSD", "vx"),      # Valetax
        ("EUR-USD.vx", "EURUSD", "vx"),
        ("EURUSDm", "EURUSD", "m"),         # ECN — the trailing lowercase is a suffix
        ("EURUSD.pro", "EURUSD", "pro"),    # prop firm
        ("EURUSD", "EURUSD", ""),
    ],
)
def test_a_brokers_suffix_never_becomes_part_of_the_pair(raw, expected_base, expected_suffix):
    """`EURUSDm` must not canonicalise to `EURUSDM`.

    It would: six uppercase letters followed by a lowercase run is a suffix on
    every real broker. Treating the run as part of the pair produces a string
    no terminal hosts, and a strategy written against EURUSD then silently
    stops resolving on every ECN account.
    """
    assert canonical(raw) == expected_base
    assert split_suffix(raw) == (expected_base, expected_suffix)


def test_suffix_case_is_preserved_because_select_depends_on_it():
    """Valetax uses lowercase `.vx`; upper-casing it breaks symbol_select."""
    assert split_suffix("EURUSD.vx")[1] == "vx"


def test_the_terminals_own_list_decides_not_a_hardcoded_table():
    """A hardcoded suffix would send EURUSD to EURUSDm on a Valetax account."""
    valetax = BrokerSymbolMap.from_terminal(
        ["EURUSD.vx", "GBPUSD.vx", "USDJPY.vx", "XAUUSD.vx"],
        server="ValetaxIntl-Live2",
    )
    assert valetax.dominant_suffix == "vx"
    assert valetax.resolve("EURUSD").resolved == "EURUSD.vx"

    ecn = BrokerSymbolMap.from_terminal(["EURUSDm", "GBPUSDm", "USDJPYm"])
    assert ecn.resolve("EURUSD").resolved == "EURUSDm"


def test_a_disabled_symbol_is_never_reported_as_tradable():
    """`trade_mode == 0` means the terminal hosts it and will not trade it.

    The lookup key is lowercased while the terminal's own name keeps its
    casing. A case mismatch there falls through to a default of 4 (FULL),
    which is precisely an unmeasured value rendered as a measured one.
    """
    broker_map = BrokerSymbolMap.from_terminal(
        ["EURUSD", "EURUSD.vx"], trade_modes={"EURUSD": 0, "EURUSD.vx": 4}
    )
    resolution = broker_map.resolve("EURUSD")
    assert resolution.resolved == "EURUSD.vx", "must pick the FULL symbol, not the DISABLED one"
    assert resolution.resolved_ok is True


def test_a_pair_the_terminal_cannot_host_is_unresolved_not_guessed():
    """No fallback string, ever. A wrong guess trades the wrong instrument."""
    broker_map = BrokerSymbolMap.from_terminal(["EURUSD.vx"])
    resolution = broker_map.resolve("AUDNZD")
    assert resolution.resolved_ok is False
    assert resolution.source == "unresolved"
    assert resolution.resolved == "AUDNZD", "the canonical name, with ok=False"


def test_the_report_names_which_pairs_failed_so_an_operator_can_act():
    """A count is not actionable; the list of names is."""
    broker_map = BrokerSymbolMap.from_terminal(["EURUSD.vx", "GBPUSD.vx"])
    report = broker_map.report(["EURUSD", "GBPUSD", "AUDNZD", "USDJPY"])
    assert report["resolved"] == 2
    assert report["unresolved"] == 2
    assert sorted(report["unresolved_pairs"]) == ["AUDNZD", "USDJPY"]
    assert report["dominant_suffix"] == "vx"