"""Contract tests for the MT5X connector: transport, refusals, market data.

No live terminal is required — every test injects a fake ``subprocess.run``
through the ``runner=`` seam, so the suite proves the parsing and fail-closed
rules rather than the host's MT5 installation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from quant_nanggroe.connectors.broker_base import Order
from quant_nanggroe.connectors.mt5x_broker import (
    MT5XBroker,
    MT5XError,
    MT5XRefused,
    MT5XUnavailable,
    backend_selected,
)

_WORKER = str(Path(__file__).resolve())


def fake_runner(stdout="", stderr="", returncode=0, calls=None):
    def runner(cmd, **kwargs):
        if calls is not None:
            calls.append(list(cmd))
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)

    return runner


def make_broker(handler, *, login=5000001, server="MetaQuotes-Demo"):
    return MT5XBroker(
        login=login,
        server=server,
        binary=sys.executable,
        worker=_WORKER,
        runner=handler,
    )


_ACCOUNT = {"login": 5000001, "server": "MetaQuotes-Demo", "trade_mode": "demo"}


def account_body(**overrides):
    return json.dumps(
        {"ok": True, "result": {**_ACCOUNT, "balance": "1000.0", "equity": "1000.0", **overrides}}
    )


@pytest.fixture
def open_gates(monkeypatch):
    """Neutralise the shared halt/edge gates for CLI-mechanics tests.

    The real gates are exercised by the refusal tests below and by the
    order_gateway/trading_permission suites; this fixture keeps transport
    tests independent of the host's kill-switch file and market calendar.
    """
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_permission_gate",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_size_gate",
        lambda *a, **k: None,
    )


def _symbol(name, mode="full"):
    return {
        "name": name,
        "digits": 5,
        "point": "0.00001",
        "tick_size": "0.00001",
        "tick_value": "0.7",
        "contract_size": "100000.0",
        "volume_min": "0.01",
        "volume_max": "500.0",
        "volume_step": "0.01",
        "trade_mode": mode,
        "visible": False,
    }


# ── transport ─────────────────────────────────────────────────────────
def test_ok_payload_is_unwrapped():
    broker = make_broker(fake_runner(stdout=json.dumps({"ok": True, "result": {"healthy": True}})))
    assert broker._call("doctor") == {"healthy": True}


def test_bare_array_payload_is_returned():
    broker = make_broker(fake_runner(stdout=json.dumps([{"name": "EURUSD"}])))
    assert broker._call("market", "symbols") == [{"name": "EURUSD"}]


def test_ok_false_is_refused_even_at_exit_zero():
    payload = {"ok": False, "error": {"code": "permission_denied", "message": "read_only"}}
    broker = make_broker(fake_runner(stdout=json.dumps(payload)))
    with pytest.raises(MT5XRefused) as exc:
        broker._call("orders", "buy", "EURUSD", "--volume", "0.01")
    assert exc.value.code == "permission_denied"


def test_nonzero_exit_carries_code_and_exit_code():
    payload = {"ok": False, "error": {"code": "adapter_unavailable", "message": "no worker"}}
    broker = make_broker(fake_runner(stdout=json.dumps(payload), returncode=3))
    with pytest.raises(MT5XRefused) as exc:
        broker._call("doctor")
    assert exc.value.code == "adapter_unavailable"
    assert exc.value.exit_code == 3


def test_unparseable_output_is_not_success():
    broker = make_broker(fake_runner(stdout="Traceback: boom", returncode=0))
    with pytest.raises(MT5XError) as exc:
        broker._call("doctor")
    assert exc.value.code == "bad_output"


def test_error_json_on_stderr_is_used_when_stdout_is_empty():
    payload = {"ok": False, "error": {"code": "timeout", "message": "slow"}}
    broker = make_broker(fake_runner(stdout="", stderr=json.dumps(payload), returncode=1))
    with pytest.raises(MT5XRefused) as exc:
        broker._call("doctor")
    assert exc.value.code == "timeout"


def test_missing_binary_is_unavailable(monkeypatch):
    monkeypatch.setattr("quant_nanggroe.connectors.mt5x_broker.shutil.which", lambda _: None)
    broker = MT5XBroker(binary=str(Path(_WORKER) / "no-such-mt5x.exe"), worker=_WORKER)
    with pytest.raises(MT5XUnavailable):
        broker.connect()


def test_missing_worker_is_unavailable():
    broker = MT5XBroker(binary=sys.executable, worker=str(Path(_WORKER) / "no-such-worker.py"))
    with pytest.raises(MT5XUnavailable):
        broker.connect()


def test_connect_requires_healthy_doctor():
    broker = make_broker(fake_runner(stdout=json.dumps({"ok": True, "result": {"healthy": False}})))
    assert broker.connect() is False


def test_connect_populates_available_symbols_from_symbols_snapshot():
    def handler(cmd, **kwargs):
        if "doctor" in cmd:
            body = {"ok": True, "result": {"healthy": True}}
        elif "account" in cmd:
            body = json.loads(account_body())
        elif "symbols" in cmd:
            body = [_symbol("EURUSD"), _symbol("XAUUSD", mode="disabled")]
        else:  # pragma: no cover - unexpected command is a test bug
            raise AssertionError(cmd)
        return SimpleNamespace(stdout=json.dumps(body), stderr="", returncode=0)

    broker = make_broker(handler)
    assert broker.connect() is True
    assert broker._available_symbols == {
        "eurusd": ("EURUSD", 4),
        "xauusd": ("XAUUSD", 0),
    }


def test_connect_resolves_exness_appended_suffix_from_terminal_catalog():
    def handler(cmd, **kwargs):
        if "doctor" in cmd:
            body = {"ok": True, "result": {"healthy": True}}
        elif "account" in cmd:
            body = json.loads(account_body(server="Exness-Real"))
        elif "symbols" in cmd:
            body = [
                _symbol("XAUUSDm", mode="full"),
                _symbol("XAUUSDm2", mode="full"),
                _symbol("EURUSD", mode="disabled"),
            ]
        else:  # pragma: no cover - unexpected command is a test bug
            raise AssertionError(cmd)
        return SimpleNamespace(stdout=json.dumps(body), stderr="", returncode=0)

    broker = make_broker(handler, server="Exness-Real")
    assert broker.connect() is True
    assert broker.broker_identity.broker_id == "exness"
    assert broker.resolve_symbol("XAUUSD") == "XAUUSDm"


def test_connect_symbol_snapshot_failure_leaves_universe_empty():
    def handler(cmd, **kwargs):
        if "doctor" in cmd:
            body = {"ok": True, "result": {"healthy": True}}
        elif "account" in cmd:
            body = json.loads(account_body())
        elif "symbols" in cmd:
            body = {"ok": False, "error": {"code": "adapter_unavailable", "message": "no terminal"}}
        else:  # pragma: no cover - unexpected command is a test bug
            raise AssertionError(cmd)
        return SimpleNamespace(stdout=json.dumps(body), stderr="", returncode=0)

    broker = make_broker(handler)
    assert broker.connect() is True
    # Fail-closed: no invented symbols, so UniverseBuilder returns no pairs.
    assert broker._available_symbols == {}


# ── volume / symbol handling ──────────────────────────────────────────
@pytest.mark.parametrize(
    ("requested", "expected"),
    [(0.019, 0.01), (0.01, 0.01), (1.0, 1.0), (0.015, 0.01)],
)
def test_clamp_volume_rounds_down(requested, expected):
    broker = make_broker(fake_runner())
    assert broker._clamp_volume(requested, _symbol("EURUSD")) == pytest.approx(expected)


@pytest.mark.parametrize("requested", [0.0, -0.01, 0.001, 0.009])
def test_clamp_volume_refuses_below_minimum(requested):
    broker = make_broker(fake_runner())
    with pytest.raises(MT5XError):
        broker._clamp_volume(requested, _symbol("EURUSD"))


def test_resolve_symbol_prefers_tradeable_variant():
    symbols = [_symbol("XAUUSD", mode="disabled"), _symbol("XAUUSD.a", mode="full")]
    broker = make_broker(fake_runner(stdout=json.dumps(symbols)))
    assert broker.resolve_symbol("XAUUSD") == "XAUUSD.a"


def test_get_rates_keeps_mt5_structured_dtype():
    candles = [
        {"time": 1, "open": "1.0", "high": "1.1", "low": "0.9", "close": "1.05",
         "tick_volume": 10, "spread": 2, "real_volume": 0},
        {"time": 2, "open": "1.05", "high": "1.2", "low": "1.0", "close": "1.1",
         "tick_volume": 12, "spread": 3, "real_volume": 0},
    ]
    broker = make_broker(fake_runner(stdout=json.dumps(candles)))
    rates = broker.get_rates("EURUSD", 16385, 2)
    assert rates.dtype.names == (
        "time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume",
    )
    assert float(rates[-1]["close"]) == pytest.approx(1.1)
    assert int(rates[-1]["tick_volume"]) == 12


# ── orders ────────────────────────────────────────────────────────────
def test_place_order_refuses_non_market_types_before_submitting():
    calls = []
    broker = make_broker(fake_runner(stdout=json.dumps([_symbol("EURUSD")]), calls=calls))
    with pytest.raises(MT5XError) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01,
                                 order_type="limit", price=1.0))
    assert exc.value.code == "unsupported_order_type"
    assert all("orders" not in " ".join(cmd) for cmd in calls)


def test_place_order_returns_ticket_for_filled(open_gates):
    symbols = json.dumps([_symbol("EURUSD")])
    result = json.dumps({"ok": True, "result": {"status": "filled", "order_ticket": 42, "retcode": 0}})

    def handler(cmd, **kwargs):
        if "account" in cmd:
            return SimpleNamespace(stdout=account_body(), stderr="", returncode=0)
        body = symbols if "symbols" in cmd else result
        return SimpleNamespace(stdout=body, stderr="", returncode=0)

    broker = make_broker(handler)
    ticket = broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market", price=1.09))
    assert ticket == "42"


def test_place_order_rejected_status_is_refused(open_gates):
    def handler(cmd, **kwargs):
        if "account" in cmd:
            return SimpleNamespace(stdout=account_body(), stderr="", returncode=0)
        if "symbols" in cmd:
            return SimpleNamespace(stdout=json.dumps([_symbol("EURUSD")]), stderr="", returncode=0)
        body = {"ok": True, "result": {"status": "rejected", "retcode": 10018, "comment": "market closed"}}
        return SimpleNamespace(stdout=json.dumps(body), stderr="", returncode=0)

    broker = make_broker(handler)
    with pytest.raises(MT5XRefused) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market", price=1.09))
    assert exc.value.retcode == 10018


def test_place_order_without_ticket_is_ambiguous_not_success(open_gates):
    def handler(cmd, **kwargs):
        if "account" in cmd:
            return SimpleNamespace(stdout=account_body(), stderr="", returncode=0)
        if "symbols" in cmd:
            return SimpleNamespace(stdout=json.dumps([_symbol("EURUSD")]), stderr="", returncode=0)
        body = {"ok": True, "result": {"status": "filled", "retcode": 0}}
        return SimpleNamespace(stdout=json.dumps(body), stderr="", returncode=0)

    broker = make_broker(handler)
    with pytest.raises(MT5XRefused) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market", price=1.09))
    assert exc.value.code == "ambiguous_submission"


def test_get_current_price_uses_ask_for_buy_and_bid_for_sell():
    def handler(cmd, **kwargs):
        if "symbols" in cmd:
            return SimpleNamespace(stdout=json.dumps([_symbol("EURUSD")]), stderr="", returncode=0)
        return SimpleNamespace(
            stdout=json.dumps({"bid": "1.0905", "ask": "1.09053", "last": None, "volume": 0}),
            stderr="",
            returncode=0,
        )

    broker = make_broker(handler)
    assert broker.get_current_price("EURUSD", "buy") == pytest.approx(1.09053)
    assert broker.get_current_price("EURUSD", "sell") == pytest.approx(1.0905)


# ── terminal gates (P0 negative controls) ────────────────────────────
def _order_handler(calls, account=None, order=None):
    order = order or json.dumps(
        {"ok": True, "result": {"status": "filled", "order_ticket": 7, "retcode": 0}}
    )

    def handler(cmd, **kwargs):
        calls.append(list(cmd))
        if "account" in cmd:
            return SimpleNamespace(
                stdout=account if account is not None else account_body(),
                stderr="",
                returncode=0,
            )
        if "symbols" in cmd:
            return SimpleNamespace(stdout=json.dumps([_symbol("EURUSD")]), stderr="", returncode=0)
        return SimpleNamespace(stdout=order, stderr="", returncode=0)

    return handler


def test_active_kill_switch_refuses_before_the_cli(monkeypatch):
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused

    def halt(*args, **kwargs):
        raise OrderGatewayRefused("KILL_SWITCH_ACTIVE: trading is halted")

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate", halt
    )
    calls = []
    broker = make_broker(_order_handler(calls))
    with pytest.raises(MT5XRefused) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market"))
    assert exc.value.code == "gate_refused"
    assert not any("orders" in cmd for cmd in calls)


def test_live_account_outside_allowlist_is_refused_before_the_cli(monkeypatch):
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "11111111")
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    calls = []
    broker = make_broker(
        _order_handler(calls, account=account_body(trade_mode="real", login=5000001))
    )
    with pytest.raises(MT5XError) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market"))
    assert exc.value.code == "account_policy_refused"
    assert not any("orders" in cmd for cmd in calls)


def test_identity_change_between_connect_and_order_is_refused(monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    calls = []
    broker = make_broker(_order_handler(calls, account=account_body(login=6000002)))
    with pytest.raises(MT5XError) as exc:
        broker.place_order(Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market"))
    assert exc.value.code == "account_identity_changed"
    assert not any("orders" in cmd for cmd in calls)


def test_missing_edge_evidence_refuses_opening_order(monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    calls = []
    broker = make_broker(_order_handler(calls))
    with pytest.raises(MT5XRefused) as exc:
        broker.place_order(
            Order(
                symbol="EURUSD",
                side="buy",
                quantity=0.01,
                order_type="market",
                metadata={"strategy": "unadmitted_demo_strategy"},
            )
        )
    assert exc.value.code == "gate_refused"
    assert not any("orders" in cmd for cmd in calls)


def test_risk_reducing_order_passes_the_edge_gate(monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    calls = []
    broker = make_broker(_order_handler(calls))
    broker.get_positions = lambda: [
        SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01)
    ]
    ticket = broker.place_order(
        Order(
            symbol="EURUSD",
            side="sell",
            quantity=0.01,
            order_type="market",
            metadata={"reduce_only": True},
        )
    )
    assert ticket == "7"
    assert any("orders" in cmd for cmd in calls)


def test_size_veto_refuses_opening_order_before_cli(monkeypatch):
    """Negative control: a size veto at the connector must stop the CLI.

    The real ``enforce_size_gate`` -> ``RiskManager.check_trade`` path runs; only
    the verdict is forced so the test is deterministic and needs no broker.
    """
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_permission_gate",
        lambda *a, **k: None,
    )
    from quant_nanggroe.engine.execution import builder

    class _RegisteredRisk:
        def get_risk_manager_for(self, login):
            return RiskManager() if int(login) == 5000001 else None

    monkeypatch.setattr(
        builder, "get_execution_manager_if_built", lambda: _RegisteredRisk()
    )
    monkeypatch.setattr(
        RiskManager,
        "check_trade",
        lambda *a, **k: {"verdict": "VETOED", "reason": "TEST_OVERSIZE"},
    )
    calls: list[list[str]] = []
    broker = make_broker(_order_handler(calls))
    with pytest.raises(MT5XRefused) as exc:
        broker.place_order(
            Order(
                symbol="EURUSD",
                side="buy",
                quantity=500.0,
                order_type="market",
                price=1.09,
            )
        )
    assert exc.value.code == "size_refused"
    assert "TEST_OVERSIZE" in str(exc.value)
    assert not any("orders" in cmd for cmd in calls)


def test_reduce_only_skips_the_size_gate(monkeypatch):
    """Risk-reducing orders must stay reachable while new risk is gated."""
    from quant_nanggroe.engine.execution import order_gateway

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_kill_switch_gate",
        lambda *a, **k: None,
    )

    def _must_not_run(*args, **kwargs):
        raise AssertionError("size gate ran for a risk-reducing order")

    monkeypatch.setattr(order_gateway, "enforce_size_gate", _must_not_run)
    calls: list[list[str]] = []
    broker = make_broker(_order_handler(calls))
    broker.get_positions = lambda: [
        SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01)
    ]
    ticket = broker.place_order(
        Order(
            symbol="EURUSD",
            side="sell",
            quantity=0.01,
            order_type="market",
            metadata={"reduce_only": True},
        )
    )
    assert ticket == "7"
    assert any("orders" in cmd for cmd in calls)


# ── backend selection ─────────────────────────────────────────────────
def test_backend_selected_is_explicit(monkeypatch):
    monkeypatch.delenv("QNA_BROKER_BACKEND", raising=False)
    monkeypatch.delenv("QNA_MT5X_ENABLED", raising=False)
    assert backend_selected() is False
    monkeypatch.setenv("QNA_BROKER_BACKEND", "mt5x")
    assert backend_selected() is True
    monkeypatch.delenv("QNA_BROKER_BACKEND")
    monkeypatch.setenv("QNA_MT5X_ENABLED", "1")
    assert backend_selected() is True
