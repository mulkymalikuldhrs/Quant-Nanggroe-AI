"""Multi-terminal copytrade: each terminal path wires a distinct broker.

Tests that `build_execution_manager(allow_live=True)` can wire multiple MT5
brokers, each connected via its own terminal_path, with per-terminal account
identity and per-terminal symbol suffixes (e.g. XAUUSDc vs XAUUSDm).

Hermetic: no real MT5 session is opened. `MetaTrader5` is mocked via sys.modules,
`discover_accounts` is patched to return fake discovered accounts, and the
builder singleton is reset per-test.
"""
from __future__ import annotations

import asyncio
import os
import sys
import types
from unittest.mock import patch

import pytest

from quant_nanggroe.engine.execution.account_discovery import DiscoveredAccount
from quant_nanggroe.engine.execution.account_type import AccountType

# ── Fake MT5 module ──────────────────────────────────────────────────────────

class _FakeMT5:
    """Process-global fake for `import MetaTrader5 as mt5`.

    One instance serves all brokers in a single build. `initialize` is called
    with a `path=` keyword that identifies which terminal is being attached to.
    The fake tracks the active terminal so `account_info()` and `symbols_get()`
    return the correct per-terminal account and symbol set.
    """

    TRADE_RETCODE_DONE = 10009
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2

    def __init__(self):
        self._terminals: dict[str, dict] = {}
        self._active: str | None = None
        self.initialize_calls: list[dict] = []

    def register_terminal(self, path: str, login: int, server: str,
                          trade_mode: int = 0, symbols: list[str] | None = None):
        """Register a fake terminal identified by its exe path."""
        norm = os.path.normpath(path)
        self._terminals[norm] = {
            "info": types.SimpleNamespace(
                login=login, server=server, trade_mode=trade_mode,
                balance=10000.0, equity=10000.0, margin_free=10000.0,
                currency="USD",
            ),
            "symbols": symbols or [],
        }

    def initialize(self, **kwargs):
        self.initialize_calls.append(kwargs)
        path = kwargs.get("path", "")
        norm = os.path.normpath(path)
        if norm in self._terminals:
            self._active = norm
            return True
        # Unknown terminal path
        self._active = None
        return False

    def last_error(self):
        return (0, "no error")

    def shutdown(self):
        self._active = None

    def account_info(self):
        if self._active is None or self._active not in self._terminals:
            return None
        return self._terminals[self._active]["info"]

    def symbols_get(self):
        if self._active is None or self._active not in self._terminals:
            return []
        out = []
        for sym in self._terminals[self._active]["symbols"]:
            out.append(types.SimpleNamespace(
                name=sym, trade_mode=4,  # FULL
            ))
        return out

    def symbol_select(self, symbol, add=True):
        return True

    def symbol_info(self, symbol):
        return types.SimpleNamespace(
            volume_min=0.01, volume_max=100.0, volume_step=0.01,
            filling_mode=1, digits=5, point=0.00001,
        )

    def symbol_info_tick(self, symbol):
        return types.SimpleNamespace(ask=1.5, bid=1.4)

    def order_send(self, req):
        raise AssertionError("these tests must never reach order_send")


# ── Fixtures ─────────────────────────────────────────────────────────────────

# Distinct terminal paths (using forward slashes for cross-platform test stability)
TERMINAL1_DIR = "/fake/Terminal1"
TERMINAL2_DIR = "/fake/Terminal2"
TERMINAL1_EXE = TERMINAL1_DIR + "/terminal64.exe"
TERMINAL2_EXE = TERMINAL2_DIR + "/terminal64.exe"


@pytest.fixture
def fake_mt5():
    """A fresh _FakeMT5 registered as MetaTrader5 in sys.modules."""
    fake = _FakeMT5()
    fake.register_terminal(
        path=TERMINAL1_EXE,
        login=113901763, server="Server1-Demo",
        trade_mode=0,  # DEMO
        symbols=["XAUUSDc", "XAUUSDm", "EURUSDc", "EURUSDm"],
    )
    fake.register_terminal(
        path=TERMINAL2_EXE,
        login=113901764, server="Server2-Demo",
        trade_mode=0,  # DEMO
        symbols=["XAUUSDc", "XAUUSDm", "GBPUSDc", "GBPUSDm"],
    )
    return fake


