"""The trailing-stop applier must be REACHABLE from the live path, and gated.

A safe applier nothing calls leaves the original defect in place. These
assert OBSERVABLE BEHAVIOUR only: whether a broker `modify_position` was
actually issued, and with what ticket and stop. None of them assert on source
text, file contents, line numbers, or the presence of a call site — an
assertion that a string appears in a file would pass for a call in dead code
and would prove nothing about the broker.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "qna_autonomous_cycle.py"


class FakeBroker:
    """Records every modify_position. The only broker used in these tests."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    async def modify_position(
        self, ticket: int, stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        self.calls.append({"ticket": ticket, "sl": stop_loss, "tp": take_profit})
        return {"success": True}


class FakeKillSwitch:
    """LEVEL_3 is the case that must never send: can_hold_positions() False."""

    def __init__(self, *, active: bool = False, can_hold: bool = True) -> None:
        self.is_active = active
        self._can_hold = can_hold

    def can_hold_positions(self) -> bool:
        return self._can_hold

    def can_trade(self) -> bool:
        return not self.is_active


class StubTrailingManager:
    """One computed stop, and a `update()` that returns no close signal."""

    def __init__(self, stop: float, symbol: str = "XAUUSD") -> None:
        state = type("S", (), {"current_stop": stop})()
        self._positions = {symbol: state}

    def update(self, symbol: str, price: float, atr: Optional[float] = None):
        return None

    def get_stop_price(self, symbol: str) -> Optional[float]:
        s = self._positions.get(symbol)
        return s.current_stop if s else None


class StubEM:
    def __init__(self, broker: Any, kill_switch: Any = None) -> None:
        self._brokers = {"mt5": broker}
        self._kill_switch = kill_switch


class StubPipeline:
    """Carries only what the real methods read.

    The real AutonomousPipeline is never constructed: it boots services, a
    broker, and — with QNA_LIVE_TRADING=1 in the environment — arms live
    trading. The REAL `_trailing_step` and `_apply_trailing_stops` are bound
    onto this stub, so the executed code is production code.
    """

    def __init__(self, em: Any, trailing: Any, positions: List[Dict[str, Any]]) -> None:
        self._em = em
        self._trailing_stop = trailing
        self._positions = positions
        self._active_strategy_name = "rsi_macd"

    def _open_positions_broker_truth(self, symbol: str) -> List[Dict[str, Any]]:
        return self._positions

    async def _trailing_step(self, df, symbol, current_price, regime, steps):
        from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
        return await AutonomousPipeline._trailing_step(
            self, df, symbol, current_price, regime, steps
        )

    async def _apply_trailing_stops(self, symbol: str, current_price: float) -> int:
        from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
        return await AutonomousPipeline._apply_trailing_stops(
            self, symbol, current_price
        )


def permission_file(tmp_path: Path, *, allowed: bool) -> Path:
    if allowed:
        payload = {"version": 1, "strategies": {"rsi_macd": {
            "oos_profit_factor": 1.85, "oos_trades": 320,
            "oos_profit_factor_basis": "net",
            "oos_profit_factor_gross": 2.0,
            "evidence_schema": "v2",
            "wf_refit_per_fold": True,
            "wf_warmup_bars": 50,
            "wf_purge_bars": 50,
            "wf_embargo_bars": 50,
            "deflated_sharpe_ratio": 0.83,
            "pbo": 0.22,
            "trade_list_sha256": "a" * 64,
            # Evidence freshness is part of the v2 contract
            # (trading_permission.py:366-378): an entry with no `measured_at`
            # is refused EVIDENCE_TIMESTAMP_REQUIRED, and a naive one would
            # crash the age arithmetic. Fresh UTC per run so it is never stale.
            "measured_at": datetime.now(timezone.utc).isoformat(),
        }}}
    else:
        payload = {"version": 1, "strategies": {}}
    path = tmp_path / "trading_permission.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def long_pos(**kw: Any) -> Dict[str, Any]:
    base = {"ticket": 42, "symbol": "XAUUSD", "side": "buy",
            "stop_price": 0.0, "current_price": 2100.0}
    base.update(kw)
    return base