@pytest.fixture
def patched_build_env(monkeypatch, fake_mt5):
    """Patch everything build_execution_manager touches.

    - Mock MetaTrader5 in sys.modules so MT5Broker.connect() attaches to our fake.
    - Patch discover_accounts to return 2 DiscoveredAccount objects.
    - Patch record_account to avoid touching the real ledger.
    - Reset the builder singleton so a second call re-builds.
    """
    import quant_nanggroe.engine.execution.builder as builder_mod

    # Mock the MetaTrader5 module
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)

    # Two discovered accounts — each with its own terminal path
    discovered = [
        DiscoveredAccount(
            login=113901763, server="Server1-Demo", name="Terminal1",
            terminal_path=TERMINAL1_DIR,
            account_type=AccountType.DEMO,
        ),
        DiscoveredAccount(
            login=113901764, server="Server2-Demo", name="Terminal2",
            terminal_path=TERMINAL2_DIR,
            account_type=AccountType.DEMO,
        ),
    ]

    # Patch discover_accounts at the import site inside build_execution_manager
    import quant_nanggroe.engine.execution.account_discovery as disc_mod
    monkeypatch.setattr(disc_mod, "discover_accounts", lambda extra=None: list(discovered))

    # Patch record_account to avoid touching the real ledger
    import quant_nanggroe.engine.execution.account_ledger as ledger_mod
    # P1.1 fix: patch load_ledger to return tradable=True for test accounts
    def _fake_load_ledger():
        return {
            "mt5:113901763": {"login": 113901763, "server": "Server1-Demo", "tradable": True},
            "mt5:113901764": {"login": 113901764, "server": "Server2-Demo", "tradable": True},
        }
    monkeypatch.setattr(ledger_mod, "load_ledger", _fake_load_ledger)
    # Never write test accounts to the real ledger on disk.
    monkeypatch.setattr(ledger_mod, "record_account", lambda *a, **k: None)

    # Reset the builder singleton so build_execution_manager re-runs
    builder_mod._em_singleton = None
    builder_mod._connection_tasks.clear()
    builder_mod._execution_backend_status = "unknown"

    # Ensure QNA_ALLOW_PAPER is not set so we don't get a paper fallback path
    monkeypatch.delenv("QNA_ALLOW_PAPER", raising=False)
    # Isolate the account allowlist: importing quant_nanggroe.api.app elsewhere in
    # the session runs load_dotenv() (api/app.py:25), which injects the host's
    # real QNA_TRADABLE_ACCOUNTS (a single login) into os.environ. Without this
    # delenv the second terminal (113901764) is refused as analysis-only and the
    # multi-terminal wiring tests measure the host .env, not the code.
    monkeypatch.delenv("QNA_TRADABLE_ACCOUNTS", raising=False)
    # Set QNA_LIVE_TRADING so allow_live resolves True even if not passed
    monkeypatch.setenv("QNA_LIVE_TRADING", "1")

    yield discovered

    # Restore singleton
    builder_mod._em_singleton = None


@pytest.fixture(autouse=True)
def _reset_singleton():
    """Ensure the builder singleton is reset between tests."""
    import quant_nanggroe.engine.execution.builder as builder_mod
    builder_mod._em_singleton = None
    builder_mod._connection_tasks.clear()
    yield
    builder_mod._em_singleton = None
    builder_mod._connection_tasks.clear()


# ── Tests ────────────────────────────────────────────────────────────────────

def test_multiterminal_wires_two_distinct_brokers(patched_build_env, fake_mt5):
    """Two discovered terminals with different logins must produce two brokers."""
    from quant_nanggroe.engine.execution.builder import build_execution_manager

    em = build_execution_manager(allow_live=True)

    brokers = em.get_brokers()
    assert len(brokers) == 2, (
        f"expected 2 brokers, got {len(brokers)}: {list(brokers.keys())}"
    )


def test_multiterminal_brokers_have_distinct_names(patched_build_env, fake_mt5):
    """Each broker must be registered under a unique name to avoid key collision."""
    from quant_nanggroe.engine.execution.builder import build_execution_manager

    em = build_execution_manager(allow_live=True)

    brokers = em.get_brokers()
    names = sorted(brokers.keys())
    assert len(names) == 2, f"duplicate broker names: {names}"
    assert "mt5-113901763" in names
    assert "mt5-113901764" in names