class FakeFrame:
    """Minimal stand-in for the OHLCV frame; no ATR path is needed."""

    def __init__(self) -> None:
        self.columns = ["open", "high", "low", "close", "volume"]

    def __len__(self) -> int:
        return 3


@pytest.fixture(autouse=True)
def _permission(monkeypatch, tmp_path):
    """Route the applier's evidence load at a tmp file, never the repo's.

    Defaults to ALLOWED so the send tests exercise the path end-to-end;
    individual tests override it to assert a denial blocks the send.
    """
    import quant_nanggroe.engine.risk.trading_permission as tp

    def _install(allowed: bool):
        def _load(path=None):
            return tp.load_permission(permission_file(tmp_path, allowed=allowed))
        monkeypatch.setattr(
            "quant_nanggroe.engine.risk.trailing_stop_broker.load_permission", _load
        )

    _install(True)
    return _install


def _pipeline(*, positions, kill_switch=None, stop=2080.0, broker=None):
    broker = broker if broker is not None else FakeBroker()
    em = StubEM(broker, kill_switch)
    return StubPipeline(em, StubTrailingManager(stop), positions), broker


# ── the live cycle path reaches the broker ────────────────────────────

@pytest.mark.asyncio
async def test_cycle_step_sends_a_tightening_stop_to_the_broker():
    """Drive the real _trailing_step and observe the broker call."""
    pipe, broker = _pipeline(positions=[long_pos()])
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == [{"ticket": 42, "sl": 2080.0, "tp": None}]


@pytest.mark.asyncio
async def test_cycle_step_sends_the_broker_the_trailing_managers_stop():
    """The value sent is the manager's computed stop, not a constant."""
    pipe, broker = _pipeline(positions=[long_pos()], stop=2091.5)
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert [c["sl"] for c in broker.calls] == [2091.5]


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_no_position_is_tracked():
    pipe, broker = _pipeline(positions=[])
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == []


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_without_a_broker_modify_api():
    """No modify API means no send — never a hand-rolled order_send."""
    em = StubEM(object(), None)
    pipe = StubPipeline(em, StubTrailingManager(2080.0), [long_pos()])
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_without_a_trailing_manager():
    broker = FakeBroker()
    pipe = StubPipeline(StubEM(broker), None, [long_pos()])
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == []


# ── every gate still blocks the live path ─────────────────────────────

@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_kill_switch_is_level_3():
    """LEVEL_3 forbids holding: nothing may be sent, justification or not."""
    pipe, broker = _pipeline(
        positions=[long_pos()], kill_switch=FakeKillSwitch(active=True, can_hold=False),
    )
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == [], "LEVEL_3 must not send even a risk-reducing tighten"


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_permission_is_denied(_permission):
    """Driven through the CYCLE, not apply_stop in isolation."""
    _permission(False)
    pipe, broker = _pipeline(positions=[long_pos()])
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == [], "denied permission must reach no broker modify"


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_the_strategy_is_not_the_validated_one(_permission):
    """The cycle names a strategy; an unvalidated one must not gain a stop."""
    _permission(True)
    pipe, broker = _pipeline(positions=[long_pos()])
    pipe._active_strategy_name = "never_validated_strategy"
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == []


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_side_is_unknown():
    """A position with no usable side must not be sent."""
    pipe, broker = _pipeline(
        positions=[{"ticket": 42, "symbol": "XAUUSD", "side": "",
                    "stop_price": 0.0, "current_price": 2100.0}],
    )
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == []


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_the_stop_would_loosen():
    pipe, broker = _pipeline(positions=[long_pos(stop_price=2090.0)], stop=2080.0)
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == [], "a loosening stop must never reach the broker"


@pytest.mark.asyncio
async def test_cycle_step_sends_nothing_when_the_broker_already_has_that_stop():
    pipe, broker = _pipeline(positions=[long_pos(stop_price=2080.0)], stop=2080.0)
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert broker.calls == []


@pytest.mark.asyncio
async def test_cycle_step_honours_the_zero_sl_sentinel_as_no_protection():
    """sl=0.0 is MT5's no-stop sentinel: a real stop must still be sent."""
    pipe, broker = _pipeline(positions=[long_pos(stop_price=0.0)], stop=2080.0)
    await pipe._trailing_step(FakeFrame(), "XAUUSD", 2100.0, "unknown", [])
    assert [c["sl"] for c in broker.calls] == [2080.0]


# ── the operator script cannot write a stop without the gates ─────────

def _load_script():
    spec = importlib.util.spec_from_file_location("qna_cycle_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _script_fakes():
    """A fake MT5 whose order_send RECORDS, so an ungated write is observable."""

    class FakeTick:
        bid, ask = 2100.0, 2100.0

    class FakeMT5:
        ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
        TRADE_ACTION_SLTP, TRADE_ACTION_DEAL = 2, 1
        TRADE_RETCODE_DONE = 10009
        ORDER_FILLING_FOK, ORDER_TIME_GTC = 0, 0

        def __init__(self) -> None:
            self.raw_sends: List[Dict[str, Any]] = []

        def positions_get(self):
            return [type("P", (), {"symbol": "XAUUSD", "type": 0, "price_open": 2000.0,
                                   "sl": 0.0, "tp": 0.0, "volume": 0.01,
                                   "ticket": 42})()]

        def symbol_info_tick(self, sym):
            return FakeTick()

        def order_send(self, request):
            self.raw_sends.append(request)
            return type("R", (), {"retcode": self.TRADE_RETCODE_DONE,
                                  "comment": "Done"})()

    return FakeMT5()


@pytest.mark.asyncio
async def test_script_manage_trailing_sends_no_raw_order_send(tmp_path, _permission):
    """With a real applier wired, the script itself issues no raw order_send."""
    module = _load_script()
    from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager

    mt5 = _script_fakes()
    mgr = TrailingStopManager(state_file=tmp_path / "ts.json")
    mgr.config.activation_pct = 0.01
    mgr.config.trail_pct = 0.01

    broker = FakeBroker()
    from quant_nanggroe.engine.risk.trailing_stop_broker import TrailingStopApplier
    applier = TrailingStopApplier(broker)

    assert await module.manage_trailing(mt5, mgr, applier, strategy="rsi_macd") == 1
    assert mt5.raw_sends == [], "the script must not write the stop itself"
    assert broker.calls, "the stop must be issued by the applier instead"


@pytest.mark.asyncio
async def test_script_manage_trailing_writes_nothing_without_an_applier(tmp_path):
    """No applier => no writes at all, not a fallback to a raw order_send."""
    module = _load_script()
    from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager

    mt5 = _script_fakes()
    mgr = TrailingStopManager(state_file=tmp_path / "ts.json")

    await module.manage_trailing(mt5, mgr, None)
    assert mt5.raw_sends == [], "a missing applier must mean zero broker writes"


@pytest.mark.asyncio
async def test_script_manage_trailing_writes_nothing_when_permission_denied(tmp_path, _permission):
    """The gates bind the script's path exactly as they bind the cycle's."""
    _permission(False)
    module = _load_script()
    from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager
    from quant_nanggroe.engine.risk.trailing_stop_broker import TrailingStopApplier

    mt5 = _script_fakes()
    mgr = TrailingStopManager(state_file=tmp_path / "ts.json")
    broker = FakeBroker()

    assert await module.manage_trailing(
        mt5, mgr, TrailingStopApplier(broker), strategy="rsi_macd",
    ) == 0
    assert broker.calls == []
    assert mt5.raw_sends == []


@pytest.mark.asyncio
async def test_script_manage_trailing_respects_a_level_3_halt(tmp_path):
    """The gates apply to the script's path exactly as they do the cycle's."""
    module = _load_script()
    from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager
    from quant_nanggroe.engine.risk.trailing_stop_broker import TrailingStopApplier

    mt5 = _script_fakes()
    mgr = TrailingStopManager(state_file=tmp_path / "ts.json")

    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker, kill_switch=FakeKillSwitch(active=True, can_hold=False),
    )
    assert await module.manage_trailing(mt5, mgr, applier) == 0
    assert broker.calls == []
    assert mt5.raw_sends == []