def test_multiterminal_brokers_connected_via_distinct_terminal_paths(
    patched_build_env, fake_mt5
):
    """Each MT5Broker must have initialized the correct terminal path."""
    from quant_nanggroe.engine.execution.builder import build_execution_manager

    em = build_execution_manager(allow_live=True)

    brokers = em.get_brokers()

    # Each MT5ExecutionBroker wraps an MT5Broker; check the underlying terminal_path
    terminal_paths = []
    for broker in brokers.values():
        mt5_handle = broker._mt5  # MT5Broker
        tp = getattr(mt5_handle, "terminal_path", "")
        terminal_paths.append(tp)

    # One broker should have been created with Terminal1 dir, another with Terminal2 dir
    assert any("Terminal1" in tp for tp in terminal_paths), (
        f"Terminal1 not found in terminal paths: {terminal_paths}"
    )
    assert any("Terminal2" in tp for tp in terminal_paths), (
        f"Terminal2 not found in terminal paths: {terminal_paths}"
    )


def test_multiterminal_brokers_resolve_distinct_suffixes(patched_build_env, fake_mt5):
    """Broker 1 has EURUSD symbols, Broker 2 has GBPUSD symbols — per-broker snapshot."""
    from quant_nanggroe.engine.execution.builder import build_execution_manager

    em = build_execution_manager(allow_live=True)

    brokers = em.get_brokers()

    # Terminal1 has EURUSD*, Terminal2 has GBPUSD* — verify each broker
    # resolved symbols from its OWN terminal, not a shared one.
    syms_broker1 = set()
    syms_broker2 = set()
    for broker in brokers.values():
        mt5_handle = broker._mt5
        avail = getattr(mt5_handle, "_available_symbols", {})
        broker_syms = set(avail.keys()) if avail else set()
        tp = getattr(mt5_handle, "terminal_path", "")
        if "Terminal1" in tp:
            syms_broker1 = broker_syms
        elif "Terminal2" in tp:
            syms_broker2 = broker_syms

    assert syms_broker1, f"Broker1 (Terminal1) has no symbols: {syms_broker1}"
    assert syms_broker2, f"Broker2 (Terminal2) has no symbols: {syms_broker2}"
    # Terminal1 has EURUSD*, Terminal2 has GBPUSD*
    assert any("eurusd" in s for s in syms_broker1), (
        f"Terminal1 should have EURUSD symbols: {syms_broker1}"
    )
    assert any("gbpusd" in s for s in syms_broker2), (
        f"Terminal2 should have GBPUSD symbols: {syms_broker2}"
    )


def test_multiterminal_from_terminal_path_classmethod(fake_mt5):
    """from_terminal_path constructs a broker that connects via the path."""
    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    # Register a terminal at the exe path
    test_exe = "/fake/TestTerminal/terminal64.exe"
    fake_mt5.register_terminal(
        path=test_exe,
        login=555555, server="TestServer", trade_mode=2,
        symbols=["EURUSD"],
    )
    sys.modules["MetaTrader5"] = fake_mt5
    try:
        broker = MT5Broker.from_terminal_path("/fake/TestTerminal")
        assert broker.terminal_path == "/fake/TestTerminal"
        assert broker.login == 0  # no credential login provided
        assert broker.password == ""
        assert broker.connected is False

        result = broker.connect()
        assert result is True
        assert broker.connected is True
        assert broker.login == 555555
        assert broker.server == "TestServer"
        assert broker.account_type is AccountType.LIVE
    finally:
        sys.modules.pop("MetaTrader5", None)


def test_multiterminal_init_accepts_terminal_path():
    """MT5Broker.__init__ accepts terminal_path and stores it."""
    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    b = MT5Broker(terminal_path="/fake/MyTerminal")
    assert b.terminal_path == "/fake/MyTerminal"
    assert b.login == 0
    assert b.password == ""


def test_multiterminal_no_singleton_returned(patched_build_env, fake_mt5):
    """build_execution_manager returns the freshly built EM, not a stale singleton."""
    import quant_nanggroe.engine.execution.builder as builder_mod
    from quant_nanggroe.engine.execution.builder import build_execution_manager

    em = build_execution_manager(allow_live=True)
    assert em is not None
    assert builder_mod._em_singleton is em
